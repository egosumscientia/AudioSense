"""API de la plataforma industrial F10."""

from __future__ import annotations

import os
import threading
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.industrial import export, plan
from app.industrial.compare import compare_metric, compare_signals
from app.industrial.dashboard import build_dashboard, build_signal
from app.industrial.repository import PlatformRepository
from app.industrial.reports import build_report

router = APIRouter(prefix="/v3/platform", tags=["Industrial platform"])

_repository: Optional[PlatformRepository] = None
_repository_lock = threading.Lock()


def get_platform() -> PlatformRepository:
    global _repository
    with _repository_lock:
        if _repository is None:
            _repository = PlatformRepository(os.getenv("AUDIOSENSE_F10_DB") or None)
        return _repository


def reset_platform(path: str = ":memory:") -> PlatformRepository:
    """Reinicia el repositorio; usado por pruebas y por el script de evidencia."""
    global _repository
    if _repository is not None:
        _repository.close()
    _repository = PlatformRepository(path)
    return _repository


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


class ReportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    author: str = Field(min_length=1, max_length=120)
    asset_ids: List[str] = Field(min_length=1)
    from_ts: Optional[str] = None
    to_ts: Optional[str] = None
    conditions: Optional[List[str]] = None
    metrics: Optional[List[str]] = None


class PlanMove(BaseModel):
    x: float
    y: float


@router.get("/health")
def platform_health(repo: PlatformRepository = Depends(get_platform)) -> dict:
    repo = repo
    return {
        "status": "ok",
        "schema_version": "f10.1",
        "repository": repo.summary(),
        "not_spl": True,
        "not_a_diagnosis": True,
    }


@router.get("/catalog")
def catalog(repo: PlatformRepository = Depends(get_platform)) -> dict:
    from app.industrial.fixtures import catalog as fixture_catalog

    result = fixture_catalog()
    result["sensors"] = repo.sensors()
    return result


@router.get("/dashboard")
def dashboard(
    asset_id: Optional[str] = Query(None),
    sensor_id: Optional[str] = Query(None),
    repo: PlatformRepository = Depends(get_platform),
) -> dict:
    try:
        return build_dashboard(repo, asset_id=asset_id, sensor_id=sensor_id)
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc


@router.get("/signals")
def signal(
    asset_id: str = Query(..., min_length=1),
    sensor_id: Optional[str] = Query(None),
    reading_id: Optional[str] = Query(None),
    max_waveform_points: int = Query(512, ge=32, le=2048),
    max_spectrum_bins: int = Query(256, ge=16, le=1024),
    repo: PlatformRepository = Depends(get_platform),
) -> dict:
    try:
        return build_signal(
            repo,
            asset_id=asset_id,
            sensor_id=sensor_id,
            reading_id=reading_id,
            max_waveform_points=max_waveform_points,
            max_spectrum_bins=max_spectrum_bins,
        )
    except (LookupError, ValueError, RuntimeError) as exc:
        raise _error(exc) from exc


@router.get("/history")
def history(
    asset_id: Optional[str] = Query(None),
    sensor_id: Optional[str] = Query(None),
    from_ts: Optional[str] = Query(None, alias="from"),
    to_ts: Optional[str] = Query(None, alias="to"),
    provenance: Optional[str] = Query(None),
    condition: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=200),
    order: str = Query("asc"),
    repo: PlatformRepository = Depends(get_platform),
) -> dict:
    try:
        return repo.query_readings(
            asset_id=asset_id,
            sensor_id=sensor_id,
            from_ts=from_ts,
            to_ts=to_ts,
            provenance=provenance,
            condition=condition,
            page=page,
            per_page=per_page,
            order=order,
        )
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc


@router.get("/history/{reading_id}")
def reading_detail(reading_id: str, repo: PlatformRepository = Depends(get_platform)) -> dict:
    reading = repo.get_reading(reading_id)
    if reading is None:
        raise HTTPException(status_code=404, detail="lectura no encontrada")
    return reading


@router.get("/compare")
def compare(
    metric: str = Query(...),
    baseline_asset: str = Query(...),
    target_asset: str = Query(...),
    baseline_condition: Optional[str] = Query(None),
    target_condition: Optional[str] = Query(None),
    sensor_id: Optional[str] = Query(None),
    baseline_sensor_id: Optional[str] = Query(None),
    target_sensor_id: Optional[str] = Query(None),
    from_ts: Optional[str] = Query(None, alias="from"),
    to_ts: Optional[str] = Query(None, alias="to"),
    repo: PlatformRepository = Depends(get_platform),
) -> dict:
    baseline = {
        "asset_id": baseline_asset,
        "sensor_id": baseline_sensor_id or sensor_id or f"{baseline_asset}-mic",
        "condition": baseline_condition,
        "from_ts": from_ts,
        "to_ts": to_ts,
    }
    target = {
        "asset_id": target_asset,
        "sensor_id": target_sensor_id or sensor_id or f"{target_asset}-mic",
        "condition": target_condition,
        "from_ts": from_ts,
        "to_ts": to_ts,
    }
    try:
        return compare_metric(
            repo, metric=metric, baseline=baseline, target=target
        )
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc


@router.get("/compare/signals")
def compare_signals_endpoint(
    baseline_asset: str = Query(...),
    target_asset: str = Query(...),
    sensor_id: Optional[str] = Query(None),
    baseline_sensor_id: Optional[str] = Query(None),
    target_sensor_id: Optional[str] = Query(None),
    baseline_condition: Optional[str] = Query(None),
    target_condition: Optional[str] = Query(None),
    repo: PlatformRepository = Depends(get_platform),
) -> dict:
    try:
        return compare_signals(
            repo,
            baseline_asset=baseline_asset,
            target_asset=target_asset,
            sensor_id=sensor_id,
            baseline_sensor_id=baseline_sensor_id,
            target_sensor_id=target_sensor_id,
            baseline_condition=baseline_condition,
            target_condition=target_condition,
        )
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc


@router.post("/reports")
def create_report(request: ReportRequest, repo: PlatformRepository = Depends(get_platform)) -> dict:
    try:
        return build_report(
            repo,
            title=request.title,
            author=request.author,
            asset_ids=request.asset_ids,
            from_ts=request.from_ts,
            to_ts=request.to_ts,
            conditions=request.conditions,
            metrics=request.metrics,
        )
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc


@router.get("/reports")
def list_reports(repo: PlatformRepository = Depends(get_platform)) -> dict:
    return {"items": repo.reports()}


@router.get("/reports/{report_id}")
def get_report(report_id: str, repo: PlatformRepository = Depends(get_platform)) -> dict:
    report = repo.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="informe no encontrado")
    return report


@router.get("/reports/{report_id}/csv")
def export_csv(report_id: str, repo: PlatformRepository = Depends(get_platform)) -> Response:
    report = repo.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="informe no encontrado")
    return Response(
        content=export.report_to_csv(report),
        media_type=export.CSV_MEDIA_TYPE,
        headers={
            "Content-Disposition": export.content_disposition(
                f"{report_id}.csv"
            )
        },
    )


@router.get("/reports/{report_id}/pdf")
def export_pdf(report_id: str, repo: PlatformRepository = Depends(get_platform)) -> Response:
    report = repo.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="informe no encontrado")
    return Response(
        content=export.report_to_pdf(report),
        media_type=export.PDF_MEDIA_TYPE,
        headers={
            "Content-Disposition": export.content_disposition(
                f"{report_id}.pdf"
            )
        },
    )


@router.get("/plan")
def get_plan(repo: PlatformRepository = Depends(get_platform)) -> dict:
    return plan.build_plan(repo)


@router.patch("/plan/assets/{asset_id}")
def move_plan_asset(asset_id: str, move: PlanMove, repo: PlatformRepository = Depends(get_platform)) -> dict:
    try:
        return plan.move_asset(repo, asset_id, move.x, move.y)
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc
