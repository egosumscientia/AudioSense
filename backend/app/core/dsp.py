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


def _real_number(value: object) -> bool:
    return (
        not isinstance(value, (bool, np.bool_))
        and isinstance(value, (int, float, np.integer, np.floating))
    )


def as_signal(y: Iterable[float], *, name: str = "senal") -> np.ndarray:
    """Convierte a vector 1D float; rechaza matrices multicanal.

    No se aplana una matriz: mezclar canales de forma implicita alteraria
    amplitudes y fases. Para audio multicanal debe seleccionarse un canal o
    usarse el analisis explicito por canal.
    """
    try:
        raw = np.asarray(y)
    except Exception as exc:
        raise ValueError(f"{name} invalida") from exc
    if raw.dtype.kind == "b":
        raise ValueError(f"{name} no admite valores booleanos")
    if raw.dtype.kind == "O":
        if any(not _real_number(item) for item in raw.flat):
            raise ValueError(f"{name} contiene valores no numericos")
    elif raw.dtype.kind not in "iuf":
        raise ValueError(f"{name} contiene valores no numericos")
    try:
        arr = np.asarray(y, dtype=float)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} contiene valores no numericos") from exc
    if arr.ndim != 1:
        raise ValueError(
            f"{name} debe ser 1D; se recibio un arreglo de {arr.ndim} dimensiones. "
            "Seleccione un canal explicitamente."
        )
    if arr.size == 0:
        raise ValueError(f"{name} vacia: no hay muestras para analizar")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contiene valores no finitos (NaN/Inf)")
    return arr


def validate_sample_rate(sr: float) -> float:
    """Valida una frecuencia de muestreo positiva y finita."""
    if not _real_number(sr):
        raise ValueError(f"frecuencia de muestreo invalida: {sr!r} Hz")
    try:
        sr = float(sr)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"frecuencia de muestreo invalida: {sr!r} Hz") from exc
    if not math.isfinite(sr) or sr <= 0:
        raise ValueError(f"frecuencia de muestreo invalida: {sr!r} Hz")
    return sr


def _valid_positive(value: object) -> float:
    if not _real_number(value):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return number if math.isfinite(number) and number > 0.0 else 0.0


def rms_amplitude(y: Iterable[float]) -> float:
    """RMS lineal de la senal (unidad de amplitud, no dB)."""
    arr = as_signal(y)
    return float(np.sqrt(np.mean(np.square(arr))))


def peak_amplitude(y: Iterable[float]) -> float:
    """Pico absoluto lineal."""
    arr = as_signal(y)
    return float(np.max(np.abs(arr)))


AES17_FULL_SCALE_SINE_RMS = 1.0 / math.sqrt(2.0)


def amplitude_to_dbfs(amplitude: float) -> Optional[float]:
    """dBFS legado relativo a amplitud de muestra a escala completa = 1.0.

    Esta convencion no es la de AES17, que referencia una sinusoide a escala
    completa (RMS ``1/sqrt(2)``). Por eso, para una sinusoide, este resultado
    queda 3,0103 dB por debajo del dBFS AES17. Se conserva por compatibilidad;
    use :func:`rms_to_dbfs_aes17` cuando se requiera la convencion AES17.
    Silencio -> None.
    """
    amplitude = _valid_positive(amplitude)
    if amplitude <= 0.0:
        return None
    return 20.0 * math.log10(amplitude)


def rms_to_dbfs_aes17(amplitude: float) -> Optional[float]:
    """dBFS con referencia AES17: RMS de sinusoide a escala completa."""
    amplitude = _valid_positive(amplitude)
    if amplitude <= 0.0:
        return None
    return 20.0 * math.log10(amplitude / AES17_FULL_SCALE_SINE_RMS)


def power_to_dbfs(power: float) -> Optional[float]:
    """dBFS legado de potencia media (amplitud^2); silencio -> None.

    Comparte la referencia de :func:`amplitude_to_dbfs`: potencia 1.0 = 0 dB,
    no la potencia de una sinusoide a escala completa (AES17: 0,5 = 0 dBFS).
    """
    power = _valid_positive(power)
    if power <= 0.0:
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


def _one_sided_power(y: np.ndarray) -> np.ndarray:
    """Potencia media por bin (unidades ``amplitud^2``), no densidad por Hz.

    Se elimina la media y se duplican los bins interiores de un solo lado, de
    modo que ``sum(power) == mean((y-media)**2)`` (Parseval). No es una PSD
    con unidades por Hz; para densidad espectral usar
    :func:`app.core.spectral.welch_psd` o :func:`app.core.spectral.fft_spectrum`.
    """
    y = y - np.mean(y)
    n = y.size
    spectrum = np.fft.rfft(y)
    power = np.square(np.abs(spectrum)) / float(n * n)
    if n % 2 == 0:
        if power.size > 2:
            power[1:-1] *= 2.0
    else:
        if power.size > 1:
            power[1:] *= 2.0
    return power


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
    power = _one_sided_power(arr)
    bins = power[1:]  # excluir DC
    total = float(np.sum(power))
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
    raw_edges = list(band_edges_hz)
    if len(raw_edges) < 2:
        raise ValueError("se requieren al menos dos bordes de banda")
    edges = []
    for edge in raw_edges:
        if not _real_number(edge):
            raise ValueError("los bordes de banda deben ser numeros finitos")
        try:
            value = float(edge)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("los bordes de banda deben ser numeros finitos") from exc
        if not math.isfinite(value):
            raise ValueError("los bordes de banda deben ser numeros finitos")
        edges.append(value)
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise ValueError("los bordes de banda deben ser estrictamente crecientes")
    if edges[0] < 0:
        raise ValueError("los bordes de banda no pueden ser negativos")

    nyquist = sr / 2.0
    power = _one_sided_power(arr)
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
        band_power = float(np.sum(power[mask]))
        if band_power <= _POWER_EPS:
            levels.append(None)
        else:
            levels.append(power_to_dbfs(band_power))
    return levels
