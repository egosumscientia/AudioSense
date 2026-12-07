"""Inferencia con IsolationForest, sin DB ni framework.

Recibe un ``bundle`` ya cargado (modelo + scaler + metadatos) y features de
una ventana. La salida es un puntaje estadistico, no una probabilidad.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.core.features import ensure_feature_vector


def score_window(
    bundle: Optional[Dict[str, Any]], features: Dict[str, float]
) -> Optional[Dict[str, Any]]:
    """Puntua una ventana. Devuelve None si el bundle no es utilizable."""
    if not bundle:
        return None
    model = bundle.get("model")
    scaler = bundle.get("scaler")
    feature_names = bundle.get("feature_names")
    if model is None or scaler is None or not feature_names:
        return None

    feature_vector = ensure_feature_vector(features, feature_names)
    X = scaler.transform(feature_vector)
    # score_samples: valores mas pequenos = mas anomalos.
    score = float(model.score_samples(X)[0])
    threshold = float(bundle["threshold"])
    is_anomaly = score < threshold
    mean = float(bundle.get("score_mean", 0.0))
    std = float(bundle.get("score_std", 1.0)) or 1.0

    return {
        "status": "Anomalo" if is_anomaly else "OK",
        "is_anomaly": is_anomaly,
        "anomaly_score": score,
        "threshold": threshold,
        "margin": score - threshold,
        "score_mean": mean,
        "score_std": std,
        "z_score": (score - mean) / std,
        "threshold_pct": bundle.get("threshold_pct"),
        "window_size": bundle.get("window_size"),
        "method": "IsolationForest.score_samples",
        "score_direction": "lower_is_more_anomalous",
        # Resultado de modelo, no una medicion ni un diagnostico.
        "result_type": "model_estimate",
        "model_training_provenance": bundle.get("training_provenance", "unknown"),
    }
