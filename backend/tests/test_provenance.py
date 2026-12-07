"""Distincion explicita entre datos reales, sinteticos y resultados de modelo."""

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import training
from app.core.provenance import summarize_sources
from app.db import Base
from app.models import Measurement
from app.utils import model_loader


def synthetic_records(n=100, seed=0):
    rng = np.random.default_rng(seed)
    return [
        {
            "value": float(abs(rng.normal(0.3, 0.02))),
            "frequency": float(abs(rng.normal(1000.0, 30.0))),
            "status": "OK",
            "source": "synthetic",
        }
        for _ in range(n)
    ]


def test_resumen_de_procedencia():
    assert summarize_sources([])["provenance"] == "unknown"
    assert summarize_sources([{"source": "real"}])["provenance"] == "real"
    assert summarize_sources([{"source": "synthetic"}])["provenance"] == "synthetic"
    assert (
        summarize_sources([{"source": "real"}, {"source": "synthetic"}])["provenance"]
        == "mixed"
    )
    assert summarize_sources([{"source": None}])["provenance"] == "unknown"
    # 'unknown' residual no oculta un origen conocido.
    mixed_unknown = summarize_sources(
        [{"source": "real"}, {"source": None}]
    )
    assert mixed_unknown["provenance"] == "real"
    assert mixed_unknown["source_counts"] == {"real": 1, "unknown": 1}


def test_entrenamiento_registra_procedencia():
    bundle = training.train_model(
        synthetic_records(), window_size=5, threshold_pct=5, n_estimators=20
    )
    assert bundle["training_provenance"] == "synthetic"
    assert bundle["data_sources"] == {"synthetic": 100}


def test_inferencia_reporta_tipo_de_resultado_y_procedencia():
    bundle = training.train_model(
        synthetic_records(), window_size=5, threshold_pct=5, n_estimators=20
    )
    from app.core.anomaly import score_window
    from app.core.features import compute_window_features

    result = score_window(bundle, compute_window_features(synthetic_records()[:5]))
    assert result["result_type"] == "model_estimate"
    assert result["model_training_provenance"] == "synthetic"


def test_score_recent_window_adaptador_reporta_procedencia(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    bundle = training.train_model(
        synthetic_records(), window_size=5, threshold_pct=5, n_estimators=20
    )
    monkeypatch.setattr(model_loader, "get_model", lambda: bundle)

    with Session() as db:
        for rec in synthetic_records()[:5]:
            db.add(
                Measurement(
                    value=rec["value"],
                    frequency=rec["frequency"],
                    status=rec["status"],
                    source=rec["source"],
                )
            )
        db.commit()

        result = model_loader.score_recent_window(session=db)

    engine.dispose()

    assert "detail" in result and result["detail"] is None
    assert result["result_type"] == "model_estimate"
    assert result["provenance"] == "synthetic"
    assert result["source_counts"] == {"synthetic": 5}
    assert result["model_training_provenance"] == "synthetic"
