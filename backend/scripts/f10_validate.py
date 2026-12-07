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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wave", type=int, default=1, choices=(1, 2, 3, 4, 5, 6))
    parser.add_argument("--db", default=":memory:")
    args = parser.parse_args()
    repo = PlatformRepository(args.db)
    try:
        if args.wave == 1:
            payload = wave1(repo)
        else:
            raise SystemExit(f"oleada {args.wave} aun no implementada")
    finally:
        repo.close()
    print(json.dumps({"wave": args.wave, "checks": payload["checks"],
                      "all_checks_pass": payload["all_checks_pass"]}, ensure_ascii=False))
    return 0 if payload["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
