"""Pruebas de features de ventana con valores de resultado conocido."""

import pytest

from app.utils import features


def records(n, value=1.0, frequency=100.0, status="OK"):
    return [
        {"value": value, "frequency": frequency, "status": status} for _ in range(n)
    ]


def test_ventana_vacia():
    assert features.compute_window_features([]) == {}


def test_estadisticas_de_ventana_constante():
    feats = features.compute_window_features(records(10))
    assert feats["value_mean"] == 1.0
    assert feats["value_std"] == 0.0
    assert feats["value_median"] == 1.0
    assert feats["value_iqr"] == 0.0
    assert feats["value_slope"] == 0.0
    assert feats["frequency_mean"] == 100.0
    assert feats["corr_value_frequency"] == 0.0  # sin varianza
    assert feats["anom_rate"] == 0.0


def test_pendiente_lineal_conocida():
    window = [
        {"value": float(i), "frequency": 100.0, "status": "OK"} for i in range(10)
    ]
    feats = features.compute_window_features(window)
    assert feats["value_slope"] == pytest.approx(1.0)
    assert feats["value_min"] == 0.0
    assert feats["value_max"] == 9.0


def test_correlacion_perfecta():
    window = [
        {"value": float(i), "frequency": float(10 * i), "status": "OK"}
        for i in range(10)
    ]
    feats = features.compute_window_features(window)
    assert feats["corr_value_frequency"] == pytest.approx(1.0)


def test_tasa_de_etiquetas_anomalas():
    window = records(8) + records(2, status="Anomalo")
    feats = features.compute_window_features(window)
    assert feats["anom_rate"] == pytest.approx(0.2)


def test_rechaza_valores_no_finitos():
    bad = records(3)
    bad[1]["value"] = float("nan")
    with pytest.raises(ValueError, match="finitos"):
        features.compute_window_features(bad)


def test_matriz_de_ventanas_deslizantes():
    data = [
        {"value": float(i), "frequency": 100.0, "status": "OK"} for i in range(20)
    ]
    matrix = features.build_feature_matrix(data, window_size=5)
    assert len(matrix) == 16  # 20 - 5 + 1
    assert "anom_rate" in matrix[0]

    without = features.build_feature_matrix(
        data, window_size=5, include_anom_rate=False
    )
    assert "anom_rate" not in without[0]

    assert features.build_feature_matrix(data, window_size=50) == []
    with pytest.raises(ValueError):
        features.build_feature_matrix(data, window_size=0)


def test_vector_de_features_reordena_y_rellena():
    vector = features.ensure_feature_vector({"a": 1.0, "b": 2.0}, ["b", "a", "c"])
    assert vector.shape == (1, 3)
    assert vector.tolist() == [[2.0, 1.0, 0.0]]

    with pytest.raises(ValueError):
        features.ensure_feature_vector({"a": float("inf")}, ["a"])
