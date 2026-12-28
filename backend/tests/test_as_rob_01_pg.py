"""AS-ROB-01-R: verificaciones PostgreSQL real de rechazos, atomicidad y .aus."""
from __future__ import annotations

import io
import json
import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.industrial import dashboard, reports
from app.industrial.repository import PlatformRepository, get_engine_for_user
from app.projects import aus, service
from tests.test_as_ux_02_projects import (
    _rewrite_archive,
    build_rich_project,
    canon,
    make_archive,
    make_user,
)

PG_URL = os.getenv("F15_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="F15_TEST_POSTGRES_URL no configurada")


@pytest.fixture(scope="module")
def pg_engine():
    eng = create_engine(PG_URL, pool_pre_ping=True)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", PG_URL)
    saved = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = PG_URL
    try:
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
        from app.industrial.repository import ensure_legacy_project_row
        ensure_legacy_project_row(conn)


def test_pg_rechazos_atomicidad_aus_y_senal_excluida(pg_engine, tmp_path):
    user = make_user(9001, ["read", "write", "admin"])
    engine = get_engine_for_user(9001, PG_URL)
    for payload in (
        {"name": "X", "assets": 5},
        {"name": "X", "assets": [{"asset_id": "a1", "name": "A", "x": True}]},
        {"name": "X", "assets": [{"asset_id": "a1", "name": "A"}],
         "sensors": [{"sensor_id": "s1", "asset_id": "a1", "kind": "mic",
                      "sample_rate_hz": 16000, "bandwidth_hz": 9000}]},
        {"name": "X", "environment": "physical_acquisition",
         "capture_scope": {"company": "ACME", "provenance": "synthetic",
                           "devices": {"d1": ["a1"]}}},
    ):
        with pytest.raises(service.ProjectValidationError):
            service.create_project(engine, user, payload)

    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src_engine, _src_url, src_user, src_pid, *_ = build_rich_project(src_dir)
    archive = make_archive(src_engine, src_user, src_pid)
    with __import__("zipfile").ZipFile(io.BytesIO(archive)) as zf:
        raw = {n: zf.read(n) for n in zf.namelist() if n != "manifest.sha256"}
    manifest = json.loads(raw["manifest.json"])
    manifest["format_version"] = True
    bad_manifest = _rewrite_archive(archive, {"manifest.json": canon(manifest).encode()})

    before = service.list_projects(engine, user)["projects"]
    with pytest.raises(aus.AusFormatError):
        aus.import_project_aus(engine, user, io.BytesIO(bad_manifest))
    after_reject = service.list_projects(engine, user)["projects"]
    assert [p["project_id"] for p in before] == [p["project_id"] for p in after_reject]

    imported = aus.import_project_aus(engine, user, io.BytesIO(archive))
    assert imported["counts"]["readings"] == 3 and imported["counts"]["captures"] == 1
    repo = PlatformRepository.for_project(imported["project_id"], user_id=9001, url=PG_URL)
    with pytest.raises(LookupError):
        dashboard.build_signal(repo, asset_id="fan-01", sensor_id="fan-01-mic", reading_id="ext-1")
    report = reports.build_report(
        repo, title="PG AS-ROB", author="A", asset_ids=["fan-01"], metrics=["rms_dbfs"],
    )
    assert report["signals"] and report["not_a_diagnosis"] is True
    # Recuperación tras reinicio lógico: conexiones nuevas y lectura persistida.
    with pg_engine.connect() as conn:
        count = conn.execute(text(
            "SELECT COUNT(*) FROM f10_readings WHERE project_id = :p"
        ), {"p": imported["project_id"]}).scalar()
    assert count == 3
