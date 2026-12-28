"""Endpoints de autenticacion, sesiones, usuarios y auditoria."""

from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.db import engine
from app.security.service import (
    SESSION_COOKIE,
    SecurityService,
    SecurityValidationError,
    _session_ttl_minutes,
)

router = APIRouter(prefix="/auth", tags=["Security"])


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(default="viewer", pattern="^(viewer|operator|admin)$")


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Optional[str] = Field(default=None, pattern="^(viewer|operator|admin)$")
    is_active: Optional[bool] = Field(default=None, strict=True)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=12, max_length=256)


def _service() -> SecurityService:
    return SecurityService(engine)


def _token(request: Request) -> Optional[str]:
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return cookie
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def _cookie_secure(request: Request) -> bool:
    if os.getenv("AUDIOSENSE_TLS_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    return request.url.scheme == "https"


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=_session_ttl_minutes() * 60,
        httponly=True,
        secure=_cookie_secure(request),
        samesite="strict",
        path="/",
    )


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response):
    result = _service().authenticate(
        payload.username, payload.password,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    if result is None:
        raise HTTPException(status_code=401, detail="Credenciales invalidas o cuenta bloqueada")
    token, context = result
    _set_session_cookie(response, request, token)
    return {"user": context, "expires_in": _session_ttl_minutes() * 60}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = _token(request)
    _service().logout(token, ip=request.client.host if request.client else None)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "ok"}


@router.get("/me")
def me(request: Request):
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="No autenticado")
    return {"user": user}


@router.get("/users")
def list_users():
    return {"users": _service().list_users()}


@router.post("/users", status_code=201)
def create_user(payload: UserCreate):
    try:
        return _service().create_user(payload.username, payload.password, payload.role)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/users/{user_id}")
def update_user(user_id: int, payload: UserUpdate):
    try:
        return _service().update_user(user_id, role_name=payload.role, is_active=payload.is_active)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/users/{user_id}/password")
def change_password(user_id: int, payload: PasswordChange):
    try:
        _service().change_password(user_id, payload.password)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok"}


@router.get("/audit")
def audit(limit: int = 100):
    return {"events": _service().list_audit(limit=limit)}
