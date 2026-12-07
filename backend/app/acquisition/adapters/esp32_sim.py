"""Simulador del firmware ESP32 y fuente de adquisicion F09.3.

Genera exactamente los marcos del componente C y puede exponerse como
``AcquisitionSource`` para probar el protocolo sin hardware.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from app.acquisition.firmware_protocol import (
    FLAG_FIRST_BLOCK,
    FLAG_OVERFLOW,
    SOURCE_I2S,
    FirmwareFrame,
    decode_frame,
    encode_frame,
)
from app.lab.acquisition import AcquiredFrame


class Esp32DeviceSimulator:
    """Genera marcos F09x deterministas con tono y ruido reproducible."""

    def __init__(
        self,
        *,
        sample_rate_hz: int = 16000,
        channels: int = 2,
        block_samples: int = 256,
        duration_s: float = 1.0,
        seed: int = 42,
        amplitude: float = 0.2,
        frequency_hz: float = 440.0,
    ):
        if block_samples < 1 or channels < 1:
            raise ValueError("block_samples y channels deben ser >= 1")
        self.sample_rate_hz = int(sample_rate_hz)
        self.channels = int(channels)
        self.block_samples = int(block_samples)
        self.total_samples = int(round(float(duration_s) * sample_rate_hz))
        self._rng = np.random.default_rng(seed)
        t = np.arange(self.total_samples, dtype=np.float64) / self.sample_rate_hz
        base = amplitude * np.sin(2.0 * np.pi * frequency_hz * t)
        base += 0.01 * self._rng.standard_normal(self.total_samples)
        self._data = np.repeat(base[:, None], self.channels, axis=1).astype(np.float32)
        self._position = 0
        self.sequence = 0

    def next_frame(self, *, dropped_before: int = 0) -> Optional[bytes]:
        if self._position >= self.total_samples:
            return None
        end = min(self._position + self.block_samples, self.total_samples)
        payload = self._data[self._position : end]
        samples = int(payload.shape[0])
        flags = (FLAG_FIRST_BLOCK if self.sequence == 0 else 0) | (
            FLAG_OVERFLOW if dropped_before else 0
        )
        frame = FirmwareFrame(
            flags=flags,
            channels=self.channels,
            sequence=self.sequence,
            start_sample=self._position,
            sample_rate_hz=self.sample_rate_hz,
            format=0,
            source=SOURCE_I2S,
            payload_bytes=samples * self.channels * 4,
            device_time_ns=int(round(self._position / self.sample_rate_hz * 1e9)),
            reserved=min(int(dropped_before), 0xFFFF),
        )
        encoded = encode_frame(frame, payload)
        self._position = end
        self.sequence += 1
        return encoded

    def next_decoded(self) -> Optional[tuple[FirmwareFrame, np.ndarray]]:
        encoded = self.next_frame()
        if encoded is None:
            return None
        frame, payload, _ = decode_frame(encoded)
        return frame, payload

    def reset(self) -> None:
        self._position = 0
        self.sequence = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "sample_rate_hz": self.sample_rate_hz,
            "channels": self.channels,
            "block_samples": self.block_samples,
            "total_samples": self.total_samples,
            "sequence": self.sequence,
            "position": self._position,
        }


class Esp32AcquisitionSource:
    """Adapta el simulador al contrato ``AcquisitionSource`` de F08/F09.0."""

    def __init__(self, simulator: Optional[Esp32DeviceSimulator] = None, **kwargs):
        self.simulator = simulator or Esp32DeviceSimulator(**kwargs)
        self._opened = False
        self.frame_index = 0
        self.pending = 0

    def open(self) -> Dict[str, Any]:
        self._opened = True
        return {
            "device_id": "esp32-sim",
            "protocol": "F09x/ASF1",
            "sample_rate_hz": self.simulator.sample_rate_hz,
            "channels": self.simulator.channels,
            "provenance": "synthetic",
            "calibration_status": "uncalibrated_simulation",
        }

    def read(self, n_samples: int) -> Optional[AcquiredFrame]:
        if not self._opened:
            raise RuntimeError("fuente no abierta")
        encoded = self.simulator.next_frame()
        if encoded is None:
            return None
        frame, payload, _ = decode_frame(encoded)
        start = int(frame.start_sample)
        return AcquiredFrame(
            data=payload,
            sample_rate_hz=frame.sample_rate_hz,
            channels=frame.channels,
            frame_index=int(frame.sequence),
            start_sample=start,
            timestamps_s=(start + np.arange(payload.shape[0])) / frame.sample_rate_hz,
            metadata={
                "protocol": "F09x/ASF1",
                "device_time_ns": int(frame.device_time_ns),
                "payload_bytes": int(frame.payload_bytes),
                "source": int(frame.source),
                "provenance": "synthetic",
            },
        )

    def close(self) -> None:
        self._opened = False
