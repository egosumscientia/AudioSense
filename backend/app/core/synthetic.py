"""Senales sinteticas reproducibles con verdad matematica conocida."""

from __future__ import annotations

from typing import Iterable, Optional, Sequence

import numpy as np

from app.core import dsp


def _number(value, name: str) -> float:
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
    return number


def _samples(sample_rate_hz: float, seconds: float) -> tuple:
    sr = dsp.validate_sample_rate(sample_rate_hz)
    seconds = _number(seconds, "seconds")
    if seconds <= 0.0:
        raise ValueError("seconds debe ser > 0")
    n = int(round(sr * seconds))
    if n < 1:
        raise ValueError("la duracion produce menos de una muestra")
    return np.arange(n, dtype=float) / sr, sr


def _amp(amplitude: float, name: str = "amplitude") -> float:
    value = _number(amplitude, name)
    if value < 0.0:
        raise ValueError(f"{name} debe ser finita y >= 0")
    return value


def tone(
    freq_hz: float,
    amplitude: float = 1.0,
    seconds: float = 1.0,
    sample_rate_hz: float = 16000,
    *,
    phase_rad: float = 0.0,
) -> np.ndarray:
    t, sr = _samples(sample_rate_hz, seconds)
    freq = _number(freq_hz, "freq_hz")
    if freq < 0.0 or freq > sr / 2.0:
        raise ValueError("freq_hz debe estar en [0, Nyquist]")
    phase = _number(phase_rad, "phase_rad")
    return _amp(amplitude) * np.sin(2.0 * np.pi * freq * t + phase)


def harmonics(
    f0_hz: float,
    amplitudes: Sequence[float],
    seconds: float = 1.0,
    sample_rate_hz: float = 16000,
    *,
    phases_rad: Optional[Sequence[float]] = None,
) -> np.ndarray:
    t, sr = _samples(sample_rate_hz, seconds)
    f0 = _number(f0_hz, "f0_hz")
    if f0 <= 0.0 or f0 > sr / 2.0:
        raise ValueError("f0_hz debe estar en (0, Nyquist]")
    amps = np.asarray(list(amplitudes), dtype=float)
    if amps.size == 0 or not np.all(np.isfinite(amps)) or np.any(amps < 0.0):
        raise ValueError("amplitudes debe ser una lista finita no negativa")
    phases = (
        np.zeros(amps.size)
        if phases_rad is None
        else np.asarray(list(phases_rad), dtype=float)
    )
    if phases.size != amps.size or not np.all(np.isfinite(phases)):
        raise ValueError("phases_rad debe coincidir con amplitudes")
    out = np.zeros_like(t)
    for order, (amp, phase) in enumerate(zip(amps, phases), start=1):
        frequency = order * f0
        if frequency > sr / 2.0:
            break
        out += amp * np.sin(2.0 * np.pi * frequency * t + phase)
    return out


def impulse_train(
    rate_hz: float,
    amplitude: float = 1.0,
    seconds: float = 1.0,
    sample_rate_hz: float = 16000,
    *,
    start_s: float = 0.0,
    width_samples: int = 1,
) -> np.ndarray:
    t, sr = _samples(sample_rate_hz, seconds)
    rate = _number(rate_hz, "rate_hz")
    start = _number(start_s, "start_s")
    if isinstance(width_samples, (bool, np.bool_)) or not isinstance(width_samples, (int, np.integer)):
        raise ValueError("width_samples debe ser entero")
    width = int(width_samples)
    if rate <= 0.0:
        raise ValueError("rate_hz debe ser > 0")
    if start < 0.0:
        raise ValueError("start_s debe ser >= 0")
    if width < 1:
        raise ValueError("width_samples debe ser >= 1")
    out = np.zeros_like(t)
    first = int(round(start * sr))
    step = sr / rate
    position = first
    while position < out.size:
        out[position : min(out.size, position + width)] += _amp(amplitude)
        position += int(round(step))
        if int(round(step)) < 1:
            raise ValueError("rate_hz produce un paso menor que una muestra")
    return out


def am_modulated(
    carrier_hz: float,
    modulation_hz: float,
    depth: float = 0.5,
    amplitude: float = 1.0,
    seconds: float = 1.0,
    sample_rate_hz: float = 16000,
) -> np.ndarray:
    t, sr = _samples(sample_rate_hz, seconds)
    fc = _number(carrier_hz, "carrier_hz")
    fm = _number(modulation_hz, "modulation_hz")
    if fc <= 0.0 or fm <= 0.0:
        raise ValueError("carrier_hz y modulation_hz deben ser > 0")
    if fc > sr / 2.0:
        raise ValueError("carrier_hz no puede superar Nyquist")
    m = _number(depth, "depth")
    if not (0.0 <= m <= 1.0):
        raise ValueError("depth debe estar en [0, 1]")
    return (
        _amp(amplitude)
        * (1.0 + m * np.cos(2.0 * np.pi * fm * t))
        * np.cos(2.0 * np.pi * fc * t)
    )


def damped_resonance(
    freq_hz: float,
    decay_rate: float = 5.0,
    amplitude: float = 1.0,
    seconds: float = 1.0,
    sample_rate_hz: float = 16000,
    *,
    phase_rad: float = 0.0,
) -> np.ndarray:
    t, sr = _samples(sample_rate_hz, seconds)
    freq = _number(freq_hz, "freq_hz")
    decay = _number(decay_rate, "decay_rate")
    phase = _number(phase_rad, "phase_rad")
    if freq <= 0.0 or freq > sr / 2.0:
        raise ValueError("freq_hz debe estar en (0, Nyquist]")
    if decay < 0.0:
        raise ValueError("decay_rate debe ser >= 0")
    return (
        _amp(amplitude)
        * np.exp(-decay * t)
        * np.sin(2.0 * np.pi * freq * t + phase)
    )


def white_noise(
    seconds: float = 1.0,
    sample_rate_hz: float = 16000,
    *,
    rms: float = 0.1,
    seed: int = 0,
) -> np.ndarray:
    t, _ = _samples(sample_rate_hz, seconds)
    sigma = _number(rms, "rms")
    if sigma < 0.0:
        raise ValueError("rms debe ser >= 0")
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, (int, np.integer)) or int(seed) < 0:
        raise ValueError("seed debe ser entero >= 0")
    return np.random.default_rng(int(seed)).normal(0.0, sigma, t.size)


def dc_signal(
    value: float = 0.5, seconds: float = 1.0, sample_rate_hz: float = 16000
) -> np.ndarray:
    t, _ = _samples(sample_rate_hz, seconds)
    value = _number(value, "value")
    return np.full(t.size, value, dtype=float)


def silence(seconds: float = 1.0, sample_rate_hz: float = 16000) -> np.ndarray:
    t, _ = _samples(sample_rate_hz, seconds)
    return np.zeros(t.size, dtype=float)


def multichannel(signals: Iterable[Iterable[float]]) -> np.ndarray:
    arrays = [dsp.as_signal(signal, name="canal") for signal in signals]
    if not arrays:
        raise ValueError("se requiere al menos un canal")
    lengths = {array.size for array in arrays}
    if len(lengths) != 1:
        raise ValueError("todos los canales deben tener la misma longitud")
    return np.column_stack(arrays)
