"""Heuristicas de tamizaje acustico, independientes de framework y DB.

No son un diagnostico ni una probabilidad calibrada: aplican umbrales
documentados sobre magnitudes/indicadores ya calculados.

Estado cientifico: **no validado**. Los umbrales son valores de ingenieria
sin calibracion contra un conjunto independiente ni respaldo de una norma;
solo sirven como tamizaje y deben mantenerse rotulados como
``heuristic_estimate``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

HEURISTIC_VALIDATION = {
    "validated": False,
    "basis": "umbrales de ingenieria sin calibracion publicada",
    "use": "tamizaje; no diagnostico ni deteccion validada",
}

# Umbrales expresados en unidades conocidas.
HEURISTIC_THRESHOLDS = {
    "high_level_dbfs": -3.0,       # nivel cercano a escala completa
    "high_freq_hz": 8500.0,        # contenido dominante muy alto
    "low_freq_hz": 50.0,           # posible componente de continua/rumble
    "high_flatness": 0.25,         # indicador espectral tipo ruido
    "high_crest_factor": 6.0,      # pico/RMS alto (transitorios)
    "low_snr_db": 3.0,             # piso de ruido cercano a la senal
}


def heuristic_reasons(
    *,
    dominant_hz: float,
    flatness: float,
    crest: Optional[float],
    snr_db: Optional[float],
    sr: float,
    windows_data: List[Dict[str, Any]],
    machine_type: str,
    profile_data: Dict[str, Any],
) -> List[str]:
    """Aplica la heuristica y devuelve motivos legibles (vacio = normal)."""
    t = HEURISTIC_THRESHOLDS
    reasons: List[str] = []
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
            reasons.append(f"flatness alta ({flatness:.3f} > {t['high_flatness']})")
        if snr_db is not None and snr_db < t["low_snr_db"]:
            reasons.append(
                f"SNR estimado bajo ({snr_db:.1f} dB < {t['low_snr_db']} dB)"
            )
        if crest is not None and crest > t["high_crest_factor"]:
            reasons.append(
                f"crest factor alto ({crest:.2f} > {t['high_crest_factor']})"
            )
    return reasons
