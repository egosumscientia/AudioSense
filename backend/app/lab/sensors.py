"""Modelos de sensor simulados para el laboratorio F08.

No son sensores calibrados ni representan hardware concreto. El modelo aplica
ganancia, ancho de banda (primer orden causal), ruido gaussiano y cuantizacion.
La calibracion fisica se declara pendiente.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Tuple

import numpy as np

from app.core import filters

KINDS = ("microphone", "accelerometer")


@dataclass(frozen=True)
class SensorSpec:
    sensor_id: str
    kind: str
    sample_rate_hz: float
    channels: int
    gain: float = 1.0
    bandwidth_hz: float = 8000.0
    noise_rms: float = 0.0
    bit_depth: int = 16
    full_scale: float = 1.0
    input_unit: str = "amplitud lineal sintetica"
    output_unit: str = "amplitud digital (FS=1.0)"
    calibration_status: str = "uncalibrated_simulation"

    def __post_init__(self):
        if not self.sensor_id:
            raise ValueError("sensor_id requerido")
        if self.kind not in KINDS:
            raise ValueError(f"kind no soportado: {self.kind!r}")
        if not np.isfinite(self.sample_rate_hz) or self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz debe ser > 0")
        if int(self.channels) < 1:
            raise ValueError("channels debe ser >= 1")
        if not np.isfinite(self.gain) or self.gain <= 0:
            raise ValueError("gain debe ser > 0")
        if not np.isfinite(self.bandwidth_hz) or self.bandwidth_hz <= 0:
            raise ValueError("bandwidth_hz debe ser > 0")
        if self.bandwidth_hz > self.sample_rate_hz / 2.0:
            raise ValueError("bandwidth_hz no puede superar Nyquist")
        if not np.isfinite(self.noise_rms) or self.noise_rms < 0:
            raise ValueError("noise_rms debe ser >= 0")
        if not (1 <= int(self.bit_depth) <= 32):
            raise ValueError("bit_depth debe estar en [1, 32]")
        if not np.isfinite(self.full_scale) or self.full_scale <= 0:
            raise ValueError("full_scale debe ser > 0")


def as_channels(data) -> np.ndarray:
    arr = np.asarray(data, dtype=float)
    if arr.ndim == 1:
        arr = arr[:, None]
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        raise ValueError("se requiere una matriz (muestras, canales)")
    if not np.all(np.isfinite(arr)):
        raise ValueError("la senal contiene NaN/Inf")
    return arr


def apply_sensor(
    data,
    spec: SensorSpec,
    *,
    seed: int = 42,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Aplica el sensor por canal de forma independiente y reproducible."""
    arr = as_channels(data)
    if arr.shape[1] != int(spec.channels):
        raise ValueError(
            f"se esperaban {spec.channels} canales y se recibieron {arr.shape[1]}"
        )
    rng = np.random.default_rng(int(seed))
    output = np.empty_like(arr, dtype=float)
    nyquist = spec.sample_rate_hz / 2.0
    apply_bandwidth = spec.bandwidth_hz < nyquist * 0.999
    for channel in range(arr.shape[1]):
        signal = arr[:, channel] * spec.gain
        if apply_bandwidth:
            result = filters.apply_filter(
                signal,
                spec.sample_rate_hz,
                "lowpass",
                min(spec.bandwidth_hz, nyquist * 0.999),
                order=1,
                zero_phase=False,
            )
            signal = result.y
        if spec.noise_rms > 0:
            signal = signal + rng.normal(0.0, spec.noise_rms, signal.size)
        step = 2.0 * spec.full_scale / (2 ** int(spec.bit_depth))
        signal = np.round(signal / step) * step
        signal = np.clip(signal, -spec.full_scale, spec.full_scale)
        output[:, channel] = signal
    metadata = {
        "sensor_id": spec.sensor_id,
        "kind": spec.kind,
        "sample_rate_hz": float(spec.sample_rate_hz),
        "channels": int(spec.channels),
        "gain": float(spec.gain),
        "bandwidth_hz": float(spec.bandwidth_hz),
        "noise_rms": float(spec.noise_rms),
        "bit_depth": int(spec.bit_depth),
        "full_scale": float(spec.full_scale),
        "input_unit": spec.input_unit,
        "output_unit": spec.output_unit,
        "calibration_status": spec.calibration_status,
        "quantization_step": float(step),
        "provenance": "synthetic",
    }
    return output, metadata
