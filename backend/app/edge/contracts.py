"""Contratos estables de AudioSense Edge (F09).

Un bloque es la unidad de adquisicion, secuenciacion y persistencia. Incluye
suficiente informacion para reconstruir orden, tiempo, unidades y procedencia
sin depender del transporte ni del dispositivo.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional, Tuple

import numpy as np

BLOCK_SCHEMA_VERSION = "1.1"
SUPPORTED_BLOCK_SCHEMA_VERSIONS = ("1.0", "1.1")


class DeviceStatus(str, Enum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    DEGRADED = "degraded"
    OFFLINE = "offline"
    RECONNECTING = "reconnecting"


class GapKind(str, Enum):
    SOURCE_GAP = "source_gap"
    BUFFER_OVERFLOW = "buffer_overflow"
    RECOVERY_LOSS = "recovery_loss"
    CLOCK_DISCONTINUITY = "clock_discontinuity"


@dataclass(frozen=True)
class BlockEnvelope:
    """Bloque inmutable con datos, tiempo, orden e integridad."""

    device_id: str
    stream_id: str
    sequence: int
    start_sample: int
    sample_rate_hz: float
    channels: int
    acquired_monotonic_ns: int
    device_time_ns: int
    data_sha256: str
    payload: np.ndarray = field(repr=False, compare=False)
    provenance: str = "synthetic"
    calibration_status: str = "uncalibrated_simulation"
    units: str = "amplitud digital (FS=1.0)"
    schema_version: str = BLOCK_SCHEMA_VERSION
    session_id: Optional[int] = None

    def __post_init__(self):
        if self.schema_version not in SUPPORTED_BLOCK_SCHEMA_VERSIONS:
            raise ValueError(
                f"schema_version no soportada: {self.schema_version}"
            )
        if self.session_id is not None and int(self.session_id) < 0:
            raise ValueError("session_id debe ser >= 0")
        if self.session_id is not None and self.schema_version == "1.0":
            raise ValueError("session_id requiere schema_version >= 1.1")

    @property
    def block_id(self) -> str:
        if self.session_id is None:
            return f"{self.device_id}:{self.stream_id}:{self.sequence}"
        return (
            f"{self.device_id}:{self.stream_id}:"
            f"s{int(self.session_id)}:{int(self.sequence)}"
        )

    @property
    def n_samples(self) -> int:
        return int(self.payload.shape[0])

    def header(self) -> Dict[str, Any]:
        header = {
            "schema_version": self.schema_version,
            "device_id": self.device_id,
            "stream_id": self.stream_id,
            "sequence": int(self.sequence),
            "start_sample": int(self.start_sample),
            "sample_rate_hz": float(self.sample_rate_hz),
            "channels": int(self.channels),
            "n_samples": self.n_samples,
            "acquired_monotonic_ns": int(self.acquired_monotonic_ns),
            "device_time_ns": int(self.device_time_ns),
            "data_sha256": self.data_sha256,
            "provenance": self.provenance,
            "calibration_status": self.calibration_status,
            "units": self.units,
        }
        if self.session_id is not None:
            header["session_id"] = int(self.session_id)
        return header


def payload_sha256(payload: np.ndarray) -> str:
    array = np.ascontiguousarray(np.asarray(payload, dtype="<f8"))
    return hashlib.sha256(array.tobytes()).hexdigest()


def make_block(
    *,
    device_id: str,
    stream_id: str,
    sequence: int,
    start_sample: int,
    sample_rate_hz: float,
    acquired_monotonic_ns: int,
    payload: np.ndarray,
    device_time_ns: Optional[int] = None,
    provenance: str = "synthetic",
    calibration_status: str = "uncalibrated_simulation",
    units: str = "amplitud digital (FS=1.0)",
    session_id: Optional[int] = None,
    schema_version: str = BLOCK_SCHEMA_VERSION,
) -> BlockEnvelope:
    """Construye y valida un bloque; el payload se copia y es contiguo."""

    if schema_version not in SUPPORTED_BLOCK_SCHEMA_VERSIONS:
        raise ValueError(f"schema_version no soportada: {schema_version}")
    if session_id is not None and int(session_id) < 0:
        raise ValueError("session_id debe ser >= 0")
    if session_id is not None and schema_version == "1.0":
        raise ValueError("session_id requiere schema_version >= 1.1")
    if not device_id or not stream_id:
        raise ValueError("device_id y stream_id son obligatorios")
    if int(sequence) < 0 or int(start_sample) < 0:
        raise ValueError("sequence y start_sample deben ser >= 0")
    if not np.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz debe ser > 0")
    data = np.ascontiguousarray(np.asarray(payload, dtype=float))
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    if data.ndim != 2 or data.shape[0] < 1 or data.shape[1] < 1:
        raise ValueError("payload debe ser [muestras, canales] no vacio")
    if not np.all(np.isfinite(data)):
        raise ValueError("payload contiene valores no finitos")
    if device_time_ns is None:
        device_time_ns = int(round(int(start_sample) / float(sample_rate_hz) * 1e9))
    return BlockEnvelope(
        device_id=device_id,
        stream_id=stream_id,
        sequence=int(sequence),
        start_sample=int(start_sample),
        sample_rate_hz=float(sample_rate_hz),
        channels=int(data.shape[1]),
        acquired_monotonic_ns=int(acquired_monotonic_ns),
        device_time_ns=int(device_time_ns),
        data_sha256=payload_sha256(data),
        payload=data.copy(),
        provenance=provenance,
        calibration_status=calibration_status,
        units=units,
        schema_version=schema_version,
        session_id=None if session_id is None else int(session_id),
    )


@dataclass(frozen=True)
class Discontinuity:
    kind: str
    stream_id: str
    expected_sequence: int
    observed_sequence: int
    missing_blocks: int
    detail: str

    @property
    def is_duplicate(self) -> bool:
        return self.kind == "duplicate"


@dataclass(frozen=True)
class GapEvent:
    """Perdida explicita y contabilizada; nunca silenciosa."""

    kind: GapKind
    stream_id: str
    sequence_start: int
    sequence_end: int
    missing_blocks: int
    detected_monotonic_ns: int
    detail: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind.value,
            "stream_id": self.stream_id,
            "sequence_start": int(self.sequence_start),
            "sequence_end": int(self.sequence_end),
            "missing_blocks": int(self.missing_blocks),
            "detected_monotonic_ns": int(self.detected_monotonic_ns),
            "detail": self.detail,
        }


@dataclass(frozen=True)
class SequenceState:
    """Resultado de observar una secuencia."""

    accepted: bool
    duplicate: bool
    discontinuity: Optional[Discontinuity] = None


@dataclass(frozen=True)
class AppendResult:
    written: bool
    duplicate: bool
    out_of_order: bool
    record_bytes: int
    segment: Optional[str] = None


@dataclass(frozen=True)
class SessionRecovery:
    """Resumen compacto por sesion; no retiene payloads."""

    device_id: str
    stream_id: str
    session_id: Optional[int]
    blocks: int
    first_sequence: int
    last_sequence: int
    last_end_sample: int
    first_sha256: str
    last_sha256: str
    gap_blocks: int = 0


@dataclass(frozen=True)
class RecoveryReport:
    recovered_blocks: Tuple[BlockEnvelope, ...]
    duplicates_removed: int
    corrupt_records: int
    truncated_bytes: int
    segments: Tuple[str, ...]
    ordering_anomalies: int
    streams: Tuple[str, ...]
    sequence_gaps: int = 0
    recovered_total: int = 0
    sessions: Tuple[SessionRecovery, ...] = ()

    @property
    def recovered_count(self) -> int:
        return len(self.recovered_blocks) or self.recovered_total

    def summary(self) -> Dict[str, Any]:
        return {
            "recovered_blocks": self.recovered_count,
            "recovered_total": self.recovered_total,
            "duplicates_removed": self.duplicates_removed,
            "corrupt_records": self.corrupt_records,
            "truncated_bytes": self.truncated_bytes,
            "segments": list(self.segments),
            "ordering_anomalies": self.ordering_anomalies,
            "streams": list(self.streams),
            "sequence_gaps": self.sequence_gaps,
            "sessions": len(self.sessions),
        }
