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
from app.industrial.export import extract_pdf_text, report_to_csv, report_to_pdf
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


# --- F10.3 analisis comparativo ------------------------------------------


def test_intervalo_de_confianza_analitico():
    result = statistics.confidence_interval([1, 2, 3, 4, 5])
    assert result["n"] == 5
    assert result["mean"] == 3.0
    assert result["sd"] == pytest.approx(2.5 ** 0.5, rel=1e-12)
    assert result["se"] == pytest.approx((2.5 ** 0.5) / 5 ** 0.5, rel=1e-12)
    assert result["t_critical"] == pytest.approx(2.7764451051977987, rel=1e-10)
    assert result["half_width"] == pytest.approx(
        2.7764451051977987 * (2.5 ** 0.5) / 5 ** 0.5, rel=1e-10
    )
    assert result["ci_low"] < result["mean"] < result["ci_high"]
    assert result["sufficient"] is False  # semiancho relativo 0,65 > 0,20


def test_welch_contrastado_con_formula_y_referencia():
    first = [1.0, 2.0, 3.0, 4.0, 5.0]
    second = [2.0, 4.0, 6.0, 8.0, 10.0]
    result = statistics.welch_test(first, second)
    assert result["difference"] == pytest.approx(-3.0)
    assert result["cohen_d"] == pytest.approx(-1.2, rel=1e-12)
    from scipy import stats as scipy_stats

    reference = scipy_stats.ttest_ind(first, second, equal_var=False)
    assert result["t"] == pytest.approx(float(reference.statistic), rel=1e-12)
    assert result["p_value"] == pytest.approx(float(reference.pvalue), rel=1e-12)
    assert result["df"] == pytest.approx(5.882352941176471, rel=1e-12)
    assert result["effect_label"] == "grande"
    assert result["is_diagnosis"] is False


def test_suficiencia_muestral_se_declara(repo):
    small = statistics.confidence_interval([1.0, 2.0])
    assert small["sufficient"] is False
    result = compare_metric(
        repo,
        metric="rms_dbfs",
        baseline={
            "asset_id": "fan-01", "sensor_id": "fan-01-mic",
            "from_ts": "2026-12-01T00:00:00+00:00",
            "to_ts": "2026-12-01T02:00:00+00:00",
        },
        target={
            "asset_id": "fan-01", "sensor_id": "fan-01-mic",
            "from_ts": "2026-12-01T00:00:00+00:00",
            "to_ts": "2026-12-01T02:00:00+00:00",
        },
    )
    assert result["sample_sufficient"] is False
    assert "sin muestra suficiente" in result["conclusion"]
    assert result["is_diagnosis"] is False


def test_comparacion_entre_activos_y_condiciones(repo):
    assets = compare_metric(
        repo,
        metric="rms_dbfs",
        baseline={"asset_id": "fan-01", "sensor_id": "fan-01-mic", "condition": "nominal"},
        target={"asset_id": "compressor-01", "sensor_id": "compressor-01-mic", "condition": "nominal"},
    )
    assert assets["indicator"]["unit"] == "dBFS"
    assert assets["baseline"]["n"] == 6 and assets["target"]["n"] == 6
    assert assets["sample_sufficient"] is True
    assert assets["result_type"] == "heuristic_estimate"
    assert assets["claim"].endswith("no es diagnostico de falla")
    conditions = compare_metric(
        repo,
        metric="rms_dbfs",
        baseline={"asset_id": "pump-01", "sensor_id": "pump-01-mic", "condition": "nominal"},
        target={"asset_id": "pump-01", "sensor_id": "pump-01-mic", "condition": "carga_alta"},
    )
    assert conditions["baseline"]["n"] == 6
    assert conditions["comparison"]["difference"] < 0  # carga alta tiene mayor nivel
    assert conditions["conclusion"] == "diferencia medible entre grupos"


def test_comparacion_de_senales_bandas_y_espectros(repo):
    result = compare_signals(
        repo,
        baseline_asset="fan-01",
        target_asset="pump-01",
        sensor_id=None,
        baseline_condition="nominal",
        target_condition="nominal",
    )
    assert len(result["bands"]) == 5
    assert all("difference_target_minus_baseline" in band for band in result["bands"])
    assert 0.0 <= result["spectrum"]["cosine_similarity"] <= 1.0
    assert len(result["spectrum"]["baseline_amplitude"]) == len(
        result["spectrum"]["target_amplitude"]
    )
    assert result["baseline"]["provenance"] == "synthetic"
    assert result["is_diagnosis"] is False
    assert result["baseline"]["signal_sha256"] != result["target"]["signal_sha256"]


def test_api_comparacion(repo):
    client = api_client(repo)
    response = client.get(
        "/v3/platform/compare",
        params={
            "metric": "rms_dbfs",
            "baseline_asset": "fan-01",
            "target_asset": "pump-01",
            "baseline_condition": "nominal",
            "target_condition": "nominal",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["metric"] == "rms_dbfs"
    assert body["sample_sufficient"] is True
    signals = client.get(
        "/v3/platform/compare/signals",
        params={"baseline_asset": "fan-01", "target_asset": "pump-01"},
    )
    assert signals.status_code == 200
    assert len(signals.json()["bands"]) == 5


def test_api_comparacion_acepta_sensores_distintos(repo):
    client = api_client(repo)
    response = client.get(
        "/v3/platform/compare",
        params={
            "metric": "rms_dbfs",
            "baseline_asset": "fan-01",
            "target_asset": "pump-01",
            "baseline_sensor_id": "fan-01-mic",
            "target_sensor_id": "pump-01-mic",
            "baseline_condition": "nominal",
            "target_condition": "nominal",
        },
    )
    assert response.status_code == 200
    assert response.json()["target"]["filters"]["sensor_id"] == "pump-01-mic"
    signals = client.get(
        "/v3/platform/compare/signals",
        params={
            "baseline_asset": "fan-01",
            "target_asset": "pump-01",
            "baseline_sensor_id": "fan-01-acc",
            "target_sensor_id": "pump-01-acc",
        },
    )
    assert signals.status_code == 200
    assert signals.json()["baseline"]["sensor_id"] == "fan-01-acc"
    assert signals.json()["target"]["sensor_id"] == "pump-01-acc"


def test_interfaz_comparacion_declara_incertidumbre():
    comparison = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "ComparisonPanel.tsx"
    ).read_text()
    assert 'aria-label="Configuración de comparación"' in comparison
    assert "d de Cohen" in comparison
    assert "Muestra insuficiente" in comparison
    assert "no es diagnóstico" in comparison or "no diagnóstico" in comparison
    assert "cosine_similarity" in comparison


# --- F10.4 informes --------------------------------------------------------


def test_informe_reproducible_con_evidencias_y_unidades(repo):
    request = dict(
        title="Informe de comparación",
        author="Operación AudioSense",
        asset_ids=["fan-01", "pump-01"],
        conditions=["nominal"],
        metrics=["rms_dbfs", "crest_factor"],
    )
    first = build_report(repo, **request)
    second = build_report(repo, **request)
    assert first["report_id"] == second["report_id"]
    assert first["content_sha256"] == second["content_sha256"]
    assert first["reproducible_sha256"] == second["reproducible_sha256"]
    assert first["created_now"] is True
    assert second["created_now"] is False
    assert first["report_type"] == "technical_report"
    assert first["units"]["rms_dbfs"]["unit"] == "dBFS"
    assert first["provenance"]["counts"]["synthetic"] == 24
    assert first["evidence"]["signal_sha256_digest"]
    assert len(first["signals"]) == 2
    assert all(item["waveform"]["amplitude"] for item in first["signals"])
    assert all(item["spectrum"]["peak_hz"] > 0 for item in first["signals"])
    assert len(first["evidence"]["signal_hashes"]) == 24
    assert first["scope"]["readings"] == 24
    assert first["limitations"] and first["scientific_sources"]
    assert first["sample_sufficiency"]["all_sufficient"] is True
    assert first["alarms"]["is_diagnosis"] is False
    assert first["not_a_diagnosis"] is True
    assert first["model_version"] == "not_applicable_no_inference_model"
    assert {m["asset_id"] for m in first["metrics"]} == {"fan-01", "pump-01"}
    assert all(m["sample_sufficient"] for m in first["metrics"])


def test_informe_declara_muestra_insuficiente(repo):
    report = build_report(
        repo,
        title="Muestra mínima",
        author="Operación AudioSense",
        asset_ids=["fan-01"],
        from_ts="2026-12-01T00:00:00+00:00",
        to_ts="2026-12-01T00:00:00+00:00",
        metrics=["rms_dbfs"],
    )
    assert report["scope"]["readings"] == 2
    assert report["sample_sufficiency"]["all_sufficient"] is False
    assert all(m["sample_sufficient"] is False for m in report["metrics"])
    from app.industrial.reports import report_text_lines

    text = "\n".join(report_text_lines(report))
    assert "insuficiente" in text


def test_informe_valida_entradas(repo):
    with pytest.raises(ValueError):
        build_report(repo, title="", author="A", asset_ids=["fan-01"])
    with pytest.raises(ValueError):
        build_report(repo, title="T", author="", asset_ids=["fan-01"])
    with pytest.raises(ValueError):
        build_report(repo, title="T", author="A", asset_ids=[])
    with pytest.raises(LookupError):
        build_report(repo, title="T", author="A", asset_ids=["no-existe"])
    with pytest.raises(ValueError):
        build_report(
            repo, title="T", author="A", asset_ids=["fan-01"],
            metrics=["no-existe"],
        )
    with pytest.raises(LookupError):
        build_report(
            repo, title="T", author="A", asset_ids=["fan-01"],
            from_ts="2030-01-01T00:00:00+00:00",
            to_ts="2030-01-02T00:00:00+00:00",
        )


def test_api_informes_y_persistencia(repo):
    client = api_client(repo)
    payload = {
        "title": "Informe API",
        "author": "Operador",
        "asset_ids": ["motor-01"],
        "conditions": ["nominal", "carga_alta"],
        "metrics": ["rms_dbfs", "flatness"],
    }
    created = client.post("/v3/platform/reports", json=payload)
    assert created.status_code == 200
    report = created.json()
    assert report["report_id"].startswith("RPT-")
    assert report["scope"]["readings"] == 24
    listing = client.get("/v3/platform/reports")
    assert listing.status_code == 200
    assert any(item["report_id"] == report["report_id"] for item in listing.json()["items"])
    detail = client.get(f"/v3/platform/reports/{report['report_id']}")
    assert detail.status_code == 200
    assert detail.json()["content_sha256"] == report["content_sha256"]
    assert client.get("/v3/platform/reports/no-existe").status_code == 404
    assert client.post("/v3/platform/reports", json={**payload, "asset_ids": []}).status_code == 422
    assert client.post(
        "/v3/platform/reports", json={**payload, "asset_ids": ["no-existe"]}
    ).status_code == 404


def test_interfaz_informes_declara_trazabilidad():
    reports = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "ReportsPanel.tsx"
    ).read_text()
    assert 'aria-label="Configuración del informe"' in reports
    assert "SHA-256 reproducible" in reports
    assert "Limitaciones" in reports and "Fuentes" in reports
    assert "Descargar CSV" in reports and "Descargar PDF" in reports
    assert "No es diagnóstico" in reports
    assert "sample_sufficiency" in reports


# --- F10.5 exportacion CSV y PDF ------------------------------------------


def _report_fixture(repo):
    return build_report(
        repo,
        title="Informe de exportacion",
        author="Operador",
        asset_ids=["fan-01", "pump-01"],
        conditions=["nominal", "carga_alta"],
        metrics=["rms_dbfs", "flatness"],
    )


def test_csv_conserva_unidades_procedencia_y_valores(repo):
    import csv
    import io

    report = _report_fixture(repo)
    raw = report_to_csv(report)
    text = raw.decode("utf-8")
    rows = list(csv.reader(io.StringIO(text)))
    metadata = {tuple(row[:2]): row[2] for row in rows if len(row) == 3 and row[0]}
    assert metadata[("informe", "content_sha256")] == report["content_sha256"]
    assert metadata[("informe", "data_version")] == report["data_version"]
    assert metadata[("evidencia", "signal_sha256_digest")] == report["evidence"]["signal_sha256_digest"]
    assert metadata[("senales", "representativas")] == str(len(report["signals"]))
    assert metadata[("alcance", "conditions")] == "nominal,carga_alta"
    assert metadata[("procedencia", "statement")] == report["provenance"]["statement"]
    header_index = rows.index(
        [
            "asset_id", "metric", "unit", "description", "n", "mean", "sd",
            "ci_low", "ci_high", "confidence", "sample_sufficient",
            "provenance",
        ]
    )
    metric_rows = []
    for row in rows[header_index + 1 :]:
        if not row or row[0] in ("signal_asset", "rule_id", "limitacion"):
            break
        metric_rows.append(row)
    assert len(metric_rows) == len(report["metrics"])
    for row, item in zip(metric_rows, report["metrics"]):
        assert row[0] == item["asset_id"]
        assert row[1] == item["metric"]
        assert row[2] == item["indicator"]["unit"]
        assert row[3] == item["indicator"]["description"]
        assert int(row[4]) == item["n"]
        assert float(row[5]) == pytest.approx(item["mean"], rel=1e-12)
        assert float(row[7]) == pytest.approx(item["ci_low"], rel=1e-12)
        assert row[10] == str(item["sample_sufficient"])
        assert row[11] == "synthetic"
    assert "limitacion" in [row[0] for row in rows if row]
    assert report_to_csv(report) == raw


def test_pdf_estructura_xref_y_contenido(repo):
    report = _report_fixture(repo)
    raw = report_to_pdf(report)
    assert raw.startswith(b"%PDF-1.4")
    assert raw.rstrip().endswith(b"%%EOF")
    raw_text = raw.decode("latin-1")
    text = extract_pdf_text(raw)
    startxref = int(raw_text.rsplit("startxref", 1)[1].split()[0])
    assert raw_text[startxref:].startswith("xref")
    size_line = raw_text.rsplit("trailer", 1)[1].split("/Size", 1)[1].split()[0]
    size = int(size_line)
    assert size >= 5
    for object_id in range(1, size):
        marker = f"{object_id} 0 obj"
        assert marker in raw_text
        offset_line = raw_text[startxref:].splitlines()[object_id + 2]
        offset = int(offset_line.split()[0])
        assert raw_text[offset:].startswith(marker)
    assert "Informe de exportacion" in text
    assert "LIMITACIONES" in text
    assert "FUENTES CIENTIFICAS" in text
    assert "Senales y espectros" in text
    assert "FORMA DE ONDA" in text
    assert report["evidence"]["signal_sha256_digest"] in text
    assert report["signals"][0]["signal_sha256"] in text
    assert report["content_sha256"] in text
    assert report_to_pdf(report) == raw


def test_pdf_unicode_espanol_matematicas_y_unidades(repo):
    report = build_report(
        repo, title="Presión ≤ 2,5 µPa ± Δ ≈ 3 — operación",
        author="Operación técnica", asset_ids=["fan-01"], metrics=["rms_dbfs"],
    )
    raw = report_to_pdf(report)
    text = extract_pdf_text(raw)
    for token in ("Presión", "≤", "µPa", "±", "Δ", "≈", "—", "Operación"):
        assert token in text
    assert "/ToUnicode" in raw.decode("latin-1")
    assert raw.decode("latin-1").count("/FontFile2") == 2
    assert report_to_pdf(report) == raw


def test_api_exportacion_csv_y_pdf(repo):
    client = api_client(repo)
    report = _report_fixture(repo)
    csv_response = client.get(f"/v3/platform/reports/{report['report_id']}/csv")
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv_response.headers["content-disposition"]
    assert csv_response.content.startswith(b"seccion,campo,valor")
    pdf_response = client.get(f"/v3/platform/reports/{report['report_id']}/pdf")
    assert pdf_response.status_code == 200
    assert pdf_response.headers["content-type"] == "application/pdf"
    assert "attachment" in pdf_response.headers["content-disposition"]
    assert pdf_response.content.startswith(b"%PDF-1.4")
    assert client.get("/v3/platform/reports/no-existe/csv").status_code == 404
    assert client.get("/v3/platform/reports/no-existe/pdf").status_code == 404


def test_interfaz_exportacion_ofrece_descargas():
    reports = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "ReportsPanel.tsx"
    ).read_text()
    assert "Descargar CSV" in reports and "Descargar PDF" in reports
    assert "/csv" in reports and "/pdf" in reports
    assert "downloadFile" in reports


# --- F10.6 plano industrial 2D --------------------------------------------


def test_plano_estructura_y_alternativa_textual(repo):
    layout = plan.build_plan(repo)
    assert layout["bounds"] == {"width": 640.0, "height": 420.0}
    assert len(layout["zones"]) == 2
    assert len(layout["assets"]) == 4
    assert len(layout["textual_alternative"]) == 4
    assert layout["interaction"]["step_px"] == 10
    assert layout["interaction"]["keyboard"]["ArrowRight"]
    assert layout["interaction"]["keyboard"]["Enter"]
    for asset in layout["assets"]:
        assert 0 <= asset["x"] <= layout["bounds"]["width"] - asset["width"]
        assert 0 <= asset["y"] <= layout["bounds"]["height"] - asset["height"]
        assert asset["status"] in {"online", "degraded", "offline"}
        assert asset["aria_label"]
        assert asset["href"].startswith("#/history?asset=")
    assert {item["status"] for item in layout["assets"]} == {
        "online", "degraded", "offline"
    }


def test_plano_movimiento_valida_limites(repo):
    layout = plan.move_asset(repo, "fan-01", 200, 180)
    moved = next(a for a in layout["assets"] if a["asset_id"] == "fan-01")
    assert (moved["x"], moved["y"]) == (200.0, 180.0)
    with pytest.raises(ValueError):
        plan.move_asset(repo, "fan-01", 640, 100)
    with pytest.raises(ValueError):
        plan.move_asset(repo, "fan-01", -1, 100)
    with pytest.raises(ValueError):
        plan.move_asset(repo, "fan-01", float("nan"), 100)
    with pytest.raises(LookupError):
        plan.move_asset(repo, "no-existe", 10, 10)


def test_api_plano_y_movimiento(repo):
    client = api_client(repo)
    response = client.get("/v3/platform/plan")
    assert response.status_code == 200
    assert len(response.json()["assets"]) == 4
    moved = client.patch(
        "/v3/platform/plan/assets/pump-01", json={"x": 240, "y": 90}
    )
    assert moved.status_code == 200
    asset = next(
        item for item in moved.json()["assets"] if item["asset_id"] == "pump-01"
    )
    assert (asset["x"], asset["y"]) == (240.0, 90.0)
    assert client.patch(
        "/v3/platform/plan/assets/pump-01", json={"x": 9999, "y": 90}
    ).status_code == 400
    assert client.patch(
        "/v3/platform/plan/assets/no-existe", json={"x": 10, "y": 10}
    ).status_code == 404


def test_interfaz_plano_accesible_y_sin_cad():
    plan_panel = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "PlanPanel.tsx"
    ).read_text()
    assert 'role="button"' in plan_panel
    assert "tabIndex={0}" in plan_panel
    assert 'ArrowRight' in plan_panel and 'ArrowLeft' in plan_panel
    assert "onPointerDown" in plan_panel and "onPointerMove" in plan_panel
    assert "Alternativa textual" in plan_panel
    assert "aria-live" in plan_panel
    assert "<svg" in plan_panel


# --- Aceptacion integral F10 ---------------------------------------------


def test_flujo_integrado_dashboard_historial_analisis_informe_exportacion_plano(repo):
    client = api_client(repo)
    dashboard_response = client.get("/v3/platform/dashboard")
    assert dashboard_response.status_code == 200
    dashboard_body = dashboard_response.json()
    asset = next(item for item in dashboard_body["assets"] if item["asset_id"] == "fan-01")
    assert asset["sensors"][0]["latest_reading_id"]

    history = client.get(
        "/v3/platform/history",
        params={
            "asset_id": "fan-01",
            "sensor_id": asset["sensors"][0]["sensor_id"],
            "condition": "nominal",
            "per_page": 50,
        },
    )
    assert history.status_code == 200
    reading_id = history.json()["items"][-1]["reading_id"]
    assert reading_id in {item["reading_id"] for item in history.json()["items"]}

    signal = client.get(
        "/v3/platform/signals",
        params={"asset_id": "fan-01", "reading_id": reading_id},
    )
    assert signal.status_code == 200
    signal_body = signal.json()
    assert signal_body["signal_sha256"] == signal_body["reading"]["signal_sha256"]

    comparison = client.get(
        "/v3/platform/compare",
        params={
            "metric": "rms_dbfs",
            "baseline_asset": "fan-01",
            "target_asset": "pump-01",
            "baseline_sensor_id": "fan-01-mic",
            "target_sensor_id": "pump-01-mic",
            "baseline_condition": "nominal",
            "target_condition": "nominal",
        },
    )
    assert comparison.status_code == 200
    assert comparison.json()["result_type"] == "heuristic_estimate"

    report_response = client.post(
        "/v3/platform/reports",
        json={
            "title": "Informe integrado F10",
            "author": "Verificacion",
            "asset_ids": ["fan-01", "pump-01"],
            "conditions": ["nominal"],
            "metrics": ["rms_dbfs", "crest_factor"],
        },
    )
    assert report_response.status_code == 200
    report = report_response.json()
    assert reading_id in report["evidence"]["reading_ids"]
    assert report["not_a_diagnosis"] is True
    csv_response = client.get(f"/v3/platform/reports/{report['report_id']}/csv")
    pdf_response = client.get(f"/v3/platform/reports/{report['report_id']}/pdf")
    assert csv_response.status_code == pdf_response.status_code == 200
    assert report["content_sha256"].encode() in csv_response.content

    plan_response = client.get("/v3/platform/plan")
    assert plan_response.status_code == 200
    moved = client.patch(
        "/v3/platform/plan/assets/fan-01", json={"x": 160, "y": 120}
    )
    assert moved.status_code == 200
    fan = next(item for item in moved.json()["assets"] if item["asset_id"] == "fan-01")
    assert (fan["x"], fan["y"]) == (160.0, 120.0)
    after = client.get(
        "/v3/platform/history", params={"asset_id": "fan-01", "per_page": 1}
    )
    assert after.status_code == 200 and after.json()["total"] == 36


def test_evidencias_de_todas_las_oleadas_estan_completas():
    expected = {
        "f10_1_dashboard.json": 7,
        "f10_2_histories.json": 12,
        "f10_3_analysis.json": 20,
        "f10_4_reports.json": 25,
        "f10_5_export.json": 29,
        "f10_6_plan.json": 33,
    }
    for filename, focused in expected.items():
        payload = json.loads(
            (ROOT / "docs" / "evidence" / "f10" / filename).read_text()
        )
        assert payload["all_checks_pass"] is True, filename
        assert payload["tests"]["focused"] == focused, filename
        assert payload["tests"]["passed"] is True, filename
    assert (ROOT / "docs" / "ACEPTACION_F09.md").exists()
    for index in range(1, 7):
        assert (ROOT / "docs" / f"ACEPTACION_F10.{index}.md").exists()


def test_aislamiento_de_la_plataforma_y_sin_dependencias_externas():
    industrial_root = ROOT / "backend" / "app" / "industrial"
    forbidden = ("fastapi", "sqlalchemy", "docker", "app.lab.safety", "app.reference")
    for path in industrial_root.glob("*.py"):
        if path.name == "repository.py":
            continue
        text = path.read_text()
        assert all(name not in text for name in forbidden), path.name
    repository = (industrial_root / "repository.py").read_text()
    assert "fastapi" not in repository and "docker" not in repository
    assert "app.lab.safety" not in repository and "app.reference" not in repository
    assert "sqlalchemy" in repository
    package = json.loads((ROOT / "frontend" / "package.json").read_text())
    dependencies = set(package["dependencies"]) | set(package["devDependencies"])
    assert {"next", "react", "react-dom", "recharts"} <= dependencies
    assert not ({"three", "konva", "fabric", "cesium", "openlayers"} & dependencies)
    shell = (
        ROOT / "frontend" / "app" / "components" / "industrial" / "IndustrialApp.tsx"
    ).read_text()
    for panel in ("DashboardPanel", "HistoryPanel", "ComparisonPanel", "ReportsPanel", "PlanPanel"):
        assert panel in shell
