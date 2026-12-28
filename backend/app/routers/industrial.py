"""API de la plataforma industrial F10."""

from __future__ import annotations

import math
import os
import threading
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.industrial import export, plan
from app.industrial.compare import compare_metric, compare_signals
from app.industrial.dashboard import build_dashboard, build_signal
from app.industrial.repository import (
    LEGACY_PROJECT_ID,
    PlatformRepository,
    ProjectRevisionConflict,
    get_engine_for_user,
)
from app.industrial.reports import build_report
from app.projects import service as project_service

router = APIRouter(prefix="/v3/platform", tags=["Industrial platform"])

_repository: Optional[PlatformRepository] = None
_repository_lock = threading.Lock()


def _auth_disabled() -> bool:
    return os.getenv("AUDIOSENSE_AUTH_DISABLED", "").strip().lower() in {
        "1", "true", "yes", "on",
    }


def get_platform(
    request: Request,
    project_id: Optional[str] = Query(None, include_in_schema=False),
    x_project_id: Optional[str] = Header(None, alias="X-Project-Id"),
) -> PlatformRepository:
    """Resuelve el repositorio del proyecto autorizado para el usuario actual.

    Solo en el modo heredado sin autenticacion (pruebas/uso offline explicito)
    se conserva el repositorio global. Con autenticacion, cada peticion queda
    ligada a un proyecto concreto mediante autorizacion efectiva y RLS.
    """
    if _auth_disabled():
        global _repository
        with _repository_lock:
            if _repository is None:
                _repository = PlatformRepository.configured()
            return _repository
    user = getattr(request.state, "user", None)
    if not user or user.get("user_id") is None:
        raise HTTPException(status_code=401, detail="No autenticado")
    uid = int(user["user_id"])
    engine = get_engine_for_user(uid)
    requested = (x_project_id or project_id or "").strip()
    if not requested:
        requested = project_service.resolve_active_project(engine, user) or ""
    if not requested:
        raise HTTPException(
            status_code=400,
            detail="Seleccione o active un proyecto antes de consultar la plataforma.",
        )
    write = request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}
    try:
        with engine.connect() as conn:
            project_service.require_project_access(
                conn, user, requested, write=write
            )
    except project_service.ProjectNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except project_service.ProjectForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return PlatformRepository.for_project(requested, user_id=uid)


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
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    author: str = Field(min_length=1, max_length=120)
    asset_ids: List[str] = Field(min_length=1)
    from_ts: Optional[str] = None
    to_ts: Optional[str] = None
    conditions: Optional[List[str]] = None
    metrics: Optional[List[str]] = None

    @field_validator("asset_ids", "conditions", "metrics", mode="after")
    @classmethod
    def check_text_items(cls, value):
        if value is not None and any(not isinstance(item, str) or not item.strip() for item in value):
            raise ValueError("elementos de lista invalidos")
        return value


class PlanMove(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float
    y: float
    revision: Optional[int] = Field(default=None, ge=1)

    @field_validator("x", "y", mode="before")
    @classmethod
    def check_coordinate(cls, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("coordenada debe ser numerica")
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("coordenada debe ser numerica") from exc
        if not math.isfinite(number):
            raise ValueError("coordenada debe ser finita")
        return number

    @field_validator("revision", mode="before")
    @classmethod
    def check_revision(cls, value):
        if value is None:
            return value
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("revision debe ser entero")
        return value


def get_platform_for_health(
    request: Request,
    project_id: Optional[str] = Query(None, include_in_schema=False),
    x_project_id: Optional[str] = Header(None, alias="X-Project-Id"),
) -> Optional[PlatformRepository]:
    if _auth_disabled():
        return get_platform(request, project_id, x_project_id)
    user = getattr(request.state, "user", None)
    if not user or user.get("user_id") is None:
        raise HTTPException(status_code=401, detail="No autenticado")
    uid = int(user["user_id"])
    engine = get_engine_for_user(uid)
    requested = (x_project_id or project_id or "").strip()
    if not requested:
        requested = project_service.resolve_active_project(engine, user) or ""
    if not requested:
        return None
    try:
        with engine.connect() as conn:
            project_service.require_project_access(conn, user, requested)
    except project_service.ProjectNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except project_service.ProjectForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return PlatformRepository.for_project(requested, user_id=uid)


@router.get("/health")
def platform_health(
    repo: Optional[PlatformRepository] = Depends(get_platform_for_health),
) -> dict:
    if repo is None:
        return {
            "status": "ok",
            "schema_version": "f10.1",
            "repository": {
                "project_id": None,
                "assets": 0,
                "sensors": 0,
                "readings": 0,
                "reports": 0,
                "provenances": [],
                "conditions": [],
                "backend": "postgresql",
            },
            "project_required": True,
            "not_spl": True,
            "not_a_diagnosis": True,
        }
    return {
        "status": "ok",
        "schema_version": "f10.1",
        "repository": repo.summary(),
        "not_spl": True,
        "not_a_diagnosis": True,
    }


@router.get("/catalog")
def catalog(repo: PlatformRepository = Depends(get_platform)) -> dict:
    return repo.catalog()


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
    max_spectrum_bins: Optional[int] = Query(None, ge=16, le=1024),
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
    try:
        reading = repo.get_reading(reading_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="lectura corrupta o invalida") from exc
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
    except (LookupError, ValueError, RuntimeError) as exc:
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
    except (LookupError, ValueError, RuntimeError) as exc:
        raise _error(exc) from exc


@router.get("/reports")
def list_reports(repo: PlatformRepository = Depends(get_platform)) -> dict:
    return {"items": repo.reports()}


@router.get("/reports/{report_id}")
def get_report(report_id: str, repo: PlatformRepository = Depends(get_platform)) -> dict:
    try:
        report = repo.get_report(report_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="informe corrupto o invalido") from exc
    if report is None:
        raise HTTPException(status_code=404, detail="informe no encontrado")
    return report


@router.get("/reports/{report_id}/csv")
def export_csv(report_id: str, repo: PlatformRepository = Depends(get_platform)) -> Response:
    try:
        report = repo.get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="informe no encontrado")
        content = export.report_to_csv(report)
    except HTTPException:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="informe con estructura no exportable") from exc
    return Response(
        content=content,
        media_type=export.CSV_MEDIA_TYPE,
        headers={
            "Content-Disposition": export.content_disposition(
                f"{report_id}.csv"
            )
        },
    )


@router.get("/reports/{report_id}/pdf")
def export_pdf(report_id: str, repo: PlatformRepository = Depends(get_platform)) -> Response:
    try:
        report = repo.get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="informe no encontrado")
        content = export.report_to_pdf(report)
    except HTTPException:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="informe con estructura no exportable") from exc
    return Response(
        content=content,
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
    if repo.project_id != LEGACY_PROJECT_ID and move.revision is None:
        raise HTTPException(
            status_code=400,
            detail="revision requerida para mover activos del proyecto",
        )
    try:
        return plan.move_asset(
            repo, asset_id, move.x, move.y, revision=move.revision
        )
    except ProjectRevisionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (LookupError, ValueError) as exc:
        raise _error(exc) from exc
