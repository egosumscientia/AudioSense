"""F15: persistencia PostgreSQL de autenticacion, autorizacion y auditoria.

Requiere F15_TEST_POSTGRES_URL y, para las pruebas de API, DATABASE_URL
apuntando a la misma base PostgreSQL. No usa SQLite ni sesiones en memoria.
"""

from __future__ import annotations

import hashlib
import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db import engine as app_engine
from app.security.service import SecurityService, hash_token

PG_URL = os.getenv("F15_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="F15_TEST_POSTGRES_URL no configurada")


@pytest.fixture(scope="module")
def pg_engine():
    eng = create_engine(PG_URL, pool_pre_ping=True)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", PG_URL)
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean(pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE auth_audit, auth_sessions, auth_users, "
            "auth_role_permissions, auth_roles, auth_permissions, auth_audit_head "
            "RESTART IDENTITY CASCADE"
        ))
    SecurityService(pg_engine).ensure_seed_roles()
    yield


def svc(pg_engine):
    return SecurityService(pg_engine)


def test_migrations_schema_constraints_and_indexes(pg_engine):
    inspector = inspect(pg_engine)
    tables = set(inspector.get_table_names())
    assert {"auth_users", "auth_roles", "auth_permissions", "auth_role_permissions",
            "auth_sessions", "auth_audit", "auth_audit_head", "alembic_version"} <= tables
    indexes = {item["name"] for item in inspector.get_indexes("auth_sessions")}
    assert {"ix_auth_sessions_user", "ix_auth_sessions_expiry"} <= indexes
    audit_indexes = {item["name"] for item in inspector.get_indexes("auth_audit")}
    assert {"ix_auth_audit_created", "ix_auth_audit_event"} <= audit_indexes
    with pg_engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0002_seed_security"


def test_argon2id_and_session_token_hash_only(pg_engine):
    service = svc(pg_engine)
    service.create_user("alice", "CorrectHorseBattery1", "operator")
    with pg_engine.connect() as conn:
        row = conn.execute(text("SELECT password_hash FROM auth_users WHERE username='alice'")).one()
    assert row[0].startswith("$argon2id$")
    assert "CorrectHorseBattery1" not in row[0]
    result = service.authenticate("alice", "CorrectHorseBattery1", ip="127.0.0.1")
    assert result is not None
    token, context = result
    assert context["role"] == "operator"
    with pg_engine.connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM auth_sessions")).scalar()
    assert stored == hash_token(token)
    assert stored != token
    assert len(stored) == 64
    reopened = SecurityService(create_engine(PG_URL))
    assert reopened.session_context(token) is not None


def test_lock_persists_and_blocks_correct_password(pg_engine):
    service = svc(pg_engine)
    service.create_user("bob", "CorrectHorseBattery2", "viewer")
    for _ in range(5):
        assert service.authenticate("bob", "incorrecta") is None
    with pg_engine.connect() as conn:
        row = conn.execute(text(
            "SELECT failed_attempts, locked_until FROM auth_users WHERE username='bob'"
        )).one()
    assert row[0] == 5
    assert row[1] is not None
    reopened = SecurityService(create_engine(PG_URL))
    assert reopened.authenticate("bob", "CorrectHorseBattery2") is None
    with pg_engine.connect() as conn:
        events = conn.execute(text("SELECT event FROM auth_audit ORDER BY id")).scalars().all()
    assert "LOGIN_FAILED" in events


def test_logout_revocation_persists(pg_engine):
    service = svc(pg_engine)
    service.create_user("carol", "CorrectHorseBattery3", "viewer")
    token, _ = service.authenticate("carol", "CorrectHorseBattery3")
    assert service.session_context(token) is not None
    assert service.logout(token) is True
    with pg_engine.connect() as conn:
        revoked = conn.execute(text("SELECT revoked_at FROM auth_sessions")).scalar()
    assert revoked is not None
    assert SecurityService(create_engine(PG_URL)).session_context(token) is None


def test_audit_chain_and_tamper_detection(pg_engine):
    service = svc(pg_engine)
    service.create_user("dave", "CorrectHorseBattery4", "viewer")
    service.authenticate("dave", "CorrectHorseBattery4")
    assert service.verify_audit_chain() == (True, None)
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE auth_audit SET detail = CAST(:detail AS json) "
                "WHERE id = (SELECT MAX(id) FROM auth_audit)"
            ),
            {"detail": '{"tampered": true}'},
        )
    ok, bad_id = service.verify_audit_chain()
    assert ok is False and bad_id is not None


def test_integrity_constraints(pg_engine):
    service = svc(pg_engine)
    service.create_user("erin", "CorrectHorseBattery5", "viewer")
    with pytest.raises(Exception):
        service.create_user("erin", "CorrectHorseBattery5", "viewer")
    with pytest.raises(Exception):
        service.create_user("frank", "CorrectHorseBattery6", "unknown")
    with pytest.raises(IntegrityError):
        with pg_engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO auth_users (username,password_hash,role_id) "
                "VALUES ('plain', 'texto-plano', 1)"
            ))
    with pytest.raises(IntegrityError):
        with pg_engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO auth_users (username,password_hash,role_id) "
                "VALUES ('nofk', '$argon2id$v=19$m=65536,t=3,p=4$abc$def', 999)"
            ))
    with pg_engine.connect() as conn:
        user_id = conn.execute(text("SELECT id FROM auth_users WHERE username='erin'")).scalar()
    with pytest.raises(IntegrityError):
        with pg_engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO auth_sessions (id,user_id,token_hash,expires_at) "
                "VALUES ('x', :uid, 'short', now() + interval '1 hour')"
            ), {"uid": user_id})


def test_users_roles_permissions_survive_restart(pg_engine):
    service = svc(pg_engine)
    service.create_user("grace", "CorrectHorseBattery7", "admin")
    reopened = SecurityService(create_engine(PG_URL))
    users = reopened.list_users()
    assert any(item["username"] == "grace" and item["role"] == "admin" for item in users)
    token, context = reopened.authenticate("grace", "CorrectHorseBattery7")
    assert set(context["permissions"]) == {"read", "write", "admin"}


# --------------------------------------------------------------- API tests
def _api_ready():
    return PG_URL and app_engine.url.get_backend_name() == "postgresql"


@pytest.mark.skipif(not _api_ready(), reason="DATABASE_URL debe apuntar a PostgreSQL")
def test_api_login_logout_and_authorization(pg_engine):
    os.environ["AUDIOSENSE_AUTH_DISABLED"] = "0"
    service = svc(pg_engine)
    service.create_user("admin-api", "CorrectHorseBattery8", "admin")
    service.create_user("viewer-api", "CorrectHorseBattery9", "viewer")
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        assert client.get("/v3/platform/health").status_code == 401
        assert client.post("/auth/login", json={
            "username": "admin-api", "password": "incorrecta"
        }).status_code == 401
        login = client.post("/auth/login", json={
            "username": "admin-api", "password": "CorrectHorseBattery8"
        })
        assert login.status_code == 200
        assert client.get("/v3/platform/health").status_code == 200
        me = client.get("/auth/me")
        assert me.status_code == 200 and me.json()["user"]["role"] == "admin"
        created = client.post("/auth/users", json={
            "username": "operator-api", "password": "CorrectHorseBattery10",
            "role": "operator",
        })
        assert created.status_code == 201
        assert client.get("/auth/audit").status_code == 200
        assert client.post("/auth/logout").status_code == 200
        assert client.get("/v3/platform/health").status_code == 401

    with TestClient(app) as client:
        assert client.post("/auth/login", json={
            "username": "viewer-api", "password": "CorrectHorseBattery9"
        }).status_code == 200
        response = client.post("/v3/platform/reports", json={
            "title": "x", "author": "y", "asset_ids": ["fan-01"]
        })
        assert response.status_code == 403
        assert client.get("/auth/me").status_code == 200
