"""Fuentes sintéticas reproducibles para el laboratorio F08.

Modelo aditivo: tono fundamental + armónicos + modulación AM + perturbaciones
+ ruido + impulsos/resonancia. Los parámetros y la verdad numérica se declaran;
no se infiere un fallo físico.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Tuple

import numpy as np

from app.core import synthetic


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    family: str
    condition: str
    fundamental_hz: float
    amplitude: float = 0.4
    harmonics: Tuple[Tuple[int, float], ...] = ()
    modulation_hz: float = 0.0
    modulation_depth: float = 0.0
    noise_rms: float = 0.0
    impulse_rate_hz: float = 0.0
    impulse_amplitude: float = 0.0
    resonance_hz: float = 0.0
    resonance_decay: float = 0.0
    resonance_amplitude: float = 0.0
    frequency_shift_hz: float = 0.0
    phase_rad: float = 0.0

    def __post_init__(self):
        if not self.source_id or not self.family or not self.condition:
            raise ValueError("source_id, family y condition son obligatorios")
        if isinstance(self.fundamental_hz, bool) or not isinstance(self.fundamental_hz, (int, float)) or not np.isfinite(self.fundamental_hz) or self.fundamental_hz <= 0:
            raise ValueError("fundamental_hz debe ser > 0")
        if isinstance(self.amplitude, bool) or not isinstance(self.amplitude, (int, float)) or not np.isfinite(self.amplitude) or self.amplitude < 0:
            raise ValueError("amplitude debe ser >= 0")
        for order, amplitude in self.harmonics:
            if isinstance(order, bool) or not isinstance(order, (int, np.integer)) or int(order) < 2 or isinstance(amplitude, bool) or not isinstance(amplitude, (int, float)) or not np.isfinite(amplitude) or amplitude < 0:
                raise ValueError("armónicos deben tener orden >= 2 y amplitud >= 0")
        for name in (
            "modulation_hz", "modulation_depth", "noise_rms", "impulse_rate_hz",
            "impulse_amplitude", "resonance_hz", "resonance_decay",
            "resonance_amplitude", "frequency_shift_hz", "phase_rad",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value) or value < 0:
                raise ValueError(f"{name} debe ser finito y >= 0")


def render_source(
    spec: SourceSpec,
    sample_rate_hz: float,
    seconds: float,
    *,
    seed: int = 42,
    channels: int = 1,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    if isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, (int, float)) or isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        raise ValueError("sample_rate_hz, seconds y channels inválidos")
    if isinstance(channels, bool) or not isinstance(channels, (int, np.integer)):
        raise ValueError("sample_rate_hz, seconds y channels inválidos")
    try:
        sr = float(sample_rate_hz)
        seconds = float(seconds)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("sample_rate_hz, seconds y channels inválidos") from exc
    if not np.isfinite(sr) or not np.isfinite(seconds) or sr <= 0 or seconds <= 0 or int(channels) < 1:
        raise ValueError("sample_rate_hz, seconds y channels inválidos")
    effective_f0 = spec.fundamental_hz + spec.frequency_shift_hz
    if effective_f0 <= 0 or effective_f0 >= sr / 2.0:
        raise ValueError("frecuencia efectiva fuera de Nyquist")
    base = synthetic.tone(
        effective_f0, spec.amplitude, seconds, sr, phase_rad=spec.phase_rad
    )
    if spec.harmonics:
        harmonic_signal = np.zeros_like(base)
        t = np.arange(base.size) / sr
        for order, amplitude in spec.harmonics:
            target = order * effective_f0
            if target >= sr / 2.0:
                continue
            harmonic_signal += amplitude * np.sin(2.0 * np.pi * target * t)
        base = base + harmonic_signal
    t = np.arange(base.size) / sr
    if spec.modulation_hz > 0 and spec.modulation_depth > 0:
        base = base * (1.0 + spec.modulation_depth * np.cos(2.0 * np.pi * spec.modulation_hz * t))
    if spec.impulse_rate_hz > 0 and spec.impulse_amplitude > 0:
        base = base + synthetic.impulse_train(
            spec.impulse_rate_hz, spec.impulse_amplitude, seconds, sr
        )
    if spec.resonance_hz > 0 and spec.resonance_amplitude > 0:
        base = base + synthetic.damped_resonance(
            min(spec.resonance_hz, sr / 2.0 * 0.999),
            spec.resonance_decay,
            spec.resonance_amplitude,
            seconds,
            sr,
        )
    if spec.noise_rms > 0:
        base = base + synthetic.white_noise(seconds, sr, rms=spec.noise_rms, seed=seed)
    data = np.repeat(base[:, None], int(channels), axis=1)
    truth = {
        "source_id": spec.source_id,
        "family": spec.family,
        "condition": spec.condition,
        "fundamental_hz": float(spec.fundamental_hz),
        "effective_fundamental_hz": float(effective_f0),
        "amplitude": float(spec.amplitude),
        "harmonics": [[int(order), float(amplitude)] for order, amplitude in spec.harmonics],
        "modulation_hz": float(spec.modulation_hz),
        "modulation_depth": float(spec.modulation_depth),
        "noise_rms": float(spec.noise_rms),
        "impulse_rate_hz": float(spec.impulse_rate_hz),
        "resonance_hz": float(spec.resonance_hz),
        "frequency_shift_hz": float(spec.frequency_shift_hz),
        "phase_rad": float(spec.phase_rad),
        "sample_rate_hz": sr,
        "duration_s": seconds,
        "channels": int(channels),
        "provenance": "synthetic",
        "not_a_fault_diagnosis": True,
    }
    return data, truth
