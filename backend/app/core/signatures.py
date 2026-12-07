"""Firmas acusticas reproducibles a partir de caracteristicas F05.

Una firma es un vector de caracteristicas escalares de una senal 1D. El
analisis de deteccion usa un canal explicito; no se mezclan canales.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

import numpy as np

from app.core import dsp, envelope, features_advanced

SIGNATURE_VERSION = "1.0.0"
BANDS_HZ = [
    (0.0, 500.0),
    (500.0, 1000.0),
    (1000.0, 2000.0),
    (2000.0, 4000.0),
    (4000.0, 8000.0),
]

FEATURE_NAMES = [
    "log_rms_amplitude",
    "crest_factor",
    "kurtosis_excess",
    "skewness",
    "zero_crossing_rate",
    "dominant_norm",
    "centroid_norm",
    "bandwidth_norm",
    "rolloff85_norm",
    "flatness",
    "band_rel_0_500",
    "band_rel_500_1000",
    "band_rel_1000_2000",
    "band_rel_2000_4000",
    "band_rel_4000_8000",
    "log_envelope_mean",
    "envelope_cv",
]


def _safe_log(value: float) -> float:
    return float(np.log10(max(float(value), 1e-12)))


def extract_signature(y: Iterable[float], sample_rate_hz: float) -> Dict[str, Any]:
    """Extrae una firma 1D con caracteristicas F05 y metadatos."""
    arr = dsp.as_signal(y, name="senal")
    sr = dsp.validate_sample_rate(sample_rate_hz)
    nyquist = sr / 2.0
    analysis = features_advanced.analyze_channel(
        arr, sr, window="hann", bands_hz=BANDS_HZ
    )
    time = analysis["time"]
    spectral = analysis["spectral"]
    bands = analysis["bands"]
    env = envelope.envelope(arr)
    env_mean = float(np.mean(env))
    env_std = float(np.std(env))
    crest = time["crest_factor"]
    features = {
        "log_rms_amplitude": _safe_log(time["rms_amplitude"]),
        "crest_factor": float(crest) if crest is not None else 0.0,
        "kurtosis_excess": float(time["kurtosis_excess"]),
        "skewness": float(time["skewness"]),
        "zero_crossing_rate": float(time["zero_crossing_rate"]),
        "dominant_norm": float(spectral["dominant_hz"]) / nyquist,
        "centroid_norm": float(spectral["centroid_hz"]) / nyquist,
        "bandwidth_norm": float(spectral["bandwidth_hz"]) / nyquist,
        "rolloff85_norm": float(spectral["rolloff85_hz"]) / nyquist,
        "flatness": float(spectral["flatness"]),
        "band_rel_0_500": float(bands[0]["relative_power"]),
        "band_rel_500_1000": float(bands[1]["relative_power"]),
        "band_rel_1000_2000": float(bands[2]["relative_power"]),
        "band_rel_2000_4000": float(bands[3]["relative_power"]),
        "band_rel_4000_8000": float(bands[4]["relative_power"]),
        "log_envelope_mean": _safe_log(env_mean),
        "envelope_cv": float(env_std / (env_mean + 1e-12)),
    }
    vector = np.asarray([features[name] for name in FEATURE_NAMES], dtype=float)
    if not np.all(np.isfinite(vector)):
        raise ValueError("la firma contiene valores no finitos")
    return {
        "signature_version": SIGNATURE_VERSION,
        "sample_rate_hz": sr,
        "samples": int(arr.size),
        "duration_s": float(arr.size / sr),
        "channel_policy": "single_channel_explicit",
        "features": features,
    }


def feature_vector(
    features: Dict[str, float], names: Sequence[str] = FEATURE_NAMES
) -> np.ndarray:
    vector = np.asarray([float(features.get(name, 0.0)) for name in names], dtype=float)
    if not np.all(np.isfinite(vector)):
        raise ValueError("el vector de firma contiene NaN/Inf")
    return vector


def feature_matrix(
    records: Iterable[Dict[str, Any]],
    features_by_signal: Dict[str, Dict[str, float]],
    names: Sequence[str] = FEATURE_NAMES,
) -> np.ndarray:
    return np.vstack(
        [
            feature_vector(features_by_signal[record["signal_id"]], names)
            for record in records
        ]
    )


def summarize_signatures(
    records: Iterable[Dict[str, Any]],
    features_by_signal: Dict[str, Dict[str, float]],
    *,
    group_fields: Sequence[str] = (
        "machine_family",
        "asset_id",
        "condition",
        "noise_condition_db",
    ),
) -> List[Dict[str, Any]]:
    """Agrega firmas por grupo con media, desviacion y mediana por caracteristica."""
    groups: Dict[tuple, List[Dict[str, float]]] = {}
    for record in records:
        signal_id = record["signal_id"]
        if signal_id not in features_by_signal:
            raise ValueError(f"falta la firma de {signal_id}")
        key = tuple(record.get(field) for field in group_fields)
        groups.setdefault(key, []).append(features_by_signal[signal_id])
    output = []
    for key in sorted(groups, key=lambda item: tuple(str(value) for value in item)):
        rows = groups[key]
        matrix = np.asarray(
            [[row[name] for name in FEATURE_NAMES] for row in rows], dtype=float
        )
        output.append(
            {
                "group": dict(zip(group_fields, key)),
                "signals": len(rows),
                "features": {
                    name: {
                        "mean": float(np.mean(matrix[:, index])),
                        "std": float(np.std(matrix[:, index], ddof=0)),
                        "median": float(np.median(matrix[:, index])),
                    }
                    for index, name in enumerate(FEATURE_NAMES)
                },
            }
        )
    return output
