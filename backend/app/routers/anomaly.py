import math

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.lab.safety import LabOperationDisabled, require_lab_enabled
from app.utils import model_loader
from app.utils.train_if import train_and_save
from app.core.features import DEFAULT_WINDOW_SIZE

router = APIRouter(prefix="/anomaly", tags=["Model"])


@router.get("/stream")
def analyze_stream(db: Session = Depends(get_db)):
    """
    Evalúa la última ventana de mediciones usando el modelo entrenado (IsolationForest).
    Devuelve el puntaje de anomalía y estado.
    """
    result = model_loader.score_recent_window(db)
    return result


@router.post("/train")
def train_model(window_size: int = None, threshold_pct: float | None = None):
    """
    Entrena y guarda el modelo IsolationForest con las muestras actuales.

    Es una operacion de laboratorio: requiere ``ALLOW_LAB_OPERATIONS=1`` y no
    debe poder reemplazar el modelo desde una peticion anonima.
    """
    try:
        require_lab_enabled()
    except LabOperationDisabled as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if window_size is not None:
        if isinstance(window_size, bool) or not isinstance(window_size, int) or window_size < 1:
            raise HTTPException(status_code=400, detail="window_size debe ser entero >= 1")
    if threshold_pct is not None:
        try:
            pct = float(threshold_pct)
        except (TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(status_code=400, detail="threshold_pct debe ser numerico") from exc
        if isinstance(threshold_pct, bool) or not math.isfinite(pct) or not 0.0 < pct < 100.0:
            raise HTTPException(status_code=400, detail="threshold_pct debe estar en (0, 100)")
    try:
        bundle = train_and_save(
            window_size=window_size if window_size is not None else DEFAULT_WINDOW_SIZE,
            threshold_pct=threshold_pct,
        )
        # recarga modelo en cache
        model_loader.load_model()
        return {
            "success": True,
            "message": "Modelo entrenado y guardado",
            "window_size": bundle.get("window_size"),
            "threshold": bundle.get("threshold"),
            "threshold_pct": bundle.get("threshold_pct"),
            "score_mean": bundle.get("score_mean"),
            "score_std": bundle.get("score_std"),
            "train_windows": bundle.get("train_windows"),
            "train_samples": bundle.get("train_samples"),
            "training_provenance": bundle.get("training_provenance", "unknown"),
            "data_sources": bundle.get("data_sources", {}),
            "note": bundle.get("note", ""),
        }
    except (ValueError, OverflowError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail="Error interno al entrenar el modelo"
        ) from exc
