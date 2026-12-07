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
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from app.edge.contracts import (
    AppendResult,
    BlockEnvelope,
    RecoveryReport,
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


def recover(root: Path | str, *, repair: bool = True) -> RecoveryReport:
    """Recupera bloques validos, trunca cola corrupta y deduplica."""

    root = Path(root)
    blocks: List[BlockEnvelope] = []
    seen: Set[str] = set()
    duplicates = 0
    corrupt = 0
    truncated = 0
    ordering = 0
    sequence_gaps = 0
    segments = []
    last_sequence: Dict[str, int] = {}

    for path in _segment_files(root):
        segments.append(path.name)
        raw = path.read_bytes()
        offset = 0
        valid_end = 0
        while offset < len(raw):
            try:
                block, offset = _decode_record(raw, offset)
            except _CorruptRecord:
                corrupt += 1
                truncated += len(raw) - valid_end
                if repair:
                    os.truncate(path, valid_end)
                break
            valid_end = offset
            if block.block_id in seen:
                duplicates += 1
                continue
            previous = last_sequence.get(block.stream_id)
            if previous is not None:
                if block.sequence <= previous:
                    ordering += 1
                elif block.sequence > previous + 1:
                    sequence_gaps += block.sequence - previous - 1
            seen.add(block.block_id)
            last_sequence[block.stream_id] = block.sequence
            blocks.append(block)

    return RecoveryReport(
        recovered_blocks=tuple(blocks),
        duplicates_removed=duplicates,
        corrupt_records=corrupt,
        truncated_bytes=truncated,
        segments=tuple(segments),
        ordering_anomalies=ordering,
        streams=tuple(sorted(last_sequence)),
        sequence_gaps=sequence_gaps,
    )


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
        self._last_sequence: Dict[str, int] = {}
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
        self.recovery = recover(self.root, repair=repair)
        for block in self.recovery.recovered_blocks:
            self._seen.add(block.block_id)
            self._last_sequence[block.stream_id] = block.sequence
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
        previous = self._last_sequence.get(block.stream_id)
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
        self._last_sequence[block.stream_id] = block.sequence
        self._segment_records += 1
        self.records_written += 1
        self.bytes_written += len(record)
        return AppendResult(
            True, False, False, len(record), self._path.name if self._path else None
        )

    def close(self) -> None:
        self._close_segment()
        self.opened = False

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
