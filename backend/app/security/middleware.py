"""Middleware de autenticacion, autorizacion y proteccion CSRF basica."""

from __future__ import annotations

import os
from typing import Iterable

from fastapi import Request
from fastapi.responses import JSONResponse

from app.db import engine
from app.security.service import SESSION_COOKIE, SecurityService

PUBLIC_PATHS = {"/", "/auth/login"}
ADMIN_PREFIXES = ("/auth/users", "/auth/roles", "/auth/audit")
WRITE_PREFIXES = (
    "/analyze",
    "/anomaly/train",
    "/v2/",
    "/v3/platform/reports",
    "/v3/platform/plan",
    "/v3/f09x/devices",
)
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
ROLE_RANK = {"viewer": 1, "operator": 2, "admin": 3}


def _auth_disabled() -> bool:
    return os.getenv("AUDIOSENSE_AUTH_DISABLED", "").strip().lower() in {
        "1", "true", "yes", "on",
    }


def _allowed_origins() -> Iterable[str]:
    default = (
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:3001,http://127.0.0.1:3001"
    )
    return tuple(
        item.strip()
        for item in os.getenv("AUDIOSENSE_CORS_ORIGINS", default).split(",")
        if item.strip()
    )


def _required_role(path: str, method: str) -> int:
    if any(path == prefix or path.startswith(prefix + "/") for prefix in ADMIN_PREFIXES):
        return ROLE_RANK["admin"]
    if method.upper() in UNSAFE_METHODS and any(
        path == prefix or path.startswith(prefix + "/") for prefix in WRITE_PREFIXES
    ):
        return ROLE_RANK["operator"]
    return ROLE_RANK["viewer"]


def install_security_middleware(app) -> None:
    service = SecurityService(engine)

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        if _auth_disabled() or request.method == "OPTIONS":
            return await call_next(request)
        path = request.url.path
        if path in PUBLIC_PATHS:
            return await call_next(request)
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            header = request.headers.get("authorization", "")
            if header.lower().startswith("bearer "):
                token = header[7:].strip()
        context = service.session_context(token)
        if context is None:
            return JSONResponse({"detail": "No autenticado"}, status_code=401)
        request.state.user = context
        required = _required_role(path, request.method)
        if ROLE_RANK.get(context.get("role"), 0) < required:
            try:
                service.audit_event(
                    "AUTHORIZATION_DENIED",
                    actor_user_id=context.get("user_id"),
                    session_id=context.get("session_id"),
                    ip=request.client.host if request.client else None,
                    detail={"path": path, "method": request.method, "role": context.get("role")},
                )
            except Exception:
                pass
            return JSONResponse({"detail": "No autorizado"}, status_code=403)
        if request.method in UNSAFE_METHODS and request.cookies.get(SESSION_COOKIE):
            origin = request.headers.get("origin")
            if origin and origin not in _allowed_origins():
                return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
        return await call_next(request)
