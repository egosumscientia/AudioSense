"""Metricas binarias, calibracion e incertidumbre bootstrap.

Convencion: etiqueta 1 = anomalo, 0 = normal; puntuacion mayor = mas anomalo.
Las etiquetas de evaluacion no se usan para ajustar ni seleccionar.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


def _arrays(labels: Iterable[int], scores: Iterable[float]) -> tuple:
    y = np.asarray(list(labels), dtype=int)
    s = np.asarray(list(scores), dtype=float)
    if y.ndim != 1 or s.ndim != 1 or y.size != s.size or y.size == 0:
        raise ValueError("etiquetas y puntuaciones deben ser vectores del mismo tamano")
    if not np.all(np.isin(y, (0, 1))):
        raise ValueError("las etiquetas deben ser binarias 0/1")
    if not np.all(np.isfinite(s)):
        raise ValueError("las puntuaciones contienen NaN/Inf")
    return y, s


def _rate(numerator: int, denominator: int) -> Optional[float]:
    return float(numerator / denominator) if denominator else None


def binary_metrics(
    labels: Iterable[int],
    scores: Iterable[float],
    threshold: float,
    *,
    probabilities: Optional[Iterable[float]] = None,
) -> Dict[str, Any]:
    """Metricas en un punto operativo y metricas independientes del umbral."""
    y, s = _arrays(labels, scores)
    threshold = float(threshold)
    predicted = s > threshold
    tp = int(np.sum((predicted == 1) & (y == 1)))
    fp = int(np.sum((predicted == 1) & (y == 0)))
    tn = int(np.sum((predicted == 0) & (y == 0)))
    fn = int(np.sum((predicted == 0) & (y == 1)))
    sensitivity = _rate(tp, tp + fn)
    specificity = _rate(tn, tn + fp)
    precision = _rate(tp, tp + fp)
    npv = _rate(tn, tn + fn)
    f1 = (
        float(2 * precision * sensitivity / (precision + sensitivity))
        if precision is not None and sensitivity is not None and (precision + sensitivity) > 0
        else None
    )
    balanced = (
        float((sensitivity + specificity) / 2.0)
        if sensitivity is not None and specificity is not None
        else None
    )
    both_classes = np.unique(y).size == 2
    metrics: Dict[str, Any] = {
        "n": int(y.size),
        "positives": int(np.sum(y == 1)),
        "negatives": int(np.sum(y == 0)),
        "threshold": threshold,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "sensitivity": sensitivity,
        "specificity": specificity,
        "false_positive_rate": (1.0 - specificity) if specificity is not None else None,
        "false_negative_rate": (1.0 - sensitivity) if sensitivity is not None else None,
        "precision": precision,
        "negative_predictive_value": npv,
        "f1": f1,
        "balanced_accuracy": balanced,
        "roc_auc": float(roc_auc_score(y, s)) if both_classes else None,
        "pr_auc": float(average_precision_score(y, s)) if both_classes else None,
        "brier_score": None,
        "calibration": None,
    }
    if probabilities is not None:
        probs = np.asarray(list(probabilities), dtype=float)
        if probs.size != y.size or not np.all(np.isfinite(probs)):
            raise ValueError("probabilidades invalidas o de tamano distinto")
        metrics["brier_score"] = float(brier_score_loss(y, probs))
        bins = calibration_bins(probs, y)
        metrics["calibration"] = bins
    return metrics


def calibration_bins(
    probabilities: Iterable[float],
    labels: Iterable[int],
    *,
    n_bins: int = 5,
) -> Dict[str, Any]:
    """Curva de fiabilidad por bins de igual ancho y ECE."""
    p = np.asarray(list(probabilities), dtype=float)
    y = np.asarray(list(labels), dtype=int)
    if p.size != y.size or p.size == 0:
        raise ValueError("probabilidades y etiquetas no coinciden")
    if not (0.0 <= p.min() and p.max() <= 1.0 and np.all(np.isfinite(p))):
        raise ValueError("las probabilidades deben estar en [0, 1]")
    edges = np.linspace(0.0, 1.0, int(n_bins) + 1)
    bins = []
    ece = 0.0
    for index in range(int(n_bins)):
        lower, upper = edges[index], edges[index + 1]
        mask = (p >= lower) & (p < upper) if index < n_bins - 1 else (p >= lower) & (p <= upper)
        count = int(np.sum(mask))
        if count == 0:
            bins.append(
                {
                    "lower": float(lower),
                    "upper": float(upper),
                    "count": 0,
                    "mean_probability": None,
                    "observed_rate": None,
                }
            )
            continue
        mean_probability = float(np.mean(p[mask]))
        observed = float(np.mean(y[mask]))
        ece += (count / p.size) * abs(mean_probability - observed)
        bins.append(
            {
                "lower": float(lower),
                "upper": float(upper),
                "count": count,
                "mean_probability": mean_probability,
                "observed_rate": observed,
            }
        )
    return {"bins": bins, "ece": float(ece), "n_bins": int(n_bins)}


def bootstrap_ci(
    labels: Iterable[int],
    scores: Iterable[float],
    threshold: float,
    *,
    probabilities: Optional[Iterable[float]] = None,
    n_boot: int = 1000,
    seed: int = 42,
    confidence: float = 0.95,
) -> Dict[str, Any]:
    """Intervalo bootstrap percentil, remuestreando por clase."""
    y, s = _arrays(labels, scores)
    probs = None
    if probabilities is not None:
        probs = np.asarray(list(probabilities), dtype=float)
        if probs.size != y.size or not np.all(np.isfinite(probs)):
            raise ValueError("probabilidades invalidas o de tamano distinto")
    if int(n_boot) < 1:
        raise ValueError("n_boot debe ser >= 1")
    if not (0.0 < confidence < 1.0):
        raise ValueError("confidence debe estar en (0, 1)")
    normal_idx = np.flatnonzero(y == 0)
    anomalous_idx = np.flatnonzero(y == 1)
    if normal_idx.size == 0 or anomalous_idx.size == 0:
        return {"n_boot": 0, "confidence": confidence, "intervals": {}}
    rng = np.random.default_rng(int(seed))
    collected: Dict[str, list] = {
        "roc_auc": [],
        "pr_auc": [],
        "sensitivity": [],
        "specificity": [],
        "precision": [],
        "f1": [],
        "brier_score": [],
    }
    for _ in range(int(n_boot)):
        idx = np.concatenate(
            [
                rng.choice(normal_idx, size=normal_idx.size, replace=True),
                rng.choice(anomalous_idx, size=anomalous_idx.size, replace=True),
            ]
        )
        metrics = binary_metrics(
            y[idx],
            s[idx],
            threshold,
            probabilities=probs[idx] if probs is not None else None,
        )
        for key in collected:
            value = metrics.get(key)
            if value is not None and np.isfinite(value):
                collected[key].append(float(value))
    alpha = (1.0 - confidence) / 2.0
    intervals = {}
    for key, values in collected.items():
        if not values:
            continue
        intervals[key] = {
            "lower": float(np.quantile(values, alpha)),
            "upper": float(np.quantile(values, 1.0 - alpha)),
            "valid_resamples": len(values),
        }
    return {
        "n_boot": int(n_boot),
        "confidence": float(confidence),
        "seed": int(seed),
        "intervals": intervals,
    }
