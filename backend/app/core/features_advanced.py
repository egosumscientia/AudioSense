"""Caracteristicas temporales y espectrales por canal.

Todas las funciones de una senal reciben una senal 1D. ``analyze_channels``
separa explicitamente las columnas de una matriz y procesa cada canal por
separado; nunca promedia ni mezcla canales de forma implicita.

Unidades:
- tiempo: amplitud lineal (escala completa = 1.0), potencia = amplitud^2.
- bandas: potencia media ``entrada^2`` y RMS lineal; dBFS relativo a 1.0.
- armonicos y bandas laterales: amplitud lineal y potencia en el bin mas
  cercano; la resolucion es ``sr/N`` y se declara en el resultado.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

import numpy as np
from scipy import stats

from app.core import dsp, spectral

_POWER_EPS = 1e-20


def channel_matrix(y: Iterable[float], *, channels: Optional[int] = None) -> np.ndarray:
    """Devuelve una matriz (muestras, canales) sin mezclar canales."""
    try:
        raw = np.asarray(y)
    except Exception as exc:
        raise ValueError("la senal debe ser numerica") from exc
    if raw.dtype.kind == "b":
        raise ValueError("la senal no admite valores booleanos")
    if raw.dtype.kind not in "iuf":
        raise ValueError("la senal debe ser numerica")
    try:
        arr = np.asarray(y, dtype=float)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("la senal debe ser numerica") from exc
    if arr.ndim == 1:
        arr = arr[:, None]
    elif arr.ndim != 2:
        raise ValueError("la senal debe ser 1D o 2D (muestras, canales)")
    if arr.shape[0] == 0 or arr.shape[1] == 0:
        raise ValueError("la senal no contiene muestras o canales")
    if not np.all(np.isfinite(arr)):
        raise ValueError("la senal contiene valores no finitos (NaN/Inf)")
    if channels is not None:
        if isinstance(channels, (bool, np.bool_)) or not isinstance(channels, (int, np.integer)):
            raise ValueError("channels debe ser entero")
        if int(channels) != arr.shape[1]:
            raise ValueError(
                f"se esperaban {channels} canales y se recibieron {arr.shape[1]}"
            )
    return arr


def time_features(y: Iterable[float]) -> Dict[str, Any]:
    """RMS, pico, cresta, curtosis, asimetria, energia y cruces por cero."""
    arr = dsp.as_signal(y)
    n = arr.size
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=0))
    rms = dsp.rms_amplitude(arr)
    peak = dsp.peak_amplitude(arr)
    crest = dsp.crest_factor(arr)
    energy = float(np.sum(np.square(arr)))
    power = float(np.mean(np.square(arr)))
    if n >= 3 and std > 0.0:
        skewness = float(stats.skew(arr, bias=False))
        kurtosis = float(stats.kurtosis(arr, fisher=True, bias=False))
        if not np.isfinite(skewness):
            skewness = 0.0
        if not np.isfinite(kurtosis):
            kurtosis = 0.0
    else:
        skewness = 0.0
        kurtosis = 0.0
    crossings = int(np.count_nonzero(np.diff(np.signbit(arr)))) if n > 1 else 0
    return {
        "samples": int(n),
        "mean": mean,
        "std": std,
        "rms_amplitude": rms,
        "peak_amplitude": peak,
        "crest_factor": crest,
        "skewness": skewness,
        "kurtosis_excess": kurtosis,
        "energy": energy,
        "power": power,
        "zero_crossing_rate": crossings / max(1, n - 1),
        "units": {
            "mean/std/rms/peak": "amplitud lineal",
            "energy": "amplitud^2 * muestras",
            "power": "amplitud^2",
            "crest/skew/kurtosis/zero_crossing_rate": "adimensional",
        },
    }


def spectral_features(spectrum: spectral.Spectrum) -> Dict[str, Any]:
    """Descriptores globales del espectro, robustos a silencio."""
    power = np.asarray(spectrum.power, dtype=float)
    magnitude = np.asarray(spectrum.amplitude, dtype=float)
    freqs = np.asarray(spectrum.freqs_hz, dtype=float)
    total_power = float(np.sum(power))
    total_magnitude = float(np.sum(magnitude))
    if total_power <= 0.0 or total_magnitude <= 0.0:
        return {
            "centroid_hz": 0.0,
            "bandwidth_hz": 0.0,
            "rolloff85_hz": 0.0,
            "flatness": 0.0,
            "dominant_hz": 0.0,
            "total_power": 0.0,
            "weighting": "magnitude",
        }
    # Centroide, ancho de banda y rolloff ponderados por magnitud, conforme a
    # la convencion timbrica de Tzanetakis & Cook (2002).
    centroid = float(np.sum(freqs * magnitude) / total_magnitude)
    bandwidth = float(
        np.sqrt(np.sum(np.square(freqs - centroid) * magnitude) / total_magnitude)
    )
    cumulative = np.cumsum(magnitude)
    rolloff_index = int(np.searchsorted(cumulative, 0.85 * total_magnitude))
    rolloff = float(freqs[min(rolloff_index, freqs.size - 1)])
    nonzero = power[power > 0.0]
    if nonzero.size == 0:
        flatness = 0.0
    else:
        geometric = float(np.exp(np.mean(np.log(np.maximum(nonzero, 1e-300)))))
        flatness = float(min(1.0, max(0.0, geometric / float(np.mean(nonzero)))))
    if freqs.size > 1 and np.max(spectrum.amplitude[1:]) > 0.0:
        dominant = float(freqs[int(np.argmax(spectrum.amplitude[1:])) + 1])
    else:
        dominant = 0.0
    return {
        "centroid_hz": centroid,
        "bandwidth_hz": bandwidth,
        "rolloff85_hz": rolloff,
        "flatness": flatness,
        "dominant_hz": dominant,
        "total_power": total_power,
        "weighting": "magnitude",
    }


def _validate_bands(bands_hz: Iterable[Iterable[float]], nyquist: float) -> List[tuple]:
    try:
        raw_bands = list(bands_hz)
    except Exception as exc:
        raise ValueError("bandas invalidas") from exc
    bands = []
    for item in raw_bands:
        try:
            lo_raw, hi_raw = item
        except Exception as exc:
            raise ValueError("cada banda requiere dos bordes") from exc
        for value in (lo_raw, hi_raw):
            if isinstance(value, (bool, np.bool_)) or not isinstance(
                value, (int, float, np.integer, np.floating)
            ):
                raise ValueError("los bordes de banda deben ser numeros finitos")
        try:
            lo, hi = float(lo_raw), float(hi_raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("los bordes de banda deben ser numeros finitos") from exc
        if not (np.isfinite(lo) and np.isfinite(hi)):
            raise ValueError("los bordes de banda deben ser finitos")
        bands.append((lo, hi))
    if not bands:
        raise ValueError("se requiere al menos una banda")
    for lo, hi in bands:
        if lo < 0.0 or hi > nyquist or lo >= hi:
            raise ValueError(
                f"banda invalida [{lo}, {hi}] Hz; se requiere 0 <= low < high <= Nyquist"
            )
    return bands


def band_features(
    spectrum: spectral.Spectrum, bands_hz: Iterable[Iterable[float]]
) -> List[Dict[str, Any]]:
    """Potencia y RMS por banda a partir del espectro de una senal 1D."""
    nyquist = spectrum.sample_rate_hz / 2.0
    bands = _validate_bands(bands_hz, nyquist)
    total = float(np.sum(spectrum.power))
    result = []
    for lo, hi in bands:
        if hi >= nyquist:
            mask = (spectrum.freqs_hz >= lo) & (spectrum.freqs_hz <= hi)
        else:
            mask = (spectrum.freqs_hz >= lo) & (spectrum.freqs_hz < hi)
        power = float(np.sum(spectrum.power[mask]))
        if power <= _POWER_EPS:
            power = 0.0
        rms = float(np.sqrt(power))
        result.append(
            {
                "band_hz": (lo, hi),
                "power": power,
                "rms_amplitude": rms,
                "rms_dbfs": dsp.amplitude_to_dbfs(rms),
                "relative_power": (power / total) if total > 0.0 else 0.0,
            }
        )
    return result


def _nearest_bin(spectrum: spectral.Spectrum, frequency_hz: float) -> int:
    return int(np.argmin(np.abs(spectrum.freqs_hz - float(frequency_hz))))


def harmonic_features(
    spectrum: spectral.Spectrum,
    f0_hz: float,
    *,
    n_harmonics: int = 5,
) -> Dict[str, Any]:
    """Amplitudes/potencias armonicas en el bin mas cercano a k*f0."""
    if isinstance(f0_hz, (bool, np.bool_)) or not isinstance(
        f0_hz, (int, float, np.integer, np.floating)
    ):
        raise ValueError("f0_hz debe ser > 0")
    try:
        f0 = float(f0_hz)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("f0_hz debe ser > 0") from exc
    if not np.isfinite(f0) or f0 <= 0.0:
        raise ValueError("f0_hz debe ser > 0")
    if isinstance(n_harmonics, (bool, np.bool_)) or not isinstance(n_harmonics, (int, np.integer)) or int(n_harmonics) < 1:
        raise ValueError("n_harmonics debe ser un entero >= 1")
    nyquist = spectrum.sample_rate_hz / 2.0
    harmonics = []
    for order in range(1, int(n_harmonics) + 1):
        target = order * f0
        if target > nyquist:
            break
        index = _nearest_bin(spectrum, target)
        harmonics.append(
            {
                "order": order,
                "target_hz": target,
                "bin_hz": float(spectrum.freqs_hz[index]),
                "amplitude": float(spectrum.amplitude[index]),
                "power": float(spectrum.power[index]),
            }
        )
    fundamental = harmonics[0]["amplitude"] if harmonics else 0.0
    if len(harmonics) > 1 and fundamental > 0.0:
        residual = float(
            np.sqrt(np.sum(np.square([h["amplitude"] for h in harmonics[1:]])))
        )
        thd = residual / fundamental
        thd_db = 20.0 * float(np.log10(thd)) if thd > 0.0 else None
    else:
        thd = None
        thd_db = None
    return {
        "f0_hz": f0,
        "resolution_hz": spectrum.resolution_hz,
        "harmonics": harmonics,
        "thd_amplitude": thd,
        "thd_db": thd_db,
    }


def sideband_features(
    spectrum: spectral.Spectrum,
    carrier_hz: float,
    modulation_hz: float,
    *,
    n_sidebands: int = 1,
) -> Dict[str, Any]:
    """Bandas laterales de amplitud en f_c +/- m*f_m (bin mas cercano)."""
    for value in (carrier_hz, modulation_hz):
        if isinstance(value, (bool, np.bool_)) or not isinstance(
            value, (int, float, np.integer, np.floating)
        ):
            raise ValueError("carrier_hz y modulation_hz deben ser > 0")
    try:
        fc = float(carrier_hz)
        fm = float(modulation_hz)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("carrier_hz y modulation_hz deben ser > 0") from exc
    if not (np.isfinite(fc) and np.isfinite(fm)) or fc <= 0.0 or fm <= 0.0:
        raise ValueError("carrier_hz y modulation_hz deben ser > 0")
    if isinstance(n_sidebands, (bool, np.bool_)) or not isinstance(n_sidebands, (int, np.integer)) or int(n_sidebands) < 1:
        raise ValueError("n_sidebands debe ser un entero >= 1")
    nyquist = spectrum.sample_rate_hz / 2.0
    if fc > nyquist:
        raise ValueError("carrier_hz no puede superar Nyquist")
    carrier_index = _nearest_bin(spectrum, fc)
    carrier_amplitude = float(spectrum.amplitude[carrier_index])
    sidebands = []
    for order in range(1, int(n_sidebands) + 1):
        for sign, label in ((-1.0, "lower"), (1.0, "upper")):
            target = fc + sign * order * fm
            if target < 0.0 or target > nyquist:
                raise ValueError(
                    f"banda lateral {label} de orden {order} fuera de Nyquist"
                )
            index = _nearest_bin(spectrum, target)
            amplitude = float(spectrum.amplitude[index])
            sidebands.append(
                {
                    "order": order,
                    "side": label,
                    "target_hz": target,
                    "bin_hz": float(spectrum.freqs_hz[index]),
                    "amplitude": amplitude,
                    "power": float(spectrum.power[index]),
                    "relative_to_carrier": (
                        amplitude / carrier_amplitude
                        if carrier_amplitude > 0.0
                        else None
                    ),
                }
            )
    first = [s for s in sidebands if s["order"] == 1]
    modulation_index = None
    if carrier_amplitude > 0.0 and len(first) == 2:
        modulation_index = (first[0]["amplitude"] + first[1]["amplitude"]) / carrier_amplitude
    return {
        "carrier_hz": fc,
        "modulation_hz": fm,
        "resolution_hz": spectrum.resolution_hz,
        "carrier_amplitude": carrier_amplitude,
        "sidebands": sidebands,
        "modulation_index_estimate": modulation_index,
    }


def analyze_channel(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    window: str = "hann",
    bands_hz: Optional[Iterable[Iterable[float]]] = None,
    f0_hz: Optional[float] = None,
    n_harmonics: int = 5,
    carrier_hz: Optional[float] = None,
    modulation_hz: Optional[float] = None,
    n_sidebands: int = 1,
) -> Dict[str, Any]:
    """Analiza una senal 1D; no mezcla canales."""
    sr = dsp.validate_sample_rate(sample_rate_hz)
    arr = dsp.as_signal(y)
    spectrum = spectral.fft_spectrum(arr, sr, window=window)
    result: Dict[str, Any] = {
        "sample_rate_hz": sr,
        "samples": int(arr.size),
        "duration_s": float(arr.size / sr),
        "time": time_features(arr),
        "spectral": spectral_features(spectrum),
        "spectrum_resolution_hz": spectrum.resolution_hz,
        "window": window,
    }
    if bands_hz is not None:
        result["bands"] = band_features(spectrum, bands_hz)
    if f0_hz is not None:
        result["harmonics"] = harmonic_features(
            spectrum, f0_hz, n_harmonics=n_harmonics
        )
    if carrier_hz is not None and modulation_hz is not None:
        result["sidebands"] = sideband_features(
            spectrum, carrier_hz, modulation_hz, n_sidebands=n_sidebands
        )
    return result


def analyze_channels(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    channels: Optional[int] = None,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    """Procesa cada canal por separado y etiqueta ``channel_index``."""
    matrix = channel_matrix(y, channels=channels)
    results = []
    for index in range(matrix.shape[1]):
        channel_result = analyze_channel(matrix[:, index], sample_rate_hz, **kwargs)
        channel_result["channel_index"] = index
        channel_result["channel_policy"] = "independent_per_channel"
        results.append(channel_result)
    return results
