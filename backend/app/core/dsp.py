"""Magnitudes y estimadores DSP independientes de FastAPI/DB.

Convenciones (documentadas para evitar ambiguedades):

- ``amplitud``: valor lineal normalizado de la muestra. En audio digital se
  asume escala completa = 1.0.
- ``dBFS``: nivel relativo a escala completa digital. NO es dB SPL ni una
  magnitud calibrada; 0 dBFS = onda a escala completa.
- ``flatness``: indicador adimensional 0..1 (plano = ruido, ~0 = tono).
- ``SNR``: estimacion estadistica bajo supuesto de ruido aditivo de banda
  ancha; no es una medicion calibrada.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional

import numpy as np

# Potencia minima representable antes de considerar una banda como silencio.
_POWER_EPS = 1e-20
# Numero minimo de bins para estimar un piso de ruido.
_MIN_NOISE_BINS = 8
# Si el piso de ruido es menor que esta fraccion de la potencia total, no es
# medible de forma fiable y el SNR se reporta como None.
_MIN_MEASURABLE_NOISE_RATIO = 1e-10
# Si la potencia atribuible a senal es menor que esta fraccion del total, el
# estimador no distingue senal de ruido (p. ej. ruido puro) y SNR -> None.
_MIN_SIGNAL_POWER_RATIO = 0.05


def as_signal(y: Iterable[float], *, name: str = "senal") -> np.ndarray:
    """Convierte a vector float y valida vacio / valores no finitos."""
    arr = np.asarray(y, dtype=float).ravel()
    if arr.size == 0:
        raise ValueError(f"{name} vacia: no hay muestras para analizar")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contiene valores no finitos (NaN/Inf)")
    return arr


def validate_sample_rate(sr: float) -> float:
    """Valida una frecuencia de muestreo positiva y finita."""
    sr = float(sr)
    if not math.isfinite(sr) or sr <= 0:
        raise ValueError(f"frecuencia de muestreo invalida: {sr!r} Hz")
    return sr


def rms_amplitude(y: Iterable[float]) -> float:
    """RMS lineal de la senal (unidad de amplitud, no dB)."""
    arr = as_signal(y)
    return float(np.sqrt(np.mean(np.square(arr))))


def peak_amplitude(y: Iterable[float]) -> float:
    """Pico absoluto lineal."""
    arr = as_signal(y)
    return float(np.max(np.abs(arr)))


def amplitude_to_dbfs(amplitude: float) -> Optional[float]:
    """Convierte una amplitud RMS lineal a dBFS. Silencio -> None."""
    amplitude = float(amplitude)
    if not math.isfinite(amplitude) or amplitude <= 0.0:
        return None
    return 20.0 * math.log10(amplitude)


def power_to_dbfs(power: float) -> Optional[float]:
    """Convierte potencia media (amplitud^2) a dBFS. Potencia nula -> None."""
    power = float(power)
    if not math.isfinite(power) or power <= 0.0:
        return None
    return 10.0 * math.log10(power)


def crest_factor(y: Iterable[float]) -> Optional[float]:
    """Relacion pico/RMS (adimensional). Silencio -> None."""
    arr = as_signal(y)
    rms = rms_amplitude(arr)
    if rms <= 0.0:
        return None
    return peak_amplitude(arr) / rms


def dominant_frequency(y: Iterable[float], sr: float) -> float:
    """Frecuencia del pico espectral (Hz), ignorando el componente DC.

    Usa ventana Hann para reducir fuga espectral. La resolucion es
    1/duration; se devuelve el centro del bin, no una interpolacion.
    """
    arr = as_signal(y)
    sr = validate_sample_rate(sr)
    if arr.size < 2:
        return 0.0
    # Eliminar la media evita que un offset DC (y su fuga espectral) domine
    # el pico; un offset no es una frecuencia.
    arr = arr - np.mean(arr)
    windowed = arr * np.hanning(arr.size)
    spectrum = np.abs(np.fft.rfft(windowed))
    freqs = np.fft.rfftfreq(arr.size, d=1.0 / sr)
    if spectrum.size < 2 or float(np.max(spectrum)) <= 0.0:
        # Silencio: no existe frecuencia dominante (no inventar 1 Hz).
        return 0.0
    # Ignorar DC: un offset de continua no es una frecuencia dominante.
    idx = int(np.argmax(spectrum[1:])) + 1
    return float(freqs[idx])


def _one_sided_psd(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """PSD de un lado tal que ``sum(psd) == mean((y-media)**2)`` (Parseval).

    Se elimina la media para excluir la componente DC del analisis espectral.
    """
    y = y - np.mean(y)
    n = y.size
    spectrum = np.fft.rfft(y)
    psd = np.square(np.abs(spectrum)) / float(n * n)
    if n % 2 == 0:
        if psd.size > 2:
            psd[1:-1] *= 2.0
    else:
        if psd.size > 1:
            psd[1:] *= 2.0
    freqs = np.fft.rfftfreq(n, d=1.0 / 1.0)  # normalizado; solo proporciones
    return freqs, psd


def spectral_flatness(y: Iterable[float]) -> float:
    """Flatness espectral 0..1 (media geometrica / aritmetica de potencia).

    Se excluye DC. 1 indica espectro plano (ruido), valores cercanos a 0
    indican contenido tonal.
    """
    arr = as_signal(y)
    if arr.size < 2:
        return 0.0
    arr = arr - np.mean(arr)
    power = np.square(np.abs(np.fft.rfft(arr)))[1:]
    if power.size == 0 or float(np.max(power)) <= _POWER_EPS:
        return 0.0
    power = np.maximum(power, _POWER_EPS)
    geo = math.exp(float(np.mean(np.log(power))))
    arith = float(np.mean(power))
    if arith <= 0.0:
        return 0.0
    return float(min(1.0, max(0.0, geo / arith)))


def estimate_snr_db(y: Iterable[float]) -> Optional[float]:
    """Estimacion de SNR (dB) por piso de ruido espectral.

    Supone ruido aditivo de banda ancha y estacionario. El piso se estima
    como la mediana de la potencia por bin (corregida por la mediana de una
    distribucion exponencial, factor 1/ln2) y la senal como la potencia total
    menos ese piso. No sustituye una medicion con ruido de referencia.

    Devuelve None si no hay piso de ruido medible (p. ej. tono puro).
    """
    arr = as_signal(y)
    if arr.size < _MIN_NOISE_BINS:
        return None
    _, psd = _one_sided_psd(arr)
    bins = psd[1:]  # excluir DC
    total = float(np.sum(psd))
    if total <= 0.0:
        return None
    median_bin = float(np.median(bins))
    if median_bin <= 0.0:
        return None
    # La mediana de una exponencial es ln(2) * media; corregimos a media.
    noise_power = (median_bin / math.log(2.0)) * float(bins.size)
    if noise_power <= 0.0 or noise_power < total * _MIN_MEASURABLE_NOISE_RATIO:
        return None
    signal_power = total - noise_power
    if signal_power <= 0.0 or signal_power < total * _MIN_SIGNAL_POWER_RATIO:
        return None
    return 10.0 * math.log10(signal_power / noise_power)


def band_power_levels_dbfs(
    y: Iterable[float],
    sr: float,
    band_edges_hz: Iterable[float],
) -> List[Optional[float]]:
    """Nivel RMS en dBFS por banda espectral.

    Las bandas que caen total o parcialmente por encima de Nyquist se
    recortan a Nyquist; las que quedan fuera devuelven None (no un piso
    arbitrario). Una banda sin energia devuelve None.
    """
    arr = as_signal(y)
    sr = validate_sample_rate(sr)
    edges = [float(e) for e in band_edges_hz]
    if len(edges) < 2:
        raise ValueError("se requieren al menos dos bordes de banda")
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise ValueError("los bordes de banda deben ser estrictamente crecientes")
    if edges[0] < 0:
        raise ValueError("los bordes de banda no pueden ser negativos")

    nyquist = sr / 2.0
    freqs, psd = _one_sided_psd(arr)
    # Reconstruir frecuencias reales (la PSD normalizada solo da proporciones).
    freqs = np.fft.rfftfreq(arr.size, d=1.0 / sr)

    levels: List[Optional[float]] = []
    for lo, hi in zip(edges, edges[1:]):
        lo_c, hi_c = max(lo, 0.0), min(hi, nyquist)
        if lo_c >= nyquist or hi_c <= lo_c:
            levels.append(None)
            continue
        if lo_c == hi_c:
            levels.append(None)
            continue
        last = hi_c >= nyquist
        mask = (freqs >= lo_c) & ((freqs <= hi_c) if last else (freqs < hi_c))
        power = float(np.sum(psd[mask]))
        if power <= _POWER_EPS:
            levels.append(None)
        else:
            levels.append(power_to_dbfs(power))
    return levels
