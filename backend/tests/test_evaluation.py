"""Metricas binarias, calibracion e intervalos bootstrap."""

import numpy as np
import pytest

from app.core import evaluation


def test_metricas_perfectas_e_invertidas():
    labels = [0, 0, 1, 1]
    perfect = evaluation.binary_metrics(labels, [0.1, 0.2, 0.8, 0.9], 0.5)
    assert perfect["roc_auc"] == 1.0
    assert perfect["sensitivity"] == 1.0
    assert perfect["specificity"] == 1.0
    assert perfect["false_positive_rate"] == 0.0
    inverted = evaluation.binary_metrics(labels, [0.9, 0.8, 0.2, 0.1], 0.5)
    assert inverted["roc_auc"] == 0.0
    assert inverted["sensitivity"] == 0.0
    assert inverted["specificity"] == 0.0


def test_matriz_de_confusion_y_tasas():
    metrics = evaluation.binary_metrics(
        [0, 0, 1, 1, 1], [0.1, 0.7, 0.8, 0.2, 0.9], 0.5
    )
    assert (metrics["tp"], metrics["fp"], metrics["tn"], metrics["fn"]) == (2, 1, 1, 1)
    assert metrics["sensitivity"] == pytest.approx(2 / 3)
    assert metrics["specificity"] == pytest.approx(1 / 2)
    assert metrics["false_positive_rate"] == pytest.approx(1 / 2)
    assert metrics["false_negative_rate"] == pytest.approx(1 / 3)
    assert metrics["precision"] == pytest.approx(2 / 3)
    assert metrics["f1"] == pytest.approx(2 / 3)


def test_bootstrap_reproducible_y_ordenado():
    rng = np.random.default_rng(0)
    labels = np.array([0] * 40 + [1] * 40)
    scores = np.concatenate(
        [rng.normal(0, 1, 40), rng.normal(1.5, 1, 40)]
    )
    first = evaluation.bootstrap_ci(labels, scores, 0.5, n_boot=200, seed=3)
    second = evaluation.bootstrap_ci(labels, scores, 0.5, n_boot=200, seed=3)
    assert first == second
    for interval in first["intervals"].values():
        assert interval["lower"] <= interval["upper"]
    assert first["intervals"]["roc_auc"]["valid_resamples"] > 0


def test_calibracion_y_brier():
    labels = [0, 0, 1, 1]
    perfect = evaluation.calibration_bins([0.1, 0.2, 0.8, 0.9], labels, n_bins=2)
    assert perfect["ece"] == pytest.approx(0.15)
    metrics = evaluation.binary_metrics(
        labels, [0.2, 0.2, 0.8, 0.8], 0.5, probabilities=[0.2, 0.2, 0.8, 0.8]
    )
    assert metrics["brier_score"] == pytest.approx(0.04)
    assert metrics["calibration"]["ece"] == pytest.approx(0.2)


def test_sin_ambas_clases_no_inventa_auc():
    metrics = evaluation.binary_metrics([0, 0, 0], [0.1, 0.2, 0.3], 0.5)
    assert metrics["roc_auc"] is None
    assert metrics["pr_auc"] is None
    ci = evaluation.bootstrap_ci([0, 0, 0], [0.1, 0.2, 0.3], 0.5, n_boot=10)
    assert ci["intervals"] == {}


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        evaluation.binary_metrics([0, 2], [0.1, 0.2], 0.5)
    with pytest.raises(ValueError):
        evaluation.binary_metrics([0, 1], [0.1], 0.5)
    with pytest.raises(ValueError):
        evaluation.binary_metrics([0, 1], [0.1, np.nan], 0.5)
    with pytest.raises(ValueError):
        evaluation.calibration_bins([0.5, 1.2], [0, 1])
    with pytest.raises(ValueError):
        evaluation.bootstrap_ci([0, 1], [0.1, 0.9], 0.5, n_boot=0)
