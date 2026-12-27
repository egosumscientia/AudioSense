"""AS-UX-02 sobre PostgreSQL real: migracion, RLS, concurrencia y recuperacion."""
from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.industrial import dashboard, reports
from app.industrial import repository as repo_mod
from app.industrial.repository import (
    PlatformRepository,
    ensure_legacy_project_row,
    get_engine_for_user,
)
from app.projects import aus, service
import tests.test_as_ux_02_projects as helpers

PG_URL = os.getenv("F15_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="F15_TEST_POSTGRES_URL no configurada")


def make_user(uid, perms=("read", "write", "admin")):
    return {
        "user_id": uid,
        "username": f"pguser{uid}",
        "role": "admin",
        "permissions": list(perms),
    }


@pytest.fixture(scope="module")
def pg_engine():
    eng = create_engine(PG_URL, pool_pre_ping=True)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", PG_URL)
    os.environ.setdefault("DATABASE_URL", PG_URL)
    # migration env usa DATABASE_URL si está definida; apuntamos a la base de prueba.
    saved = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = PG_URL
    try:
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
    finally:
        if saved is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = saved
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_f10(pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE f10_capture, f10_reports, f10_readings, f10_sensors, "
            "f10_assets, f10_active_projects, f10_project_members, f10_projects CASCADE"
        ))
        ensure_legacy_project_row(conn)
    yield


def reset_engine_cache():
    with repo_mod._ENGINE_CACHE_LOCK:
        for engine in repo_mod._ENGINE_CACHE.values():
            engine.dispose()
        repo_mod._ENGINE_CACHE.clear()


def test_esquema_migrado_rls_y_funciones(pg_engine):
    inspector = inspect(pg_engine)
    tables = set(inspector.get_table_names())
    assert {"f10_projects", "f10_project_members", "f10_active_projects",
            "f10_assets", "f10_sensors", "f10_readings", "f10_capture", "f10_reports"} <= tables
    for table in ("f10_assets", "f10_sensors", "f10_readings", "f10_capture", "f10_reports"):
        cols = {c["name"] for c in inspector.get_columns(table)}
        assert "project_id" in cols
        pk = inspector.get_pk_constraint(table)
        assert "project_id" in pk["constrained_columns"]
    with pg_engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        assert version == "0003_projects"
        policies = {
            (row[0], row[1]) for row in conn.execute(text(
                "SELECT tablename, policyname FROM pg_policies WHERE schemaname='public'"
            )).all()
        }
        for table in ("f10_assets", "f10_sensors", "f10_readings", "f10_capture", "f10_reports"):
            assert (table, f"{table}_select") in policies
            assert (table, f"{table}_write") in policies
        assert ("f10_projects", "f10_projects_select") in policies
        assert ("f10_active_projects", "f10_active_projects_own") in policies
        funcs = {
            row[0] for row in conn.execute(text(
                "SELECT proname FROM pg_proc WHERE proname LIKE 'f10_%'"
            )).all()
        }
        assert {"f10_current_user_id", "f10_project_role", "f10_is_member"} <= funcs
        legacy = conn.execute(text(
            "SELECT name, environment FROM f10_projects WHERE project_id='legacy-f10'"
        )).one()
        assert legacy[0] == "Proyecto heredado F10"


def test_creacion_concurrencia_y_persistencia_pg(pg_engine):
    reset_engine_cache()
    engine = get_engine_for_user(1, PG_URL)
    user = make_user(1)
    p = service.create_project(engine, user, {"name": "PG Project", "company": "ACME"})
    pid = p["project_id"]
    service.update_project(engine, user, pid, {
        "revision": 1,
        "assets": [{"asset_id": "fan-01", "name": "Fan", "family": "fan", "zone": "Z",
                    "x": 10, "y": 10, "width": 96, "height": 64}],
        "sensors": [{"sensor_id": "fan-01-mic", "asset_id": "fan-01", "kind": "microphone",
                     "sample_rate_hz": 16000, "channels": 1, "bandwidth_hz": 8000,
                     "calibration_status": "uncalibrated", "provenance": "synthetic"}],
    })
    results = []
    lock = threading.Lock()

    def worker(name):
        eng = get_engine_for_user(1, PG_URL)
        try:
            value = service.update_project(eng, user, pid, {"name": name, "revision": 2})
            with lock:
                results.append(("ok", value["revision"], value["name"]))
        except Exception as exc:  # noqa: BLE001
            with lock:
                results.append(("error", type(exc).__name__))

    threads = [threading.Thread(target=worker, args=(f"Concurrente {i}",)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    successes = [item for item in results if item[0] == "ok"]
    conflicts = [item for item in results if item[0] == "error" and item[1] == "ProjectConflict"]
    assert len(successes) == 1 and len(conflicts) == 1, results
    assert successes[0][1] == 3
    # Recuperacion tras reinicio: se descartan motores y conexiones y se reabre.
    reset_engine_cache()
    reopened = get_engine_for_user(1, PG_URL)
    final = service.get_project(reopened, user, pid)
    assert final["revision"] == 3
    assert final["name"] == successes[0][2]
    assert final["assets"][0]["asset_id"] == "fan-01"


def test_export_import_aus_pg_y_reinicio(pg_engine, tmp_path):
    reset_engine_cache()
    engine = get_engine_for_user(5, PG_URL)
    user = make_user(5)
    p = service.create_project(engine, user, {"name": "PG .aus", "environment": "experimental"})
    pid = p["project_id"]
    service.update_project(engine, user, pid, {
        "assets": [{"asset_id": "fan-01", "name": "Fan", "family": "fan", "zone": "Z",
                    "x": 10, "y": 10, "width": 96, "height": 64}],
        "sensors": [{"sensor_id": "fan-01-mic", "asset_id": "fan-01", "kind": "microphone",
                     "sample_rate_hz": 16000, "channels": 1, "bandwidth_hz": 8000,
                     "calibration_status": "uncalibrated_simulation", "provenance": "synthetic"}],
    })
    rid, sha = helpers.insert_fixture_reading(engine, pid)
    repo = PlatformRepository.for_project(pid, user_id=5, url=PG_URL)
    report = reports.build_report(repo, title="PG R", author="A", asset_ids=["fan-01"], metrics=["rms_dbfs"])
    duplicate = service.duplicate_project(engine, user, pid)
    assert duplicate["project_id"] != pid
    assert duplicate["counts"]["readings"] == 1 and duplicate["counts"]["reports"] == 1
    duplicate_repo = PlatformRepository.for_project(duplicate["project_id"], user_id=5, url=PG_URL)
    assert duplicate_repo.reports()[0]["content_sha256"] == report["content_sha256"]
    temp = aus.export_project_aus(engine, user, pid)
    archive = temp.read()
    temp.close()
    assert len(archive) > 0
    imported = aus.import_project_aus(engine, user, __import__("io").BytesIO(archive))
    new_pid = imported["project_id"]
    assert new_pid != pid and imported["counts"]["readings"] == 1
    reset_engine_cache()
    reopened_engine = get_engine_for_user(5, PG_URL)
    repo2 = PlatformRepository.for_project(new_pid, user_id=5, url=PG_URL)
    assert repo2.get_reading(rid)["signal_sha256"] == sha
    assert repo2.reports()[0]["content_sha256"] == report["content_sha256"]
    dash = dashboard.build_dashboard(repo2)
    assert dash["kpis"]["readings_total"] == 1
    signal = dashboard.build_signal(repo2, asset_id="fan-01", sensor_id="fan-01-mic", reading_id=rid)
    assert signal["signal_sha256"] == sha
    assert service.get_project(reopened_engine, user, new_pid)["counts"]["readings"] == 1


def test_rls_efectiva_con_rol_no_propietario(pg_engine):
    with pg_engine.connect() as conn:
        is_super = conn.execute(text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")).scalar()
        if not is_super:
            pytest.skip("se requiere superusuario para probar RLS con rol no propietario")
    reset_engine_cache()
    engine1 = get_engine_for_user(101, PG_URL)
    engine2 = get_engine_for_user(202, PG_URL)
    u1, u2 = make_user(101), make_user(202)
    p1 = service.create_project(engine1, u1, {"name": "RLS 1"})
    p2 = service.create_project(engine2, u2, {"name": "RLS 2"})
    service.update_project(engine1, u1, p1["project_id"], {
        "assets": [{"asset_id": "fan-01", "name": "Fan", "family": "fan",
                    "zone": "Z", "x": 10, "y": 10, "width": 96, "height": 64}],
    })
    role = f"aus_rls_{uuid.uuid4().hex[:10]}"
    with pg_engine.begin() as conn:
        conn.execute(text(f'CREATE ROLE "{role}" NOLOGIN'))
        conn.execute(text(
            f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{role}"'
        ))
        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{role}"'))
    try:
        with pg_engine.connect() as conn:
            trans = conn.begin()
            conn.execute(text(f'SET LOCAL ROLE "{role}"'))
            conn.execute(text("SELECT set_config('app.user_id', '101', true)"))
            visible = {row[0] for row in conn.execute(text("SELECT project_id FROM f10_projects")).all()}
            assert p1["project_id"] in visible
            assert p2["project_id"] not in visible
            assets = conn.execute(text("SELECT project_id, asset_id FROM f10_assets")).all()
            assert assets == [(p1["project_id"], "fan-01")]
            with pytest.raises(DBAPIError):
                conn.execute(text(
                    "INSERT INTO f10_assets (project_id, asset_id, name, family, zone, x, y, width, height, description) "
                    "VALUES (:pid, 'intruso', 'X', 'f', 'z', 0, 0, 10, 10, '')"
                ), {"pid": p2["project_id"]})
            trans.rollback()
        with pg_engine.connect() as conn:
            conn.execute(text(f'SET ROLE "{role}"'))
            conn.execute(text("SELECT set_config('app.user_id', '202', false)"))
            visible2 = {row[0] for row in conn.execute(text("SELECT project_id FROM f10_projects")).all()}
            assert visible2 == {p2["project_id"]}
            conn.execute(text("RESET ROLE"))
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(f'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM "{role}"'))
            conn.execute(text(f'REVOKE ALL ON SCHEMA public FROM "{role}"'))
            conn.execute(text(f'DROP ROLE IF EXISTS "{role}"'))


def test_migracion_no_destructiva_de_datos_heredados(monkeypatch):
    """Crea una base temporal con el esquema F10 antiguo y migra a head."""
    if not PG_URL:
        pytest.skip("sin PostgreSQL")
    admin = create_engine(PG_URL, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            is_super = conn.execute(text(
                "SELECT rolsuper FROM pg_roles WHERE rolname = current_user"
            )).scalar()
            if not is_super:
                pytest.skip("se requiere superusuario para crear base temporal")
            name = f"aus_mig_{uuid.uuid4().hex[:10]}"
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()
    base_url = make_url(PG_URL)
    temp_url = base_url.set(database=name)
    temp_url_str = temp_url.render_as_string(hide_password=False)
    # URL de socket sin host en caso de conexiones locales.
    temp_engine = create_engine(temp_url_str)
    try:
        with temp_engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE f10_assets (
                    asset_id VARCHAR(64) PRIMARY KEY, name VARCHAR(200) NOT NULL,
                    family VARCHAR(64) NOT NULL, zone VARCHAR(64) NOT NULL,
                    x DOUBLE PRECISION NOT NULL, y DOUBLE PRECISION NOT NULL,
                    width DOUBLE PRECISION NOT NULL, height DOUBLE PRECISION NOT NULL,
                    description TEXT NOT NULL
                );
                CREATE TABLE f10_sensors (
                    sensor_id VARCHAR(96) PRIMARY KEY, asset_id VARCHAR(64) NOT NULL,
                    kind VARCHAR(32) NOT NULL, sample_rate_hz DOUBLE PRECISION NOT NULL,
                    channels INTEGER NOT NULL, bandwidth_hz DOUBLE PRECISION NOT NULL,
                    calibration_status VARCHAR(64) NOT NULL, provenance VARCHAR(16) NOT NULL
                );
                CREATE TABLE f10_readings (
                    reading_id VARCHAR(96) PRIMARY KEY, asset_id VARCHAR(64) NOT NULL,
                    sensor_id VARCHAR(96) NOT NULL, recorded_at VARCHAR(40) NOT NULL,
                    condition VARCHAR(32) NOT NULL, provenance VARCHAR(16) NOT NULL,
                    signal_seed INTEGER NOT NULL, signal_sha256 VARCHAR(64) NOT NULL,
                    indicators TEXT NOT NULL, acquisition_health TEXT NOT NULL,
                    metadata TEXT NOT NULL
                );
                CREATE TABLE f10_reports (
                    report_id VARCHAR(64) PRIMARY KEY,
                    content_sha256 VARCHAR(64) NOT NULL UNIQUE,
                    created_at VARCHAR(40) NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX idx_f10_readings_time ON f10_readings (recorded_at, asset_id, sensor_id);
                CREATE INDEX idx_f10_readings_asset ON f10_readings (asset_id, sensor_id, recorded_at);
                INSERT INTO f10_assets VALUES ('fan-01','Ventilador','fan','Zona A',48,56,96,64,'desc');
                INSERT INTO f10_sensors VALUES ('fan-01-mic','fan-01','microphone',16000,1,8000,'uncalibrated_simulation','synthetic');
                INSERT INTO f10_readings VALUES (
                    'RD-legacy-00','fan-01','fan-01-mic','2026-12-01T00:00:00+00:00','nominal','synthetic',
                    12345,'abc123','{"rms_dbfs":-20.0}','{"status":"online"}','{"scenario_id":"s"}'
                );
            """))
            payload = json.dumps({"report_id": "RPT-LEGACY", "content_sha256": "f" * 64})
            conn.execute(text(
                "INSERT INTO f10_reports VALUES ('RPT-LEGACY', :sha, '2026-12-01T00:00:00+00:00', :payload)"
            ), {"sha": "f" * 64, "payload": payload})
        monkeypatch.setenv("DATABASE_URL", temp_url_str)
        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", temp_url_str)
        command.upgrade(cfg, "head")
        with temp_engine.connect() as conn:
            reading = conn.execute(text(
                "SELECT project_id, reading_id, signal_seed, signal_sha256, indicators, metadata "
                "FROM f10_readings WHERE reading_id='RD-legacy-00'"
            )).one()
            assert reading[0] == "legacy-f10" and reading[1] == "RD-legacy-00"
            assert reading[2] == 12345 and reading[3] == "abc123"
            assert json.loads(reading[4]) == {"rms_dbfs": -20.0}
            assert json.loads(reading[5]) == {"scenario_id": "s"}
            report = conn.execute(text(
                "SELECT project_id, content_sha256, payload FROM f10_reports WHERE report_id='RPT-LEGACY'"
            )).one()
            assert report[0] == "legacy-f10" and report[1] == "f" * 64
            assert conn.execute(text("SELECT count(*) FROM f10_projects WHERE project_id='legacy-f10'")).scalar() == 1
            policies = conn.execute(text(
                "SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename LIKE 'f10_%'"
            )).scalar()
            assert policies >= 10
    finally:
        temp_engine.dispose()
        admin = create_engine(PG_URL, isolation_level="AUTOCOMMIT")
        try:
            with admin.connect() as conn:
                conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        finally:
            admin.dispose()
