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


def _finite_float(value, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} debe ser numerico")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} debe ser numerico") from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"{name} debe ser finito")
    return number


def train_and_save(window_size: int = DEFAULT_WINDOW_SIZE, threshold_pct: float = None) -> Dict:
    pct = (
        _finite_float(threshold_pct, "threshold_pct")
        if threshold_pct is not None
        else _finite_float(os.getenv("MODEL_THRESHOLD_PCT", "5"), "threshold_pct")
    )
    if not (0.0 < pct < 100.0):
        raise ValueError(f"threshold_pct debe estar en (0, 100) (recibido {pct})")
    raw_window = DEFAULT_WINDOW_SIZE if window_size is None else window_size
    if isinstance(raw_window, bool) or not isinstance(raw_window, int):
        raise ValueError(f"window_size debe ser entero >= 1 (recibido {raw_window!r})")
    requested_window = int(raw_window)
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
