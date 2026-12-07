"""Persistencia append-only, integridad y recuperacion (F09).

Formato de registro::

    MAGIC "ASB1" | header_len u32 | payload_len u32 | header JSON | payload f8 | crc32 u32

El CRC32 protege el registro completo y el SHA-256 del encabezado protege el
payload. La recuperacion trunca solo la cola invalida y deduplica por
``(device_id, stream_id, sequence)`` de forma idempotente. Los principios de
registro previo y recuperacion siguen ARIES (Mohan et al., 1992); no se
implementa el algoritmo transaccional completo.
"""

from __future__ import annotations

import json
import os
import struct
import zlib
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from app.edge.contracts import (
    AppendResult,
    BlockEnvelope,
    RecoveryReport,
    SessionRecovery,
    make_block,
)

MAGIC = b"ASB1"
_HEADER_STRUCT = struct.Struct("<4sII")
_CRC_STRUCT = struct.Struct("<I")
_MAX_HEADER_BYTES = 1 << 20
_MAX_PAYLOAD_BYTES = 1 << 26  # 64 MiB: cota de bloque, no de archivo completo


class _CorruptRecord(Exception):
    pass


def _encode_record(block: BlockEnvelope) -> bytes:
    header = json.dumps(block.header(), sort_keys=True, separators=(",", ":")).encode()
    payload = np.ascontiguousarray(block.payload, dtype="<f8").tobytes()
    body = header + payload
    return (
        _HEADER_STRUCT.pack(MAGIC, len(header), len(payload))
        + body
        + _CRC_STRUCT.pack(zlib.crc32(body) & 0xFFFFFFFF)
    )


def _decode_record(raw: bytes, offset: int) -> Tuple[BlockEnvelope, int]:
    size = len(raw)
    if offset + _HEADER_STRUCT.size > size:
        raise _CorruptRecord("cabecera truncada")
    magic, header_len, payload_len = _HEADER_STRUCT.unpack_from(raw, offset)
    if magic != MAGIC:
        raise _CorruptRecord("magic invalido")
    if header_len > _MAX_HEADER_BYTES or payload_len > _MAX_PAYLOAD_BYTES:
        raise _CorruptRecord("longitudes fuera de rango")
    body_start = offset + _HEADER_STRUCT.size
    body_end = body_start + header_len + payload_len
    end = body_end + _CRC_STRUCT.size
    if end > size:
        raise _CorruptRecord("registro truncado")
    header_bytes = raw[body_start : body_start + header_len]
    payload_bytes = raw[body_start + header_len : body_end]
    (crc,) = _CRC_STRUCT.unpack_from(raw, body_end)
    if (zlib.crc32(header_bytes + payload_bytes) & 0xFFFFFFFF) != crc:
        raise _CorruptRecord("CRC32 no coincide")
    try:
        header = json.loads(header_bytes.decode("utf-8"))
        channels = int(header["channels"])
        n_samples = int(header["n_samples"])
    except (ValueError, KeyError, UnicodeDecodeError) as exc:
        raise _CorruptRecord(f"encabezado invalido: {exc}") from exc
    expected = n_samples * channels * 8
    if expected != payload_len:
        raise _CorruptRecord("tamano de payload incoherente")
    payload = np.frombuffer(payload_bytes, dtype="<f8").reshape(n_samples, channels)
    try:
        block = make_block(
            device_id=str(header["device_id"]),
            stream_id=str(header["stream_id"]),
            sequence=int(header["sequence"]),
            start_sample=int(header["start_sample"]),
            sample_rate_hz=float(header["sample_rate_hz"]),
            acquired_monotonic_ns=int(header["acquired_monotonic_ns"]),
            device_time_ns=int(header["device_time_ns"]),
            payload=payload,
            provenance=str(header["provenance"]),
            calibration_status=str(header["calibration_status"]),
            units=str(header["units"]),
            session_id=(
                None
                if header.get("session_id") is None
                else int(header["session_id"])
            ),
            schema_version=str(header.get("schema_version", "1.0")),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise _CorruptRecord(f"bloque invalido: {exc}") from exc
    if block.data_sha256 != header.get("data_sha256"):
        raise _CorruptRecord("SHA-256 del payload no coincide")
    return block, end


def _segment_files(root: Path) -> List[Path]:
    if not root.exists():
        return []
    return sorted(root.glob("segment-*.asb"))


def _scan_segment(
    path: Path, *, repair: bool, on_block: Callable[[BlockEnvelope], None]
) -> Tuple[int, int]:
    """Lee un segmento registro a registro; nunca carga el archivo completo."""

    size = path.stat().st_size
    valid_end = 0
    corrupt = 0
    truncated = 0
    with open(path, "rb") as handle:
        offset = 0
        while offset < size:
            record_header = handle.read(_HEADER_STRUCT.size)
            if len(record_header) < _HEADER_STRUCT.size:
                corrupt += 1
                truncated = size - valid_end
                break
            magic, header_len, payload_len = _HEADER_STRUCT.unpack(record_header)
            if (
                magic != MAGIC
                or header_len > _MAX_HEADER_BYTES
                or payload_len > _MAX_PAYLOAD_BYTES
            ):
                corrupt += 1
                truncated = size - valid_end
                break
            body = handle.read(header_len + payload_len)
            crc_raw = handle.read(_CRC_STRUCT.size)
            if (
                len(body) != header_len + payload_len
                or len(crc_raw) != _CRC_STRUCT.size
            ):
                corrupt += 1
                truncated = size - valid_end
                break
            record = record_header + body + crc_raw
            try:
                block, end = _decode_record(record, 0)
            except _CorruptRecord:
                corrupt += 1
                truncated = size - valid_end
                break
            if end != len(record):
                corrupt += 1
                truncated = size - valid_end
                break
            valid_end = offset + len(record)
            offset = valid_end
            on_block(block)
    if truncated and repair:
        os.truncate(path, valid_end)
    return corrupt, truncated


def _scan(
    root: Path | str, *, repair: bool, collect: bool
) -> Tuple[RecoveryReport, Set[str], Dict[Tuple[str, Optional[int]], int]]:
    """Escanea segmentos con memoria acotada por registro.

    ``collect=False`` no retiene payloads; devuelve solo identificadores y el
    resumen compacto por sesion.
    """

    root = Path(root)
    blocks: List[BlockEnvelope] = []
    seen: Set[str] = set()
    duplicates = 0
    corrupt = 0
    truncated = 0
    ordering = 0
    sequence_gaps = 0
    segments: List[str] = []
    last_sequence: Dict[Tuple[str, Optional[int]], int] = {}
    sessions: Dict[Tuple[str, Optional[int]], Dict[str, object]] = {}

    def on_block(block: BlockEnvelope) -> None:
        nonlocal duplicates, ordering, sequence_gaps
        if block.block_id in seen:
            duplicates += 1
            return
        key = (block.stream_id, block.session_id)
        previous = last_sequence.get(key)
        if previous is not None:
            if block.sequence <= previous:
                ordering += 1
            elif block.sequence > previous + 1:
                gap = block.sequence - previous - 1
                sequence_gaps += gap
                sessions[key]["gap_blocks"] = int(sessions[key]["gap_blocks"]) + gap
        seen.add(block.block_id)
        last_sequence[key] = block.sequence
        if key not in sessions:
            sessions[key] = {
                "device_id": block.device_id,
                "stream_id": block.stream_id,
                "session_id": block.session_id,
                "blocks": 0,
                "first_sequence": block.sequence,
                "last_sequence": block.sequence,
                "last_end_sample": block.start_sample + block.n_samples,
                "first_sha256": block.data_sha256,
                "last_sha256": block.data_sha256,
                "gap_blocks": 0,
            }
        state = sessions[key]
        state["blocks"] = int(state["blocks"]) + 1
        state["last_sequence"] = block.sequence
        state["last_end_sample"] = block.start_sample + block.n_samples
        state["last_sha256"] = block.data_sha256
        if collect:
            blocks.append(block)

    for path in _segment_files(root):
        segments.append(path.name)
        segment_corrupt, segment_truncated = _scan_segment(
            path, repair=repair, on_block=on_block
        )
        corrupt += segment_corrupt
        truncated += segment_truncated

    session_rows = tuple(
        SessionRecovery(
            device_id=str(row["device_id"]),
            stream_id=str(row["stream_id"]),
            session_id=row["session_id"],
            blocks=int(row["blocks"]),
            first_sequence=int(row["first_sequence"]),
            last_sequence=int(row["last_sequence"]),
            last_end_sample=int(row["last_end_sample"]),
            first_sha256=str(row["first_sha256"]),
            last_sha256=str(row["last_sha256"]),
            gap_blocks=int(row["gap_blocks"]),
        )
        for row in sessions.values()
    )
    report = RecoveryReport(
        recovered_blocks=tuple(blocks),
        duplicates_removed=duplicates,
        corrupt_records=corrupt,
        truncated_bytes=truncated,
        segments=tuple(segments),
        ordering_anomalies=ordering,
        streams=tuple(sorted({row.stream_id for row in session_rows})),
        sequence_gaps=sequence_gaps,
        recovered_total=sum(row.blocks for row in session_rows),
        sessions=session_rows,
    )
    return report, seen, last_sequence


def recover(root: Path | str, *, repair: bool = True) -> RecoveryReport:
    """Recupera bloques validos, trunca cola corrupta y deduplica."""
    report, _, _ = _scan(root, repair=repair, collect=True)
    return report


class SegmentStore:
    """Escritor append-only por segmentos con deduplicacion idempotente."""

    def __init__(
        self,
        root: Path | str,
        *,
        max_records_per_segment: int = 32,
        fsync_each: bool = False,
    ):
        if int(max_records_per_segment) < 1:
            raise ValueError("max_records_per_segment debe ser >= 1")
        self.root = Path(root)
        self.max_records_per_segment = int(max_records_per_segment)
        self.fsync_each = bool(fsync_each)
        self._seen: Set[str] = set()
        self._last_sequence: Dict[Tuple[str, Optional[int]], int] = {}
        self._segment_index = 0
        self._segment_records = 0
        self._file = None
        self._path: Optional[Path] = None
        self.bytes_written = 0
        self.records_written = 0
        self.duplicates_rejected = 0
        self.out_of_order_rejected = 0
        self.recovery: Optional[RecoveryReport] = None
        self.opened = False

    def open(self, *, repair: bool = True) -> RecoveryReport:
        self.root.mkdir(parents=True, exist_ok=True)
        self.recovery, seen, last_sequence = _scan(
            self.root, repair=repair, collect=False
        )
        self._seen = set(seen)
        self._last_sequence = dict(last_sequence)
        existing = [p.name for p in _segment_files(self.root)]
        if existing:
            last = existing[-1]
            try:
                self._segment_index = int(last.split("-")[1].split(".")[0]) + 1
            except (IndexError, ValueError):
                self._segment_index = len(existing)
        self.opened = True
        return self.recovery

    def _ensure_open(self) -> None:
        if not self.opened:
            self.open()

    def _open_segment(self) -> None:
        self._close_segment()
        while True:
            path = self.root / f"segment-{self._segment_index:06d}.asb"
            self._segment_index += 1
            if not path.exists():
                break
        self._path = path
        self._file = open(path, "ab", buffering=0)
        self._segment_records = 0

    def _close_segment(self) -> None:
        if self._file is not None:
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
            self._file = None
            self._path = None

    def append(self, block: BlockEnvelope) -> AppendResult:
        self._ensure_open()
        if block.block_id in self._seen:
            self.duplicates_rejected += 1
            return AppendResult(False, True, False, 0, None)
        key = (block.stream_id, block.session_id)
        previous = self._last_sequence.get(key)
        if previous is not None and block.sequence <= previous:
            self.out_of_order_rejected += 1
            return AppendResult(False, False, True, 0, None)
        if self._file is None or self._segment_records >= self.max_records_per_segment:
            self._open_segment()
        record = _encode_record(block)
        assert self._file is not None
        self._file.write(record)
        self._file.flush()
        if self.fsync_each:
            os.fsync(self._file.fileno())
        self._seen.add(block.block_id)
        self._last_sequence[key] = block.sequence
        self._segment_records += 1
        self.records_written += 1
        self.bytes_written += len(record)
        return AppendResult(
            True, False, False, len(record), self._path.name if self._path else None
        )

    def close(self) -> None:
        self._close_segment()
        self.opened = False

    def block_ids(self) -> Set[str]:
        """Identificadores recuperados, sin conservar payloads."""
        return set(self._seen)

    def status(self) -> dict:
        return {
            "root": str(self.root),
            "records_written": self.records_written,
            "bytes_written": self.bytes_written,
            "duplicates_rejected": self.duplicates_rejected,
            "out_of_order_rejected": self.out_of_order_rejected,
            "segments": len(_segment_files(self.root)),
            "recovery": self.recovery.summary() if self.recovery else None,
        }

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
