"""Envolvente y demodulacion de amplitud mediante transformada de Hilbert.

La senal analitica se calcula sobre la senal centrada (media eliminada) para
evitar que un offset DC domine la envolvente. La envolvente es ``|z(t)|`` y
la frecuencia instantanea es ``d(phase)/dt / (2*pi)``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

import numpy as np
from scipy import signal

from app.core import dsp, filters, spectral


@dataclass(frozen=True)
class DemodulationResult:
    envelope: np.ndarray
    analytic: np.ndarray
    sample_rate_hz: float
    band_hz: Optional[Tuple[float, float]]
    carrier_hz: Optional[float]
    lowpass_hz: Optional[float]
    zero_phase: bool


def analytic_signal(y: Iterable[float], *, detrend: bool = True) -> np.ndarray:
    arr = dsp.as_signal(y)
    if arr.size < 2:
        raise ValueError("la senal analitica requiere al menos 2 muestras")
    if detrend:
        arr = arr - np.mean(arr)
    return np.asarray(signal.hilbert(arr), dtype=complex)


def envelope(y: Iterable[float], *, detrend: bool = True) -> np.ndarray:
    """Envolvente instantanea; una sola muestra devuelve su valor absoluto."""
    arr = dsp.as_signal(y)
    if arr.size == 1:
        return np.abs(arr.astype(float))
    return np.abs(analytic_signal(arr, detrend=detrend))


def instantaneous_phase(y: Iterable[float], *, detrend: bool = True) -> np.ndarray:
    return np.angle(analytic_signal(y, detrend=detrend))


def instantaneous_frequency(
    y: Iterable[float], sample_rate_hz: float, *, detrend: bool = True
) -> np.ndarray:
    """Frecuencia instantanea en Hz; longitud ``N-1`` (diferencias de fase)."""
    sr = dsp.validate_sample_rate(sample_rate_hz)
    phase = np.unwrap(instantaneous_phase(y, detrend=detrend))
    if phase.size < 2:
        raise ValueError("se requieren al menos 2 muestras")
    return np.diff(phase) * sr / (2.0 * np.pi)


def demodulate_amplitude(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    band_hz: Optional[Tuple[float, float]] = None,
    carrier_hz: Optional[float] = None,
    lowpass_hz: Optional[float] = None,
    order: int = 4,
) -> DemodulationResult:
    """Demodula amplitud: filtro de banda opcional + Hilbert + paso bajo opcional.

    ``carrier_hz`` se registra como metadato de la portadora supuesta; la
    envolvente de Hilbert no requiere desplazamiento a banda base. El filtro
    de banda y el paso bajo usan la politica de fase cero/causal de
    :mod:`app.core.filters` y se declara ``zero_phase``.
    """
    sr = dsp.validate_sample_rate(sample_rate_hz)
    arr = dsp.as_signal(y)
    if carrier_hz is not None:
        if isinstance(carrier_hz, (bool, np.bool_)) or not isinstance(
            carrier_hz, (int, float, np.integer, np.floating)
        ):
            raise ValueError("carrier_hz debe estar en (0, Nyquist]")
        try:
            carrier = float(carrier_hz)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("carrier_hz debe estar en (0, Nyquist]") from exc
        if not np.isfinite(carrier) or carrier <= 0.0 or carrier > sr / 2.0:
            raise ValueError("carrier_hz debe estar en (0, Nyquist]")
    zero_phase = True
    if band_hz is not None:
        filtered = filters.apply_filter(
            arr, sr, "bandpass", band_hz, order=order, zero_phase=True
        )
        arr = filtered.y
        zero_phase = zero_phase and filtered.zero_phase
    analytic = analytic_signal(arr)
    env = np.abs(analytic)
    if lowpass_hz is not None:
        filtered_env = filters.apply_filter(
            env, sr, "lowpass", lowpass_hz, order=order, zero_phase=True
        )
        env = filtered_env.y
        zero_phase = zero_phase and filtered_env.zero_phase
    return DemodulationResult(
        envelope=np.asarray(env, dtype=float),
        analytic=analytic,
        sample_rate_hz=sr,
        band_hz=tuple(band_hz) if band_hz is not None else None,
        carrier_hz=float(carrier_hz) if carrier_hz is not None else None,
        lowpass_hz=float(lowpass_hz) if lowpass_hz is not None else None,
        zero_phase=zero_phase,
    )


def envelope_spectrum(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    window: str = "hann",
    detrend: bool = True,
) -> spectral.Spectrum:
    """Espectro de la envolvente; util para recuperar la frecuencia de modulacion."""
    return spectral.fft_spectrum(
        envelope(y, detrend=detrend), sample_rate_hz, window=window, detrend=True
    )
