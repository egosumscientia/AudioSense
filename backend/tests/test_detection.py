"""Detectores no supervisados: ajuste normal, umbral y calibracion."""

import numpy as np
import pytest

from app.core import detection, evaluation


def dataset(seed=0):
    rng = np.random.default_rng(seed)
    normal_train = rng.normal(0.0, 1.0, size=(200, 4))
    normal_val = rng.normal(0.0, 1.0, size=(100, 4))
    anomaly_val = rng.normal(3.0, 1.2, size=(100, 4))
    normal_test = rng.normal(0.0, 1.0, size=(100, 4))
    anomaly_test = rng.normal(3.0, 1.2, size=(100, 4))
    return normal_train, normal_val, anomaly_val, normal_test, anomaly_test


def test_mahalanobis_manual_identity():
    model = detection.MahalanobisModel(
        mean=np.zeros(2), precision=np.eye(2), shrinkage=0.0
    )
    scores = model.score(np.array([[3.0, 4.0], [0.0, 0.0]]))
    assert scores == pytest.approx([5.0, 0.0])


@pytest.mark.parametrize("method", detection.DETECTION_METHODS)
def test_detectores_puntuan_anomalias_mas_alto(method):
    train, _, val_anom, _, test_anom = dataset()
    detector = detection.fit_detector(
        method, train, [f"f{i}" for i in range(4)], random_state=7
    )
    assert detector.score_matrix(test_anom).mean() > detector.score_matrix(
        np.zeros((50, 4))
    ).mean()


def test_isolation_forest_es_reproducible():
    train, *_ = dataset()
    names = [f"f{i}" for i in range(4)]
    first = detection.fit_detector("isolation_forest", train, names, random_state=11)
    second = detection.fit_detector("isolation_forest", train, names, random_state=11)
    sample = np.random.default_rng(3).normal(size=(20, 4))
    assert first.score_matrix(sample) == pytest.approx(second.score_matrix(sample))


@pytest.mark.parametrize("method", detection.DETECTION_METHODS)
def test_umbral_calibrado_en_validacion(method):
    train, normal_val, anomaly_val, _, _ = dataset()
    names = [f"f{i}" for i in range(4)]
    detector = detection.fit_detector(method, train, names, random_state=5)
    labels = np.concatenate([np.zeros(len(normal_val)), np.ones(len(anomaly_val))])
    X_val = np.vstack([normal_val, anomaly_val])
    result = detection.calibrate_threshold(
        detector, X_val, labels, target_specificity=0.90
    )
    assert result["validation_specificity"] >= 0.90
    assert result["validation_sensitivity"] > 0.80
    assert detector.threshold == result["threshold"]


def test_calibracion_de_probabilidades_es_monotona():
    train, normal_val, anomaly_val, _, _ = dataset()
    names = [f"f{i}" for i in range(4)]
    detector = detection.fit_detector("mahalanobis", train, names)
    labels = np.concatenate([np.zeros(len(normal_val)), np.ones(len(anomaly_val))])
    X_val = np.vstack([normal_val, anomaly_val])
    detection.calibrate_threshold(detector, X_val, labels)
    calibration = detection.fit_probability_calibration(detector, X_val, labels)
    assert calibration is not None
    low = detector.probability(detector.threshold - 1.0)
    high = detector.probability(detector.threshold + 1.0)
    assert 0.0 <= low < high <= 1.0


def test_prediccion_requiere_umbral():
    train, *_ = dataset()
    detector = detection.fit_detector(
        "mahalanobis", train, [f"f{i}" for i in range(4)]
    )
    with pytest.raises(ValueError):
        detector.predict_features({f"f{i}": 0.0 for i in range(4)})


def test_pipeline_sintetico_supera_auc_alto():
    train, normal_val, anomaly_val, normal_test, anomaly_test = dataset(seed=9)
    names = [f"f{i}" for i in range(4)]
    detector = detection.fit_detector("mahalanobis", train, names)
    labels_val = np.concatenate([np.zeros(len(normal_val)), np.ones(len(anomaly_val))])
    X_val = np.vstack([normal_val, anomaly_val])
    detection.calibrate_threshold(detector, X_val, labels_val)
    detection.fit_probability_calibration(detector, X_val, labels_val)
    X_test = np.vstack([normal_test, anomaly_test])
    labels_test = np.concatenate(
        [np.zeros(len(normal_test)), np.ones(len(anomaly_test))]
    )
    scores = detector.score_matrix(X_test)
    probs = [detector.probability(score) for score in scores]
    metrics = evaluation.binary_metrics(
        labels_test, scores, detector.threshold, probabilities=probs
    )
    assert metrics["roc_auc"] > 0.95
    assert metrics["pr_auc"] > 0.95
    assert metrics["sensitivity"] > 0.80
    assert metrics["specificity"] > 0.80


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        detection.fit_detector("no-existe", np.zeros((10, 2)), ["a", "b"])
    with pytest.raises(ValueError):
        detection.fit_detector("mahalanobis", np.zeros((4, 2)), ["a", "b"])
    with pytest.raises(ValueError):
        detection.fit_detector("mahalanobis", [[0.0, np.nan]] * 10, ["a", "b"])
    with pytest.raises(ValueError):
        detection.calibrate_threshold(
            detection.Detector(
                "mahalanobis",
                detection.RobustStandardizer(np.zeros(2), np.ones(2)),
                detection.MahalanobisModel(np.zeros(2), np.eye(2), 0.0),
                ["a", "b"],
            ),
            np.zeros((4, 2)),
            [1, 1, 1, 1],
        )
