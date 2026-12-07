"""Deteccion de anomalias con linea base estadistica e Isolation Forest.

Los detectores son no supervisados: se ajustan solo con la clase normal de
entrenamiento. El umbral y la calibracion de probabilidades se ajustan en
validacion; la evaluacion no participa en el ajuste.

Puntuaciones: mayor valor = mas anomalo. Resultado ``model_estimate``, no
diagnostico ni probabilidad de fallo fisico.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.special import expit
from sklearn.covariance import LedoitWolf
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

DETECTION_METHODS = ("mahalanobis", "isolation_forest")
SCORE_DIRECTION = "higher_is_more_anomalous"


def _matrix(X) -> np.ndarray:
    arr = np.asarray(X, dtype=float)
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        raise ValueError("X debe ser una matriz (muestras, caracteristicas)")
    if not np.all(np.isfinite(arr)):
        raise ValueError("X contiene NaN/Inf")
    return arr


@dataclass
class RobustStandardizer:
    median: np.ndarray
    scale: np.ndarray

    @classmethod
    def fit(cls, X) -> "RobustStandardizer":
        arr = _matrix(X)
        median = np.median(arr, axis=0)
        q75 = np.quantile(arr, 0.75, axis=0)
        q25 = np.quantile(arr, 0.25, axis=0)
        scale = q75 - q25
        std = np.std(arr, axis=0)
        scale = np.where(scale > 1e-12, scale, np.where(std > 1e-12, std, 1.0))
        return cls(median=median, scale=scale)

    def transform(self, X) -> np.ndarray:
        arr = _matrix(X)
        if arr.shape[1] != self.median.size:
            raise ValueError("numero de caracteristicas incompatible")
        return (arr - self.median) / self.scale

    def to_dict(self) -> Dict[str, Any]:
        return {
            "median": self.median.tolist(),
            "scale": self.scale.tolist(),
        }


@dataclass
class MahalanobisModel:
    mean: np.ndarray
    precision: np.ndarray
    shrinkage: float

    @classmethod
    def fit(cls, X) -> "MahalanobisModel":
        arr = _matrix(X)
        if arr.shape[0] < 5:
            raise ValueError("Mahalanobis requiere al menos 5 muestras normales")
        estimator = LedoitWolf().fit(arr)
        return cls(
            mean=np.asarray(estimator.location_, dtype=float),
            precision=np.asarray(estimator.precision_, dtype=float),
            shrinkage=float(estimator.shrinkage_),
        )

    def score(self, X) -> np.ndarray:
        arr = _matrix(X)
        diff = arr - self.mean
        distance2 = np.einsum("ij,jk,ik->i", diff, self.precision, diff)
        return np.sqrt(np.maximum(distance2, 0.0))


@dataclass
class Detector:
    method: str
    standardizer: RobustStandardizer
    model: Any
    feature_names: List[str]
    threshold: Optional[float] = None
    calibration: Optional[Dict[str, float]] = None
    training_metadata: Dict[str, Any] = field(default_factory=dict)

    def score_matrix(self, X) -> np.ndarray:
        scaled = self.standardizer.transform(X)
        if hasattr(self.model, "score_samples"):
            # IsolationForest: valores menores = mas anomalos.
            scores = -np.asarray(self.model.score_samples(scaled), dtype=float)
        else:
            scores = np.asarray(self.model.score(scaled), dtype=float)
        if not np.all(np.isfinite(scores)):
            raise ValueError("el detector produjo puntuaciones no finitas")
        return scores

    def score_features(self, features: Dict[str, float]) -> float:
        vector = np.asarray(
            [[float(features.get(name, 0.0)) for name in self.feature_names]],
            dtype=float,
        )
        return float(self.score_matrix(vector)[0])

    def probability(self, score: float) -> Optional[float]:
        if not self.calibration:
            return None
        return float(expit(self.calibration["coef"] * score + self.calibration["intercept"]))

    def predict_features(self, features: Dict[str, float]) -> Dict[str, Any]:
        score = self.score_features(features)
        if self.threshold is None:
            raise ValueError("el detector no tiene umbral calibrado")
        is_anomaly = score > float(self.threshold)
        return {
            "method": self.method,
            "score": score,
            "anomaly_score": score,
            "threshold": float(self.threshold),
            "margin": score - float(self.threshold),
            "is_anomaly": bool(is_anomaly),
            "status": "Anomalo" if is_anomaly else "OK",
            "probability_anomaly": self.probability(score),
            "score_direction": SCORE_DIRECTION,
            "result_type": "model_estimate",
            "detection_output": "anomaly_detection",
        }

    def metadata(self) -> Dict[str, Any]:
        payload = {
            "method": self.method,
            "threshold": self.threshold,
            "feature_names": list(self.feature_names),
            "standardizer": self.standardizer.to_dict(),
            "calibration": self.calibration,
            "score_direction": SCORE_DIRECTION,
            "training_metadata": self.training_metadata,
        }
        if isinstance(self.model, MahalanobisModel):
            payload["model"] = {
                "type": "ledoit_wolf_mahalanobis",
                "shrinkage": self.model.shrinkage,
                "mean": self.model.mean.tolist(),
                "precision_diagonal": np.diag(self.model.precision).tolist(),
            }
        return payload


def fit_detector(
    method: str,
    X_train_normal,
    feature_names: List[str],
    *,
    random_state: int = 42,
    n_estimators: int = 200,
) -> Detector:
    """Ajusta un detector no supervisado usando solo muestras normales."""
    key = str(method).strip().lower()
    if key not in DETECTION_METHODS:
        raise ValueError(f"metodo no soportado: {method!r}")
    arr = _matrix(X_train_normal)
    if len(feature_names) != arr.shape[1]:
        raise ValueError("feature_names no coincide con la matriz")
    standardizer = RobustStandardizer.fit(arr)
    scaled = standardizer.transform(arr)
    if key == "mahalanobis":
        model = MahalanobisModel.fit(scaled)
        training = {"type": key, "n_normal": int(arr.shape[0])}
    else:
        model = IsolationForest(
            n_estimators=int(n_estimators),
            contamination="auto",
            random_state=int(random_state),
            n_jobs=1,
        )
        model.fit(scaled)
        training = {
            "type": key,
            "n_normal": int(arr.shape[0]),
            "n_estimators": int(n_estimators),
            "random_state": int(random_state),
        }
    return Detector(
        method=key,
        standardizer=standardizer,
        model=model,
        feature_names=list(feature_names),
        training_metadata=training,
    )


def calibrate_threshold(
    detector: Detector,
    X_validation,
    labels_validation,
    *,
    target_specificity: float = 0.90,
) -> Dict[str, Any]:
    """Fija el umbral en el cuantil de validacion para la especificidad objetivo."""
    target = float(target_specificity)
    if not (0.0 < target < 1.0):
        raise ValueError("target_specificity debe estar en (0, 1)")
    scores = detector.score_matrix(X_validation)
    labels = np.asarray(labels_validation, dtype=int)
    if labels.size != scores.size:
        raise ValueError("etiquetas y puntuaciones no coinciden")
    if not np.all(np.isin(labels, (0, 1))):
        raise ValueError("las etiquetas deben ser binarias 0/1")
    normal = scores[labels == 0]
    if normal.size == 0:
        raise ValueError("se requiere al menos una muestra normal en validacion")
    threshold = float(np.quantile(normal, target, method="higher"))
    specificity = float(np.mean(normal <= threshold))
    anomalous = scores[labels == 1]
    sensitivity = float(np.mean(anomalous > threshold)) if anomalous.size else None
    detector.threshold = threshold
    return {
        "target_specificity": target,
        "threshold": threshold,
        "validation_specificity": specificity,
        "validation_sensitivity": sensitivity,
        "validation_normal": int(normal.size),
        "validation_anomalous": int(anomalous.size),
    }


def fit_probability_calibration(
    detector: Detector,
    X_validation,
    labels_validation,
) -> Optional[Dict[str, Any]]:
    """Calibracion de Platt sobre puntuaciones de validacion."""
    if detector.threshold is None:
        raise ValueError("calibre el umbral antes de la calibracion")
    scores = detector.score_matrix(X_validation)
    labels = np.asarray(labels_validation, dtype=int)
    if labels.size != scores.size:
        raise ValueError("etiquetas y puntuaciones no coinciden")
    if np.unique(labels).size < 2:
        return None
    model = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000)
    model.fit(scores.reshape(-1, 1), labels)
    calibration = {
        "method": "platt_logistic",
        "coef": float(model.coef_[0, 0]),
        "intercept": float(model.intercept_[0]),
    }
    detector.calibration = calibration
    return calibration


def validation_scores(
    detector: Detector,
    X_validation,
    labels_validation,
) -> Dict[str, Any]:
    scores = detector.score_matrix(X_validation)
    labels = np.asarray(labels_validation, dtype=int)
    metrics: Dict[str, Any] = {}
    if np.unique(labels).size == 2:
        metrics["roc_auc"] = float(roc_auc_score(labels, scores))
        metrics["pr_auc"] = float(average_precision_score(labels, scores))
    else:
        metrics["roc_auc"] = None
        metrics["pr_auc"] = None
    return {"scores": scores, "labels": labels, "metrics": metrics}
