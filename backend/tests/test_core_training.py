"""Entrenamiento/inferencia desacoplados de la fuente de datos."""

import numpy as np
import pytest

from app.core import anomaly, training
from app.core.features import compute_window_features
from app.core.ports import MeasurementSource


class InMemorySource:
    """Implementacion de prueba del puerto MeasurementSource."""

    def __init__(self, records):
        self.records = records

    def fetch_all(self):
        return list(self.records)

    def fetch_recent(self, limit):
        return list(self.records[-limit:])


def normal_records(n=200, seed=0):
    rng = np.random.default_rng(seed)
    return [
        {
            "timestamp": i,
            "value": float(abs(rng.normal(0.3, 0.02))),
            "frequency": float(abs(rng.normal(1000.0, 30.0))),
            "status": "OK",
            "source": "synthetic",
        }
        for i in range(n)
    ]


def anomalous_window():
    return [
        {"value": 0.95, "frequency": 5000.0, "status": "Anomalo"}
        for _ in range(10)
    ]


def test_fuente_en_memoria_cumple_el_protocolo():
    assert isinstance(InMemorySource(normal_records()), MeasurementSource)


def test_entrena_desde_fuente_sin_base_de_datos():
    source = InMemorySource(normal_records())
    bundle = training.train_from_source(
        source, window_size=10, threshold_pct=5, n_estimators=50
    )

    assert bundle["window_size"] == 10
    assert 0.0 < bundle["threshold_pct"] < 100.0
    assert np.isfinite(bundle["threshold"])
    assert bundle["model"] is not None
    assert bundle["scaler"] is not None
    assert "anom_rate" not in bundle["feature_names"]
    assert bundle["train_windows"] >= 1
    assert bundle["train_samples"] == 200
    assert bundle["training_quality"] == "clean"
    assert bundle["training_provenance"] == "synthetic"
    assert bundle["data_sources"] == {"synthetic": 200}


def test_fallback_de_entrenamiento_se_declara():
    records = [
        {"timestamp": i, "value": 0.95, "frequency": 5000.0,
         "status": "Anomalo", "source": "synthetic"}
        for i in range(30)
    ]
    bundle = training.train_model(
        records, window_size=10, threshold_pct=5, n_estimators=20
    )
    assert bundle["training_quality"] == "lowest_anom_rate_fallback"
    assert bundle["note"]


def test_score_window_detecta_ventana_extrema_mas_anomala():
    bundle = training.train_from_source(
        InMemorySource(normal_records()), window_size=10, threshold_pct=5,
        n_estimators=50,
    )

    clean = anomaly.score_window(
        bundle, compute_window_features(normal_records()[:10])
    )
    extreme = anomaly.score_window(
        bundle, compute_window_features(anomalous_window())
    )

    assert clean is not None and extreme is not None
    # score_samples: menor = mas anomalo.
    assert extreme["anomaly_score"] < clean["anomaly_score"]
    assert extreme["is_anomaly"] is True
    assert extreme["margin"] < 0
    assert extreme["score_direction"] == "lower_is_more_anomalous"


def test_score_window_sin_bundle_devuelve_none():
    assert anomaly.score_window(None, {}) is None
    assert anomaly.score_window({"model": None}, {}) is None


def test_entrenamiento_valida_parametros_y_datos():
    with pytest.raises(ValueError):
        training.train_model(normal_records(), window_size=0, threshold_pct=5)
    with pytest.raises(ValueError):
        training.train_model(normal_records(), window_size=10, threshold_pct=0)
    with pytest.raises(RuntimeError):
        training.train_model(normal_records(5), window_size=10, threshold_pct=5)
    with pytest.raises(RuntimeError):
        training.train_from_source(
            InMemorySource(normal_records(5)), window_size=10, threshold_pct=5
        )


def test_fetch_recent_del_puerto_es_coherente():
    records = normal_records(20)
    source = InMemorySource(records)
    assert source.fetch_recent(5) == records[-5:]
