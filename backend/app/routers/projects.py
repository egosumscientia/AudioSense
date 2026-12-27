"""API de proyectos AudioSense Industrial y formato nativo .aus."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.industrial.repository import get_engine_for_user
from app.projects import aus, service

router = APIRouter(prefix="/v3/projects", tags=["Projects"])


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    company: str = Field(default="", max_length=200)
    plant: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=4000)
    environment: str = Field(default="experimental")
    capture_scope: Optional[dict] = None
    assets: Optional[List[dict]] = None
    sensors: Optional[List[dict]] = None


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    company: Optional[str] = Field(default=None, max_length=200)
    plant: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=4000)
    environment: Optional[str] = None
    capture_scope: Optional[dict] = None
    assets: Optional[List[dict]] = None
    sensors: Optional[List[dict]] = None
    revision: Optional[int] = Field(default=None, ge=1)


class DuplicateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)


class MemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(ge=1)
    role: str


class LegacyAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(ge=1)
    role: str = Field(default="admin", pattern="^(viewer|operator|admin)$")


def _user(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if not user or user.get("user_id") is None:
        raise HTTPException(status_code=401, detail="No autenticado")
    return user


def _engine(request: Request):
    user = _user(request)
    return get_engine_for_user(int(user["user_id"]))


def _call(fn):
    try:
        return fn()
    except service.ProjectNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except service.ProjectForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except service.ProjectConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (service.ProjectValidationError, aus.AusFormatError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_projects(request: Request, engine=Depends(_engine)):
    user = _user(request)
    return _call(lambda: service.list_projects(engine, user))


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, request: Request, engine=Depends(_engine)):
    user = _user(request)
    return _call(lambda: service.create_project(engine, user, payload.model_dump()))


@router.post("/import", status_code=201)
async def import_project(
    request: Request,
    file: UploadFile = File(...),
    engine=Depends(_engine),
):
    user = _user(request)
    try:
        await run_in_threadpool(file.file.seek, 0)
        result = await run_in_threadpool(
            aus.import_project_aus, engine, user, file.file
        )
        return result
    except service.ProjectForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (service.ProjectValidationError, aus.AusFormatError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await file.close()


@router.post("/deactivate")
def deactivate_project(request: Request, engine=Depends(_engine)):
    user = _user(request)
    return _call(lambda: service.deactivate_project(engine, user))


@router.post("/legacy/assign")
def assign_legacy_project(
    payload: LegacyAssignRequest, request: Request, engine=Depends(_engine)
):
    user = _user(request)
    ip = request.client.host if request.client else None
    return _call(
        lambda: service.assign_legacy_project(
            engine, user, payload.user_id, payload.role, ip=ip
        )
    )


@router.get("/{project_id}")
def get_project(project_id: str, request: Request, engine=Depends(_engine)):
    user = _user(request)
    return _call(lambda: service.get_project(engine, user, project_id))


@router.patch("/{project_id}")
def update_project(
    project_id: str, payload: ProjectUpdate, request: Request, engine=Depends(_engine)
):
    user = _user(request)
    values = payload.model_dump(exclude_unset=True)
    return _call(lambda: service.update_project(engine, user, project_id, values))


@router.delete("/{project_id}")
def delete_project(
    project_id: str,
    request: Request,
    confirm: bool = Query(default=False),
    engine=Depends(_engine),
):
    user = _user(request)
    return _call(lambda: service.delete_project(engine, user, project_id, confirm=confirm))


@router.post("/{project_id}/duplicate", status_code=201)
def duplicate_project(
    project_id: str,
    request: Request,
    payload: Optional[DuplicateRequest] = None,
    engine=Depends(_engine),
):
    user = _user(request)
    data = payload.model_dump() if payload else {}
    return _call(lambda: service.duplicate_project(engine, user, project_id, data))


@router.post("/{project_id}/activate")
def activate_project(project_id: str, request: Request, engine=Depends(_engine)):
    user = _user(request)
    return _call(lambda: service.activate_project(engine, user, project_id))


def _stream_file(fileobj):
    try:
        while True:
            chunk = fileobj.read(65536)
            if not chunk:
                break
            yield chunk
    finally:
        fileobj.close()


@router.get("/{project_id}/export.aus")
def export_project(project_id: str, request: Request, engine=Depends(_engine)):
    user = _user(request)
    temp = _call(lambda: aus.export_project_aus(engine, user, project_id))
    filename = f"{project_id}.aus"
    return StreamingResponse(
        _stream_file(temp),
        media_type=aus.MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{project_id}/members")
def list_members(project_id: str, request: Request, engine=Depends(_engine)):
    user = _user(request)
    return _call(lambda: service.list_members(engine, user, project_id))


@router.post("/{project_id}/members")
def set_member(
    project_id: str, payload: MemberRequest, request: Request, engine=Depends(_engine)
):
    user = _user(request)
    return _call(
        lambda: service.set_member(engine, user, project_id, payload.user_id, payload.role)
    )


@router.delete("/{project_id}/members/{user_id}")
def remove_member(
    project_id: str, user_id: int, request: Request, engine=Depends(_engine)
):
    user = _user(request)
    return _call(lambda: service.remove_member(engine, user, project_id, user_id))
