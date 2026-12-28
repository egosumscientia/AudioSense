"""Contratos de adquisicion multisensor F09.2.

Distingue tres familias de datos: senales muestreadas, variables operativas y
eventos. Las senales se convierten a ``BlockEnvelope`` de F09.0 para reutilizar
buffer, persistencia, integridad y recuperacion sin duplicar esa
infraestructura. Las variables y eventos usan un registro append-only propio.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, Optional, Tuple

import numpy as np

from app.edge.contracts import BlockEnvelope, make_block


class SignalKind(str, Enum):
    SAMPLED_SIGNAL = "sampled_signal"
    OPERATIONAL_VARIABLE = "operational_variable"
    EVENT = "event"


class ChannelKind(str, Enum):
    AUDIO = "audio"
    VIBRATION = "vibration"
    ANALOG_VOLTAGE = "analog_voltage"
    ANALOG_CURRENT = "analog_current"
    DIGITAL = "digital"
    TEMPERATURE = "temperature"
    SPEED = "speed"
    TORQUE = "torque"
    PRESSURE = "pressure"
    FLOW = "flow"
    LEVEL = "level"
    STRAIN = "strain"
    ENVIRONMENTAL = "environmental"
    OPERATIONAL = "operational"
    EVENT = "event"


class QualityStatus(str, Enum):
    GOOD = "good"
    SUSPECT = "suspect"
    BAD = "bad"


class CalibrationStatus(str, Enum):
    CALIBRATED = "calibrated"
    UNCALIBRATED_SIMULATION = "uncalibrated_simulation"
    EXPIRED = "expired"
    UNKNOWN = "unknown"


class DeviceState(str, Enum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    DEGRADED = "degraded"
    OFFLINE = "offline"
    RECONNECTING = "reconnecting"


PROVENANCES = ("real", "synthetic", "unknown")


def _text(value: Any, name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} debe ser texto")
    text = value.strip()
    if not text and not allow_empty:
        raise ValueError(f"{name} no puede estar vacio")
    return text


def _finite(value: Any, name: str, *, minimum: Optional[float] = None) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError(f"{name} debe ser numerico")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} debe ser numerico") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} debe ser finito")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} debe ser >= {minimum}")
    return number


def _integer(value: Any, name: str, *, minimum: Optional[int] = None,
             maximum: Optional[int] = None) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} debe ser entero")
    number = int(value)
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} debe ser >= {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} debe ser <= {maximum}")
    return number


@dataclass(frozen=True)
class Calibration:
    """Cadena de calibracion declarada; no se infiere sensibilidad."""

    calibration_id: str
    method: str
    reference: str
    sensitivity: Optional[float]
    unit: str
    uncertainty: Optional[float] = None
    coverage_factor: Optional[float] = None
    valid_from_ns: Optional[int] = None
    valid_to_ns: Optional[int] = None
    certificate: Optional[str] = None
    status: CalibrationStatus = CalibrationStatus.UNKNOWN

    def __post_init__(self):
        object.__setattr__(self, "calibration_id", _text(self.calibration_id, "calibration_id"))
        object.__setattr__(self, "method", _text(self.method, "method"))
        object.__setattr__(self, "reference", _text(self.reference, "reference"))
        object.__setattr__(self, "unit", _text(self.unit, "unit"))
        if self.sensitivity is not None:
            object.__setattr__(self, "sensitivity", _finite(self.sensitivity, "sensitivity"))
        if self.uncertainty is not None:
            object.__setattr__(self, "uncertainty", _finite(self.uncertainty, "uncertainty", minimum=0.0))
        if self.coverage_factor is not None:
            factor = _finite(self.coverage_factor, "coverage_factor", minimum=0.0)
            if factor <= 0.0:
                raise ValueError("coverage_factor debe ser > 0")
            object.__setattr__(self, "coverage_factor", factor)
        if self.valid_from_ns is not None:
            object.__setattr__(self, "valid_from_ns", _integer(self.valid_from_ns, "valid_from_ns", minimum=0))
        if self.valid_to_ns is not None:
            object.__setattr__(self, "valid_to_ns", _integer(self.valid_to_ns, "valid_to_ns", minimum=0))
        if (
            self.valid_from_ns is not None
            and self.valid_to_ns is not None
            and int(self.valid_to_ns) <= int(self.valid_from_ns)
        ):
            raise ValueError("valid_to_ns debe superar valid_from_ns")
        object.__setattr__(self, "status", CalibrationStatus(self.status))

    def is_valid(self, timestamp_ns: int) -> bool:
        if self.status is not CalibrationStatus.CALIBRATED:
            return False
        if self.valid_from_ns is not None and timestamp_ns < self.valid_from_ns:
            return False
        if self.valid_to_ns is not None and timestamp_ns > self.valid_to_ns:
            return False
        return True

    def as_dict(self) -> Dict[str, Any]:
        return {
            "calibration_id": self.calibration_id,
            "method": self.method,
            "reference": self.reference,
            "sensitivity": self.sensitivity,
            "unit": self.unit,
            "uncertainty": self.uncertainty,
            "coverage_factor": self.coverage_factor,
            "valid_from_ns": self.valid_from_ns,
            "valid_to_ns": self.valid_to_ns,
            "certificate": self.certificate,
            "status": self.status.value,
        }


@dataclass(frozen=True)
class ChannelQuality:
    channel_id: str
    status: QualityStatus = QualityStatus.GOOD
    flags: Tuple[str, ...] = ()
    score: Optional[float] = None

    def __post_init__(self):
        object.__setattr__(self, "channel_id", _text(self.channel_id, "channel_id"))
        object.__setattr__(self, "status", QualityStatus(self.status))
        object.__setattr__(self, "flags", tuple(str(flag) for flag in self.flags))
        if self.score is not None:
            object.__setattr__(self, "score", _finite(self.score, "score", minimum=0.0))

    def as_dict(self) -> Dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "status": self.status.value,
            "flags": list(self.flags),
            "score": self.score,
        }


@dataclass(frozen=True)
class ChannelSpec:
    channel_id: str
    device_id: str
    name: str
    kind: ChannelKind
    unit: str
    sample_rate_hz: Optional[float] = None
    bandwidth_hz: Optional[float] = None
    resolution_bits: Optional[int] = None
    range_min: Optional[float] = None
    range_max: Optional[float] = None
    coupling: Optional[str] = None
    calibration: Optional[Calibration] = None
    enabled: bool = True
    capabilities: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "channel_id", _text(self.channel_id, "channel_id"))
        object.__setattr__(self, "device_id", _text(self.device_id, "device_id"))
        object.__setattr__(self, "name", _text(self.name, "name"))
        object.__setattr__(self, "kind", ChannelKind(self.kind))
        object.__setattr__(self, "unit", _text(self.unit, "unit"))
        if self.sample_rate_hz is not None:
            object.__setattr__(self, "sample_rate_hz", _finite(self.sample_rate_hz, "sample_rate_hz", minimum=0.0))
            if self.sample_rate_hz <= 0:
                raise ValueError("sample_rate_hz debe ser > 0")
        if self.bandwidth_hz is not None:
            object.__setattr__(self, "bandwidth_hz", _finite(self.bandwidth_hz, "bandwidth_hz", minimum=0.0))
            if self.bandwidth_hz <= 0:
                raise ValueError("bandwidth_hz debe ser > 0")
            if self.sample_rate_hz is not None and self.bandwidth_hz > self.sample_rate_hz / 2.0:
                raise ValueError("bandwidth_hz supera Nyquist")
        if self.resolution_bits is not None:
            object.__setattr__(self, "resolution_bits", _integer(self.resolution_bits, "resolution_bits", minimum=1))
        if self.range_min is not None:
            object.__setattr__(self, "range_min", _finite(self.range_min, "range_min"))
        if self.range_max is not None:
            object.__setattr__(self, "range_max", _finite(self.range_max, "range_max"))
        if (
            self.range_min is not None
            and self.range_max is not None
            and self.range_max <= self.range_min
        ):
            raise ValueError("range_max debe superar range_min")
        if not isinstance(self.enabled, (bool, np.bool_)):
            raise ValueError("enabled debe ser booleano")
        object.__setattr__(self, "enabled", bool(self.enabled))
        if self.capabilities is None:
            object.__setattr__(self, "capabilities", {})
        elif not isinstance(self.capabilities, dict):
            raise ValueError("capabilities debe ser un objeto")

    def as_dict(self) -> Dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "device_id": self.device_id,
            "name": self.name,
            "kind": self.kind.value,
            "unit": self.unit,
            "sample_rate_hz": self.sample_rate_hz,
            "bandwidth_hz": self.bandwidth_hz,
            "resolution_bits": self.resolution_bits,
            "range_min": self.range_min,
            "range_max": self.range_max,
            "coupling": self.coupling,
            "calibration": self.calibration.as_dict() if self.calibration else None,
            "enabled": self.enabled,
            "capabilities": dict(self.capabilities),
        }


@dataclass(frozen=True)
class DeviceCapabilities:
    discovery: bool = False
    read_only: bool = True
    max_channels: int = 1
    max_sample_rate_hz: Optional[float] = None
    block_size: Optional[int] = None
    timestamping: bool = False
    operational_variables: bool = False
    events: bool = False
    protocols: Tuple[str, ...] = ()

    def __post_init__(self):
        for name in ("discovery", "read_only", "timestamping",
                     "operational_variables", "events"):
            if not isinstance(getattr(self, name), (bool, np.bool_)):
                raise ValueError(f"{name} debe ser booleano")
        object.__setattr__(self, "max_channels", _integer(self.max_channels, "max_channels", minimum=1))
        if self.max_sample_rate_hz is not None:
            rate = _finite(self.max_sample_rate_hz, "max_sample_rate_hz", minimum=0.0)
            if rate <= 0.0:
                raise ValueError("max_sample_rate_hz debe ser > 0")
            object.__setattr__(self, "max_sample_rate_hz", rate)
        if self.block_size is not None:
            object.__setattr__(self, "block_size", _integer(self.block_size, "block_size", minimum=1))
        object.__setattr__(self, "protocols", tuple(str(p) for p in self.protocols))

    def as_dict(self) -> Dict[str, Any]:
        return {
            "discovery": self.discovery,
            "read_only": self.read_only,
            "max_channels": self.max_channels,
            "max_sample_rate_hz": self.max_sample_rate_hz,
            "block_size": self.block_size,
            "timestamping": self.timestamping,
            "operational_variables": self.operational_variables,
            "events": self.events,
            "protocols": list(self.protocols),
        }


@dataclass(frozen=True)
class DeviceSpec:
    device_id: str
    manufacturer: str
    model: str
    adapter_id: str
    interface: str
    protocol: str
    provenance: str = "synthetic"
    serial: Optional[str] = None
    firmware: Optional[str] = None
    state: DeviceState = DeviceState.UNKNOWN
    capabilities: DeviceCapabilities = field(default_factory=DeviceCapabilities)
    channels: Tuple[ChannelSpec, ...] = ()
    metadata: Dict[str, Any] = field(default_factory=dict)
    version: int = 1

    def __post_init__(self):
        for name in ("device_id", "manufacturer", "model", "adapter_id", "interface", "protocol"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        if self.provenance not in PROVENANCES:
            raise ValueError(f"provenance debe ser {PROVENANCES}")
        if not isinstance(self.metadata, dict):
            raise ValueError("metadata debe ser un objeto")
        object.__setattr__(self, "state", DeviceState(self.state))
        object.__setattr__(self, "channels", tuple(self.channels))
        channel_ids = [channel.channel_id for channel in self.channels]
        if len(set(channel_ids)) != len(channel_ids):
            raise ValueError("canales duplicados en el dispositivo")
        for channel in self.channels:
            if channel.device_id != self.device_id:
                raise ValueError(f"canal {channel.channel_id} no pertenece a {self.device_id}")
            if channel.sample_rate_hz is not None:
                if self.capabilities.max_sample_rate_hz is not None and (
                    channel.sample_rate_hz > self.capabilities.max_sample_rate_hz
                ):
                    raise ValueError(f"canal {channel.channel_id} supera la frecuencia maxima")
            if self.capabilities.max_channels < len(self.channels):
                raise ValueError("numero de canales supera max_channels")
        object.__setattr__(self, "version", _integer(self.version, "version", minimum=1))

    def channel(self, channel_id: str) -> ChannelSpec:
        for channel in self.channels:
            if channel.channel_id == channel_id:
                return channel
        raise KeyError(f"canal desconocido: {channel_id}")

    def as_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "manufacturer": self.manufacturer,
            "model": self.model,
            "serial": self.serial,
            "firmware": self.firmware,
            "adapter_id": self.adapter_id,
            "interface": self.interface,
            "protocol": self.protocol,
            "provenance": self.provenance,
            "state": self.state.value,
            "capabilities": self.capabilities.as_dict(),
            "channels": [channel.as_dict() for channel in self.channels],
            "metadata": dict(self.metadata),
            "version": int(self.version),
        }


@dataclass(frozen=True)
class SampledSignal:
    """Bloque muestreado con canales, unidades y calidad homogeneas.

    Las unidades y el estado de calibracion deben ser uniformes para convertirse
    en ``BlockEnvelope``. Mezclar unidades exige flujos separados; no se
    silencia una unidad heterogenea bajo una etiqueta comun.
    """

    device_id: str
    stream_id: str
    sequence: int
    start_sample: int
    sample_rate_hz: float
    channel_ids: Tuple[str, ...]
    acquired_monotonic_ns: int
    device_time_ns: int
    payload: np.ndarray = field(repr=False, compare=False)
    units: Tuple[str, ...]
    quality: Tuple[ChannelQuality, ...]
    provenance: str = "synthetic"
    calibration_status: str = CalibrationStatus.UNCALIBRATED_SIMULATION.value
    schema_version: str = "f09.2"
    session_id: Optional[int] = None

    def __post_init__(self):
        if self.session_id is not None:
            object.__setattr__(self, "session_id", _integer(self.session_id, "session_id", minimum=0))
        object.__setattr__(self, "device_id", _text(self.device_id, "device_id"))
        object.__setattr__(self, "stream_id", _text(self.stream_id, "stream_id"))
        object.__setattr__(self, "sequence", _integer(self.sequence, "sequence", minimum=0))
        object.__setattr__(self, "start_sample", _integer(self.start_sample, "start_sample", minimum=0))
        object.__setattr__(self, "sample_rate_hz", _finite(self.sample_rate_hz, "sample_rate_hz", minimum=0.0))
        if self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz debe ser > 0")
        raw_payload = np.asarray(self.payload)
        if raw_payload.dtype.kind == "b":
            raise ValueError("payload booleano no admitido")
        if raw_payload.dtype.kind not in "iuf":
            raise ValueError("payload debe contener numeros reales")
        try:
            data = np.ascontiguousarray(np.asarray(self.payload, dtype=float))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("payload numerico invalido") from exc
        if data.ndim == 1:
            data = data.reshape(-1, 1)
        if data.ndim != 2 or data.shape[0] < 1 or data.shape[1] < 1:
            raise ValueError("payload debe ser [muestras, canales] no vacio")
        if not np.all(np.isfinite(data)):
            raise ValueError("payload contiene valores no finitos")
        object.__setattr__(self, "payload", data)
        channels = tuple(str(c) for c in self.channel_ids)
        units = tuple(str(u) for u in self.units)
        quality = tuple(self.quality)
        if len(set(channels)) != len(channels):
            raise ValueError("channel_ids duplicados")
        if len(channels) != data.shape[1]:
            raise ValueError("channel_ids no coincide con las columnas del payload")
        if len(units) != data.shape[1]:
            raise ValueError("units no coincide con las columnas del payload")
        if len(quality) != data.shape[1]:
            raise ValueError("quality no coincide con las columnas del payload")
        if any(not isinstance(q, ChannelQuality) for q in quality):
            raise ValueError("quality contiene elementos invalidos")
        if [q.channel_id for q in quality] != list(channels):
            raise ValueError("quality debe seguir el orden de channel_ids")
        if self.provenance not in PROVENANCES:
            raise ValueError(f"provenance debe ser {PROVENANCES}")
        object.__setattr__(self, "channel_ids", channels)
        object.__setattr__(self, "units", units)
        object.__setattr__(self, "quality", quality)
        object.__setattr__(self, "acquired_monotonic_ns", _integer(self.acquired_monotonic_ns, "acquired_monotonic_ns", minimum=0))
        object.__setattr__(self, "device_time_ns", _integer(self.device_time_ns, "device_time_ns", minimum=0))

    @property
    def block_id(self) -> str:
        if self.session_id is None:
            return f"{self.device_id}:{self.stream_id}:{int(self.sequence)}"
        return (
            f"{self.device_id}:{self.stream_id}:"
            f"s{int(self.session_id)}:{int(self.sequence)}"
        )

    @property
    def n_samples(self) -> int:
        return int(self.payload.shape[0])

    @property
    def channels(self) -> int:
        return int(self.payload.shape[1])

    def uniform_units(self) -> str:
        unique = sorted(set(self.units))
        if len(unique) != 1:
            raise ValueError("unidades heterogeneas: separe el flujo por unidad")
        return unique[0]

    def to_block(self, session_id: Optional[int] = None) -> BlockEnvelope:
        effective_session = (
            self.session_id if session_id is None else int(session_id)
        )
        return make_block(
            device_id=self.device_id,
            stream_id=self.stream_id,
            sequence=int(self.sequence),
            start_sample=int(self.start_sample),
            sample_rate_hz=float(self.sample_rate_hz),
            acquired_monotonic_ns=int(self.acquired_monotonic_ns),
            device_time_ns=int(self.device_time_ns),
            payload=self.payload,
            provenance=self.provenance,
            calibration_status=self.calibration_status,
            units=self.uniform_units(),
            session_id=effective_session,
        )

    def sidecar(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "block_id": self.block_id,
            "device_id": self.device_id,
            "stream_id": self.stream_id,
            "sequence": int(self.sequence),
            "start_sample": int(self.start_sample),
            "sample_rate_hz": float(self.sample_rate_hz),
            "channel_ids": list(self.channel_ids),
            "units": list(self.units),
            "quality": [q.as_dict() for q in self.quality],
            "provenance": self.provenance,
            "calibration_status": self.calibration_status,
            "session_id": self.session_id,
            "device_time_ns": int(self.device_time_ns),
            "acquired_monotonic_ns": int(self.acquired_monotonic_ns),
            "payload_sha256": hashlib.sha256(
                np.ascontiguousarray(self.payload, dtype="<f8").tobytes()
            ).hexdigest(),
        }


@dataclass(frozen=True)
class OperationalSample:
    device_id: str
    variable_id: str
    timestamp_ns: int
    value: float
    unit: str
    quality: QualityStatus = QualityStatus.GOOD
    provenance: str = "synthetic"
    calibration_status: str = CalibrationStatus.UNCALIBRATED_SIMULATION.value
    sequence: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "device_id", _text(self.device_id, "device_id"))
        object.__setattr__(self, "variable_id", _text(self.variable_id, "variable_id"))
        object.__setattr__(self, "unit", _text(self.unit, "unit"))
        object.__setattr__(self, "timestamp_ns", _integer(self.timestamp_ns, "timestamp_ns", minimum=0))
        object.__setattr__(self, "value", _finite(self.value, "value"))
        object.__setattr__(self, "quality", QualityStatus(self.quality))
        if self.provenance not in PROVENANCES:
            raise ValueError(f"provenance debe ser {PROVENANCES}")
        object.__setattr__(self, "sequence", _integer(self.sequence, "sequence", minimum=0))
        if not isinstance(self.metadata, dict):
            raise ValueError("metadata debe ser un objeto")

    @property
    def record_id(self) -> str:
        return f"{self.device_id}:{self.variable_id}:{self.sequence}"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": SignalKind.OPERATIONAL_VARIABLE.value,
            "device_id": self.device_id,
            "variable_id": self.variable_id,
            "timestamp_ns": int(self.timestamp_ns),
            "value": float(self.value),
            "unit": self.unit,
            "quality": self.quality.value,
            "provenance": self.provenance,
            "calibration_status": self.calibration_status,
            "sequence": int(self.sequence),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class EventRecord:
    device_id: str
    event_id: str
    timestamp_ns: int
    event_type: str
    severity: str
    code: str
    message: str = ""
    quality: QualityStatus = QualityStatus.GOOD
    provenance: str = "synthetic"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        for name in ("device_id", "event_id", "event_type", "severity", "code"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        object.__setattr__(self, "timestamp_ns", _integer(self.timestamp_ns, "timestamp_ns", minimum=0))
        object.__setattr__(self, "quality", QualityStatus(self.quality))
        if self.provenance not in PROVENANCES:
            raise ValueError(f"provenance debe ser {PROVENANCES}")
        if not isinstance(self.metadata, dict):
            raise ValueError("metadata debe ser un objeto")

    @property
    def record_id(self) -> str:
        return f"{self.device_id}:{self.event_id}"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": SignalKind.EVENT.value,
            "device_id": self.device_id,
            "event_id": self.event_id,
            "timestamp_ns": int(self.timestamp_ns),
            "event_type": self.event_type,
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "quality": self.quality.value,
            "provenance": self.provenance,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class DiscoveryCandidate:
    device_id: str
    manufacturer: str
    model: str
    adapter_id: str
    interface: str
    protocol: str
    address: Optional[str] = None
    serial: Optional[str] = None
    capabilities: DeviceCapabilities = field(default_factory=DeviceCapabilities)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "manufacturer": self.manufacturer,
            "model": self.model,
            "adapter_id": self.adapter_id,
            "interface": self.interface,
            "protocol": self.protocol,
            "address": self.address,
            "serial": self.serial,
            "capabilities": self.capabilities.as_dict(),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class AdapterInfo:
    adapter_id: str
    name: str
    version: str
    protocols: Tuple[str, ...]
    interfaces: Tuple[str, ...]
    read_only: bool = True
    discovery: bool = False
    manufacturer_independent: bool = True

    def as_dict(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.adapter_id,
            "name": self.name,
            "version": self.version,
            "protocols": list(self.protocols),
            "interfaces": list(self.interfaces),
            "read_only": self.read_only,
            "discovery": self.discovery,
            "manufacturer_independent": self.manufacturer_independent,
        }


def unique_units(signals: Iterable[SampledSignal]) -> Tuple[str, ...]:
    return tuple(sorted({unit for signal in signals for unit in signal.units}))
