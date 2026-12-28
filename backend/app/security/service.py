"""Servicio de seguridad con persistencia PostgreSQL.

Argon2id para contrasenas; SHA-256 para hashes de tokens de sesion y cadena de
auditoria. Las sesiones, revocaciones, bloqueos y auditoria se persisten en
tablas; no se guardan tokens ni contrasenas en claro.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.security.models import (
    auth_audit,
    auth_audit_head,
    auth_permissions,
    auth_role_permissions,
    auth_roles,
    auth_sessions,
    auth_users,
)

SESSION_COOKIE = "audiosense_session"
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
MIN_PASSWORD_LENGTH = 12
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,64}$")
ARGON2 = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

ROLE_PERMISSIONS = {
    "viewer": ("read",),
    "operator": ("read", "write"),
    "admin": ("read", "write", "admin"),
}
PERMISSION_DESCRIPTIONS = {
    "read": "Consultar datos y estado",
    "write": "Crear informes, analizar y operar configuracion no administrativa",
    "admin": "Administrar usuarios, roles y auditoria",
}


class SecurityValidationError(ValueError):
    """Entrada de seguridad invalida."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return _as_utc(value).isoformat()


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _session_ttl_minutes() -> int:
    return max(1, int(os.getenv("AUDIOSENSE_SESSION_TTL_MINUTES", "480")))


def _session_idle_minutes() -> int:
    return max(1, int(os.getenv("AUDIOSENSE_SESSION_IDLE_MINUTES", "30")))


class SecurityService:
    def __init__(self, engine):
        self.engine = engine

    # ------------------------------------------------------------- roles
    def ensure_seed_roles(self) -> None:
        with Session(self.engine) as session, session.begin():
            permission_ids: Dict[str, int] = {}
            for name, description in PERMISSION_DESCRIPTIONS.items():
                row = session.execute(
                    select(auth_permissions.c.id).where(auth_permissions.c.name == name)
                ).first()
                if row:
                    permission_ids[name] = int(row[0])
                else:
                    result = session.execute(
                        insert(auth_permissions).values(name=name, description=description)
                    )
                    permission_ids[name] = int(result.inserted_primary_key[0])
            role_ids: Dict[str, int] = {}
            for role_name, permissions in ROLE_PERMISSIONS.items():
                row = session.execute(
                    select(auth_roles.c.id).where(auth_roles.c.name == role_name)
                ).first()
                if row:
                    role_ids[role_name] = int(row[0])
                else:
                    result = session.execute(
                        insert(auth_roles).values(
                            name=role_name, description=f"Rol {role_name}"
                        )
                    )
                    role_ids[role_name] = int(result.inserted_primary_key[0])
                for permission in permissions:
                    exists = session.execute(
                        select(auth_role_permissions.c.role_id).where(
                            auth_role_permissions.c.role_id == role_ids[role_name],
                            auth_role_permissions.c.permission_id == permission_ids[permission],
                        )
                    ).first()
                    if not exists:
                        session.execute(
                            insert(auth_role_permissions).values(
                                role_id=role_ids[role_name],
                                permission_id=permission_ids[permission],
                            )
                        )
            head = session.execute(
                select(auth_audit_head.c.id).where(auth_audit_head.c.id == 1)
            ).first()
            if not head:
                session.execute(
                    insert(auth_audit_head).values(id=1, last_hash=None)
                )

    # ------------------------------------------------------------- audit
    def append_audit(
        self,
        session: Session,
        event: str,
        *,
        actor_user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        ip: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        head = session.execute(
            select(auth_audit_head.c.last_hash)
            .where(auth_audit_head.c.id == 1)
            .with_for_update()
        ).first()
        if head is None:
            session.execute(insert(auth_audit_head).values(id=1, last_hash=None))
            previous = None
        else:
            previous = head[0]
        created_at = _now()
        payload = {
            "event": str(event),
            "actor_user_id": actor_user_id,
            "session_id": session_id,
            "ip": ip,
            "detail": detail or {},
            "created_at": _iso(created_at),
        }
        digest = hashlib.sha256(
            (previous or "").encode("utf-8") + _canonical(payload)
        ).hexdigest()
        session.execute(
            insert(auth_audit).values(
                event=payload["event"],
                actor_user_id=actor_user_id,
                session_id=session_id,
                ip=ip,
                detail=payload["detail"],
                prev_hash=previous,
                hash=digest,
                created_at=created_at,
            )
        )
        session.execute(
            update(auth_audit_head)
            .where(auth_audit_head.c.id == 1)
            .values(last_hash=digest)
        )
        return {"event": event, "hash": digest, "prev_hash": previous}

    def audit_event(self, event: str, **kwargs: Any) -> None:
        with Session(self.engine) as session, session.begin():
            self.append_audit(session, event, **kwargs)

    def verify_audit_chain(self) -> Tuple[bool, Optional[int]]:
        with Session(self.engine) as session:
            rows = session.execute(
                select(auth_audit).order_by(auth_audit.c.id.asc())
            ).mappings().all()
        previous = None
        for row in rows:
            created_at = _as_utc(row["created_at"])
            payload = {
                "event": row["event"],
                "actor_user_id": row["actor_user_id"],
                "session_id": row["session_id"],
                "ip": row["ip"],
                "detail": row["detail"] or {},
                "created_at": _iso(created_at),
            }
            expected = hashlib.sha256(
                (previous or "").encode("utf-8") + _canonical(payload)
            ).hexdigest()
            if row["prev_hash"] != previous or row["hash"] != expected:
                return False, int(row["id"])
            previous = row["hash"]
        return True, None

    # ------------------------------------------------------------- users
    def create_user(
        self, username: str, password: str, role_name: str = "viewer"
    ) -> Dict[str, Any]:
        username = str(username).strip()
        if not USERNAME_PATTERN.match(username):
            raise SecurityValidationError("username invalido")
        if len(str(password)) < MIN_PASSWORD_LENGTH or str(password) == username:
            raise SecurityValidationError(
                f"password debe tener >= {MIN_PASSWORD_LENGTH} caracteres y no ser igual al usuario"
            )
        self.ensure_seed_roles()
        try:
            with Session(self.engine) as session, session.begin():
                role = session.execute(
                    select(auth_roles.c.id).where(auth_roles.c.name == role_name)
                ).first()
                if role is None:
                    raise SecurityValidationError(f"rol desconocido: {role_name}")
                result = session.execute(
                    insert(auth_users).values(
                        username=username,
                        password_hash=ARGON2.hash(str(password)),
                        role_id=int(role[0]),
                        is_active=True,
                        failed_attempts=0,
                    )
                )
                user_id = int(result.inserted_primary_key[0])
                self.append_audit(
                    session, "USER_CREATED", actor_user_id=user_id,
                    detail={"username": username, "role": role_name},
                )
        except IntegrityError as exc:
            raise SecurityValidationError("username ya existe") from exc
        except SecurityValidationError:
            raise
        return {"id": user_id, "username": username, "role": role_name}

    def _user_context(self, session: Session, user_row) -> Dict[str, Any]:
        role = session.execute(
            select(auth_roles.c.name).where(auth_roles.c.id == user_row["role_id"])
        ).first()
        permissions = session.execute(
            select(auth_permissions.c.name)
            .select_from(
                auth_role_permissions.join(
                    auth_permissions,
                    auth_role_permissions.c.permission_id == auth_permissions.c.id,
                )
            )
            .where(auth_role_permissions.c.role_id == user_row["role_id"])
        ).scalars().all()
        return {
            "user_id": int(user_row["id"]),
            "username": user_row["username"],
            "role": role[0] if role else "unknown",
            "permissions": sorted(permissions),
        }

    def authenticate(
        self, username: str, password: str, *, ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Optional[Tuple[str, Dict[str, Any]]]:
        now = _now()
        with Session(self.engine) as session, session.begin():
            user = session.execute(
                select(auth_users).where(auth_users.c.username == str(username).strip())
            ).mappings().first()
            if user is None:
                self.append_audit(session, "LOGIN_FAILED", ip=ip,
                                  detail={"username": str(username)})
                return None
            locked_until = _as_utc(user["locked_until"])
            if locked_until is not None and locked_until > now:
                self.append_audit(session, "LOGIN_LOCKED", actor_user_id=int(user["id"]), ip=ip)
                return None
            if not bool(user["is_active"]):
                self.append_audit(session, "LOGIN_DISABLED", actor_user_id=int(user["id"]), ip=ip)
                return None
            try:
                ARGON2.verify(user["password_hash"], str(password))
            except (VerifyMismatchError, InvalidHashError):
                failed = int(user["failed_attempts"]) + 1
                locked = now + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED_ATTEMPTS else None
                session.execute(
                    update(auth_users).where(auth_users.c.id == user["id"]).values(
                        failed_attempts=failed, locked_until=locked, updated_at=now
                    )
                )
                self.append_audit(
                    session, "LOGIN_FAILED", actor_user_id=int(user["id"]), ip=ip,
                    detail={"failed_attempts": failed, "locked": locked is not None},
                )
                return None
            session.execute(
                update(auth_users).where(auth_users.c.id == user["id"]).values(
                    failed_attempts=0, locked_until=None, last_login_at=now, updated_at=now
                )
            )
            token = secrets.token_urlsafe(32)
            session_id = str(uuid.uuid4())
            expires = now + timedelta(minutes=_session_ttl_minutes())
            session.execute(
                insert(auth_sessions).values(
                    id=session_id, user_id=int(user["id"]), token_hash=hash_token(token),
                    created_at=now, expires_at=expires, last_seen_at=now,
                    ip=ip, user_agent=(str(user_agent)[:255] if user_agent else None),
                )
            )
            context = self._user_context(session, user)
            self.append_audit(
                session, "LOGIN_SUCCESS", actor_user_id=int(user["id"]),
                session_id=session_id, ip=ip,
            )
            return token, context

    def session_context(self, token: Optional[str]) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        now = _now()
        with Session(self.engine) as session, session.begin():
            row = session.execute(
                select(auth_sessions, auth_users)
                .join(auth_users, auth_sessions.c.user_id == auth_users.c.id)
                .where(auth_sessions.c.token_hash == hash_token(token))
            ).mappings().first()
            if row is None:
                return None
            session_id = row["id"] if "id" in row else None
            # Columnas con el mismo nombre se desambiguan por posicion.
            session_row = {
                "id": row["id"],
                "user_id": row["user_id"],
                "expires_at": row["expires_at"],
                "revoked_at": row["revoked_at"],
                "last_seen_at": row["last_seen_at"],
            }
            user_row = {
                "id": row["user_id"],
                "username": row["username"],
                "role_id": row["role_id"],
                "is_active": row["is_active"],
            }
            expires = _as_utc(session_row["expires_at"])
            revoked = _as_utc(session_row["revoked_at"])
            last_seen = _as_utc(session_row["last_seen_at"])
            if revoked is not None or expires <= now:
                session.execute(
                    update(auth_sessions).where(auth_sessions.c.id == session_row["id"]).values(revoked_at=now)
                )
                self.append_audit(session, "SESSION_EXPIRED", actor_user_id=int(user_row["id"]),
                                  session_id=session_row["id"])
                return None
            if last_seen + timedelta(minutes=_session_idle_minutes()) <= now:
                session.execute(
                    update(auth_sessions).where(auth_sessions.c.id == session_row["id"]).values(revoked_at=now)
                )
                self.append_audit(session, "SESSION_IDLE_EXPIRED", actor_user_id=int(user_row["id"]),
                                  session_id=session_row["id"])
                return None
            if not bool(user_row["is_active"]):
                session.execute(
                    update(auth_sessions).where(auth_sessions.c.id == session_row["id"]).values(revoked_at=now)
                )
                self.append_audit(session, "SESSION_DISABLED", actor_user_id=int(user_row["id"]),
                                  session_id=session_row["id"])
                return None
            session.execute(
                update(auth_sessions).where(auth_sessions.c.id == session_row["id"]).values(last_seen_at=now)
            )
            context = self._user_context(session, user_row)
            context["session_id"] = session_row["id"]
            return context

    def logout(self, token: Optional[str], *, ip: Optional[str] = None) -> bool:
        if not token:
            return False
        now = _now()
        with Session(self.engine) as session, session.begin():
            row = session.execute(
                select(auth_sessions).where(auth_sessions.c.token_hash == hash_token(token))
            ).mappings().first()
            if row is None:
                return False
            if row["revoked_at"] is None:
                session.execute(
                    update(auth_sessions).where(auth_sessions.c.id == row["id"]).values(revoked_at=now)
                )
                self.append_audit(session, "LOGOUT", actor_user_id=int(row["user_id"]),
                                  session_id=row["id"], ip=ip)
            return True

    def change_password(self, user_id: int, new_password: str) -> None:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or not 1 <= user_id <= 2**31 - 1:
            raise SecurityValidationError("usuario no encontrado")
        if len(str(new_password)) < MIN_PASSWORD_LENGTH:
            raise SecurityValidationError("password demasiado corto")
        with Session(self.engine) as session, session.begin():
            row = session.execute(
                select(auth_users.c.id).where(auth_users.c.id == int(user_id))
            ).first()
            if row is None:
                raise SecurityValidationError("usuario no encontrado")
            session.execute(
                update(auth_users).where(auth_users.c.id == int(user_id)).values(
                    password_hash=ARGON2.hash(str(new_password)), updated_at=_now()
                )
            )
            session.execute(
                update(auth_sessions)
                .where(auth_sessions.c.user_id == int(user_id), auth_sessions.c.revoked_at.is_(None))
                .values(revoked_at=_now())
            )
            self.append_audit(session, "PASSWORD_CHANGED", actor_user_id=int(user_id))

    def update_user(
        self, user_id: int, *, role_name: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or not 1 <= user_id <= 2**31 - 1:
            raise SecurityValidationError("usuario no encontrado")
        with Session(self.engine) as session, session.begin():
            user = session.execute(
                select(auth_users).where(auth_users.c.id == int(user_id))
            ).mappings().first()
            if user is None:
                raise SecurityValidationError("usuario no encontrado")
            values = {"updated_at": _now()}
            if role_name is not None:
                role = session.execute(
                    select(auth_roles.c.id).where(auth_roles.c.name == role_name)
                ).first()
                if role is None:
                    raise SecurityValidationError(f"rol desconocido: {role_name}")
                values["role_id"] = int(role[0])
            if is_active is not None:
                values["is_active"] = bool(is_active)
                if not is_active:
                    session.execute(
                        update(auth_sessions).where(
                            auth_sessions.c.user_id == int(user_id),
                            auth_sessions.c.revoked_at.is_(None),
                        ).values(revoked_at=_now())
                    )
            session.execute(update(auth_users).where(auth_users.c.id == int(user_id)).values(**values))
            self.append_audit(session, "USER_UPDATED", actor_user_id=int(user_id),
                              detail={"role": role_name, "is_active": is_active})
        return {"id": int(user_id), "role": role_name, "is_active": is_active}

    def list_users(self) -> List[Dict[str, Any]]:
        with Session(self.engine) as session:
            rows = session.execute(
                select(auth_users, auth_roles.c.name)
                .join(auth_roles, auth_users.c.role_id == auth_roles.c.id)
                .order_by(auth_users.c.username)
            ).mappings().all()
        return [
            {
                "id": int(row["id"]),
                "username": row["username"],
                "role": row["name"],
                "is_active": bool(row["is_active"]),
                "failed_attempts": int(row["failed_attempts"]),
                "locked_until": _iso(row["locked_until"]) if row["locked_until"] else None,
            }
            for row in rows
        ]

    def list_audit(self, limit: int = 100) -> List[Dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with Session(self.engine) as session:
            rows = session.execute(
                select(auth_audit).order_by(auth_audit.c.id.desc()).limit(limit)
            ).mappings().all()
        return [dict(row) for row in rows]

    def bootstrap_admin(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        self.ensure_seed_roles()
        with Session(self.engine) as session:
            exists = session.execute(
                select(auth_users.c.id).where(auth_users.c.username == str(username).strip())
            ).first()
        if exists:
            return None
        return self.create_user(username, password, "admin")
