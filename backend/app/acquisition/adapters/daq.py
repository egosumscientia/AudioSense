"""Arquitectura de adaptadores acústicos, vibratorios y DAQ (F09.6).

Declara acondicionamiento, ganancia, rango, resolución, ancho de banda,
antialiasing, unidades y calibración. El adaptador virtual valida la cadena
software; no sustituye la validación eléctrica o metrológica de un DAQ real.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.acquisition.adapters.base import ReadOnlyAdapterMixin
from app.acquisition.contracts import (
    AdapterInfo,
    CalibrationStatus,
    ChannelKind,
    ChannelQuality,
    DeviceCapabilities,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)


@dataclass(frozen=True)
class DaqChannelConfig:
    channel_id: str
    kind: ChannelKind
    unit: str
    range_min: float
    range_max: float
    bandwidth_hz: float
    anti_alias_hz: float
    resolution_bits: int = 24
    gain: float = 1.0
    coupling: str = "AC"
    calibration_status: str = CalibrationStatus.UNKNOWN.value
    sensitivity: Optional[float] = None
    sensitivity_unit: Optional[str] = None

    def __post_init__(self):
        if not self.channel_id or not self.unit:
            raise ValueError("channel_id y unit son obligatorios")
        object.__setattr__(self, "kind", ChannelKind(self.kind))
        if not np.isfinite(self.range_min) or not np.isfinite(self.range_max):
            raise ValueError("rango no finito")
        if self.range_max <= self.range_min:
            raise ValueError("range_max debe superar range_min")
        if not np.isfinite(self.bandwidth_hz) or self.bandwidth_hz <= 0:
            raise ValueError("bandwidth_hz debe ser > 0")
        if not np.isfinite(self.anti_alias_hz) or self.anti_alias_hz <= 0:
            raise ValueError("anti_alias_hz debe ser > 0")
        if self.anti_alias_hz < self.bandwidth_hz:
            raise ValueError("anti_alias_hz debe cubrir bandwidth_hz")
        if not 8 <= int(self.resolution_bits) <= 32:
            raise ValueError("resolution_bits fuera de rango")
        if not np.isfinite(self.gain) or not 0.01 <= self.gain <= 10000:
            raise ValueError("gain fuera de rango")
        if self.coupling not in {"AC", "DC", "IEPE", "charge"}:
            raise ValueError("coupling no soportado")
        try:
            CalibrationStatus(self.calibration_status)
        except ValueError as exc:
            raise ValueError("calibration_status invalido") from exc
        if self.sensitivity is not None:
            if not np.isfinite(self.sensitivity) or self.sensitivity <= 0:
                raise ValueError("sensitivity debe ser > 0")
            if not self.sensitivity_unit:
                raise ValueError("sensitivity_unit obligatoria con sensitivity")

    def as_dict(self) -> Dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "kind": self.kind.value,
            "unit": self.unit,
            "range_min": float(self.range_min),
            "range_max": float(self.range_max),
            "bandwidth_hz": float(self.bandwidth_hz),
            "anti_alias_hz": float(self.anti_alias_hz),
            "resolution_bits": int(self.resolution_bits),
            "gain": float(self.gain),
            "coupling": self.coupling,
            "calibration_status": self.calibration_status,
            "sensitivity": self.sensitivity,
            "sensitivity_unit": self.sensitivity_unit,
        }


@dataclass(frozen=True)
class DaqProfile:
    device_id: str
    manufacturer: str
    model: str
    interface: str
    protocol: str
    sample_rate_hz: float
    block_samples: int
    channels: Tuple[DaqChannelConfig, ...]
    provenance: str = "synthetic"

    def __post_init__(self):
        if not self.device_id or not self.manufacturer or not self.model:
            raise ValueError("identificacion del DAQ incompleta")
        if not np.isfinite(self.sample_rate_hz) or self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz invalida")
        if int(self.block_samples) < 1:
            raise ValueError("block_samples debe ser >= 1")
        channels = tuple(self.channels)
        if not channels:
            raise ValueError("se requiere al menos un canal")
        if len({channel.channel_id for channel in channels}) != len(channels):
            raise ValueError("channel_id duplicado")
        for channel in channels:
            if channel.bandwidth_hz > self.sample_rate_hz / 2:
                raise ValueError(f"{channel.channel_id}: bandwidth supera Nyquist")
            if channel.anti_alias_hz > self.sample_rate_hz / 2:
                raise ValueError(f"{channel.channel_id}: anti_alias supera Nyquist")
        units = {channel.unit for channel in channels}
        if len(units) != 1:
            raise ValueError(
                "unidades heterogeneas: separe el perfil en flujos por unidad"
            )
        object.__setattr__(self, "channels", channels)

    @property
    def unit(self) -> str:
        return self.channels[0].unit

    @property
    def calibration_status(self) -> str:
        values = {channel.calibration_status for channel in self.channels}
        return values.pop() if len(values) == 1 else "unknown"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "manufacturer": self.manufacturer,
            "model": self.model,
            "interface": self.interface,
            "protocol": self.protocol,
            "sample_rate_hz": float(self.sample_rate_hz),
            "block_samples": int(self.block_samples),
            "unit": self.unit,
            "calibration_status": self.calibration_status,
            "provenance": self.provenance,
            "channels": [channel.as_dict() for channel in self.channels],
        }


class VirtualDaqAdapter(ReadOnlyAdapterMixin):
    """DAQ virtual reproducible con cuantización y saturación declaradas."""

    info = AdapterInfo(
        adapter_id="virtual_daq",
        name="DAQ virtual con acondicionamiento validado",
        version="1.0.0",
        protocols=("virtual",),
        interfaces=("virtual",),
        read_only=True,
        discovery=True,
    )

    def __init__(
        self,
        profile: DaqProfile,
        *,
        stream_id: str = "signals",
        duration_s: float = 1.0,
        seed: int = 42,
        amplitude_fraction: float = 0.2,
    ):
        self.profile = profile
        self.stream_id = stream_id
        self.duration_s = float(duration_s)
        self.seed = int(seed)
        self.amplitude_fraction = float(amplitude_fraction)
        if not 0 < self.amplitude_fraction <= 1.0:
            raise ValueError("amplitude_fraction debe estar en (0, 1]")
        self._data, self._saturated = self._render()
        self._position = 0
        self._sequence = 0
        self._opened = False

    def _render(self) -> Tuple[np.ndarray, np.ndarray]:
        total = int(round(self.duration_s * self.profile.sample_rate_hz))
        rng = np.random.default_rng(self.seed)
        columns = []
        saturated = np.zeros(len(self.profile.channels), dtype=bool)
        for index, channel in enumerate(self.profile.channels):
            center = (channel.range_min + channel.range_max) / 2.0
            amplitude = self.amplitude_fraction * (channel.range_max - channel.range_min)
            frequency = 120.0 if channel.kind is ChannelKind.VIBRATION else 1000.0
            t = np.arange(total, dtype=float) / self.profile.sample_rate_hz
            values = center + amplitude * np.sin(
                2.0 * np.pi * frequency * t + index * 0.1
            )
            if channel.kind in {ChannelKind.TEMPERATURE, ChannelKind.PRESSURE, ChannelKind.FLOW}:
                values = np.full(total, center) + 0.001 * amplitude * rng.standard_normal(total)
            clipped = np.clip(values, channel.range_min, channel.range_max)
            saturated[index] = bool(np.any(clipped != values))
            step = (channel.range_max - channel.range_min) / (2 ** int(channel.resolution_bits) - 1)
            columns.append(np.round((clipped - channel.range_min) / step) * step + channel.range_min)
        return np.column_stack(columns), saturated

    def open(self) -> Dict[str, Any]:
        self._opened = True
        return {**self.profile.as_dict(), "provenance": self.profile.provenance}

    def close(self) -> None:
        self._opened = False

    def discover(self) -> List[DiscoveryCandidate]:
        return [
            DiscoveryCandidate(
                device_id=self.profile.device_id,
                manufacturer=self.profile.manufacturer,
                model=self.profile.model,
                adapter_id=self.info.adapter_id,
                interface=self.profile.interface,
                protocol=self.profile.protocol,
                capabilities=DeviceCapabilities(
                    discovery=True,
                    read_only=True,
                    max_channels=len(self.profile.channels),
                    max_sample_rate_hz=self.profile.sample_rate_hz,
                    block_size=self.profile.block_samples,
                    timestamping=True,
                ),
                metadata={"virtual": True, "stream_id": self.stream_id},
            )
        ]

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        if not self._opened:
            self.open()
        if self._position >= self._data.shape[0]:
            return []
        end = min(self._position + int(max_samples), self._data.shape[0])
        block = np.array(self._data[self._position : end], copy=True)
        channels = self.profile.channels
        quality = tuple(
            ChannelQuality(
                channel_id=channel.channel_id,
                status=QualityStatus.SUSPECT if self._saturated[index] else QualityStatus.GOOD,
                flags=("saturated",) if self._saturated[index] else (),
            )
            for index, channel in enumerate(channels)
        )
        signal = SampledSignal(
            device_id=self.profile.device_id,
            stream_id=self.stream_id,
            sequence=self._sequence,
            start_sample=self._position,
            sample_rate_hz=self.profile.sample_rate_hz,
            channel_ids=tuple(channel.channel_id for channel in channels),
            acquired_monotonic_ns=int(round(self._position / self.profile.sample_rate_hz * 1e9)),
            device_time_ns=int(round(self._position / self.profile.sample_rate_hz * 1e9)),
            payload=block,
            units=tuple(channel.unit for channel in channels),
            quality=quality,
            provenance=self.profile.provenance,
            calibration_status=self.profile.calibration_status,
        )
        self._position = end
        self._sequence += 1
        return [signal]

    def read_variables(self) -> List[OperationalSample]:
        return []

    def read_events(self) -> List[EventRecord]:
        return []

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "device_id": self.profile.device_id,
            "position": self._position,
            "sequence": self._sequence,
            "saturated_channels": [
                channel.channel_id
                for index, channel in enumerate(self.profile.channels)
                if self._saturated[index]
            ],
        }
