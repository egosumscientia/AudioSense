"""Adaptador simulado comun para registro, ingesta y pruebas (F09.2)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from app.acquisition.contracts import (
    AdapterInfo,
    ChannelQuality,
    DeviceCapabilities,
    DeviceSpec,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)
from app.acquisition.adapters.base import ReadOnlyAdapterMixin


class SimulatedMultisensorAdapter(ReadOnlyAdapterMixin):
    """Genera senales, variables y eventos reproducibles desde una DeviceSpec."""

    info = AdapterInfo(
        adapter_id="simulated_multisensor",
        name="Simulador multisensor determinista",
        version="1.0.0",
        protocols=("simulated",),
        interfaces=("virtual",),
        read_only=True,
        discovery=True,
    )

    def __init__(self, config: Dict[str, Any]):
        device = config.get("device")
        if not isinstance(device, DeviceSpec):
            raise TypeError("config['device'] debe ser DeviceSpec")
        self.device = device
        self.stream_id = str(config.get("stream_id", "signals"))
        signal_channels = [
            channel for channel in device.channels if channel.sample_rate_hz is not None
        ] or list(device.channels)
        self.signal_channels = tuple(signal_channels)
        default_rate = (
            self.signal_channels[0].sample_rate_hz
            if self.signal_channels and self.signal_channels[0].sample_rate_hz
            else 16000.0
        )
        self.sample_rate_hz = float(config.get("sample_rate_hz", default_rate))
        self.duration_s = float(config.get("duration_s", 1.0))
        self.seed = int(config.get("seed", 42))
        self.amplitude = float(config.get("amplitude", 0.2))
        self.frequency_hz = float(config.get("frequency_hz", 440.0))
        self.max_samples = int(round(self.sample_rate_hz * self.duration_s))
        self.block_size = int(config.get("block_size", 1024))
        self.variable_period = int(config.get("variable_period", 1))
        self.event_every = int(config.get("event_every", 0))
        self._position = 0
        self._sequence = 0
        self._opened = False
        self._variable_sequence = 0
        self._events: List[EventRecord] = []
        self._signal_cache: Optional[np.ndarray] = None

    def _signal(self) -> np.ndarray:
        if self._signal_cache is None:
            n = self.max_samples
            t = np.arange(n, dtype=float) / self.sample_rate_hz
            rng = np.random.default_rng(self.seed)
            base = self.amplitude * np.sin(2.0 * np.pi * self.frequency_hz * t)
            base += 0.02 * rng.standard_normal(n)
            channels = max(1, len(self.signal_channels))
            self._signal_cache = np.repeat(base[:, None], channels, axis=1)
        return self._signal_cache

    def open(self) -> Dict[str, Any]:
        self._opened = True
        return {
            "adapter": self.info.adapter_id,
            "device_id": self.device.device_id,
            "sample_rate_hz": self.sample_rate_hz,
            "channels": len(self.signal_channels),
            "provenance": self.device.provenance,
            "calibration_status": self.signal_channels[0].calibration.status.value
            if self.signal_channels and self.signal_channels[0].calibration
            else "uncalibrated_simulation",
        }

    def close(self) -> None:
        self._opened = False

    def discover(self) -> List[DiscoveryCandidate]:
        return [
            DiscoveryCandidate(
                device_id=self.device.device_id,
                manufacturer=self.device.manufacturer,
                model=self.device.model,
                adapter_id=self.info.adapter_id,
                interface=self.device.interface,
                protocol=self.device.protocol,
                serial=self.device.serial,
                capabilities=self.device.capabilities,
                metadata={"simulated": True, "stream_id": self.stream_id},
            )
        ]

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        if not self._opened:
            raise RuntimeError("adaptador no abierto")
        if max_samples < 1:
            raise ValueError("max_samples debe ser >= 1")
        data = self._signal()
        if self._position >= data.shape[0]:
            return []
        end = min(self._position + int(max_samples), data.shape[0])
        block = np.array(data[self._position : end], copy=True)
        channel_ids = tuple(channel.channel_id for channel in self.signal_channels)
        units = tuple(channel.unit for channel in self.signal_channels)
        calibration = (
            self.signal_channels[0].calibration.status.value
            if self.signal_channels and self.signal_channels[0].calibration
            else "uncalibrated_simulation"
        )
        signal = SampledSignal(
            device_id=self.device.device_id,
            stream_id=self.stream_id,
            sequence=self._sequence,
            start_sample=self._position,
            sample_rate_hz=self.sample_rate_hz,
            channel_ids=channel_ids,
            acquired_monotonic_ns=self._position * 1_000_000,
            device_time_ns=int(round(self._position / self.sample_rate_hz * 1e9)),
            payload=block,
            units=units,
            quality=tuple(ChannelQuality(channel_id) for channel_id in channel_ids),
            provenance=self.device.provenance,
            calibration_status=calibration,
        )
        if self.event_every and self._sequence % self.event_every == 0:
            self._events.append(
                EventRecord(
                    device_id=self.device.device_id,
                    event_id=f"sim-{self._sequence}",
                    timestamp_ns=int(round(self._position / self.sample_rate_hz * 1e9)),
                    event_type="simulated_event",
                    severity="info",
                    code="SIM_EVENT",
                    message="evento simulado determinista",
                    provenance="synthetic",
                )
            )
        self._position = end
        self._sequence += 1
        return [signal]

    def read_variables(self) -> List[OperationalSample]:
        if not self._opened:
            raise RuntimeError("adaptador no abierto")
        if self._position % max(1, self.block_size * self.variable_period) != 0:
            return []
        channels = [
            channel for channel in self.device.channels
            if channel.kind.value in {"speed", "temperature", "analog_current", "operational"}
        ]
        samples = []
        for index, channel in enumerate(channels):
            value = 1500.0 + 10.0 * math.sin(self._sequence / 10.0 + index)
            if channel.unit == "A":
                value = 12.5 + 0.5 * math.sin(self._sequence / 7.0 + index)
            elif channel.unit == "°C":
                value = 48.0 + 2.0 * math.sin(self._sequence / 13.0 + index)
            samples.append(
                OperationalSample(
                    device_id=self.device.device_id,
                    variable_id=channel.channel_id,
                    timestamp_ns=int(
                        round(self._position / self.sample_rate_hz * 1e9)
                    ),
                    value=value,
                    unit=channel.unit,
                    quality=QualityStatus.GOOD,
                    provenance=self.device.provenance,
                    sequence=self._variable_sequence,
                )
            )
        self._variable_sequence += 1
        return samples

    def read_events(self) -> List[EventRecord]:
        events = self._events
        self._events = []
        return events

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "opened": self._opened,
            "position": self._position,
            "max_samples": self.max_samples,
            "sequence": self._sequence,
        }


def simulated_factory(config: Dict[str, Any]) -> SimulatedMultisensorAdapter:
    return SimulatedMultisensorAdapter(config)
