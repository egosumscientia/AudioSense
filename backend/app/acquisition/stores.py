"""Registro append-only idempotente para variables y eventos (F09.2).

Cada linea es un JSON canonico con ``key`` y ``payload``; el campo ``_sha256``
protege la linea. La recuperacion descarta solo la cola invalida y deduplica
por clave. No sustituye al ``SegmentStore`` de F09.0: las senales muestreadas
siguen persistiendose en segmentos con CRC32 y SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

MAX_LINE_BYTES = 1 << 20


def _canonical(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(key: str, payload: Dict[str, Any]) -> str:
    hasher = hashlib.sha256()
    hasher.update(key.encode("utf-8"))
    hasher.update(b"\x00")
    hasher.update(_canonical(payload))
    return hasher.hexdigest()


@dataclass(frozen=True)
class AppendOutcome:
    written: bool
    duplicate: bool
    record_bytes: int


@dataclass(frozen=True)
class StoreRecovery:
    records: int
    duplicates_removed: int
    corrupt_lines: int
    truncated_bytes: int
    keys: Tuple[str, ...]

    def summary(self) -> Dict[str, Any]:
        return {
            "records": self.records,
            "duplicates_removed": self.duplicates_removed,
            "corrupt_lines": self.corrupt_lines,
            "truncated_bytes": self.truncated_bytes,
            "keys": len(self.keys),
        }


class IdempotentJsonlStore:
    """JSONL append-only por clave, con verificacion de integridad."""

    def __init__(self, path: Path | str, *, fsync_each: bool = False):
        self.path = Path(path)
        self.fsync_each = bool(fsync_each)
        self._lock = threading.RLock()
        self._file = None
        self._seen: Set[str] = set()
        self.records_written = 0
        self.duplicates_rejected = 0
        self.bytes_written = 0
        self.recovery: Optional[StoreRecovery] = None
        self.opened = False

    def open(self) -> StoreRecovery:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.recovery = self._recover()
        for key in self.recovery.keys:
            self._seen.add(key)
        self._file = open(self.path, "ab", buffering=0)
        self.opened = True
        return self.recovery

    def _recover(self) -> StoreRecovery:
        if not self.path.exists():
            return StoreRecovery(0, 0, 0, 0, ())
        raw = self.path.read_bytes()
        offset = 0
        valid_end = 0
        records = 0
        duplicates = 0
        corrupt = 0
        keys: List[str] = []
        seen: Set[str] = set()
        while offset < len(raw):
            newline = raw.find(b"\n", offset)
            if newline < 0:
                corrupt += 1
                break
            line = raw[offset:newline]
            try:
                if len(line) > MAX_LINE_BYTES:
                    raise ValueError("linea excesiva")
                obj = json.loads(line.decode("utf-8"))
                key = str(obj["key"])
                payload = obj["payload"]
                digest = str(obj.pop("_sha256"))
                if not isinstance(payload, dict):
                    raise ValueError("payload no es objeto")
                if _digest(key, payload) != digest:
                    raise ValueError("SHA-256 no coincide")
            except (ValueError, KeyError, TypeError, UnicodeDecodeError):
                corrupt += 1
                break
            offset = newline + 1
            valid_end = offset
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            keys.append(key)
            records += 1
        truncated = len(raw) - valid_end
        if truncated > 0:
            os.truncate(self.path, valid_end)
        return StoreRecovery(records, duplicates, corrupt, truncated, tuple(keys))

    def append(self, key: str, payload: Dict[str, Any]) -> AppendOutcome:
        if not key:
            raise ValueError("key es obligatoria")
        with self._lock:
            if not self.opened:
                self.open()
            if key in self._seen:
                self.duplicates_rejected += 1
                return AppendOutcome(False, True, 0)
            body = {
                "key": key,
                "payload": payload,
                "_sha256": _digest(key, payload),
            }
            line = _canonical(body) + b"\n"
            if len(line) > MAX_LINE_BYTES:
                raise ValueError("registro excede el limite de linea")
            assert self._file is not None
            self._file.write(line)
            self._file.flush()
            if self.fsync_each:
                os.fsync(self._file.fileno())
            self._seen.add(key)
            self.records_written += 1
            self.bytes_written += len(line)
            return AppendOutcome(True, False, len(line))

    def keys(self) -> Set[str]:
        """Claves vivas (incluye escrituras de esta sesion)."""
        return set(self._seen)

    def read_all(self, *, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        if not self.opened:
            self.open()
        records: List[Dict[str, Any]] = []
        with self._lock:
            if self._file is not None:
                self._file.flush()
            if not self.path.exists():
                return records
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = obj.get("payload")
                if isinstance(payload, dict) and (kind is None or payload.get("kind") == kind):
                    records.append(payload)
        return records

    def close(self) -> None:
        with self._lock:
            if self._file is not None:
                self._file.flush()
                os.fsync(self._file.fileno())
                self._file.close()
                self._file = None
            self.opened = False

    def status(self) -> Dict[str, Any]:
        return {
            "path": str(self.path),
            "records_written": self.records_written,
            "bytes_written": self.bytes_written,
            "duplicates_rejected": self.duplicates_rejected,
            "recovery": self.recovery.summary() if self.recovery else None,
        }


class AcquisitionStores:
    """Agrupa segmentos muestreados y registros de variables/eventos."""

    def __init__(self, root: Path | str, *, fsync_each: bool = False):
        from app.edge.storage import SegmentStore

        self.root = Path(root)
        self.sampled = SegmentStore(self.root / "sampled", fsync_each=fsync_each)
        self.quality = IdempotentJsonlStore(
            self.root / "quality" / "blocks.jsonl", fsync_each=fsync_each
        )
        self.variables = IdempotentJsonlStore(
            self.root / "operational" / "variables.jsonl", fsync_each=fsync_each
        )
        self.events = IdempotentJsonlStore(
            self.root / "events" / "events.jsonl", fsync_each=fsync_each
        )

    def open(self) -> Dict[str, Any]:
        return {
            "sampled": self.sampled.open().summary(),
            "quality": self.quality.open().summary(),
            "variables": self.variables.open().summary(),
            "events": self.events.open().summary(),
        }

    def close(self) -> None:
        self.sampled.close()
        self.quality.close()
        self.variables.close()
        self.events.close()

    def status(self) -> Dict[str, Any]:
        return {
            "sampled": self.sampled.status(),
            "quality": self.quality.status(),
            "variables": self.variables.status(),
            "events": self.events.status(),
        }
