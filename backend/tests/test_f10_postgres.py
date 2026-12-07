"""Persistencia F10 contra PostgreSQL local (sin Docker).

Se ejecuta solo si ``F10_TEST_POSTGRES_URL`` apunta a una base disponible.
"""

import os

import pytest

from app.industrial.repository import PlatformRepository
from app.industrial.reports import build_report

POSTGRES_URL = os.getenv("F10_TEST_POSTGRES_URL")


@pytest.mark.skipif(not POSTGRES_URL, reason="F10_TEST_POSTGRES_URL no configurada")
def test_postgres_roundtrip_persistencia_y_recuperacion():
    repo = PlatformRepository(POSTGRES_URL)
    try:
        assert repo.summary()["backend"] == "postgresql"
        assert repo.count("readings") == 144
        first = repo.query_readings(
            asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
            per_page=4,
        )
        second = repo.query_readings(
            asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
            per_page=4,
        )
        assert first["total"] == 6
        assert first["result_sha256"] == second["result_sha256"]
        report = build_report(
            repo, title="PostgreSQL F10", author="Verificacion",
            asset_ids=["fan-01"], metrics=["rms_dbfs"],
        )
        again = build_report(
            repo, title="PostgreSQL F10", author="Verificacion",
            asset_ids=["fan-01"], metrics=["rms_dbfs"],
        )
        assert report["content_sha256"] == again["content_sha256"]
        assert again["created_now"] is False
        repo.move_asset("fan-01", 200, 180, bounds=(640, 420))
    finally:
        repo.close()
    reopened = PlatformRepository(POSTGRES_URL)
    try:
        assert reopened.count("readings") == 144
        assert reopened.get_asset("fan-01")["x"] == 200.0
        assert reopened.get_asset("fan-01")["y"] == 180.0
        assert reopened.get_report(report["report_id"])["report_id"] == report["report_id"]
    finally:
        reopened.move_asset("fan-01", 48, 56, bounds=(640, 420))
        reopened.close()
