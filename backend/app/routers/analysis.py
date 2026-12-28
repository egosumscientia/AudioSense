from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime, timedelta
import math
from app.core.anomaly import score_window
from app.core.features import compute_window_features
from app.db import get_db
from app.utils import model_loader

router = APIRouter(prefix="/analyses", tags=["Analyses"])

@router.get("/")
def read_measurements(
    skip: int = Query(0, ge=0),
    limit: int = Query(10000, ge=1, le=50000),
    minutes: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
):
    """
    Devuelve los datos reales de la tabla measurements para el dashboard.
    Obtiene los ùltimos registros y los reordena cronol¢gicamente.
    """
    if skip > 2**63 - 1:
        raise HTTPException(status_code=400, detail="skip fuera de rango")
    params = {"skip": skip, "limit": limit}
    where_clause = ""
    if minutes and minutes > 0:
        try:
            since = datetime.utcnow() - timedelta(minutes=minutes)
        except (OverflowError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="minutes fuera de rango") from exc
        params["since"] = since
        where_clause = "WHERE timestamp >= :since"

    query = db.execute(
        text(
            f"""
            SELECT
                id,
                timestamp,
                value,
                frequency,
                frequency AS dominant_freq_hz,
                status,
                source
            FROM measurements
            {where_clause}
            ORDER BY timestamp DESC
            OFFSET :skip LIMIT :limit
            """
        ),
        params,
    )

    # Devuelve cronol¢gico ascendente para el chart
    rows = [dict(row._mapping) for row in query][::-1]

    # Derivados: nivel en dBFS, indicador temporal de planitud y, si hay
    # modelo cargado, score/margen de IsolationForest sobre la ventana.
    model_bundle = model_loader.get_model()
    have_model = bool(model_bundle and model_bundle.get("model") and model_bundle.get("scaler"))
    window_size = int(model_bundle.get("window_size", 0)) if have_model else 0
    threshold = float(model_bundle.get("threshold", 0.0)) if have_model else None

    def geom_mean(vals: list[float]) -> float:
        vals = [v for v in vals if v > 0]
        if not vals:
            return 0.0
        return float(math.exp(sum(math.log(v) for v in vals) / len(vals)))

    values_seen: list[float] = []
    for idx, row in enumerate(rows):
        # ``value`` es amplitud lineal (escala completa = 1.0) en la BD.
        try:
            val = float(row.get("value") or 0.0)
        except (TypeError, ValueError, OverflowError):
            val = 0.0
        if not math.isfinite(val) or val < 0.0:
            val = 0.0
        values_seen.append(max(val, 1e-12))

        # Nivel en dBFS: conversion explicita, no una etiqueta "dB" sobre
        # una amplitud lineal. Silencio -> None.
        row["rms_dbfs"] = round(20 * math.log10(val), 2) if val > 0 else None

        # Indicador temporal adimensional de planitud sobre los ultimos
        # niveles; NO es flatness espectral (requiere senal de audio).
        window_vals = values_seen[max(0, len(values_seen) - 10) :]
        amean = sum(window_vals) / len(window_vals)
        gmean = geom_mean(window_vals)
        row["level_flatness_index"] = round(gmean / amean, 3) if amean > 0 else None

        # Score/margen usando IsolationForest si hay datos suficientes.
        scored = None
        if have_model and idx + 1 >= window_size:
            window_records = rows[idx + 1 - window_size : idx + 1]
            scored = score_window(model_bundle, compute_window_features(window_records))

        if scored is not None:
            row["model_score"] = scored["anomaly_score"]
            row["model_margin"] = scored["margin"]
            row["model_threshold"] = scored["threshold"]
            row["model_result_type"] = scored["result_type"]
            row["model_training_provenance"] = scored["model_training_provenance"]
        else:
            row["model_score"] = None
            row["model_margin"] = None
            row["model_threshold"] = threshold if have_model else None
            row["model_result_type"] = None
            row["model_training_provenance"] = None

    return rows


@router.get("/logs")
def stream_logs(limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db)):
    """
    Devuelve las ùltimas filas de measurements en orden descendente (log en vivo).
    """
    query = db.execute(
        text(
            """
            SELECT
                timestamp,
                value,
                frequency,
                status,
                source
            FROM measurements
            ORDER BY timestamp DESC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    rows = [dict(row._mapping) for row in query]
    return rows


@router.get("/kpis")
def kpis(db: Session = Depends(get_db)):
    """
    KPIs r pidos para cabecera del dashboard.
    - última medici¢n (value/frequency/status/timestamp)
    - % anomalias en ventana reciente (60 min)
    - total de muestras en BD
    - tasa de ingesta (muestras/min en ventana reciente)
    """
    # Obtenemos la hora de referencia (la última medición o ahora si está vacío)
    ref_query = db.execute(text("SELECT MAX(timestamp) FROM measurements")).scalar()
    reference_time = ref_query if ref_query else datetime.utcnow()
    
    window_minutes = 60
    t_window = reference_time - timedelta(minutes=window_minutes)

    last_row = db.execute(
        text(
            """
            SELECT timestamp, value, frequency, status
            FROM measurements
            ORDER BY timestamp DESC
            LIMIT 1
            """
        )
    ).mappings().first()

    total_count = db.execute(text("SELECT COUNT(*) FROM measurements")).scalar() or 0
    count_window = db.execute(
        text("SELECT COUNT(*) FROM measurements WHERE timestamp >= :t_window"),
        {"t_window": t_window},
    ).scalar() or 0
    anomalies_window = db.execute(
        text("SELECT COUNT(*) FROM measurements WHERE timestamp >= :t_window AND LOWER(status) LIKE 'anom%'"),
        {"t_window": t_window},
    ).scalar() or 0

    last_anomaly = db.execute(
        text("SELECT timestamp FROM measurements WHERE LOWER(status) LIKE 'anom%' ORDER BY timestamp DESC LIMIT 1")
    ).scalar()

    anomalies_percent = (anomalies_window / count_window * 100) if count_window else 0.0

    # La tasa se calcula sobre el intervalo realmente cubierto por los datos.
    # Si la ventana nominal (60 min) excede el historico disponible, usar el
    # intervalo observado evita subestimar la ingesta.
    first_ts = db.execute(
        text("SELECT MIN(timestamp) FROM measurements WHERE timestamp >= :t_window"),
        {"t_window": t_window},
    ).scalar()
    span_minutes = window_minutes
    if first_ts is not None:
        elapsed = (reference_time - first_ts).total_seconds() / 60.0
        if elapsed > 0:
            span_minutes = elapsed
    ingest_rate = count_window / span_minutes if span_minutes else 0.0

    # Procedencia explicita de los datos almacenados.
    source_rows = db.execute(
        text(
            "SELECT COALESCE(source, 'unknown') AS source, COUNT(*) AS n "
            "FROM measurements GROUP BY 1"
        )
    ).all()
    by_source = {str(row[0]): int(row[1]) for row in source_rows}

    return {
        "last_timestamp": last_row.get("timestamp") if last_row else None,
        "last_value": last_row.get("value") if last_row else None,
        "last_frequency": last_row.get("frequency") if last_row else None,
        "last_status": last_row.get("status") if last_row else None,
        "anomalies_percent_window": anomalies_percent,
        "total_measurements": total_count,
        "ingest_rate_per_min": ingest_rate,
        "window_minutes": window_minutes,
        "window_span_minutes": round(span_minutes, 2),
        "last_anomaly_ts": last_anomaly,
        "measurements_by_source": by_source,
        "synthetic_measurements": by_source.get("synthetic", 0),
        "real_measurements": by_source.get("real", 0),
        "unknown_measurements": by_source.get("unknown", 0),
    }


@router.get("/events")
def recent_anomalies(
    limit: int | None = Query(None, ge=1, le=1000),
    minutes: int = Query(1440, ge=1),
    page: int = Query(1, ge=1),
    per_page: int = Query(15, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Lista cronol·gica de anomalªas con puntaje del modelo (si existe).
    Por defecto trae las ỳltimas 24h (1440 min). Usa limit opcional para acotar.
    """
    model_bundle = model_loader.get_model()

    try:
        since = datetime.utcnow() - timedelta(minutes=minutes)
    except (OverflowError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="minutes fuera de rango") from exc
    offset = max(page - 1, 0) * per_page
    if offset > 2**63 - 1:
        raise HTTPException(status_code=400, detail="page fuera de rango")
    params = {"since": since, "limit": limit or per_page, "offset": offset}
    where_clause = "WHERE LOWER(status) LIKE 'anom%' AND timestamp >= :since"
    limit_clause = "LIMIT :limit OFFSET :offset"

    total = db.execute(
        text(f"SELECT COUNT(*) FROM measurements {where_clause}"),
        {"since": since},
    ).scalar() or 0

    raw_rows = (
        db.execute(
            text(
                f"""
                SELECT timestamp, value, frequency, status, source
                FROM measurements
                {where_clause}
                ORDER BY timestamp DESC
                {limit_clause}
                """
            ),
            params,
        )
        .mappings()
        .all()
    )

    # Si no hay modelo cargado, devolvemos lo b sico
    if not model_bundle:
        return [dict(r) | {"score": None, "threshold": None, "margin": None} for r in raw_rows]

    threshold = float(model_bundle.get("threshold", 0.0))
    window_size = int(model_bundle.get("window_size", 0))

    # Preparamos respuesta
    events = []
    for r in raw_rows:
        ts = r["timestamp"]
        # obtenemos ventana previa a cada timestamp
        window_rows = (
            db.execute(
                text(
                    """
                    SELECT value, frequency, status, source
                    FROM measurements
                    WHERE timestamp <= :ts
                    ORDER BY timestamp DESC
                    LIMIT :w
                    """
                ),
                {"ts": ts, "w": window_size},
            )
            .mappings()
            .all()
        )
        window_records = list(reversed([dict(x) for x in window_rows]))
        scored = None
        if len(window_records) == window_size:
            scored = score_window(
                model_bundle, compute_window_features(window_records)
            )

        events.append(
            {
                "timestamp": ts,
                "value": r.get("value"),
                "frequency": r.get("frequency"),
                "status": r.get("status"),
                "source": r.get("source"),
                "score": scored["anomaly_score"] if scored else None,
                "threshold": scored["threshold"] if scored else None,
                "margin": scored["margin"] if scored else None,
            }
        )

    return {
        "items": events,  # ordenadas desc por timestamp
        "page": page,
        "per_page": per_page,
        "total": total,
    }
