"""F13.3 REP correction: informes reales y compatibilidad sintetica.

Cubre REP-01 (reproducibilidad), REP-02 (CSV) y REP-03 (PDF) con un WAV de
prueba y readings reales persistidos. No usa las 960 grabaciones retenidas ni
calcula metricas de deteccion.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from sqlalchemy import insert, update

from app.industrial import export, reports
from app.industrial.repository import (
    PlatformRepository,
    assets_table,
    readings_table,
    sensors_table,
)

SYNTH_COMPAT_HASH = "c422539096a92f74e656059b4d90b2c573efdec4e085b59753a5258fd3fd12a9"


def _wav(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "reference.wav"
    t = np.arange(16000) / 16000.0
    y = 0.2 * np.sin(2 * np.pi * 1000 * t)
    sf.write(path, y.astype(np.float64), 16000, subtype="FLOAT")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _add_real(repo: PlatformRepository, tmp_path: Path, *, asset_id="real-fan", data_class="reference_recording"):
    path, digest = _wav(tmp_path)
    sensor_id = f"{asset_id}-mic"
    with repo.engine.begin() as conn:
        conn.execute(
            insert(assets_table).values(
                asset_id=asset_id, name="Activo real", family="fan", zone="F13",
                x=0, y=0, width=96, height=64, description="",
            )
        )
        conn.execute(
            insert(sensors_table).values(
                sensor_id=sensor_id, asset_id=asset_id, kind="microphone",
                sample_rate_hz=16000, channels=1, bandwidth_hz=8000,
                calibration_status="uncalibrated_reference", provenance="real",
            )
        )
        conn.execute(
            insert(readings_table).values(
                reading_id=f"{asset_id}-reading", asset_id=asset_id, sensor_id=sensor_id,
                recorded_at="2026-12-07T00:00:00+00:00", condition="reference",
                provenance="real", signal_seed=0, signal_sha256=digest,
                indicators=json.dumps({"rms_dbfs": -30.0}),
                acquisition_health=json.dumps({"status": "good"}),
                metadata=json.dumps({
                    "signal_path": str(path),
                    "data_class": data_class,
                    "sample_rate_hz": 16000,
                    "calibration_status": "uncalibrated_reference",
                }),
            )
        )
    return path, digest, sensor_id


def test_compatibilidad_sintetica_exacta():
    repo = PlatformRepository(":memory:")
    try:
        report = reports.build_report(
            repo, title="F13 compat", author="F13",
            asset_ids=["fan-01"], metrics=["rms_dbfs"],
        )
        assert report["content_sha256"] == SYNTH_COMPAT_HASH
    finally:
        repo.close()


def test_informe_real_reproducible_csv_pdf(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIOSENSE_SIGNAL_ROOT", str(tmp_path))
    repo = PlatformRepository(":memory:")
    try:
        path, digest, _ = _add_real(repo, tmp_path)
        first = reports.build_report(
            repo, title="F13 real", author="F13",
            asset_ids=["real-fan"], metrics=["rms_dbfs"],
        )
        second = reports.build_report(
            repo, title="F13 real", author="F13",
            asset_ids=["real-fan"], metrics=["rms_dbfs"],
        )
        assert first["content_sha256"] == second["content_sha256"]
        assert re.fullmatch(r"[0-9a-f]{64}", first["content_sha256"])
        assert first["provenance"]["data_classes"] == {"reference_recording": 1}
        assert "referencia" in first["provenance"]["statement"]
        assert first["limitations"][0].startswith("Grabaciones reales de referencia")
        assert "mimii2019" in first["scientific_sources"]
        assert first["signals"][0]["signal_sha256"] == digest
        assert first["signals"][0]["not_spl"] is True
        assert first["not_a_diagnosis"] is True
        assert any("no diagnosticos" in item for item in first["limitations"])
        csv_bytes = export.report_to_csv(first)
        assert b"provenance" in csv_bytes and b"real" in csv_bytes
        pdf = export.report_to_pdf(first)
        assert pdf.startswith(b"%PDF-1.4") and b"startxref" in pdf and pdf.rstrip().endswith(b"%%EOF")
        assert path.exists()
    finally:
        repo.close()


def test_informe_mixto_distingue_clases(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIOSENSE_SIGNAL_ROOT", str(tmp_path))
    repo = PlatformRepository(":memory:")
    try:
        _add_real(repo, tmp_path)
        report = reports.build_report(
            repo, title="F13 mixto", author="F13",
            asset_ids=["fan-01", "real-fan"], metrics=["rms_dbfs"],
        )
        classes = report["provenance"]["data_classes"]
        assert classes.get("synthetic", 0) > 0
        assert classes.get("reference_recording", 0) == 1
        assert "Mezcla" in report["provenance"]["statement"]
    finally:
        repo.close()


def test_hash_real_corrupto_rechazado(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIOSENSE_SIGNAL_ROOT", str(tmp_path))
    repo = PlatformRepository(":memory:")
    try:
        _add_real(repo, tmp_path)
        with repo.engine.begin() as conn:
            conn.execute(
                update(readings_table)
                .where(readings_table.c.reading_id == "real-fan-reading")
                .values(signal_sha256="0" * 64)
            )
        with pytest.raises(RuntimeError):
            reports.build_report(
                repo, title="F13 corrupto", author="F13",
                asset_ids=["real-fan"], metrics=["rms_dbfs"],
            )
    finally:
        repo.close()


def test_ruta_fuera_de_raiz_rechazada(tmp_path, monkeypatch):
    repo = PlatformRepository(":memory:")
    try:
        _add_real(repo, tmp_path)
        other = tmp_path / "other"
        other.mkdir()
        monkeypatch.setenv("AUDIOSENSE_SIGNAL_ROOT", str(other))
        with pytest.raises(ValueError):
            reports.build_report(
                repo, title="F13 ruta", author="F13",
                asset_ids=["real-fan"], metrics=["rms_dbfs"],
            )
    finally:
        repo.close()


def test_procedencia_campo_se_declara_sin_datos_reales():
    block, limitations, sources = reports._provenance_block(
        [{"provenance": "real", "metadata": {"data_class": "field_measurement"}}],
        {"real": 1},
    )
    assert block["data_classes"] == {"field_measurement": 1}
    assert "campo" in block["statement"].lower()
    assert any("calibracion" in item for item in limitations)
    assert "iso16063_1" in sources
