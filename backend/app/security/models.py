"""Persistencia de autenticacion, autorizacion, sesiones y auditoria.

Las tablas usan la metadata de ``app.db.Base`` para que ``create_all`` las
incluya en pruebas SQLite. PostgreSQL se migra con Alembic en
``backend/migrations``. No se almacenan contrasenas ni tokens en claro.
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    text,
)

from app.db import Base

auth_roles = Table(
    "auth_roles",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(32), nullable=False, unique=True),
    Column("description", String(200), nullable=False, server_default=text("''")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
)

auth_permissions = Table(
    "auth_permissions",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(64), nullable=False, unique=True),
    Column("description", String(200), nullable=False, server_default=text("''")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
)

auth_role_permissions = Table(
    "auth_role_permissions",
    Base.metadata,
    Column("role_id", Integer, ForeignKey("auth_roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", Integer, ForeignKey("auth_permissions.id", ondelete="CASCADE"), primary_key=True),
)

auth_users = Table(
    "auth_users",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String(64), nullable=False, unique=True),
    Column("password_hash", String(255), nullable=False),
    Column("role_id", Integer, ForeignKey("auth_roles.id", ondelete="RESTRICT"), nullable=False),
    Column("is_active", Boolean, nullable=False, server_default=text("true")),
    Column("failed_attempts", Integer, nullable=False, server_default=text("0")),
    Column("locked_until", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    Column("last_login_at", DateTime(timezone=True), nullable=True),
    CheckConstraint("failed_attempts >= 0", name="ck_auth_users_failed_attempts"),
    CheckConstraint("password_hash LIKE '$argon2id$%'", name="ck_auth_users_argon2id"),
)

auth_sessions = Table(
    "auth_sessions",
    Base.metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", Integer, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    Column("ip", String(64), nullable=True),
    Column("user_agent", String(255), nullable=True),
    CheckConstraint("length(token_hash) = 64", name="ck_auth_sessions_token_hash_len"),
    CheckConstraint("expires_at > created_at", name="ck_auth_sessions_expiry"),
    Index("ix_auth_sessions_user", "user_id"),
    Index("ix_auth_sessions_expiry", "expires_at"),
)

auth_audit_head = Table(
    "auth_audit_head",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("last_hash", String(64), nullable=True),
    CheckConstraint("id = 1", name="ck_auth_audit_head_singleton"),
)

auth_audit = Table(
    "auth_audit",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("event", String(64), nullable=False),
    Column("actor_user_id", Integer, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
    Column("session_id", String(36), ForeignKey("auth_sessions.id", ondelete="SET NULL"), nullable=True),
    Column("ip", String(64), nullable=True),
    Column("detail", JSON, nullable=False),
    Column("prev_hash", String(64), nullable=True),
    Column("hash", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    CheckConstraint("length(hash) = 64", name="ck_auth_audit_hash_len"),
    CheckConstraint("prev_hash IS NULL OR length(prev_hash) = 64", name="ck_auth_audit_prev_hash_len"),
    Index("ix_auth_audit_created", "created_at"),
    Index("ix_auth_audit_event", "event"),
)
