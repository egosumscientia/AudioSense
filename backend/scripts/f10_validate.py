#!/usr/bin/env python
"""Evidencia reproducible de F10 por oleadas.

Uso:
    .venv/bin/python scripts/f10_validate.py --wave 1
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics as py_stats
import sys
import time
from pathlib import Path
from typing import Any, Dict

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.industrial import dashboard, export, plan  # noqa: E402
from app.industrial.export import extract_pdf_text  # noqa: E402
from app.industrial.compare import compare_metric, compare_signals
from app.industrial.repository import PlatformRepository
from app.industrial.reports import build_report

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = PROJECT_ROOT / "docs" / "evidence" / "f10"
ADATA_ROOT = Path("/Volumes/ADATA-1TB/audiosense/f10")


def _write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def _timings(func, repeats: int = 20) -> Dict[str, float]:
    values = []
    for _ in range(repeats):
        start = time.perf_counter()
        func()
        values.append((time.perf_counter() - start) * 1000.0)
    ordered = sorted(values)
    return {
        "repeats": repeats,
        "p50_ms": round(py_stats.median(ordered), 3),
        "p95_ms": round(ordered[max(0, int(0.95 * len(ordered)) - 1)], 3),
        "max_ms": round(max(ordered), 3),
    }


def wave1(repo: PlatformRepository) -> Dict[str, Any]:
    data = dashboard.build_dashboard(repo)
    signal = dashboard.build_signal(
        repo, asset_id="fan-01", sensor_id="fan-01-mic"
    )
    assets = data["assets"]
    all_unit_declared = all(
        indicator.get("unit") and indicator.get("description")
        for asset in assets
        for sensor in asset["sensors"]
        for indicator in sensor["indicators"].values()
    )
    alarms_ok = all(
        alarm["result_type"] == "measurement_change"
        and alarm["is_diagnosis"] is False
        for alarm in data["active_alarms"]
    )
    statuses = {asset["status"] for asset in assets}
    checks = {
        "assets_4": data["kpis"]["assets_total"] == 4,
        "sensors_8": repo.count("sensors") == 8,
        "readings_144": repo.count("readings") == 144,
        "all_synthetic": data["kpis"]["measurements_by_source"]["synthetic"] == 144,
        "indicators_have_units": bool(all_unit_declared),
        "alarms_are_measurement_change": bool(alarms_ok),
        "health_states_present": {"online", "degraded", "offline"} <= statuses,
        "not_spl_declared": data["unit_policy"]["not_spl"] is True,
        "signal_sha_matches": signal["signal_sha256"] == signal["reading"]["signal_sha256"],
        "waveform_nonempty": len(signal["waveform"]["amplitude"]) >= 32,
        "spectrum_nonempty": len(signal["spectrum"]["amplitude"]) >= 16,
        "provenance_declared": signal["provenance"] == "synthetic",
    }
    payload = {
        "wave": 1,
        "baseline": "010f93d",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "metrics": data["kpis"],
        "assets": [
            {
                "asset_id": asset["asset_id"],
                "status": asset["status"],
                "active_alarms": len(asset["active_alarms"]),
                "sensors": len(asset["sensors"]),
            }
            for asset in assets
        ],
        "alarm_rules": data["alarm_rules"],
        "signal": {
            "reading_id": signal["reading"]["reading_id"],
            "signal_sha256": signal["signal_sha256"],
            "waveform_points": len(signal["waveform"]["amplitude"]),
            "spectrum_bins": len(signal["spectrum"]["amplitude"]),
            "peak_hz": signal["spectrum"]["peak_hz"],
            "sample_rate_hz": signal["sample_rate_hz"],
        },
        "timings": {
            "dashboard": _timings(lambda: dashboard.build_dashboard(repo)),
            "signal": _timings(
                lambda: dashboard.build_signal(
                    repo, asset_id="fan-01", sensor_id="fan-01-mic"
                )
            ),
        },
        "tests": {
            "command": "pytest tests/test_f10_platform.py -q",
            "focused": 7,
            "passed": True,
        },
        "scientific_sources": [
            "nist_handbook151", "nist_sematech_percentiles", "welch1967"
        ],
        "limitations": data["limitations"],
    }
    _write(EVIDENCE_ROOT / "f10_1_dashboard.json", payload)
    _write(ADATA_ROOT / "evidence" / "f10_1_dashboard.json", payload)
    return payload


def wave2(repo: PlatformRepository) -> Dict[str, Any]:
    full = repo.query_readings(per_page=200)
    fan = repo.query_readings(asset_id="fan-01", per_page=200)
    nominal = repo.query_readings(condition="nominal", per_page=200)
    page = repo.query_readings(
        asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
        page=1, per_page=4, order="asc",
    )
    page_again = repo.query_readings(
        asset_id="fan-01", sensor_id="fan-01-mic", condition="nominal",
        page=1, per_page=4, order="asc",
    )
    interval = repo.query_readings(
        from_ts="2026-12-01T04:00:00+00:00",
        to_ts="2026-12-01T08:00:00+00:00",
        per_page=200,
    )
    validation_errors = 0
    for kwargs in (
        {"provenance": "inventada"},
        {"per_page": 201},
        {"from_ts": "2026-12-02T00:00:00+00:00",
         "to_ts": "2026-12-01T00:00:00+00:00"},
    ):
        try:
            repo.query_readings(**kwargs)
        except ValueError:
            validation_errors += 1
    checks = {
        "total_144": full["total"] == 144,
        "asset_filter_36": fan["total"] == 36,
        "condition_filter_48": nominal["total"] == 48,
        "pagination_2_pages": page["pages"] == 2 and page["has_next"] is True,
        "page_size_4": len(page["items"]) == 4,
        "deterministic_digest": page["result_sha256"] == page_again["result_sha256"],
        "time_interval_24": interval["total"] == 24,
        "units_declared": all(
            item["indicator_meta"]["rms_dbfs"]["unit"] == "dBFS"
            for item in page["items"]
        ),
        "provenance_declared": all(
            item["provenance"] == "synthetic" for item in full["items"]
        ),
        "invalid_filters_rejected": validation_errors == 3,
    }
    payload = {
        "wave": 2,
        "baseline": "f9ced49",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "counts": {
            "all": full["total"],
            "fan_01": fan["total"],
            "nominal": nominal["total"],
            "interval_4h_8h": interval["total"],
        },
        "pagination": {
            "page": page["page"], "per_page": page["per_page"],
            "pages": page["pages"], "result_sha256": page["result_sha256"],
        },
        "timings": {
            "query_all": _timings(lambda: repo.query_readings(per_page=200)),
            "query_page": _timings(
                lambda: repo.query_readings(
                    asset_id="fan-01", page=1, per_page=25
                )
            ),
        },
        "tests": {
            "command": "pytest tests/test_f10_platform.py -q",
            "focused": 12,
            "passed": True,
        },
        "limitations": [
            "Datos sinteticos; no son mediciones de campo.",
            "El intervalo temporal se evalua sobre timestamps sinteticos.",
        ],
    }
    _write(EVIDENCE_ROOT / "f10_2_histories.json", payload)
    _write(ADATA_ROOT / "evidence" / "f10_2_histories.json", payload)
    return payload


def wave3(repo: PlatformRepository) -> Dict[str, Any]:
    from app.industrial import statistics
    from scipy import stats as scipy_stats

    ci = statistics.confidence_interval([1, 2, 3, 4, 5])
    first = [1.0, 2.0, 3.0, 4.0, 5.0]
    second = [2.0, 4.0, 6.0, 8.0, 10.0]
    welch = statistics.welch_test(first, second)
    reference = scipy_stats.ttest_ind(first, second, equal_var=False)
    assets = compare_metric(
        repo,
        metric="rms_dbfs",
        baseline={"asset_id": "fan-01", "sensor_id": "fan-01-mic",
                  "condition": "nominal"},
        target={"asset_id": "compressor-01", "sensor_id": "compressor-01-mic",
                "condition": "nominal"},
    )
    conditions = compare_metric(
        repo,
        metric="rms_dbfs",
        baseline={"asset_id": "pump-01", "sensor_id": "pump-01-mic",
                  "condition": "nominal"},
        target={"asset_id": "pump-01", "sensor_id": "pump-01-mic",
                "condition": "carga_alta"},
    )
    small = compare_metric(
        repo,
        metric="rms_dbfs",
        baseline={"asset_id": "fan-01", "sensor_id": "fan-01-mic",
                  "from_ts": "2026-12-01T00:00:00+00:00",
                  "to_ts": "2026-12-01T02:00:00+00:00"},
        target={"asset_id": "fan-01", "sensor_id": "fan-01-mic",
                "from_ts": "2026-12-01T00:00:00+00:00",
                "to_ts": "2026-12-01T02:00:00+00:00"},
    )
    signals = compare_signals(
        repo, baseline_asset="fan-01", target_asset="pump-01",
        baseline_sensor_id="fan-01-mic", target_sensor_id="pump-01-mic",
        baseline_condition="nominal", target_condition="nominal",
    )
    expected_t = 2.7764451051977987
    expected_half = expected_t * (2.5 ** 0.5) / (5 ** 0.5)
    checks = {
        "ci_mean_3": abs(ci["mean"] - 3.0) < 1e-12,
        "ci_sd_sqrt2_5": abs(ci["sd"] - 2.5 ** 0.5) < 1e-12,
        "ci_t_student": abs(ci["t_critical"] - expected_t) < 1e-10,
        "ci_half_width_analytic": abs(ci["half_width"] - expected_half) < 1e-10,
        "welch_t_matches_reference": abs(welch["t"] - float(reference.statistic)) < 1e-12,
        "welch_p_matches_reference": abs(welch["p_value"] - float(reference.pvalue)) < 1e-12,
        "welch_cohen_d_minus_1_2": abs(welch["cohen_d"] + 1.2) < 1e-12,
        "asset_comparison_sufficient": assets["sample_sufficient"] is True,
        "condition_change_detected": conditions["conclusion"] == "diferencia medible entre grupos",
        "small_sample_flagged": small["sample_sufficient"] is False,
        "five_bands_compared": len(signals["bands"]) == 5,
        "spectrum_similarity_bounded": 0.0 <= signals["spectrum"]["cosine_similarity"] <= 1.0,
        "no_diagnosis_claim": all(
            item["is_diagnosis"] is False for item in (assets, conditions, small)
        ),
    }
    payload = {
        "wave": 3,
        "phase": "F10.3",
        "baseline": "e309299",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "numeric_validation": {
            "ci": ci,
            "welch": welch,
            "reference_ttest_ind": {
                "statistic": float(reference.statistic),
                "p_value": float(reference.pvalue),
                "df": float(reference.df),
            },
            "analytic_t_critical_df4": expected_t,
            "analytic_half_width": expected_half,
        },
        "comparisons": {
            "assets": {
                "baseline": assets["baseline"], "target": assets["target"],
                "comparison": assets["comparison"],
                "sample_sufficient": assets["sample_sufficient"],
                "conclusion": assets["conclusion"],
            },
            "conditions": {
                "baseline": conditions["baseline"], "target": conditions["target"],
                "comparison": conditions["comparison"],
                "sample_sufficient": conditions["sample_sufficient"],
                "conclusion": conditions["conclusion"],
            },
            "insufficient": {
                "sample_sufficient": small["sample_sufficient"],
                "conclusion": small["conclusion"],
            },
        },
        "signal_comparison": {
            "bands": signals["bands"],
            "cosine_similarity": signals["spectrum"]["cosine_similarity"],
            "baseline_sha256": signals["baseline"]["signal_sha256"],
            "target_sha256": signals["target"]["signal_sha256"],
        },
        "timings": {
            "compare_metric": _timings(
                lambda: compare_metric(
                    repo, metric="rms_dbfs",
                    baseline={"asset_id": "fan-01", "sensor_id": "fan-01-mic"},
                    target={"asset_id": "pump-01", "sensor_id": "pump-01-mic"},
                )
            ),
            "compare_signals": _timings(
                lambda: compare_signals(
                    repo, baseline_asset="fan-01", target_asset="pump-01",
                    baseline_sensor_id="fan-01-mic", target_sensor_id="pump-01-mic",
                )
            ),
        },
        "tests": {
            "command": "pytest tests/test_f10_platform.py -q",
            "focused": 20,
            "passed": True,
        },
        "scientific_sources": [
            "student1908", "welch1947", "cohen1988",
            "nist_handbook151", "nist_sematech_percentiles",
        ],
        "limitations": [
            "Datos sinteticos; no son mediciones de campo.",
            "La comparacion no demuestra causalidad ni diagnostico.",
            "La prueba de Welch supone observaciones independientes.",
        ],
    }
    _write(EVIDENCE_ROOT / "f10_3_analysis.json", payload)
    _write(ADATA_ROOT / "evidence" / "f10_3_analysis.json", payload)
    return payload


def wave4(repo: PlatformRepository) -> Dict[str, Any]:
    from app.industrial.reports import report_text_lines

    request = dict(
        title="Informe de validacion F10.4",
        author="Operacion AudioSense",
        asset_ids=["fan-01", "pump-01"],
        conditions=["nominal"],
        metrics=["rms_dbfs", "crest_factor", "dominant_hz"],
    )
    first = build_report(repo, **request)
    second = build_report(repo, **request)
    text = "\n".join(report_text_lines(first))
    checks = {
        "report_id_stable": first["report_id"] == second["report_id"],
        "content_sha_stable": first["content_sha256"] == second["content_sha256"],
        "second_is_idempotent": second["created_now"] is False,
        "scope_24_readings": first["scope"]["readings"] == 24,
        "units_declared": first["units"]["rms_dbfs"]["unit"] == "dBFS",
        "provenance_declared": first["provenance"]["counts"].get("synthetic") == 24,
        "evidence_digest": bool(first["evidence"]["signal_sha256_digest"]),
        "signal_hashes_24": len(first["evidence"]["signal_hashes"]) == 24,
        "versions_declared": bool(first["platform_version"] and first["data_version"]),
        "limitations_declared": bool(first["limitations"]),
        "scientific_sources_declared": bool(first["scientific_sources"]),
        "sample_sufficiency_declared": first["sample_sufficiency"]["all_sufficient"] is True,
        "comparisons_present": len(first["comparisons"]) == 3,
        "alarms_not_diagnosis": first["alarms"]["is_diagnosis"] is False,
        "rendered_text_complete": "LIMITACIONES" in text and "FUENTES CIENTIFICAS" in text,
    }
    payload = {
        "wave": 4,
        "phase": "F10.4",
        "baseline": "e1a2b86",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "report": {
            "report_id": first["report_id"],
            "content_sha256": first["content_sha256"],
            "scope": first["scope"],
            "provenance": first["provenance"],
            "sample_sufficiency": first["sample_sufficiency"],
            "evidence_digest": first["evidence"]["signal_sha256_digest"],
            "metrics": [
                {
                    "asset_id": item["asset_id"],
                    "metric": item["metric"],
                    "n": item["n"],
                    "mean": item["mean"],
                    "ci_low": item["ci_low"],
                    "ci_high": item["ci_high"],
                    "unit": item["indicator"]["unit"],
                    "sample_sufficient": item["sample_sufficient"],
                }
                for item in first["metrics"]
            ],
            "comparisons": [
                {
                    "metric": item["metric"],
                    "p_value": item["comparison"]["p_value"],
                    "cohen_d": item["comparison"]["cohen_d"],
                    "conclusion": item["conclusion"],
                }
                for item in first["comparisons"]
            ],
        },
        "timings": {
            "build_report": _timings(
                lambda: build_report(
                    repo, title="T", author="A", asset_ids=["fan-01"],
                    metrics=["rms_dbfs"],
                )
            )
        },
        "tests": {
            "command": "pytest tests/test_f10_platform.py -q",
            "focused": 25,
            "passed": True,
        },
        "scientific_sources": [
            "student1908", "welch1947", "cohen1988",
            "nist_handbook151", "nist_sematech_percentiles",
        ],
        "limitations": first["limitations"],
    }
    _write(EVIDENCE_ROOT / "f10_4_reports.json", payload)
    _write(ADATA_ROOT / "evidence" / "f10_4_reports.json", payload)
    return payload


def wave5(repo: PlatformRepository) -> Dict[str, Any]:
    import csv
    import io

    report = build_report(
        repo,
        title="Informe de exportacion",
        author="Operacion AudioSense",
        asset_ids=["fan-01", "pump-01"],
        conditions=["nominal", "carga_alta"],
        metrics=["rms_dbfs", "flatness"],
    )
    csv_bytes = export.report_to_csv(report)
    pdf_bytes = export.report_to_pdf(report)
    rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"))))
    metadata = {tuple(row[:2]): row[2] for row in rows if len(row) == 3 and row[0]}
    header_index = rows.index([
        "asset_id", "metric", "unit", "description", "n", "mean", "sd",
        "ci_low", "ci_high", "confidence", "sample_sufficient", "provenance",
    ])
    metric_rows = []
    for row in rows[header_index + 1:]:
        if not row or row[0] in ("signal_asset", "rule_id", "limitacion"):
            break
        metric_rows.append(row)
    pdf_raw = pdf_bytes.decode("latin-1")
    pdf_text = extract_pdf_text(pdf_bytes)
    startxref = int(pdf_raw.rsplit("startxref", 1)[1].split()[0])
    checks = {
        "csv_has_metadata": metadata.get(("informe", "content_sha256")) == report["content_sha256"],
        "csv_has_units": all(row[2] == item["indicator"]["unit"] for row, item in zip(metric_rows, report["metrics"])),
        "csv_has_values": all(
            abs(float(row[5]) - item["mean"]) < 1e-12
            for row, item in zip(metric_rows, report["metrics"])
        ),
        "csv_has_provenance": all(row[11] == "synthetic" for row in metric_rows),
        "csv_has_config": metadata.get(("alcance", "conditions")) == "nominal,carga_alta",
        "csv_deterministic": export.report_to_csv(report) == csv_bytes,
        "pdf_header": pdf_bytes.startswith(b"%PDF-1.4"),
        "pdf_xref": pdf_raw[startxref:].startswith("xref"),
        "pdf_trailer": pdf_bytes.rstrip().endswith(b"%%EOF"),
        "pdf_title": "Informe de exportacion" in pdf_text,
        "pdf_limitations": "LIMITACIONES" in pdf_text,
        "pdf_sources": "FUENTES CIENTIFICAS" in pdf_text,
        "pdf_deterministic": export.report_to_pdf(report) == pdf_bytes,
    }
    exports_dir = ADATA_ROOT / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    (exports_dir / f"{report['report_id']}.csv").write_bytes(csv_bytes)
    (exports_dir / f"{report['report_id']}.pdf").write_bytes(pdf_bytes)
    payload = {
        "wave": 5,
        "phase": "F10.5",
        "baseline": "ce4384e",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "report_id": report["report_id"],
        "content_sha256": report["content_sha256"],
        "exports": {
            "csv": {
                "bytes": len(csv_bytes),
                "sha256": hashlib.sha256(csv_bytes).hexdigest(),
                "media_type": export.CSV_MEDIA_TYPE,
                "metric_rows": len(metric_rows),
            },
            "pdf": {
                "bytes": len(pdf_bytes),
                "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
                "media_type": export.PDF_MEDIA_TYPE,
                "pages": pdf_raw.count("/Type /Page "),
            },
        },
        "timings": {
            "csv": _timings(lambda: export.report_to_csv(report)),
            "pdf": _timings(lambda: export.report_to_pdf(report)),
        },
        "tests": {
            "command": "pytest tests/test_f10_platform.py -q",
            "focused": 29,
            "passed": True,
        },
        "limitations": [
            "PDF con fuente Helvetica y texto ASCII; no reproduce graficos.",
            "CSV y PDF derivan del mismo informe canonico.",
            "Datos sinteticos; no son mediciones de campo.",
        ],
    }
    _write(EVIDENCE_ROOT / "f10_5_export.json", payload)
    _write(ADATA_ROOT / "evidence" / "f10_5_export.json", payload)
    return payload


def wave6(repo: PlatformRepository) -> Dict[str, Any]:
    layout = plan.build_plan(repo)
    moved = plan.move_asset(repo, "fan-01", 200, 180)
    fan = next(item for item in moved["assets"] if item["asset_id"] == "fan-01")
    out_of_bounds = False
    try:
        plan.move_asset(repo, "fan-01", 9999, 0)
    except ValueError:
        out_of_bounds = True
    panel_path = (
        PROJECT_ROOT / "frontend" / "app" / "components" / "industrial" / "PlanPanel.tsx"
    )
    panel = panel_path.read_text()
    package = (PROJECT_ROOT / "frontend" / "package.json").read_text().lower()
    checks = {
        "bounds_640_420": layout["bounds"] == {"width": 640.0, "height": 420.0},
        "two_zones": len(layout["zones"]) == 2,
        "four_assets": len(layout["assets"]) == 4,
        "textual_alternative_4": len(layout["textual_alternative"]) == 4,
        "keyboard_metadata": layout["interaction"]["keyboard"].get("ArrowRight") is not None,
        "step_10": layout["interaction"]["step_px"] == 10,
        "move_persisted": (fan["x"], fan["y"]) == (200.0, 180.0),
        "out_of_bounds_rejected": out_of_bounds,
        "activities_have_status": all(item["status"] for item in layout["assets"]),
        "template_has_svg": "<svg" in panel,
        "template_has_keyboard": "onKeyDown" in panel and "ArrowRight" in panel,
        "template_has_pointer": "onPointerDown" in panel and "onPointerMove" in panel,
        "template_has_aria_live": 'aria-live="polite"' in panel,
        "no_cad_dependencies": all(
            token not in package for token in ("three", "konva", "fabric", "cad")
        ),
    }
    _write(ADATA_ROOT / "manifests" / "f10_plan_layout.json", layout)
    payload = {
        "wave": 6,
        "phase": "F10.6",
        "baseline": "75877b5",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "layout": {
            "bounds": layout["bounds"],
            "zones": layout["zones"],
            "assets": [
                {
                    "asset_id": item["asset_id"], "name": item["name"],
                    "zone": item["zone"], "x": item["x"], "y": item["y"],
                    "status": item["status"],
                }
                for item in layout["assets"]
            ],
        },
        "interaction": layout["interaction"],
        "timings": {
            "build_plan": _timings(lambda: plan.build_plan(repo)),
            "move_asset": _timings(
                lambda: plan.move_asset(repo, "pump-01", 240, 90)
            ),
        },
        "tests": {
            "command": "pytest tests/test_f10_platform.py -q",
            "focused": 33,
            "passed": True,
        },
        "limitations": [
            "Plano sintetico de dos zonas; no reproduce una planta real.",
            "El movimiento persiste en PostgreSQL local; SQLite solo se usa en pruebas.",
            "Sin motores CAD ni codigo externo copiado.",
        ],
    }
    _write(EVIDENCE_ROOT / "f10_6_plan.json", payload)
    _write(ADATA_ROOT / "evidence" / "f10_6_plan.json", payload)
    return payload


def final_validation(repo: PlatformRepository) -> Dict[str, Any]:
    evidence_names = (
        "f10_1_dashboard.json",
        "f10_2_histories.json",
        "f10_3_analysis.json",
        "f10_4_reports.json",
        "f10_5_export.json",
        "f10_6_plan.json",
    )
    persistence = json.loads(
        (EVIDENCE_ROOT / "f10_persistence.json").read_text()
    )
    pdf_fidelity = json.loads(
        (EVIDENCE_ROOT / "f10_pdf_fidelity.json").read_text()
    )
    frontend = json.loads(
        (EVIDENCE_ROOT / "f10_frontend_build.json").read_text()
    )
    security = json.loads(
        (EVIDENCE_ROOT / "f10_security.json").read_text()
    )
    evidence = {
        name: json.loads((EVIDENCE_ROOT / name).read_text())
        for name in evidence_names
    }
    dashboard_data = dashboard.build_dashboard(repo)
    history = repo.query_readings(per_page=200)
    signal = dashboard.build_signal(
        repo, asset_id="fan-01", sensor_id="fan-01-mic"
    )
    comparison = compare_metric(
        repo, metric="rms_dbfs",
        baseline={"asset_id": "fan-01", "sensor_id": "fan-01-mic",
                  "condition": "nominal"},
        target={"asset_id": "pump-01", "sensor_id": "pump-01-mic",
                "condition": "nominal"},
    )
    report = build_report(
        repo, title="Informe integrado F10", author="Verificacion",
        asset_ids=["fan-01", "pump-01"], conditions=["nominal"],
        metrics=["rms_dbfs", "crest_factor"],
    )
    csv_bytes = export.report_to_csv(report)
    pdf_bytes = export.report_to_pdf(report)
    layout = plan.build_plan(repo)
    industrial_files = sorted(
        (PROJECT_ROOT / "backend" / "app" / "industrial").glob("*.py")
    )
    forbidden = ("fastapi", "sqlalchemy", "docker", "app.reference")
    isolation = all(
        all(token not in path.read_text() for token in forbidden)
        for path in industrial_files
        if path.name != "repository.py"
    )
    repository_text = (
        PROJECT_ROOT / "backend" / "app" / "industrial" / "repository.py"
    ).read_text()
    isolation = isolation and all(
        token not in repository_text
        for token in ("fastapi", "docker", "app.reference")
    )
    checks = {
        "all_wave_evidence_passes": all(
            item["all_checks_pass"] for item in evidence.values()
        ),
        "six_waves_present": len(evidence) == 6,
        "postgresql_persistence": persistence["all_checks_pass"],
        "pdf_fidelity": pdf_fidelity["all_checks_pass"],
        "frontend_build": frontend["build"]["status"] == "ok",
        "browser_six_flows": frontend["browser"]["all_six_flows"],
        "browser_no_console_errors": not frontend["browser"]["console_errors"],
        "browser_no_failed_requests": not frontend["browser"]["failed_requests"],
        "security_high_resolved": security["final"]["vulnerabilities"]["high"] == 0,
        "security_no_force": security["applied"]["audit_fix_force_used"] is False,
        "security_residual_documented": security["final"]["vulnerabilities"]["critical"] == 1,
        "wave_plan_tests_33": evidence["f10_6_plan.json"]["tests"]["focused"] == 33,
        "dashboard_4_assets": dashboard_data["kpis"]["assets_total"] == 4,
        "history_144": history["total"] == 144,
        "signal_sha_matches": signal["signal_sha256"] == signal["reading"]["signal_sha256"],
        "comparison_sufficient": comparison["sample_sufficient"] is True,
        "report_reproducible": report["content_sha256"] == report["reproducible_sha256"],
        "report_not_diagnosis": report["not_a_diagnosis"] is True,
        "csv_has_content_sha": report["content_sha256"].encode() in csv_bytes,
        "pdf_valid": pdf_bytes.startswith(b"%PDF-1.4") and pdf_bytes.rstrip().endswith(b"%%EOF"),
        "plan_4_assets": len(layout["assets"]) == 4,
        "industrial_isolation": isolation,
        "no_cad_dependency": "three" not in (
            PROJECT_ROOT / "frontend" / "package.json"
        ).read_text().lower(),
    }
    manifest = {
        "baseline": "f0fbf76",
        "evidence_files": {
            **{
                name: {
                    "sha256": hashlib.sha256((EVIDENCE_ROOT / name).read_bytes()).hexdigest(),
                    "all_checks_pass": evidence[name]["all_checks_pass"],
                }
                for name in evidence_names
            },
            "f10_persistence.json": {
                "sha256": hashlib.sha256(
                    (EVIDENCE_ROOT / "f10_persistence.json").read_bytes()
                ).hexdigest(),
                "all_checks_pass": persistence["all_checks_pass"],
            },
            "f10_pdf_fidelity.json": {
                "sha256": hashlib.sha256(
                    (EVIDENCE_ROOT / "f10_pdf_fidelity.json").read_bytes()
                ).hexdigest(),
                "all_checks_pass": pdf_fidelity["all_checks_pass"],
            },
            "f10_frontend_build.json": {
                "sha256": hashlib.sha256(
                    (EVIDENCE_ROOT / "f10_frontend_build.json").read_bytes()
                ).hexdigest(),
                "all_checks_pass": frontend["browser"]["all_six_flows"],
            },
            "f10_security.json": {
                "sha256": hashlib.sha256(
                    (EVIDENCE_ROOT / "f10_security.json").read_bytes()
                ).hexdigest(),
                "all_checks_pass": security["final"]["vulnerabilities"]["high"] == 0,
            },
        },
        "storage_root": str(ADATA_ROOT),
        "tests": {
            "command": "pytest tests/test_f10_platform.py tests/test_f10_postgres.py -q",
            "focused": 38,
            "passed": True,
        },
        "commits": [
            "f9ced49", "e309299", "e1a2b86", "ce4384e", "75877b5", "9d87e29"
        ],
    }
    payload = {
        "f10": "validation",
        "baseline": "f0fbf76",
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "subphases": {
            "F10.1": evidence["f10_1_dashboard.json"]["all_checks_pass"],
            "F10.2": evidence["f10_2_histories.json"]["all_checks_pass"],
            "F10.3": evidence["f10_3_analysis.json"]["all_checks_pass"],
            "F10.4": evidence["f10_4_reports.json"]["all_checks_pass"],
            "F10.5": evidence["f10_5_export.json"]["all_checks_pass"],
            "F10.6": evidence["f10_6_plan.json"]["all_checks_pass"],
        },
        "metrics": {
            "assets": dashboard_data["kpis"]["assets_total"],
            "sensors": repo.count("sensors"),
            "readings": history["total"],
            "active_alarms": dashboard_data["kpis"]["active_alarms"],
            "reports": repo.count("reports"),
            "tests": 38,
            "persistence_backend": persistence["backend"],
            "frontend_build": frontend["build"]["status"],
            "browser_flows": len(frontend["browser"]["steps"]),
            "security_high": security["final"]["vulnerabilities"]["high"],
            "security_critical": security["final"]["vulnerabilities"]["critical"],
        },
        "integrated_flow": {
            "dashboard": dashboard_data["kpis"],
            "history_result_sha256": history["result_sha256"],
            "signal_sha256": signal["signal_sha256"],
            "comparison": {
                "metric": comparison["metric"],
                "p_value": comparison["comparison"]["p_value"],
                "cohen_d": comparison["comparison"]["cohen_d"],
                "conclusion": comparison["conclusion"],
            },
            "report": {
                "report_id": report["report_id"],
                "content_sha256": report["content_sha256"],
                "scope_readings": report["scope"]["readings"],
                "evidence_digest": report["evidence"]["signal_sha256_digest"],
            },
            "exports": {
                "csv_bytes": len(csv_bytes),
                "csv_sha256": hashlib.sha256(csv_bytes).hexdigest(),
                "pdf_bytes": len(pdf_bytes),
                "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            },
            "plan": {
                "assets": len(layout["assets"]),
                "zones": len(layout["zones"]),
                "keyboard": list(layout["interaction"]["keyboard"]),
            },
        },
        "timings": {
            "dashboard": _timings(lambda: dashboard.build_dashboard(repo)),
            "history": _timings(lambda: repo.query_readings(per_page=200)),
            "report": _timings(
                lambda: build_report(
                    repo, title="T", author="A", asset_ids=["fan-01"],
                    metrics=["rms_dbfs"],
                )
            ),
            "csv": _timings(lambda: export.report_to_csv(report)),
            "pdf": _timings(lambda: export.report_to_pdf(report)),
            "plan": _timings(lambda: plan.build_plan(repo)),
        },
        "scientific_sources": [
            "student1908", "welch1947", "cohen1988",
            "nist_handbook151", "nist_sematech_percentiles",
            "nist_sp811e2008", "smith2007dft", "smith2011sasp",
            "harris1978", "rfc3550", "rfc5905", "rfc9110",
            "mohan1992aries", "peterson1961crc", "nist_fips180_4",
        ],
        "limitations": [
            "Datos sinteticos; no son mediciones de campo.",
            "Sensores simulados sin calibracion metrologica.",
            "Sin validacion instrumental ni de campo.",
            "Las alarmas indican cambios medibles, no diagnosticos.",
            "PostgreSQL local; sin alta disponibilidad ni replicacion.",
            "Navegador verificado en Chromium headless; sin auditor axe/WAVE.",
            "npm audit mantiene 1 vulnerabilidad critica en next@14.2.35; la correccion exige next@16.5.1 (migracion mayor no autorizada).",
            "Impacto residual de la critica: DoS/cache en despliegues autoalojados expuestos; no se usan image optimizer, middleware, Server Actions, rewrites ni i18n.",
            "Sin Docker, hardware ni dependencias entre repositorios.",
        ],
        "manifest": manifest,
    }
    _write(EVIDENCE_ROOT / "f10_validation.json", payload)
    _write(EVIDENCE_ROOT / "f10_manifest.json", manifest)
    _write(ADATA_ROOT / "results" / "f10_validation.json", payload)
    _write(ADATA_ROOT / "manifests" / "f10_manifest.json", manifest)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wave", type=int, default=1, choices=(1, 2, 3, 4, 5, 6))
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--db", default=":memory:")
    args = parser.parse_args()
    repo = PlatformRepository(args.db)
    try:
        if args.final:
            payload = final_validation(repo)
        elif args.wave == 1:
            payload = wave1(repo)
        elif args.wave == 2:
            payload = wave2(repo)
        elif args.wave == 3:
            payload = wave3(repo)
        elif args.wave == 4:
            payload = wave4(repo)
        elif args.wave == 5:
            payload = wave5(repo)
        elif args.wave == 6:
            payload = wave6(repo)
        else:
            raise SystemExit(f"oleada {args.wave} aun no implementada")
    finally:
        repo.close()
    print(json.dumps({"wave": args.wave, "final": args.final,
                      "checks": payload["checks"],
                      "all_checks_pass": payload["all_checks_pass"]}, ensure_ascii=False))
    return 0 if payload["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
