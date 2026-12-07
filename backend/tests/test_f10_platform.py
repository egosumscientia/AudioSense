"""Pruebas focalizadas de la plataforma industrial F10."""

import json
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.industrial import alarms, dashboard, fixtures, plan, statistics
from app.industrial.compare import compare_metric, compare_signals
from app.industrial.domain import INDICATOR_SPECS
from app.industrial.export import report_to_csv, report_to_pdf
from app.industrial.repository import PlatformRepository
from app.industrial.reports import build_report
from app.routers import industrial

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def repo():
    repository = PlatformRepository()
    yield repository
    repository.close()


def api_client(repo):
    app = FastAPI()
    app.include_router(industrial.router)
    app.dependency_overrides[industrial.get_platform] = lambda: repo
    return TestClient(app)


def test_f09_evidence_checks_are_all_true():
    path = ROOT / "docs" / "evidence" / "f09" / "f09_validation.json"
    evidence = json.loads(path.read_text())
    assert all(evidence["checks"].values())
    assert evidence["summary"]["scenarios"] == 5
    assert evidence["tests"]["focused"] == 15
    assert evidence["tests"]["passed"] is True


def test_dashboard_declara_unidades_procedencia_y_no_spl(repo):
    data = dashboard.build_dashboard(repo)
    assert data["kpis"]["assets_total"] == 4
    assert data["unit_policy"]["not_spl"] is True
    assert data["provenance_policy"]["current"] == "synthetic"
    for asset in data["assets"]:
        assert asset["sensors"]
        for sensor in asset["sensors"]:
            assert sensor["provenance"] == "synthetic"
            assert sensor["health"]["loss_invariant_holds"] is True
            for key, indicator in sensor["indicators"].items():
                assert indicator["unit"] == INDICATOR_SPECS[key]["unit"]
                assert indicator["description"]
    assert data["kpis"]["measurements_by_source"]["synthetic"] == 144


def test_alarmas_son_cambio_medible_no_diagnostico(repo):
    data = dashboard.build_dashboard(repo)
    assert data["active_alarms"]
    for alarm in data["active_alarms"]:
        assert alarm["result_type"] == "measurement_change"
        assert alarm["is_diagnosis"] is False
        assert "diagnostico" in alarm["claim"]
    assert all(rule["is_diagnosis"] is False for rule in data["alarm_rules"])
    assert all(
        alarm["triggered"]
        for sensor in (s for a in data["assets"] for s in a["sensors"])
        for alarm in sensor["alarms"]
    )


def test_salud_de_adquisicion_agrega_estados(repo):
    data = dashboard.build_dashboard(repo)
    statuses = {asset["status"] for asset in data["assets"]}
    assert {"online", "degraded", "offline"} <= statuses
    offline = next(a for a in data["assets"] if a["status"] == "offline")
    assert any(
        sensor["health"]["status"] == "offline" for sensor in offline["sensors"]
    )
    assert all(asset["last_seen"] for asset in data["assets"])


def test_senal_y_espectro_reproducibles(repo):
    first = dashboard.build_signal(repo, asset_id="fan-01", sensor_id="fan-01-mic")
    second = dashboard.build_signal(repo, asset_id="fan-01", sensor_id="fan-01-mic")
    assert first["signal_sha256"] == second["signal_sha256"]
    assert first["signal_sha256"] == first["reading"]["signal_sha256"]
    assert first["reconstructed"] is True
    assert len(first["waveform"]["amplitude"]) == len(first["waveform"]["times_s"])
    assert len(first["spectrum"]["freqs_hz"]) == len(first["spectrum"]["amplitude"])
    assert 0 < first["spectrum"]["peak_hz"] <= 4000
    assert first["not_spl"] is True and first["not_a_diagnosis"] is True
    assert first["waveform"]["unit"] == "amplitud digital (FS=1.0)"


def test_api_dashboard_signals_y_errores(repo):
    client = api_client(repo)
    response = client.get("/v3/platform/dashboard")
    assert response.status_code == 200
    assert response.json()["kpis"]["assets_total"] == 4
    signal = client.get(
        "/v3/platform/signals", params={"asset_id": "fan-01", "sensor_id": "fan-01-mic"}
    )
    assert signal.status_code == 200
    assert signal.json()["reading"]["provenance"] == "synthetic"
    assert client.get(
        "/v3/platform/signals", params={"asset_id": "no-existe"}
    ).status_code == 404
    assert client.get(
        "/v3/platform/dashboard", params={"asset_id": "no-existe"}
    ).status_code == 404


def test_interfaz_declarada_accesible_y_sin_cad():
    page = (ROOT / "frontend" / "app" / "page.tsx").read_text()
    shell = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "IndustrialApp.tsx"
    ).read_text()
    panel = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "DashboardPanel.tsx"
    ).read_text()
    assert "IndustrialApp" in page
    assert 'role="tablist"' in shell and "ArrowRight" in shell
    assert "Saltar al contenido" in shell
    assert "dBFS" in panel and "no son spl" in panel.lower()
    assert 'aria-label="Indicadores clave"' in panel
    package = (ROOT / "frontend" / "package.json").read_text().lower()
    for forbidden in ("three", "konva", "fabric", "cad"):
        assert forbidden not in package




# --- F10.2 historicos ------------------------------------------------------


def test_historial_filtra_y_pagina_de_forma_determinista(repo):
    page = repo.query_readings(
        asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
        page=1, per_page=4, order="asc",
    )
    assert page["total"] == 6
    assert len(page["items"]) == 4
    assert page["pages"] == 2 and page["has_next"] is True
    assert all(item["condition"] == "nominal" for item in page["items"])
    assert all(
        item["indicator_meta"]["rms_dbfs"]["unit"] == "dBFS"
        for item in page["items"]
    )
    again = repo.query_readings(
        asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
        page=1, per_page=4, order="asc",
    )
    assert page["result_sha256"] == again["result_sha256"]
    assert page["deterministic"] is True


def test_historial_filtra_por_intervalo_y_procedencia(repo):
    result = repo.query_readings(
        from_ts="2026-12-01T04:00:00+00:00",
        to_ts="2026-12-01T08:00:00+00:00",
        provenance="synthetic",
        per_page=200,
    )
    assert result["total"] == 3 * 8
    assert {item["recorded_at"] for item in result["items"]} == {
        "2026-12-01T04:00:00+00:00",
        "2026-12-01T06:00:00+00:00",
        "2026-12-01T08:00:00+00:00",
    }


def test_historial_valida_filtros(repo):
    with pytest.raises(ValueError):
        repo.query_readings(provenance="inventada")
    with pytest.raises(ValueError):
        repo.query_readings(
            from_ts="2026-12-02T00:00:00+00:00",
            to_ts="2026-12-01T00:00:00+00:00",
        )
    with pytest.raises(ValueError):
        repo.query_readings(per_page=201)
    with pytest.raises(LookupError):
        repo.query_readings(asset_id="no-existe")
    with pytest.raises(ValueError):
        repo.query_readings(from_ts="no-es-fecha")


def test_api_historial_y_detalle(repo):
    client = api_client(repo)
    listing = client.get(
        "/v3/platform/history",
        params={"asset_id": "pump-01", "provenance": "synthetic", "per_page": 5},
    )
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 36
    assert len(body["items"]) == 5
    reading_id = body["items"][0]["reading_id"]
    detail = client.get(f"/v3/platform/history/{reading_id}")
    assert detail.status_code == 200
    assert detail.json()["reading_id"] == reading_id
    assert client.get("/v3/platform/history/no-existe").status_code == 404
    assert client.get(
        "/v3/platform/history", params={"provenance": "inventada"}
    ).status_code == 400
    assert client.get(
        "/v3/platform/history", params={"per_page": 201}
    ).status_code == 422


def test_interfaz_historicos_tiene_filtros_y_paginacion():
    history = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "HistoryPanel.tsx"
    ).read_text()
    assert 'aria-label="Filtros de histórico"' in history
    assert 'aria-label="Paginación de lecturas"' in history
    assert "Procedencia" in history and "Sintética" in history
    assert "result_sha256" in history
    assert "sensor_id" in history and "condition" in history
