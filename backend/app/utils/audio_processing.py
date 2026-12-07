"""Ingesta y analisis acustico.

El modulo distingue explicitamente:
- magnitudes fisicas relativas (amplitud lineal, dBFS),
- indicadores adimensionales (flatness, crest factor),
- estimaciones estadisticas (SNR por piso de ruido),
- heuristicas de anomalia (NO son un diagnostico ni una probabilidad).

No se normaliza la senal antes de medir nivel: la normalizacion destruiria
la informacion de nivel. Los dBFS son relativos a escala completa digital,
no dB SPL calibrados.
"""

import os
import tempfile
from typing import Any, Dict, Optional

import librosa
import numpy as np
from scipy import signal

from app.utils import units

# Umbrales de la heuristica. Son criterios de tamizaje documentados,
# expresados en unidades conocidas; no constituyen diagnostico.
HEURISTIC_THRESHOLDS = {
    "high_level_dbfs": -3.0,       # nivel cercano a escala completa
    "high_freq_hz": 8500.0,        # contenido dominante muy alto
    "low_freq_hz": 50.0,           # posible componente de continua/rumble
    "high_flatness": 0.25,         # indicador espectral tipo ruido
    "high_crest_factor": 6.0,      # pico/RMS alto (transitorios)
    "low_snr_db": 3.0,             # piso de ruido cercano a la senal
}

# Perfiles de banda por tipo de maquina (Hz). Se recortan a Nyquist.
MACHINE_BANDS = {
    "motor": (50.0, 2000.0),
    "compressor": (2000.0, 8000.0),
}

# Bordes de banda para el resumen espectral (Hz). Se recortan a Nyquist.
BAND_EDGES_HZ = [0.0, 500.0, 1000.0, 4000.0, 8000.0, 12000.0]

# Formatos que intentamos cargar; la validacion real la hace el decodificador.
_ALLOWED_SUFFIXES = {".wav", ".flac", ".ogg", ".oga", ".aiff", ".aif", ".au", ".mp3", ".m4a"}


def _round_or_none(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def _validate_band(sr: float, lowcut: float, highcut: float) -> None:
    units.validate_sample_rate(sr)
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
    arr = units.as_signal(y)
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
    arr = units.as_signal(y_window, name="ventana")
    sr = units.validate_sample_rate(sr)
    rms = units.rms_amplitude(arr)
    return {
        # ``rms_db`` se conserva por compatibilidad y ahora es dBFS real.
        "rms_db": _round_or_none(units.amplitude_to_dbfs(rms)),
        "rms_amplitude": round(rms, 6),
        "dominant_hz": int(round(units.dominant_frequency(arr, sr))),
        "flatness": round(units.spectral_flatness(arr), 4),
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
    sr = units.validate_sample_rate(sr)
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
    level = units.amplitude_to_dbfs(units.rms_amplitude(filtered))
    return {
        **base,
        # ``band_rms_db`` se conserva por compatibilidad y ahora es dBFS real.
        "band_rms_db": _round_or_none(level),
        "band_rms_dbfs": _round_or_none(level),
    }


def _heuristic_reasons(
    rms_dbfs: Optional[float],
    dominant_hz: float,
    flatness: float,
    crest: Optional[float],
    snr_db: Optional[float],
    sr: float,
    windows_data,
    machine_type: str,
    profile_data: Dict[str, Any],
) -> list[str]:
    """Aplica la heuristica documentada y devuelve motivos legibles."""
    t = HEURISTIC_THRESHOLDS
    reasons: list[str] = []
    nyquist = sr / 2.0

    found_transient = False
    for idx, w in enumerate(windows_data):
        if w["rms_db"] is not None and w["rms_db"] > t["high_level_dbfs"]:
            reasons.append(
                f"nivel alto en ventana {idx} ({w['rms_db']} dBFS > {t['high_level_dbfs']} dBFS)"
            )
            found_transient = True
        if t["high_freq_hz"] < nyquist and w["dominant_hz"] > t["high_freq_hz"]:
            reasons.append(
                f"frecuencia dominante alta en ventana {idx} "
                f"({w['dominant_hz']} Hz > {t['high_freq_hz']} Hz)"
            )
            found_transient = True
        if found_transient:
            break

    band_level = profile_data.get("band_rms_dbfs")
    if band_level is not None and band_level > t["high_level_dbfs"]:
        reasons.append(
            f"nivel alto en banda de {machine_type} "
            f"({band_level} dBFS > {t['high_level_dbfs']} dBFS)"
        )

    if not found_transient:
        if dominant_hz < t["low_freq_hz"]:
            reasons.append(
                f"frecuencia dominante muy baja ({dominant_hz:.0f} Hz < {t['low_freq_hz']} Hz)"
            )
        if flatness > t["high_flatness"]:
            reasons.append(
                f"flatness alta ({flatness:.3f} > {t['high_flatness']})"
            )
        if snr_db is not None and snr_db < t["low_snr_db"]:
            reasons.append(
                f"SNR estimado bajo ({snr_db:.1f} dB < {t['low_snr_db']} dB)"
            )
        if crest is not None and crest > t["high_crest_factor"]:
            reasons.append(
                f"crest factor alto ({crest:.2f} > {t['high_crest_factor']})"
            )
    return reasons


async def analyze_audio(file, machine_type: str = "generic") -> Dict[str, Any]:
    """Analiza un archivo subido y devuelve metricas + indicadores heuristicos."""
    filename = getattr(file, "filename", None) or "audio"
    suffix = os.path.splitext(filename)[1].lower()
    if suffix and suffix not in _ALLOWED_SUFFIXES:
        raise ValueError(f"extension de audio no soportada: {suffix}")

    payload = await file.read()
    if not payload:
        raise ValueError("archivo de audio vacio")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(payload)
        tmp_path = tmp.name

    try:
        y, sr = _load_audio(tmp_path)

        rms = units.rms_amplitude(y)
        rms_dbfs = units.amplitude_to_dbfs(rms)
        peak_dbfs = units.amplitude_to_dbfs(units.peak_amplitude(y))
        flatness = units.spectral_flatness(y)
        crest = units.crest_factor(y)
        snr_db = units.estimate_snr_db(y)
        dominant_hz = units.dominant_frequency(y, sr)

        win_length = min(max(int(round(0.5 * sr)), 1), len(y))
        hop_length = max(win_length // 2, 1)
        windows_data = [
            analyze_window(y[i : i + win_length], sr)
            for i in range(0, len(y) - win_length + 1, hop_length)
        ]

        band_levels = units.band_power_levels_dbfs(y, sr, BAND_EDGES_HZ)
        profile_data = _machine_profile(y, sr, machine_type)

        reasons = _heuristic_reasons(
            rms_dbfs=rms_dbfs,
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
            "heuristic_thresholds": dict(HEURISTIC_THRESHOLDS),
            # Metadatos de unidades y procedencia de cada cifra.
            "analysis_units": {
                "level": "dBFS (escala completa digital; no dB SPL calibrado)",
                "rms_amplitude": "lineal, escala completa = 1.0",
                "flatness": "indicador adimensional 0..1",
                "crest_factor": "indicador adimensional pico/RMS",
                "snr_db": "estimacion (piso de ruido espectral)",
                "normalized": False,
            },
            "sample_rate_hz": sr,
            "duration_s": round(len(y) / sr, 6),
            "samples": int(len(y)),
            "filename": filename,
        }

    finally:
        os.remove(tmp_path)
