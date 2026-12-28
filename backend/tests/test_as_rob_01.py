"""AS-ROB-01: regresiones focalizadas de robustez física, lógica y API."""
from __future__ import annotations

import hashlib
import io
import json
import math
import zipfile

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import insert

from app.acquisition import (
    Calibration,
    ChannelQuality,
    ChannelSpec,
    DeviceCapabilities,
    SampledSignal,
)
from app.acquisition.contracts import ChannelKind
from app.core import dsp, envelope, features_advanced, filters, spectral, timefreq
from app.industrial import compare, dashboard, plan, reports, statistics
from app.industrial.repository import (
    PlatformRepository,
    ProjectRevisionConflict,
    get_engine_for_user,
    parse_timestamp,
    readings_table,
)
from app.projects import aus, service
from app.routers import industrial, projects as projects_router
from app.routers.f09x import DeviceConfigUpdate
from app.routers.interop import Ingest
from pydantic import ValidationError

from tests.test_as_ux_02_projects import (
    _rewrite_archive,
    add_fixture_config,
    api_client,
    build_rich_project,
    canon,
    insert_fixture_reading,
    make_archive,
    make_user,
    new_engine,
)


# --- 2. Validación física y matemática ------------------------------------


def test_proyecto_rechaza_booleanos_desbordamientos_y_nyquist():
    for bad in (True, False, 10**400, "16000", float("nan"), float("inf")):
        with pytest.raises(service.ProjectValidationError):
            service.validate_asset({
                "asset_id": "a1", "name": "A", "x": bad, "y": 0,
            })
    for bad in (True, False, 0, -1, float("nan"), float("inf"), 10**400):
        with pytest.raises(service.ProjectValidationError):
            service.validate_sensor({
                "sensor_id": "s1", "asset_id": "a1", "kind": "microphone",
                "sample_rate_hz": bad,
            }, asset_ids=["a1"])
    with pytest.raises(service.ProjectValidationError):
        service.validate_sensor({
            "sensor_id": "s1", "asset_id": "a1", "kind": "microphone",
            "sample_rate_hz": 16000, "bandwidth_hz": 8000.1,
        }, asset_ids=["a1"])
    ok = service.validate_sensor({
        "sensor_id": "s1", "asset_id": "a1", "kind": "microphone",
        "sample_rate_hz": 16000, "bandwidth_hz": 8000, "channels": 1024,
    }, asset_ids=["a1"])
    assert ok["bandwidth_hz"] == 8000 and ok["channels"] == 1024
    for channels in (0, 1025, True, 1.5, "1"):
        with pytest.raises(service.ProjectValidationError):
            service.validate_sensor({
                "sensor_id": "s1", "asset_id": "a1", "kind": "microphone",
                "channels": channels,
            }, asset_ids=["a1"])
    with pytest.raises(service.ProjectValidationError):
        service.validate_asset({
            "asset_id": "a1", "name": "A", "width": 0, "height": 64,
        })
    with pytest.raises(service.ProjectValidationError):
        service.validate_asset({
            "asset_id": "a1", "name": "A", "x": 545, "width": 96, "height": 64,
        })
    boundary = service.validate_asset({
        "asset_id": "a1", "name": "A", "x": 544, "y": 356, "width": 96, "height": 64,
    })
    assert boundary["x"] == 544 and boundary["y"] == 356
    with pytest.raises(service.ProjectValidationError):
        service.validate_capture_scope({
            "company": "ACME", "provenance": "synthetic",
            "devices": {"dev1": ["no-texto"]},
        })


def test_nucleo_dsp_y_filtros_rechazan_dominios_invalidos():
    for bad in (True, False, 0, -1, float("nan"), float("inf"), "16000", 10**400):
        with pytest.raises(ValueError):
            dsp.validate_sample_rate(bad)
    for bad in ([True, False], [10**400], ["1"], np.zeros((2, 2)), []):
        with pytest.raises(ValueError):
            dsp.as_signal(bad)
    assert dsp.amplitude_to_dbfs(True) is None
    assert dsp.amplitude_to_dbfs(10**400) is None
    assert dsp.power_to_dbfs(False) is None
    for edges in ([1000, 500], [float("nan"), 1000], [True, 1000], [0, 10**400]):
        with pytest.raises(ValueError):
            dsp.band_power_levels_dbfs([0.1, -0.1, 0.0, 0.0], 16000, edges)
    assert dsp.band_power_levels_dbfs([0.0] * 16, 8000, [4000, 8000]) == [None]
    with pytest.raises(ValueError):
        spectral.get_window_values("hann", True)
    with pytest.raises(ValueError):
        spectral.welch_psd([0.1] * 32, 16000, nperseg=True)
    with pytest.raises(ValueError):
        spectral.stft_spectrogram([0.1] * 32, 16000, nperseg=8, noverlap=True)
    with pytest.raises(ValueError):
        filters.design_sos("lowpass", 16000, 1000, order=True)
    with pytest.raises(ValueError):
        filters.design_sos("lowpass", 16000, True)
    with pytest.raises(ValueError):
        filters.response_at(np.ones((1, 6)), 16000, [True])
    with pytest.raises(ValueError):
        envelope.demodulate_amplitude([0.1] * 16, 16000, carrier_hz=True)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram([0.1] * 64, 16000, n_fft=True)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram([0.1] * 64, 16000, fmin_hz=float("nan"))
    with pytest.raises(ValueError):
        features_advanced.channel_matrix([[True], [False]])
    with pytest.raises(ValueError):
        features_advanced.channel_matrix(np.zeros((4, 2)), channels=True)


def test_contratos_adquisicion_y_estadistica_rechazan_tipos_invalidos():
    with pytest.raises(ValueError):
        Calibration("c", "m", "r", 1.0, "V", 0.1, coverage_factor=0.0)
    with pytest.raises(ValueError):
        ChannelSpec("c", "d", "n", ChannelKind.AUDIO, "V",
                    sample_rate_hz=16000, bandwidth_hz=0.0)
    with pytest.raises(ValueError):
        ChannelSpec("c", "d", "n", ChannelKind.AUDIO, "V",
                    sample_rate_hz=16000, bandwidth_hz=8000.1)
    with pytest.raises(ValueError):
        ChannelSpec("c", "d", "n", ChannelKind.AUDIO, "V", resolution_bits=True)
    with pytest.raises(ValueError):
        ChannelSpec("c", "d", "n", ChannelKind.AUDIO, "V", enabled="false")
    with pytest.raises(ValueError):
        DeviceCapabilities(max_sample_rate_hz=0)
    with pytest.raises(ValueError):
        DeviceCapabilities(max_channels=True)
    common = dict(
        device_id="d", stream_id="s", sequence=0, start_sample=0,
        sample_rate_hz=16000.0,
        acquired_monotonic_ns=0, device_time_ns=0,
        units=("V",), quality=(ChannelQuality("ch0"),),
    )
    with pytest.raises(ValueError):
        SampledSignal(**common, channel_ids=("ch0",), payload=np.array([[True], [False]]))
    with pytest.raises(ValueError):
        SampledSignal(**{**common, "sequence": True}, channel_ids=("ch0",), payload=np.zeros((4, 1)))
    with pytest.raises(ValueError):
        SampledSignal(**common, channel_ids=("ch0", "ch0"), payload=np.zeros((4, 2)))
    with pytest.raises(ValueError):
        statistics.confidence_interval([True, 2.0, 3.0])
    with pytest.raises(ValueError):
        statistics.confidence_interval([1.0, 2.0], confidence=True)
    with pytest.raises(ValueError):
        statistics.confidence_interval([1.0, 2.0], confidence=float("nan"))
    assert statistics.finite_or_none(True) is None
    assert statistics.finite_or_none(10**400) is None
    assert statistics.effect_label(True) is None
    assert statistics.effect_label(float("inf")) is None


# --- 3. Robustez lógica, API y .aus ---------------------------------------


def test_repositorio_validaciones_y_comparacion_de_constantes(tmp_path):
    engine, url = new_engine(tmp_path, "rob-repo", uid=1)
    user = make_user(1, ["read", "write", "admin"])
    created = service.create_project(engine, user, {"name": "Rob"})
    pid = created["project_id"]
    add_fixture_config(engine, user, pid, 1)
    rid, _sha = insert_fixture_reading(engine, pid)
    repo = PlatformRepository.for_project(pid, user_id=1, url=url)
    with pytest.raises(LookupError):
        repo.query_readings(asset_id="fan-01", sensor_id="no-existe")
    # Otro sensor del proyecto no puede combinarse con un activo ajeno.
    second = service.update_project(engine, user, pid, {
        "revision": 2,
        "assets": [
            {"asset_id": "fan-01", "name": "Fan", "family": "fan", "zone": "Z",
             "x": 0, "y": 0, "width": 96, "height": 64},
            {"asset_id": "fan-02", "name": "Fan2", "family": "fan", "zone": "Z",
             "x": 200, "y": 0, "width": 96, "height": 64},
        ],
        "sensors": [
            {"sensor_id": "fan-01-mic", "asset_id": "fan-01", "kind": "microphone",
             "sample_rate_hz": 16000, "channels": 1, "bandwidth_hz": 8000,
             "provenance": "synthetic"},
            {"sensor_id": "fan-02-mic", "asset_id": "fan-02", "kind": "microphone",
             "sample_rate_hz": 16000, "channels": 1, "bandwidth_hz": 8000,
             "provenance": "synthetic"},
        ],
    })
    assert second["revision"] == 3
    with pytest.raises(ValueError):
        repo.query_readings(asset_id="fan-02", sensor_id="fan-01-mic")
    # Fecha imposible, invertida y desplazamiento horario normalizado.
    with pytest.raises(ValueError):
        repo.query_readings(from_ts="2026-02-30T00:00:00+00:00")
    with pytest.raises(ValueError):
        repo.query_readings(
            from_ts="2026-12-02T00:00:00+00:00",
            to_ts="2026-12-01T00:00:00+00:00",
        )
    assert parse_timestamp("2026-12-01T06:00:00+02:00") == "2026-12-01T04:00:00+00:00"
    # Paginación enorme: vacía controlada y sin desbordamiento SQL.
    huge = repo.query_readings(page=10**30, per_page=25)
    assert huge["items"] == [] and huge["page"] == 10**30
    # Plano rechaza booleanos y desbordamientos.
    for bad in (True, 10**400, float("nan")):
        with pytest.raises(ValueError):
            repo.move_asset("fan-01", bad, 10, bounds=(640, 420), expected_revision=3)
    with pytest.raises(ProjectRevisionConflict):
        repo.move_asset("fan-01", 20, 10, bounds=(640, 420), expected_revision=2)

    # Comparación de lecturas constantes: resultado estructurado, no 500.
    base_time = "2026-12-01T00:00:00+00:00"
    from app.industrial.fixtures import generate_readings
    base = next(r for r in generate_readings() if r.asset_id == "fan-01" and r.sensor_id == "fan-01-mic")
    ind = dict(base.indicators); ind["rms_dbfs"] = -20.0
    with engine.begin() as conn:
        for idx, asset, sensor in ((1, "fan-01", "fan-01-mic"), (2, "fan-02", "fan-02-mic")):
            for j in range(3):
                conn.execute(insert(readings_table).values(
                    project_id=pid, reading_id=f"const-{idx}-{j}", asset_id=asset,
                    sensor_id=sensor, recorded_at=base_time, condition="prueba",
                    provenance="synthetic", signal_seed=idx * 10 + j,
                    signal_sha256=base.signal_sha256,
                    indicators=canon(ind), acquisition_health=canon(base.acquisition_health),
                    metadata=canon(base.metadata),
                ))
    result = compare.compare_metric(
        repo, metric="rms_dbfs",
        baseline={"asset_id": "fan-01", "sensor_id": "fan-01-mic", "condition": "prueba"},
        target={"asset_id": "fan-02", "sensor_id": "fan-02-mic", "condition": "prueba"},
    )
    assert result["comparison"]["reliable"] is False
    assert result["is_diagnosis"] is False
    assert "no se emite" in result["conclusion"]


def test_api_rechaza_entradas_invalidas_sin_500(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'api-rob.db'}"
    client = api_client(monkeypatch, url)
    u1 = {"x-test-user": "1", "x-test-perms": "read,write,admin"}
    created = client.post("/v3/projects", json={"name": "API Rob"}, headers=u1)
    assert created.status_code == 201
    pid = created.json()["project_id"]
    client.post(f"/v3/projects/{pid}/activate", headers=u1)
    bad_asset = client.patch(f"/v3/projects/{pid}", headers=u1, json={
        "revision": 1,
        "assets": [{"asset_id": "a1", "name": "A", "x": True, "y": 0}],
    })
    assert bad_asset.status_code == 400
    bad_nyq = client.patch(f"/v3/projects/{pid}", headers=u1, json={
        "revision": 1,
        "assets": [{"asset_id": "a1", "name": "A", "x": 0, "y": 0}],
        "sensors": [{"sensor_id": "s1", "asset_id": "a1", "kind": "mic",
                     "sample_rate_hz": 16000, "bandwidth_hz": 9000}],
    })
    assert bad_nyq.status_code == 400
    bad_scope = client.post("/v3/projects", headers=u1, json={
        "name": "Scope", "environment": "physical_acquisition",
        "capture_scope": {"company": "ACME", "provenance": "synthetic",
                          "devices": {"d1": ["x"]}},
    })
    assert bad_scope.status_code == 400
    assert client.post("/v3/projects", headers=u1, json={
        "name": "Assets", "assets": 5,
    }).status_code == 422
    assert client.patch(f"/v3/projects/{pid}", headers=u1, json={
        "name": "X", "revision": 999999999999999999999999,
    }).status_code == 409
    assert client.get("/v3/platform/history", params={"page": 10**30}, headers=u1).status_code == 200
    # Plano con booleano: no debe desplazar el activo.
    good = client.patch(f"/v3/projects/{pid}", headers=u1, json={
        "revision": 1,
        "assets": [{"asset_id": "a1", "name": "A", "x": 10, "y": 10, "width": 96, "height": 64}],
    })
    assert good.status_code == 200 and good.json()["revision"] == 2
    bad_move = client.patch("/v3/platform/plan/assets/a1", headers=u1,
                            json={"x": True, "y": 10, "revision": 2})
    assert bad_move.status_code in (400, 422)
    assert client.patch("/v3/platform/plan/assets/a1", headers=u1, json={
        "x": 10**400, "y": 10, "revision": 2,
    }).status_code == 422
    # Informe: duplicados y métricas vacías se rechazan.
    for payload in (
        {"title": "T", "author": "A", "asset_ids": ["a1", "a1"]},
        {"title": "T", "author": "A", "asset_ids": ["a1"], "metrics": []},
        {"title": "T", "author": "A", "asset_ids": ["a1"], "conditions": ["nominal", "nominal"]},
        {"title": "   ", "author": "A", "asset_ids": ["a1"]},
    ):
        assert client.post("/v3/platform/reports", json=payload, headers=u1).status_code in (400, 404, 422)


def test_aus_rechaza_estructuras_malformadas_y_senales_excluidas(tmp_path):
    counter = {"n": 0}

    def run_mutated(mutator, fix_manifest=True):
        counter["n"] += 1
        sub = tmp_path / f"case-{counter['n']}"
        sub.mkdir()
        engine, url, user, pid, *_ = build_rich_project(sub)
        archive = make_archive(engine, user, pid)
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            raw = {n: zf.read(n) for n in zf.namelist() if n != "manifest.sha256"}
        changes = mutator(raw)
        modified = _rewrite_archive(archive, changes, fix_manifest=fix_manifest)
        engine2, _url2 = new_engine(sub, "dst", uid=2)
        user2 = make_user(2, ["read", "write", "admin"])
        with pytest.raises(aus.AusFormatError):
            aus.import_project_aus(engine2, user2, io.BytesIO(modified))

    def manifest(fn):
        def apply(raw):
            m = json.loads(raw["manifest.json"]); fn(m)
            return {"manifest.json": canon(m).encode()}
        return apply

    def project(fn):
        def apply(raw):
            d = json.loads(raw["project.json"]); fn(d)
            return {"project.json": canon(d).encode()}
        return apply

    def readings(fn):
        def apply(raw):
            rows = [json.loads(line) for line in raw["readings.jsonl"].decode().splitlines()]
            fn(rows)
            return {"readings.jsonl": b"".join(canon(r).encode() + b"\n" for r in rows)}
        return apply

    run_mutated(manifest(lambda m: m.__setitem__("format_version", True)))
    run_mutated(manifest(lambda m: m["counts"].__setitem__("assets", True)))
    run_mutated(manifest(lambda m: m.pop("created_at")))
    run_mutated(project(lambda d: d.__setitem__("format_version", True)))
    run_mutated(project(lambda d: d["assets"][0].__setitem__("w", 1)))
    run_mutated(project(lambda d: d["assets"][0].__setitem__("x", True)))
    run_mutated(project(lambda d: d["sensors"][0].__setitem__("bandwidth_hz", 9000)))
    run_mutated(project(lambda d: d.__setitem__("name", 123)))
    run_mutated(readings(lambda rs: next(r for r in rs if r["reading_id"] == "cap-1")["indicators"].__setitem__("rms_dbfs", True)))
    run_mutated(readings(lambda rs: next(r for r in rs if r["reading_id"] == "cap-1")["indicators"].__setitem__("flatness", 2.0)))
    run_mutated(readings(lambda rs: next(r for r in rs if r["reading_id"] == "cap-1")["indicators"].__setitem__("dominant_hz", 9000.0)))
    run_mutated(readings(lambda rs: rs[0].__setitem__("signal_seed", 10**400)))
    run_mutated(readings(lambda rs: rs[0].__setitem__("condition", "x" * 40)))
    run_mutated(readings(lambda rs: rs[0].__setitem__("asset_id", ["x"])))

    # Tras importar, la lectura externa excluida no se inventa y el informe sigue operativo.
    valid_dir = tmp_path / "valid"
    valid_dir.mkdir()
    engine, url, user, pid, *_ = build_rich_project(valid_dir)
    archive = make_archive(engine, user, pid)
    engine2, url2 = new_engine(valid_dir, "valid-dst", uid=2)
    user2 = make_user(2, ["read", "write", "admin"])
    imported = aus.import_project_aus(engine2, user2, io.BytesIO(archive))
    repo = PlatformRepository.for_project(imported["project_id"], user_id=2, url=url2)
    with pytest.raises(LookupError):
        dashboard.build_signal(repo, asset_id="fan-01", sensor_id="fan-01-mic", reading_id="ext-1")
    report = reports.build_report(
        repo, title="T", author="A", asset_ids=["fan-01"], metrics=["rms_dbfs"],
    )
    assert report["signals"]
    assert report["not_a_diagnosis"] is True


def test_interop_f09x_y_servicios_rechazan_datos_invalidos():
    source = "ma://mecatria/local/00000000-0000-4000-8000-000000000004"
    with pytest.raises(ValidationError):
        Ingest(
            operating_states=[], diagnostic_results=[],
            events=[{"asset_id": "a1", "value": float("nan")}],
            acoustic_indicators=[],
        )
    with pytest.raises(ValidationError):
        Ingest(
            operating_states=[], events=[], diagnostic_results=[],
            acoustic_indicators=[{"indicator": "rms_pressure", "value": 1.0, "unit": "Pa"}],
        )
    with pytest.raises(ValidationError):
        Ingest(
            operating_states=[], events=[], diagnostic_results=[],
            acoustic_indicators=[{"asset_id": "a1", "time_s": 10**400, "indicator": "rms_pressure", "value": 1.0, "unit": "Pa"}],
        )
    with pytest.raises(ValidationError):
        DeviceConfigUpdate(metadata={"x": float("inf")})


def test_servicios_proyecto_rechazan_listas_y_miembros_invalidos(tmp_path):
    engine, _url = new_engine(tmp_path, "svc", uid=1)
    user = make_user(1, ["read", "write", "admin"])
    for payload in (
        {"name": "X", "assets": 5},
        {"name": "X", "sensors": "abc"},
        {"name": "X", "assets": [{"asset_id": "a", "name": "A"},
                                 {"asset_id": "a", "name": "B"}]},
        {"name": "X", "capture_scope": {"company": "ACME", "provenance": "synthetic",
                                        "devices": {"d1": "a1", "d2": "a1"}}},
        {"name": "X", "environment": "physical_acquisition",
         "capture_scope": {"company": "ACME", "provenance": "synthetic",
                           "devices": {"d1": ["a1"]}}},
    ):
        with pytest.raises(service.ProjectValidationError):
            service.create_project(engine, user, payload)
    p = service.create_project(engine, user, {"name": "M"})
    with pytest.raises(service.ProjectValidationError):
        service.set_member(engine, user, p["project_id"], 10**40, "viewer")
    with pytest.raises(service.ProjectValidationError):
        service.remove_member(engine, user, p["project_id"], 10**40)
    with pytest.raises(service.ProjectValidationError):
        service.duplicate_project(engine, user, p["project_id"], {"name": "   "})
