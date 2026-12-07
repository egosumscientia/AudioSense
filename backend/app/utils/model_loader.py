"""Adaptador de inferencia: cache joblib + BD, delegando el puntaje al nucleo."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, Optional

import joblib
from sqlalchemy.orm import Session

from app.adapters.measurements import SqlMeasurementSource
from app.core.anomaly import score_window
from app.core.features import DEFAULT_WINDOW_SIZE, compute_window_features
from app.core.provenance import summarize_sources
from app.db import SessionLocal

MODEL_PATH = Path(__file__).resolve().parent.parent / "models_store" / "model_if.pkl"
_lock = threading.Lock()
_cached_model: Optional[Dict] = None


def load_model(path: Path = MODEL_PATH) -> Optional[Dict]:
    global _cached_model
    if not path.exists():
        _cached_model = None
        return None
    with _lock:
        _cached_model = joblib.load(path)
    return _cached_model


def get_model() -> Optional[Dict]:
    global _cached_model
    if _cached_model is None:
        return load_model()
    return _cached_model


def _insufficient(window_size: int) -> Dict:
    return {
        "detail": f"Datos insuficientes para ventana de {window_size} muestras.",
        "method": "IsolationForest.score_samples",
    }


def score_recent_window(session: Optional[Session] = None) -> Dict:
    model_bundle = get_model()
    if not model_bundle:
        return {
            "detail": "Modelo no cargado. Entrena y guarda model_if.pkl primero.",
            "method": "IsolationForest.score_samples",
        }

    window_size = int(model_bundle.get("window_size", DEFAULT_WINDOW_SIZE))
    own_session = False
    if session is None:
        own_session = True
        session = SessionLocal()

    try:
        records = SqlMeasurementSource(session).fetch_recent(window_size)
    finally:
        if own_session:
            session.close()

    if len(records) < window_size:
        return _insufficient(window_size)

    result = score_window(model_bundle, compute_window_features(records))
    if result is None:
        return _insufficient(window_size)
    result["detail"] = None
    # Procedencia de los datos que alimentaron esta estimacion.
    result.update(summarize_sources(records))
    return result
