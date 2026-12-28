"""Espectros, PSD Welch, STFT y verificacion de Parseval.

Normalizacion explicita (senal real, ventana ``w``, ``N`` muestras):

- ``amplitude = 2*|X|/sum(w)`` en bins interiores; DC y Nyquist no se duplican.
  Para un tono puro en un bin, la amplitud coincide con la amplitud del tono.
- ``power = 2*|X|^2/(N*sum(w^2))`` en bins interiores; DC y Nyquist no se
  duplican. La suma de ``power`` aproxima la potencia media ``mean(x^2)``.
- ``psd = power / df`` con ``df = sr/N``; unidades ``entrada^2/Hz``.

Parseval exacto: para la senal enventanada, ``sum(|X_full|^2) =
N*sum((w*x)^2)``. La funcion ``parseval_energy_error`` verifica esa relacion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

import numpy as np
from scipy import signal

from app.core import dsp

_EPS = 1e-300


@dataclass(frozen=True)
class Spectrum:
    freqs_hz: np.ndarray
    amplitude: np.ndarray
    power: np.ndarray
    psd: np.ndarray
    window: str
    window_values: np.ndarray
    n_fft: int
    sample_rate_hz: float
    resolution_hz: float
    detrend: bool
    units: dict


@dataclass(frozen=True)
class Spectrogram:
    magnitude: np.ndarray
    power: np.ndarray
    freqs_hz: np.ndarray
    times_s: np.ndarray
    window: str
    nperseg: int
    noverlap: int
    sample_rate_hz: float
    resolution_hz: float
    time_resolution_s: float
    units: dict


def get_window_values(window: str, n: int) -> np.ndarray:
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or int(n) < 1:
        raise ValueError("n debe ser un entero >= 1")
    try:
        values = signal.get_window(window, int(n), fftbins=True)
    except Exception as exc:
        raise ValueError(f"ventana no soportada: {window!r}") from exc
    values = np.asarray(values, dtype=float)
    if values.size != n or not np.all(np.isfinite(values)):
        raise ValueError("ventana invalida o no finita")
    if float(np.sum(values)) <= 0.0:
        raise ValueError("la ventana debe tener suma positiva")
    return values


def _detrended(y: Iterable[float], detrend: bool) -> np.ndarray:
    arr = dsp.as_signal(y)
    if detrend:
        arr = arr - np.mean(arr)
    return arr


def _interior_mask(n: int) -> np.ndarray:
    bins = np.fft.rfftfreq(n).size
    mask = np.zeros(bins, dtype=bool)
    if bins > 1:
        mask[1:] = True
    if n % 2 == 0 and bins > 1:
        mask[-1] = False  # Nyquist no se duplica
    return mask


def fft_spectrum(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    window: str = "hann",
    detrend: bool = True,
) -> Spectrum:
    """Espectro de amplitud, potencia y PSD de una senal 1D."""
    arr = _detrended(y, detrend)
    sr = dsp.validate_sample_rate(sample_rate_hz)
    n = arr.size
    if n < 2:
        raise ValueError("se requieren al menos 2 muestras para un espectro")
    w = get_window_values(window, n)
    weighted = arr * w
    spectrum = np.fft.rfft(weighted)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    df = sr / n

    sum_w = float(np.sum(w))
    sum_w2 = float(np.sum(np.square(w)))
    mask = _interior_mask(n)
    scale_amplitude = np.where(mask, 2.0 / sum_w, 1.0 / sum_w)
    scale_power = np.where(mask, 2.0 / (n * sum_w2), 1.0 / (n * sum_w2))
    amplitude = np.abs(spectrum) * scale_amplitude
    power = np.square(np.abs(spectrum)) * scale_power
    psd = power / df
    return Spectrum(
        freqs_hz=freqs,
        amplitude=amplitude,
        power=power,
        psd=psd,
        window=str(window),
        window_values=w,
        n_fft=n,
        sample_rate_hz=sr,
        resolution_hz=df,
        detrend=bool(detrend),
        units={
            "amplitude": "amplitud lineal de la entrada",
            "power": "entrada^2 (potencia media por bin)",
            "psd": "entrada^2/Hz",
            "frequency": "Hz",
        },
    )


def parseval_energy_error(
    y: Iterable[float],
    *,
    window: str = "hann",
    detrend: bool = True,
) -> float:
    """Error relativo exacto de Parseval para la senal enventanada."""
    arr = _detrended(y, detrend)
    w = get_window_values(window, arr.size)
    weighted = arr * w
    full = np.fft.fft(weighted)
    left = float(np.sum(np.square(np.abs(full))))
    right = float(arr.size * np.sum(np.square(weighted)))
    if right <= 0.0:
        return 0.0 if left == 0.0 else float("inf")
    return abs(left - right) / right


def psd_integral(spectrum: Spectrum) -> float:
    """Integral discreta de la PSD (unidades entrada^2)."""
    return float(np.sum(spectrum.psd) * spectrum.resolution_hz)


def welch_psd(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    nperseg: int = 1024,
    noverlap: Optional[int] = None,
    window: str = "hann",
    detrend: str = "constant",
) -> dict:
    """PSD por Welch con segmentos validados y metadatos de resolucion."""
    arr = dsp.as_signal(y)
    sr = dsp.validate_sample_rate(sample_rate_hz)
    n = arr.size
    if n < 2:
        raise ValueError("se requieren al menos 2 muestras para PSD")
    if isinstance(nperseg, (bool, np.bool_)) or not isinstance(nperseg, (int, np.integer)) or int(nperseg) < 2:
        raise ValueError("nperseg debe ser un entero >= 2")
    effective_nperseg = int(min(int(nperseg), n))
    if noverlap is None:
        overlap = 0
    else:
        if isinstance(noverlap, (bool, np.bool_)) or not isinstance(noverlap, (int, np.integer)):
            raise ValueError("noverlap debe ser un entero >= 0")
        overlap = int(noverlap)
    if overlap < 0:
        raise ValueError("noverlap no puede ser negativo")
    overlap = min(overlap, effective_nperseg - 1) if effective_nperseg > 1 else 0
    get_window_values(window, effective_nperseg)
    freqs, psd = signal.welch(
        arr,
        fs=sr,
        window=window,
        nperseg=effective_nperseg,
        noverlap=overlap,
        detrend=detrend,
        scaling="density",
        return_onesided=True,
    )
    psd = np.asarray(psd, dtype=float)
    if not np.all(np.isfinite(psd)) or np.any(psd < 0.0):
        raise ValueError("PSD Welch invalida (NaN, Inf o negativa)")
    return {
        "freqs_hz": np.asarray(freqs, dtype=float),
        "psd": psd,
        "nperseg": effective_nperseg,
        "noverlap": overlap,
        "resolution_hz": sr / effective_nperseg,
        "window": str(window),
        "detrend": detrend,
        "scaling": "density",
        "units": {"psd": "entrada^2/Hz", "frequency": "Hz"},
    }


def stft_spectrogram(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    nperseg: int = 1024,
    noverlap: Optional[int] = None,
    window: str = "hann",
    detrend: str = "constant",
) -> Spectrogram:
    """STFT con ejes de tiempo/frecuencia y resoluciones explicitas."""
    arr = dsp.as_signal(y)
    sr = dsp.validate_sample_rate(sample_rate_hz)
    n = arr.size
    if n < 2:
        raise ValueError("se requieren al menos 2 muestras para STFT")
    if isinstance(nperseg, (bool, np.bool_)) or not isinstance(nperseg, (int, np.integer)) or int(nperseg) < 2:
        raise ValueError("nperseg debe ser un entero >= 2")
    effective_nperseg = int(min(int(nperseg), n))
    if noverlap is None:
        overlap = effective_nperseg // 2
    else:
        if isinstance(noverlap, (bool, np.bool_)) or not isinstance(noverlap, (int, np.integer)):
            raise ValueError("noverlap debe ser un entero >= 0")
        overlap = int(noverlap)
    if overlap < 0:
        raise ValueError("noverlap no puede ser negativo")
    overlap = min(overlap, effective_nperseg - 1)
    get_window_values(window, effective_nperseg)
    freqs, times, zxx = signal.stft(
        arr,
        fs=sr,
        window=window,
        nperseg=effective_nperseg,
        noverlap=overlap,
        detrend=detrend,
        return_onesided=True,
        boundary=None,
        padded=False,
        scaling="spectrum",
    )
    magnitude = np.abs(zxx)
    power = np.square(magnitude)
    if not np.all(np.isfinite(power)):
        raise ValueError("STFT invalida (NaN/Inf)")
    return Spectrogram(
        magnitude=np.asarray(magnitude, dtype=float),
        power=np.asarray(power, dtype=float),
        freqs_hz=np.asarray(freqs, dtype=float),
        times_s=np.asarray(times, dtype=float),
        window=str(window),
        nperseg=effective_nperseg,
        noverlap=overlap,
        sample_rate_hz=sr,
        resolution_hz=sr / effective_nperseg,
        time_resolution_s=effective_nperseg / sr,
        units={
            "magnitude": (
                "magnitud unilateral sin duplicacion (A/2 para tono real "
                "alineado; scaling=spectrum de SciPy)"
            ),
            "power": "amplitud^2",
            "frequency": "Hz",
            "time": "s",
        },
    )
