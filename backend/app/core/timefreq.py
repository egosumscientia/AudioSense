"""Representacion tiempo-frecuencia: espectrograma logaritmico por bandas.

Usa STFT (F05) y promedia potencia por bandas logaritmicas; no es una escala
mel perceptual. Las unidades de salida son log10(potencia media + 1e-12) por
banda y fotograma, sin calibracion fisica.
"""

from __future__ import annotations

from typing import Iterable, Optional

import numpy as np

from app.core import dsp, spectral

_EPS = 1e-12


def log_band_spectrogram(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    n_fft: int = 512,
    hop_length: int = 256,
    n_bands: int = 64,
    fmin_hz: float = 20.0,
    fmax_hz: Optional[float] = None,
) -> dict:
    """Devuelve fotogramas x bandas con ejes y resoluciones declaradas."""
    arr = dsp.as_signal(y)
    sr = dsp.validate_sample_rate(sample_rate_hz)
    for value, name in ((n_fft, "n_fft"), (hop_length, "hop_length"), (n_bands, "n_bands")):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} debe ser entero")
    if n_fft < 16 or hop_length < 1 or hop_length > n_fft:
        raise ValueError("n_fft/hop_length invalidos")
    if n_bands < 2:
        raise ValueError("n_bands debe ser >= 2")
    nyquist = sr / 2.0
    for value in ([fmin_hz] if fmax_hz is None else [fmin_hz, fmax_hz]):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
            raise ValueError("se requiere 0 < fmin_hz < fmax_hz <= Nyquist")
    try:
        fmin = float(fmin_hz)
        fmax = nyquist if fmax_hz is None else float(fmax_hz)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("se requiere 0 < fmin_hz < fmax_hz <= Nyquist") from exc
    if not (np.isfinite(fmin) and np.isfinite(fmax) and 0.0 < fmin < fmax <= nyquist):
        raise ValueError("se requiere 0 < fmin_hz < fmax_hz <= Nyquist")
    fmin_hz = fmin
    stft = spectral.stft_spectrogram(
        arr, sr, nperseg=n_fft, noverlap=n_fft - hop_length
    )
    power = stft.power  # frecuencias x tiempos
    edges = np.geomspace(float(fmin_hz), float(fmax), int(n_bands) + 1)
    band_power = np.zeros((int(n_bands), power.shape[1]), dtype=float)
    freqs = stft.freqs_hz
    for index, (low, high) in enumerate(zip(edges[:-1], edges[1:])):
        mask = (freqs >= low) & (freqs < high)
        if not np.any(mask):
            mask = np.zeros(freqs.size, dtype=bool)
            mask[np.argmin(np.abs(freqs - (low + high) / 2.0))] = True
        band_power[index] = np.mean(power[mask], axis=0)
    frames = np.log10(band_power + _EPS).T  # tiempos x bandas
    if not np.all(np.isfinite(frames)):
        raise ValueError("representacion tiempo-frecuencia no finita")
    return {
        "frames": frames,
        "band_edges_hz": edges,
        "band_centers_hz": np.sqrt(edges[:-1] * edges[1:]),
        "times_s": stft.times_s,
        "frequency_resolution_hz": stft.resolution_hz,
        "time_resolution_s": stft.time_resolution_s,
        "unit": "log10(potencia media por banda + 1e-12); referencia digital, no dB SPL",
    }
