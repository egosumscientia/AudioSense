"""Adaptador de entrenamiento: BD -> nucleo -> persistencia joblib.

El algoritmo vive en ``app.core.training``; este modulo solo elige la fuente
(SQLAlchemy), lee configuracion de entorno y guarda el bundle.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

import joblib

from app.adapters.measurements import SqlMeasurementSource
from app.core.features import DEFAULT_WINDOW_SIZE
from app.core.training import train_from_source
from app.core.training import train_model as core_train_model
from app.db import SessionLocal

MODEL_DIR = Path(__file__).resolve().parent.parent / "models_store"
MODEL_PATH = MODEL_DIR / "model_if.pkl"


def _estimator_params() -> Dict:
    return {
        "n_estimators": int(os.getenv("MODEL_TREES", "200")),
        "contamination": float(os.getenv("MODEL_CONTAMINATION", "0.05")),
        "random_state": 42,
    }


def fetch_measurements(session) -> List[Dict]:
    """Compatibilidad: lee mediciones via el adaptador SQL."""
    return SqlMeasurementSource(session).fetch_all()


def train_model(records: List[Dict], window_size: int, threshold_pct: float) -> Dict:
    """Compatibilidad: entrena en memoria con la configuracion de entorno."""
    return core_train_model(
        records,
        window_size=window_size,
        threshold_pct=threshold_pct,
        **_estimator_params(),
    )


def train_and_save(window_size: int = DEFAULT_WINDOW_SIZE, threshold_pct: float = None) -> Dict:
    pct = float(threshold_pct) if threshold_pct is not None else float(os.getenv("MODEL_THRESHOLD_PCT", "5"))
    if not (0.0 < pct < 100.0):
        raise ValueError(f"threshold_pct debe estar en (0, 100) (recibido {pct})")
    requested_window = int(window_size or DEFAULT_WINDOW_SIZE)
    if requested_window < 1:
        raise ValueError(f"window_size debe ser >= 1 (recibido {requested_window})")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        source = SqlMeasurementSource(session)
        bundle = train_from_source(
            source,
            window_size=requested_window,
            threshold_pct=pct,
            **_estimator_params(),
        )
    joblib.dump(bundle, MODEL_PATH)
    return bundle


def main(window_size: int = DEFAULT_WINDOW_SIZE, threshold_pct: float = None):
    bundle = train_and_save(window_size=window_size, threshold_pct=threshold_pct)
    print(f"[train_if] Modelo guardado en {MODEL_PATH} | ventanas entrenadas: {bundle['train_windows']}")


if __name__ == "__main__":
    main()
