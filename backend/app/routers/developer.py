"""Rutas de laboratorio (/v2). No forman parte del flujo industrial.

Todas requieren ``ALLOW_LAB_OPERATIONS=1``. Las operaciones destructivas solo
eliminan filas con ``source = 'synthetic'``; nunca datos reales o de origen
desconocido.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.features import DEFAULT_WINDOW_SIZE
from app.db import get_db
from app.lab.safety import (
    LabOperationDisabled,
    delete_synthetic_measurements,
    require_lab_enabled,
)
from app.utils.model_loader import load_model
from app.utils.train_if import train_and_save

router = APIRouter(prefix="/v2", tags=["Developer Mode"])


def _require_lab() -> None:
    try:
        require_lab_enabled()
    except LabOperationDisabled as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/generate")
def generate_data(db: Session = Depends(get_db)):
    """Reemplaza SOLO mediciones sinteticas por 10 000 nuevas."""
    _require_lab()
    from app.lab.synthetic import populate_measurements

    try:
        deleted = delete_synthetic_measurements(db, commit=False)
        populate_measurements(db, n=10_000, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Se generaron 10 000 mediciones sinteticas",
        "deleted_synthetic": deleted,
        "source": "synthetic",
        "lab": True,
    }


@router.post("/train")
def train_model(window_size: int | None = None, threshold_pct: float | None = None):
    """Entrena IsolationForest (laboratorio)."""
    _require_lab()
    bundle = train_and_save(
        window_size=window_size or DEFAULT_WINDOW_SIZE,
        threshold_pct=threshold_pct,
    )
    load_model()
    return {
        "message": "Modelo IsolationForest entrenado",
        "window_size": bundle.get("window_size"),
        "threshold": bundle.get("threshold"),
        "threshold_pct": bundle.get("threshold_pct"),
        "train_windows": bundle.get("train_windows"),
        "train_samples": bundle.get("train_samples"),
        "training_provenance": bundle.get("training_provenance", "unknown"),
        "data_sources": bundle.get("data_sources", {}),
        "note": bundle.get("note", ""),
    }


@router.post("/update")
def update_results():
    """Ruta mantenida por compatibilidad; sin efectos sobre datos."""
    _require_lab()
    return {
        "message": "Modelo único: IsolationForest. Usa /anomaly/train para entrenar y /anomaly/stream para puntuar.",
        "deprecated": True,
    }


@router.post("/clear")
def clear_database(
    include_model: bool = False,
    db: Session = Depends(get_db),
):
    """Limpia SOLO datos sinteticos.

    ``include_model`` es opt-in: si es True tambien borra la tabla ``models``
    y el artefacto del modelo. Por defecto no toca el modelo de produccion.
    """
    _require_lab()
    deleted = delete_synthetic_measurements(db)

    model_deleted = False
    if include_model:
        db.execute(text("DELETE FROM models"))
        db.commit()
        model_path = Path(__file__).resolve().parent.parent / "models_store" / "model_if.pkl"
        if model_path.exists():
            os.remove(model_path)
        load_model()  # limpia la cache si el archivo desaparecio
        model_deleted = True

    return {
        "message": "Datos sinteticos limpiados"
        + (" y modelo eliminado" if model_deleted else ""),
        "deleted_synthetic": deleted,
        "model_deleted": model_deleted,
    }
