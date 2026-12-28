"""Entrenamiento de IsolationForest desacoplado de la fuente de datos.

La fuente debe cumplir :class:`app.core.ports.MeasurementSource`. Persistencia
y eleccion de fuente quedan en los adaptadores.
"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from app.core.features import build_feature_matrix
from app.core.ports import MeasurementSource
from app.core.provenance import summarize_sources


def train_model(
    records: List[Dict],
    window_size: int,
    threshold_pct: float,
    *,
    n_estimators: int = 200,
    contamination: float = 0.05,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Entrena con registros en memoria y devuelve el bundle serializable.

    Prioriza ventanas sin anomalias declaradas. Si no existen, aplica los
    fallbacks declarados en ``note`` y expone ``training_quality`` para que
    el consumidor no los confunda con entrenamiento nominal limpio.
    """
    if isinstance(window_size, bool) or not isinstance(window_size, int) or window_size < 1:
        raise ValueError(f"window_size debe ser >= 1 (recibido {window_size!r})")
    if isinstance(threshold_pct, bool) or not isinstance(threshold_pct, (int, float)):
        raise ValueError(
            f"threshold_pct debe estar en (0, 100) (recibido {threshold_pct!r})"
        )
    try:
        threshold_value = float(threshold_pct)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"threshold_pct debe estar en (0, 100) (recibido {threshold_pct!r})"
        ) from exc
    if not (np.isfinite(threshold_value) and 0.0 < threshold_value < 100.0):
        raise ValueError(
            f"threshold_pct debe estar en (0, 100) (recibido {threshold_pct})"
        )
    threshold_pct = threshold_value

    feature_rows = build_feature_matrix(
        records, window_size=window_size, include_anom_rate=True
    )
    if not feature_rows:
        raise RuntimeError(f"No hay suficientes datos para ventana={window_size}")

    # Entrena solo con ventanas sin anomalias declaradas (anom_rate == 0).
    clean_rows = [r for r in feature_rows if r.get("anom_rate", 0.0) == 0.0]
    note = ""
    quality = "clean"
    if not clean_rows:
        clean_rows = [r for r in feature_rows if r.get("anom_rate", 0.0) <= 0.1]
        note = "Se usaron ventanas con <=10% anomalias por falta de ventanas 100% normales."
        quality = "relaxed_10pct"
    if not clean_rows:
        sorted_rows = sorted(feature_rows, key=lambda r: r.get("anom_rate", 1.0))
        cutoff = max(1, int(len(sorted_rows) * 0.25))
        clean_rows = sorted_rows[:cutoff]
        note = "Se usaron las ventanas con menor tasa de anomalias (fallback)."
        quality = "lowest_anom_rate_fallback"
    if not clean_rows:
        raise RuntimeError("No hay ventanas utilizables para entrenar")

    feature_names = [k for k in clean_rows[0].keys() if k != "anom_rate"]
    X_raw = np.asarray(
        [[float(r.get(k, 0.0)) for k in feature_names] for r in clean_rows],
        dtype=float,
    )
    if not np.all(np.isfinite(X_raw)):
        raise ValueError("las features de entrenamiento contienen NaN/Inf")

    scaler = StandardScaler()
    X = scaler.fit_transform(X_raw)

    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=random_state,
    )
    model.fit(X)

    # score_samples: valores mas pequenos = mas anomalos.
    scores = model.score_samples(X)
    threshold = float(np.percentile(scores, threshold_pct))
    provenance = summarize_sources(records)

    return {
        "model": model,
        "scaler": scaler,
        "threshold": threshold,
        "threshold_pct": threshold_pct,
        "score_mean": float(np.mean(scores)),
        "score_std": float(np.std(scores)),
        "feature_names": feature_names,
        "window_size": window_size,
        "train_windows": len(clean_rows),
        "train_samples": len(records),
        "training_quality": quality,
        "note": note,
        # Procedencia explicita del conjunto de entrenamiento.
        "training_provenance": provenance["provenance"],
        "data_sources": provenance["source_counts"],
    }


def train_from_source(
    source: MeasurementSource,
    window_size: int,
    threshold_pct: float,
    **kwargs: Any,
) -> Dict[str, Any]:
    """Entrena leyendo registros de cualquier ``MeasurementSource``."""
    records = source.fetch_all()
    effective_window = min(window_size, len(records))
    if effective_window < 10:
        raise RuntimeError(
            f"Datos insuficientes: {len(records)} muestras, se necesitan >= 10"
        )
    return train_model(
        records, window_size=effective_window, threshold_pct=threshold_pct, **kwargs
    )
