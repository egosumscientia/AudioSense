"""Filtrado digital Butterworth con parametros validados.

Convenciones:
- ``cutoff_hz`` usa Hz reales; debe cumplir ``0 < f < sr/2``.
- ``lowpass``/``highpass`` admiten un corte; ``bandpass``/``bandstop`` dos.
- El filtrado por defecto es de fase cero (``sosfiltfilt``). Si la senal es
  demasiado corta para el relleno, se usa ``sosfilt`` causal y se declara
  ``zero_phase=False`` en el resultado; nunca se rellena silenciosamente.

El diseno usa secciones de segundo orden (SOS) para evitar inestabilidad
numerica de la forma (b, a) en ordenes altos o cortes bajos.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Tuple

import numpy as np
from scipy import signal

from app.core import dsp

FILTER_KINDS = ("lowpass", "highpass", "bandpass", "bandstop")
MIN_ORDER = 1
MAX_ORDER = 12
_EPS = 1e-300


@dataclass(frozen=True)
class FilterResult:
    """Resultado de filtrado con metadatos de diseno y fase."""

    y: np.ndarray
    sos: np.ndarray
    kind: str
    cutoff_hz: Tuple[float, ...]
    sample_rate_hz: float
    order: int
    zero_phase: bool
    padlen: int


def _normalize_cutoff(kind: str, cutoff, sr: float) -> Tuple[float, ...]:
    nyquist = sr / 2.0
    try:
        raw_input = np.asarray(cutoff)
    except Exception as exc:
        raise ValueError("cortes invalidos") from exc
    if raw_input.dtype.kind == "b":
        raise ValueError("los cortes no admiten valores booleanos")
    try:
        raw = np.asarray(cutoff, dtype=float).ravel()
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("los cortes deben ser numeros finitos") from exc
    if kind in ("lowpass", "highpass"):
        if raw.size != 1:
            raise ValueError(f"{kind} requiere un unico corte en Hz")
        edges = (float(raw[0]),)
    else:
        if raw.size != 2:
            raise ValueError(f"{kind} requiere dos cortes en Hz")
        edges = (float(raw[0]), float(raw[1]))
    if not np.all(np.isfinite(edges)):
        raise ValueError("los cortes deben ser finitos")
    if any(edge <= 0.0 for edge in edges):
        raise ValueError("los cortes deben ser > 0 Hz")
    if any(edge >= nyquist for edge in edges):
        raise ValueError(f"los cortes deben ser menores que Nyquist ({nyquist:g} Hz)")
    if len(edges) == 2 and edges[0] >= edges[1]:
        raise ValueError("en bandpass/bandstop se requiere low < high")
    return edges


def design_sos(
    kind: str,
    sample_rate_hz: float,
    cutoff_hz,
    *,
    order: int = 4,
) -> np.ndarray:
    """Disena un Butterworth SOS validando tipo, orden y cortes."""
    key = str(kind).strip().lower()
    if key not in FILTER_KINDS:
        raise ValueError(f"tipo de filtro no soportado: {kind!r}")
    sr = dsp.validate_sample_rate(sample_rate_hz)
    if isinstance(order, (bool, np.bool_)) or not isinstance(order, (int, np.integer)) or not (
        MIN_ORDER <= int(order) <= MAX_ORDER
    ):
        raise ValueError(f"order debe ser entero en [{MIN_ORDER}, {MAX_ORDER}]")
    edges = _normalize_cutoff(key, cutoff_hz, sr)
    wn = edges[0] if len(edges) == 1 else list(edges)
    return signal.butter(int(order), wn, btype=key, fs=sr, output="sos")


def _default_padlen(sos: np.ndarray) -> int:
    zeros = min(
        int(np.sum(sos[:, 2] == 0.0)),
        int(np.sum(sos[:, 5] == 0.0)),
    )
    return int(3 * (2 * len(sos) + 1 - zeros))


def apply_filter(
    y: Iterable[float],
    sample_rate_hz: float,
    kind: str,
    cutoff_hz,
    *,
    order: int = 4,
    zero_phase: bool = True,
) -> FilterResult:
    """Aplica el filtro a una senal 1D y devuelve muestras + metadatos."""
    arr = dsp.as_signal(y)
    if not isinstance(zero_phase, (bool, np.bool_)):
        raise ValueError("zero_phase debe ser booleano")
    sos = design_sos(kind, sample_rate_hz, cutoff_hz, order=order)
    sr = dsp.validate_sample_rate(sample_rate_hz)
    edges = _normalize_cutoff(str(kind).strip().lower(), cutoff_hz, sr)
    padlen = _default_padlen(sos)
    effective_zero_phase = bool(zero_phase) and arr.size > padlen
    if effective_zero_phase:
        filtered = signal.sosfiltfilt(sos, arr)
    else:
        filtered = signal.sosfilt(sos, arr)
    return FilterResult(
        y=np.asarray(filtered, dtype=float),
        sos=sos,
        kind=str(kind).strip().lower(),
        cutoff_hz=edges,
        sample_rate_hz=sr,
        order=int(order),
        zero_phase=effective_zero_phase,
        padlen=padlen,
    )


def frequency_response(
    sos: np.ndarray,
    sample_rate_hz: float,
    *,
    worN: int = 4096,
) -> dict:
    """Respuesta en frecuencia de un SOS, con magnitud lineal, dB y fase."""
    sr = dsp.validate_sample_rate(sample_rate_hz)
    if isinstance(worN, (bool, np.bool_)) or not isinstance(worN, (int, np.integer)) or int(worN) < 2:
        raise ValueError("worN debe ser un entero >= 2")
    freqs, response = signal.sosfreqz(sos, worN=int(worN), fs=sr)
    magnitude = np.abs(response)
    magnitude_db = 20.0 * np.log10(np.maximum(magnitude, _EPS))
    return {
        "freqs_hz": np.asarray(freqs, dtype=float),
        "magnitude": magnitude,
        "magnitude_db": magnitude_db,
        "phase_rad": np.angle(response),
        "unit": "magnitud lineal (entrada/salida); dB relativo a ganancia 1",
    }


def response_at(
    sos: np.ndarray,
    sample_rate_hz: float,
    frequencies_hz: Iterable[float],
) -> dict:
    """Ganancia compleja en frecuencias concretas (Hz)."""
    sr = dsp.validate_sample_rate(sample_rate_hz)
    try:
        raw_freqs = list(frequencies_hz)
        if any(isinstance(v, (bool, np.bool_)) for v in raw_freqs):
            raise ValueError("se requieren frecuencias finitas")
        freqs = np.asarray(raw_freqs, dtype=float).ravel()
    except ValueError as exc:
        if "frecuencias finitas" in str(exc):
            raise
        raise ValueError("se requieren frecuencias finitas") from exc
    except Exception as exc:
        raise ValueError("se requieren frecuencias finitas") from exc
    if freqs.size == 0 or not np.all(np.isfinite(freqs)):
        raise ValueError("se requieren frecuencias finitas")
    if np.any(freqs < 0.0) or np.any(freqs > sr / 2.0):
        raise ValueError("las frecuencias deben estar en [0, Nyquist]")
    _, response = signal.sosfreqz(sos, worN=freqs, fs=sr)
    magnitude = np.abs(response)
    return {
        "freqs_hz": freqs,
        "magnitude": magnitude,
        "magnitude_db": 20.0 * np.log10(np.maximum(magnitude, _EPS)),
        "phase_rad": np.angle(response),
    }
