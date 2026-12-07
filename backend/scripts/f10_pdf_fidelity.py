#!/usr/bin/env python
"""Contraste del PDF/CSV con el informe F10.4 y los requisitos F10.5."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.industrial.export import (  # noqa: E402
    _wrap, extract_pdf_text, report_to_csv, report_to_pdf,
)
from app.industrial.repository import PlatformRepository  # noqa: E402
from app.industrial.reports import build_report, report_text_lines  # noqa: E402

PROJECT = Path(__file__).resolve().parents[2]
EVIDENCE = PROJECT / "docs" / "evidence" / "f10"
ADATA = Path("/Volumes/ADATA-1TB/audiosense/f10")


def main() -> int:
    repo = PlatformRepository(":memory:")
    try:
        report = build_report(
            repo, title="Fidelidad PDF: presión ≤ 2,5 µPa ± Δ ≈ 3 — operación",
            author="Verificación técnica",
            asset_ids=["fan-01", "pump-01"], conditions=["nominal"],
            metrics=["rms_dbfs", "crest_factor"],
        )
    finally:
        repo.close()
    csv_bytes = report_to_csv(report)
    pdf_bytes = report_to_pdf(report)
    rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"))))
    metadata = {tuple(row[:2]): row[2] for row in rows if len(row) == 3 and row[0]}
    signal_header = rows.index([
        "signal_asset", "reading_id", "condition", "unit", "sample_rate_hz",
        "samples", "peak_hz", "signal_sha256", "provenance",
    ])
    signal_rows = []
    for row in rows[signal_header + 1:]:
        if not row or row[0] == "rule_id":
            break
        signal_rows.append(row)
    pdf_text = extract_pdf_text(pdf_bytes)
    pdf_raw = pdf_bytes.decode("latin-1")
    metric_text = [
        f"{item['mean']:.6g}" for item in report["metrics"]
    ]
    page_count = pdf_raw.count("/Type /Page ")
    text_pages = max(1, math.ceil(len(_wrap(report_text_lines(report))) / 52))
    checks = {
        "csv_content_sha": metadata.get(("informe", "content_sha256")) == report["content_sha256"],
        "csv_evidence_digest": metadata.get(("evidencia", "signal_sha256_digest")) == report["evidence"]["signal_sha256_digest"],
        "csv_units": all(
            row[2] == item["indicator"]["unit"]
            for row, item in zip(
                [r for r in rows[rows.index([
                    "asset_id", "metric", "unit", "description", "n", "mean", "sd",
                    "ci_low", "ci_high", "confidence", "sample_sufficient", "provenance",
                ]) + 1:] if r and r[0] not in ("signal_asset", "rule_id", "limitacion")],
                report["metrics"],
            )
        ),
        "csv_signal_rows": len(signal_rows) == len(report["signals"]),
        "csv_signal_hashes": all(
            row[7] == item["signal_sha256"]
            for row, item in zip(signal_rows, report["signals"])
        ),
        "csv_deterministic": report_to_csv(report) == csv_bytes,
        "pdf_content_sha": report["content_sha256"] in pdf_text,
        "pdf_evidence_digest": report["evidence"]["signal_sha256_digest"] in pdf_text,
        "pdf_signal_hashes": all(
            item["signal_sha256"] in pdf_text for item in report["signals"]
        ),
        "pdf_units": all(
            item["indicator"]["unit"] in pdf_text for item in report["metrics"]
        ),
        "pdf_metric_values": all(value in pdf_text for value in metric_text),
        "pdf_provenance": "Datos sinteticos" in pdf_text,
        "pdf_limitations": "LIMITACIONES" in pdf_text,
        "pdf_sources": "FUENTES CIENTIFICAS" in pdf_text,
        "pdf_comparisons": "COMPARACIONES" in pdf_text,
        "pdf_waveform_chart": "FORMA DE ONDA" in pdf_text,
        "pdf_spectrum_chart": "ESPECTRO DE AMPLITUD" in pdf_text,
        "pdf_chart_pages": page_count == text_pages + len(report["signals"]),
        "pdf_deterministic": report_to_pdf(report) == pdf_bytes,
        "pdf_unicode_spanish": all(
            token in pdf_text for token in ("presión", "operación", "Verificación")
        ),
        "pdf_unicode_math_units": all(
            token in pdf_text for token in ("≤", "µPa", "±", "Δ", "≈", "—")
        ),
        "pdf_embedded_font": "/ToUnicode" in pdf_raw and "/FontFile2" in pdf_raw,
        "pdf_title_fidelity": report["title"] in pdf_text,
    }
    exports = ADATA / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    (exports / "f10_pdf_fidelity.pdf").write_bytes(pdf_bytes)
    (exports / "f10_pdf_fidelity.csv").write_bytes(csv_bytes)
    payload = {
        "f10": "pdf_fidelity",
        "report_id": report["report_id"],
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "report": {
            "content_sha256": report["content_sha256"],
            "scope_readings": report["scope"]["readings"],
            "metrics": len(report["metrics"]),
            "comparisons": len(report["comparisons"]),
            "signals": len(report["signals"]),
            "evidence_digest": report["evidence"]["signal_sha256_digest"],
        },
        "files": {
            "csv": {"bytes": len(csv_bytes), "sha256": hashlib.sha256(csv_bytes).hexdigest()},
            "pdf": {"bytes": len(pdf_bytes), "sha256": hashlib.sha256(pdf_bytes).hexdigest(), "pages": page_count},
        },
        "font": {
            "name": "Noto Sans / Noto Sans Math",
            "license": "SIL Open Font License 1.1",
            "license_file": "backend/app/industrial/fonts/OFL.txt",
            "primary_sha256": hashlib.sha256(
                (PROJECT / "backend" / "app" / "industrial" / "fonts" / "NotoSans-Regular.ttf").read_bytes()
            ).hexdigest(),
            "math_sha256": hashlib.sha256(
                (PROJECT / "backend" / "app" / "industrial" / "fonts" / "NotoSansMath-Regular.ttf").read_bytes()
            ).hexdigest(),
        },
        "charts": {
            "rationale": "F10.4 exige enlazar la senal fuente; se anaden forma de onda y espectro por activo para que el PDF sea fiel al informe y no solo una tabla.",
            "waveform_pages": len(report["signals"]),
            "spectrum_per_page": 1,
        },
        "limitations": [
            "Graficos vectoriales descriptivos, sin calibracion fisica.",
            "Un activo por pagina de senal; no se grafican todas las ventanas del alcance.",
            "PDF con Helvetica estandar y texto ASCII.",
        ],
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "f10_pdf_fidelity.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )
    (ADATA / "results" / "f10_pdf_fidelity.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps({"all_checks_pass": payload["all_checks_pass"], "checks": checks}, ensure_ascii=False))
    return 0 if payload["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
