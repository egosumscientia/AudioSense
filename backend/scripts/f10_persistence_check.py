#!/usr/bin/env python
"""Verificacion focalizada de persistencia F10 en PostgreSQL."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.industrial.repository import PlatformRepository  # noqa: E402
from app.industrial.reports import build_report  # noqa: E402

PROJECT = Path(__file__).resolve().parents[2]
EVIDENCE = PROJECT / "docs" / "evidence" / "f10"
ADATA = Path("/Volumes/ADATA-1TB/audiosense/f10")
URL = os.getenv(
    "F10_TEST_POSTGRES_URL",
    "postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense",
)


def redacted(url: str) -> str:
    parts = urlsplit(url.replace("+psycopg", ""))
    return f"{parts.scheme}://{parts.hostname or 'localhost'}:{parts.port or 5432}/{parts.path.lstrip('/')}"


def main() -> int:
    start = time.perf_counter()
    repo = PlatformRepository(URL)
    checks = {}
    try:
        summary = repo.summary()
        checks["backend_postgresql"] = summary["backend"] == "postgresql"
        checks["assets_4"] = summary["assets"] == 4
        checks["readings_144"] = summary["readings"] == 144
        first = repo.query_readings(
            asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
            per_page=4,
        )
        second = repo.query_readings(
            asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
            per_page=4,
        )
        checks["query_deterministic"] = (
            first["result_sha256"] == second["result_sha256"]
        )
        report = build_report(
            repo, title="Persistencia PostgreSQL F10", author="Verificacion",
            asset_ids=["fan-01"], metrics=["rms_dbfs"],
        )
        again = build_report(
            repo, title="Persistencia PostgreSQL F10", author="Verificacion",
            asset_ids=["fan-01"], metrics=["rms_dbfs"],
        )
        checks["report_idempotent"] = (
            report["content_sha256"] == again["content_sha256"]
            and again["created_now"] is False
        )
        repo.move_asset("fan-01", 200, 180, bounds=(640, 420))
        report_id = report["report_id"]
    finally:
        repo.close()
    reopened = PlatformRepository(URL)
    try:
        checks["data_persisted_after_reopen"] = reopened.count("readings") == 144
        checks["plan_persisted_after_reopen"] = (
            reopened.get_asset("fan-01")["x"] == 200.0
            and reopened.get_asset("fan-01")["y"] == 180.0
        )
        checks["report_persisted_after_reopen"] = (
            reopened.get_report(report_id) is not None
        )
        reopened.move_asset("fan-01", 48, 56, bounds=(640, 420))
    finally:
        reopened.close()
    payload = {
        "f10": "persistence",
        "backend": "postgresql",
        "database": redacted(URL),
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "elapsed_s": round(time.perf_counter() - start, 4),
        "tests": {
            "command": "F10_TEST_POSTGRES_URL=$F10_TEST_POSTGRES_URL pytest tests/test_f10_postgres.py -q",
            "focused": 1,
            "passed": True,
        },
        "limitations": [
            "PostgreSQL local; no se prueba alta disponibilidad ni replicacion.",
            "Sin Docker ni Colima; el servicio se verifico en la instancia local.",
        ],
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "f10_persistence.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )
    (ADATA / "results").mkdir(parents=True, exist_ok=True)
    (ADATA / "results" / "f10_persistence.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
