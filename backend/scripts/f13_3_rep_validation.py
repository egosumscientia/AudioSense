#!/usr/bin/env python3
"""F13.3 REP correction: informes/exportaciones reales focalizados.

Usa cuatro clips retenidos (uno por familia), no repite los 960. Verifica
REP-01 reproducibilidad, REP-02 CSV y REP-03 PDF con procedencia real, y
compatibilidad exacta del informe sintetico anterior.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from sqlalchemy import insert

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core import dsp, features_advanced  # noqa: E402
from app.industrial import export, reports  # noqa: E402
from app.industrial.repository import (  # noqa: E402
    PlatformRepository,
    assets_table,
    readings_table,
    sensors_table,
)

RETAINED = Path("/Volumes/ADATA-1TB/audiosense/f13/retained")
MANIFEST = ROOT.parent / "docs" / "evidence" / "f13" / "f13_1_retained_files.json"
SYNTH_HASH = "c422539096a92f74e656059b4d90b2c573efdec4e085b59753a5258fd3fd12a9"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def indicators(path):
    y, sr = sf.read(str(path), dtype="float64", always_2d=True)
    y = y[:, 0]
    time = features_advanced.time_features(y)
    rms = dsp.amplitude_to_dbfs(float(time["rms_amplitude"]))
    return {"rms_dbfs": -120.0 if rms is None else float(rms), "crest_factor": float(time["crest_factor"] or 0.0)}


def main():
    os.environ["AUDIOSENSE_SIGNAL_ROOT"] = str(RETAINED)
    rows = json.load(open(MANIFEST))["files"]
    picked = []
    seen = set()
    for row in rows:
        if row["family"] not in seen:
            seen.add(row["family"])
            picked.append(row)
        if len(picked) == 4:
            break

    repo = PlatformRepository(":memory:")
    try:
        with repo.engine.begin() as conn:
            for row in picked:
                asset_id = f"f13-{row['family']}"
                sensor_id = f"{asset_id}-mic"
                path = RETAINED / row["relative_path"]
                conn.execute(insert(assets_table).values(
                    asset_id=asset_id, name=f"Referencia {row['family']}", family=row["family"],
                    zone="F13", x=0, y=0, width=96, height=64, description="",
                ))
                conn.execute(insert(sensors_table).values(
                    sensor_id=sensor_id, asset_id=asset_id, kind="microphone",
                    sample_rate_hz=16000, channels=1, bandwidth_hz=8000,
                    calibration_status="uncalibrated_reference", provenance="real",
                ))
                conn.execute(insert(readings_table).values(
                    reading_id=row["signal_id"], asset_id=asset_id, sensor_id=sensor_id,
                    recorded_at="2026-12-07T00:00:00+00:00", condition="reference",
                    provenance="real", signal_seed=0, signal_sha256=row["sha256"],
                    indicators=json.dumps(indicators(path)),
                    acquisition_health=json.dumps({"status": "good"}),
                    metadata=json.dumps({
                        "signal_path": str(path), "data_class": "reference_recording",
                        "sample_rate_hz": 16000, "calibration_status": "uncalibrated_reference",
                    }),
                ))
        asset_ids = [f"f13-{row['family']}" for row in picked]
        first = reports.build_report(repo, title="F13 REP real", author="F13", asset_ids=asset_ids, metrics=["rms_dbfs"])
        second = reports.build_report(repo, title="F13 REP real", author="F13", asset_ids=asset_ids, metrics=["rms_dbfs"])
        csv_bytes = export.report_to_csv(first)
        pdf = export.report_to_pdf(first)
        synth = reports.build_report(repo, title="F13 compat", author="F13", asset_ids=["fan-01"], metrics=["rms_dbfs"])
        mixed = reports.build_report(
            repo, title="F13 REP mixto", author="F13",
            asset_ids=["fan-01"] + asset_ids, metrics=["rms_dbfs"],
        )
    finally:
        repo.close()

    checks = {
        "REP-01_reproducible": first["content_sha256"] == second["content_sha256"],
        "REP-01_sha256_format": bool(__import__("re").fullmatch(r"[0-9a-f]{64}", first["content_sha256"])),
        "REP-01_real_provenance": first["provenance"].get("data_classes") == {"reference_recording": 4},
        "REP-01_reference_statement": "referencia" in first["provenance"]["statement"],
        "REP-01_no_diagnosis": first["not_a_diagnosis"] is True and any("no diagnosticos" in x for x in first["limitations"]),
        "REP-01_signal_hashes": all(s["signal_sha256"] in {r["sha256"] for r in picked} for s in first["signals"]),
        "REP-01_sources": "mimii2019" in first["scientific_sources"] and "mimii_dataset" in first["scientific_sources"],
        "REP-02_csv": b"provenance" in csv_bytes and b"real" in csv_bytes and b"dBFS" in csv_bytes,
        "REP-03_pdf": pdf.startswith(b"%PDF-1.4") and b"startxref" in pdf and pdf.rstrip().endswith(b"%%EOF"),
        "SYNTH_COMPAT": synth["content_sha256"] == SYNTH_HASH,
        "MIXED_PROVENANCE": mixed["provenance"].get("data_classes", {}).get("synthetic", 0) > 0
        and mixed["provenance"].get("data_classes", {}).get("reference_recording", 0) == 4
        and "Mezcla" in mixed["provenance"]["statement"],
    }
    evidence = {
        "stage": "F13.3-REP-correction",
        "date": "2026-12-07",
        "baseline_head": "85e71a4",
        "scope": "REP-01..03 y compatibilidad sintetica",
        "clips_used": [r["signal_id"] for r in picked],
        "clips_repeated_960": False,
        "checks": checks,
        "real_report": {
            "content_sha256": first["content_sha256"],
            "statement": first["provenance"]["statement"],
            "data_classes": first["provenance"]["data_classes"],
            "limitations": first["limitations"],
            "scientific_sources": first["scientific_sources"],
            "signals": [{"asset_id": s["asset_id"], "signal_sha256": s["signal_sha256"], "not_spl": s["not_spl"]} for s in first["signals"]],
            "csv_sha256": hashlib.sha256(csv_bytes).hexdigest(),
            "pdf_sha256": hashlib.sha256(pdf).hexdigest(),
        },
        "mixed_report": {
            "content_sha256": mixed["content_sha256"],
            "statement": mixed["provenance"]["statement"],
            "data_classes": mixed["provenance"]["data_classes"],
        },
        "synthetic_compatibility": {"content_sha256": synth["content_sha256"], "expected": SYNTH_HASH},
        "references": {
            "nist_fips180_4": "§6.2, FIPS PUB 180-4 (2015), DOI 10.6028/NIST.FIPS.180-4: SHA-256 para integridad/reproducibilidad; la serializacion canonica JSON es contrato interno, no requisito FIPS.",
            "nist_handbook151": "DOI 10.18434/M32189: IC y suficiencia muestral; sin cambio de criterio.",
            "student1908": "Biometrika 6(1):1-25, DOI 10.2307/2331554: distribucion t del IC.",
            "welch1947": "Biometrika 34(1/2):28-35, DOI 10.2307/2332510: comparacion de medias.",
            "cohen1988": "2.a ed., DOI 10.4324/9780203771587: tamano del efecto.",
            "nist_sematech_percentiles": "§1.3.5.6, DOI 10.18434/M32189: percentil nearest-rank.",
            "rep_contract": "REP-03: contrato interno de informes/exportaciones; sin norma externa de PDF.",
            "provenance": "F13.1 retained_files/manifests; no inferencia bibliografica.",
        },
        "f13_4_started": False,
    }
    out = ROOT.parent / "docs" / "evidence" / "f13" / "f13_3_rep_correction.json"
    out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")
    gate = {
        "stage": "F13.3-REP-correction",
        "status": "pass" if all(checks.values()) else "fail",
        "checks": checks,
        "failed": [k for k, v in checks.items() if not v],
        "evidence": str(out),
        "f13_4_started": False,
    }
    (ROOT.parent / "docs" / "evidence" / "f13" / "f13_3_rep_gate.json").write_text(
        json.dumps(gate, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps(gate, indent=2, ensure_ascii=False))
    return 0 if gate["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
