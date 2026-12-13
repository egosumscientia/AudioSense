"""Nucleo de ingesta y analisis acustico.

No depende de FastAPI, PostgreSQL ni del frontend. Recibe bytes (o una
senal ya decodificada) y devuelve metricas + clasificacion heuristica.
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Dict, Optional

import librosa
import numpy as np
from scipy import signal

from app.core import dsp
from app.core.heuristics import HEURISTIC_THRESHOLDS, heuristic_reasons

# Perfiles de banda por tipo de maquina (Hz). Se recortan a Nyquist.
MACHINE_BANDS = {
    "motor": (50.0, 2000.0),
    "compressor": (2000.0, 8000.0),
}

# Bordes de banda para el resumen espectral (Hz). Se recortan a Nyquist.
BAND_EDGES_HZ = [0.0, 500.0, 1000.0, 4000.0, 8000.0, 12000.0]

# Formatos que intentamos cargar; la validacion real la hace el decodificador.
ALLOWED_SUFFIXES = {
    ".wav", ".flac", ".ogg", ".oga", ".aiff", ".aif", ".au", ".mp3", ".m4a"
}


def _round_or_none(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def _validate_band(sr: float, lowcut: float, highcut: float) -> None:
    dsp.validate_sample_rate(sr)
    if lowcut <= 0:
        raise ValueError(f"lowcut debe ser > 0 Hz (recibido {lowcut})")
    if highcut <= lowcut:
        raise ValueError(f"highcut ({highcut} Hz) debe ser mayor que lowcut ({lowcut} Hz)")
    if highcut >= sr / 2.0:
        raise ValueError(
            f"highcut ({highcut} Hz) debe ser menor que Nyquist ({sr / 2.0} Hz)"
        )


def apply_band_filter(y, sr, lowcut, highcut, order=5):
    """Filtro Butterworth pasa-banda con validacion de limites fisicos."""
    arr = dsp.as_signal(y)
    _validate_band(sr, lowcut, highcut)
    nyq = 0.5 * sr
    # Forma SOS: la forma (b, a) de orden alto con cortes bajos es
    # numericamente inestable y puede amplificar la senal sin limite.
    sos = signal.butter(
        order, [lowcut / nyq, highcut / nyq], btype="band", output="sos"
    )
    return signal.sosfilt(sos, arr)


def analyze_window(y_window, sr) -> Dict[str, Any]:
    """Metricas de una ventana corta, con unidades explicitas."""
    arr = dsp.as_signal(y_window, name="ventana")
    sr = dsp.validate_sample_rate(sr)
    rms = dsp.rms_amplitude(arr)
    return {
        # ``rms_db`` se conserva por compatibilidad y ahora es dBFS real.
        "rms_db": _round_or_none(dsp.amplitude_to_dbfs(rms)),
        "rms_amplitude": round(rms, 6),
        "dominant_hz": int(round(dsp.dominant_frequency(arr, sr))),
        "flatness": round(dsp.spectral_flatness(arr), 4),
        "unit": "dBFS",
    }


def _load_audio(tmp_path: str):
    try:
        y, sr = librosa.load(tmp_path, sr=None, mono=True)
    except Exception as exc:  # decodificadores lanzan tipos variados
        raise ValueError(f"archivo de audio invalido o no soportado: {exc}") from exc
    if y is None or np.asarray(y).size == 0:
        raise ValueError("archivo de audio vacio o sin muestras decodificables")
    y = np.asarray(y, dtype=float).ravel()
    if not np.all(np.isfinite(y)):
        raise ValueError("la senal contiene valores no finitos (NaN/Inf)")
    sr = dsp.validate_sample_rate(sr)
    return y, float(sr)


def _machine_profile(y: np.ndarray, sr: float, machine_type: str) -> Dict[str, Any]:
    band = MACHINE_BANDS.get(machine_type)
    if band is None:
        return {}

    nyquist = sr / 2.0
    lowcut, highcut = band[0], min(band[1], nyquist * 0.999)
    base = {"profile": machine_type, "band_hz": [lowcut, highcut]}
    if lowcut >= nyquist or highcut <= lowcut:
        return {
            **base,
            "band_rms_db": None,
            "band_rms_dbfs": None,
            "note": "banda no representable con la frecuencia de muestreo dada",
        }

    filtered = apply_band_filter(y, sr, lowcut, highcut)
    level = dsp.amplitude_to_dbfs(dsp.rms_amplitude(filtered))
    return {
        **base,
        # ``band_rms_db`` se conserva por compatibilidad y ahora es dBFS real.
        "band_rms_db": _round_or_none(level),
        "band_rms_dbfs": _round_or_none(level),
    }


def analyze_signal(
    y,
    sr,
    machine_type: str = "generic",
    filename: Optional[str] = None,
    data_source: str = "provided_signal",
) -> Dict[str, Any]:
    """Analiza una senal ya decodificada (nucleo puro respecto de framework)."""
    y = dsp.as_signal(y)
    sr = dsp.validate_sample_rate(sr)

    rms = dsp.rms_amplitude(y)
    rms_dbfs = dsp.amplitude_to_dbfs(rms)
    peak_dbfs = dsp.amplitude_to_dbfs(dsp.peak_amplitude(y))
    flatness = dsp.spectral_flatness(y)
    crest = dsp.crest_factor(y)
    snr_db = dsp.estimate_snr_db(y)
    dominant_hz = dsp.dominant_frequency(y, sr)

    win_length = min(max(int(round(0.5 * sr)), 1), len(y))
    hop_length = max(win_length // 2, 1)
    windows_data = [
        analyze_window(y[i : i + win_length], sr)
        for i in range(0, len(y) - win_length + 1, hop_length)
    ]

    band_levels = dsp.band_power_levels_dbfs(y, sr, BAND_EDGES_HZ)
    profile_data = _machine_profile(y, sr, machine_type)

    reasons = heuristic_reasons(
        dominant_hz=dominant_hz,
        flatness=flatness,
        crest=crest,
        snr_db=snr_db,
        sr=sr,
        windows_data=windows_data,
        machine_type=machine_type,
        profile_data=profile_data,
    )
    anomaly = bool(reasons)

    return {
        # Nivel y espectro (magnitudes/indicadores)
        "rms_db": _round_or_none(rms_dbfs),
        "rms_amplitude": round(rms, 6),
        "peak_dbfs": _round_or_none(peak_dbfs),
        "dominant_freq_hz": int(round(dominant_hz)),
        "snr_db": _round_or_none(snr_db, 2),
        "flatness": round(flatness, 4),
        "crest_factor": _round_or_none(crest, 2),
        # Compatibilidad: antes eran dB mal etiquetados; ahora dBFS.
        "band_levels": [_round_or_none(v, 1) for v in band_levels],
        "band_edges_hz": [float(e) for e in BAND_EDGES_HZ],
        "machine_profile": profile_data,
        "windowed_analysis": windows_data,
        # Resultado heuristico, no diagnostico ni probabilidad.
        "status": "Anomalo" if anomaly else "Normal",
        "is_anomaly": anomaly,
        "mensaje": "; ".join(reasons) if anomaly else "Sin indicios heuristicos de anomalia",
        "analysis_method": "heuristic_v1",
        "heuristic_validation": "unvalidated",
        # Resultado heuristico sobre audio, no dato de produccion ni modelo.
        "result_type": "heuristic_estimate",
        "data_source": data_source,
        "heuristic_thresholds": dict(HEURISTIC_THRESHOLDS),
        # Metadatos de unidades y procedencia de cada cifra.
        "analysis_units": {
            "level": "dBFS legado (muestra a escala completa; no AES17; no dB SPL calibrado)",
            "rms_amplitude": "lineal, escala completa = 1.0",
            "flatness": "indicador adimensional 0..1",
            "crest_factor": "indicador adimensional pico/RMS",
            "snr_db": "estimacion (piso de ruido espectral)",
            "normalized": False,
        },
        "sample_rate_hz": sr,
        "duration_s": round(len(y) / sr, 6),
        "samples": int(len(y)),
        "filename": filename or "audio",
    }


def analyze_audio_bytes(
    payload: bytes, filename: Optional[str] = None, machine_type: str = "generic"
) -> Dict[str, Any]:
    """Decodifica bytes de audio y delega en :func:`analyze_signal`."""
    filename = filename or "audio"
    suffix = os.path.splitext(filename)[1].lower()
    if suffix and suffix not in ALLOWED_SUFFIXES:
        raise ValueError(f"extension de audio no soportada: {suffix}")
    if not payload:
        raise ValueError("archivo de audio vacio")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(payload)
        tmp_path = tmp.name

    try:
        y, sr = _load_audio(tmp_path)
        result = analyze_signal(
            y,
            sr,
            machine_type=machine_type,
            filename=filename,
            data_source="upload_bytes",
        )
        # El decodificador entrega mono; se declara para no confundirlo con
        # un analisis multicanal explicito (D24).
        result["channel_policy"] = "mono_downmix_by_decoder"
        result["decoded_container"] = suffix.lstrip(".") or "unknown"
        result["decoded_lossy_possible"] = suffix in {
            ".mp3", ".m4a", ".ogg", ".oga"
        }
        result["analysis_units"]["channel_policy"] = (
            "mono por decodificador; no usar para separacion de canales"
        )
        return result
    finally:
        os.remove(tmp_path)
