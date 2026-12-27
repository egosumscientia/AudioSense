"""AS-UX-02: proyectos independientes, autorizacion, aislamiento y formato .aus."""
from __future__ import annotations

import io
import json
import os
import zipfile

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, text

from app.industrial import dashboard, reports
from app.industrial.domain import INDICATOR_SPECS
from app.industrial.fixtures import generate_readings, indicators_for_signal
from app.industrial.repository import (
    PlatformRepository,
    assets_table,
    captures,
    get_engine_for_user,
    readings_table,
    reports_table,
    sensors_table,
)
from app.projects import aus, service
from app.routers import industrial, projects as projects_router


def make_user(uid: int, perms=None):
    return {
        "user_id": uid,
        "username": f"user{uid}",
        "role": "admin" if perms and "admin" in perms else "operator",
        "permissions": list(perms or ["read", "write"]),
    }


def new_engine(tmp_path, name, uid=1):
    url = f"sqlite+pysqlite:///{tmp_path / (name + '.db')}"
    return get_engine_for_user(uid, url), url


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def add_fixture_config(engine, user, pid, revision=1):
    return service.update_project(engine, user, pid, {
        "revision": revision,
        "assets": [{
            "asset_id": "fan-01", "name": "Ventilador", "family": "fan",
            "zone": "Zona A", "x": 48, "y": 56, "width": 96, "height": 64,
            "description": "Activo de prueba",
        }],
        "sensors": [{
            "sensor_id": "fan-01-mic", "asset_id": "fan-01", "kind": "microphone",
            "sample_rate_hz": 16000, "channels": 1, "bandwidth_hz": 8000,
            "calibration_status": "uncalibrated_simulation", "provenance": "synthetic",
        }],
    })


def insert_fixture_reading(engine, pid, *, reading_id=None, recorded_at=None):
    base = next(
        r for r in generate_readings()
        if r.asset_id == "fan-01" and r.sensor_id == "fan-01-mic" and r.condition == "nominal"
    )
    rid = reading_id or base.reading_id
    with engine.begin() as conn:
        conn.execute(insert(readings_table).values(
            project_id=pid,
            reading_id=rid,
            asset_id="fan-01",
            sensor_id="fan-01-mic",
            recorded_at=recorded_at or base.recorded_at,
            condition="nominal",
            provenance="synthetic",
            signal_seed=base.signal_seed,
            signal_sha256=base.signal_sha256,
            indicators=canon(base.indicators),
            acquisition_health=canon(base.acquisition_health),
            metadata=canon(base.metadata),
        ))
    return rid, base.signal_sha256


def insert_capture_reading(repo, reading_id="cap-1"):
    pcm = np.array([0.1, -0.2, 0.3, -0.4] * 64, dtype="<f8").tobytes()
    import hashlib
    sha = hashlib.sha256(pcm).hexdigest()
    header = {
        "capture": True, "session_key": "sess-1", "sequence": 1,
        "samples": 256, "sample_rate_hz": 16000,
        "data_class": "synthetic", "not_spl": True,
    }
    repo.insert_capture_block(
        reading_id=reading_id, session_key="sess-1", sequence=1,
        header=header, pcm=pcm,
    )
    indicators = indicators_for_signal(np.frombuffer(pcm, dtype="<f8").reshape(-1, 1), 16000)
    repo.insert_capture_reading(
        reading_id=reading_id,
        asset_id="fan-01",
        sensor_id="fan-01-mic",
        recorded_at="2026-12-20T00:00:00+00:00",
        provenance="synthetic",
        signal_sha256=sha,
        indicators=indicators,
        health={"status": "online"},
        metadata=header,
    )
    repo.mark_capture_published(reading_id)
    return sha


def make_archive(engine, user, pid) -> bytes:
    temp = aus.export_project_aus(engine, user, pid)
    data = temp.read()
    temp.close()
    return data


def test_creacion_vacia_edicion_revision_y_persistencia(tmp_path):
    engine, url = new_engine(tmp_path, "a")
    user = make_user(1, ["read", "write", "admin"])
    created = service.create_project(engine, user, {
        "name": "Planta Norte", "company": "ACME", "plant": "N1",
        "description": "Proyecto vacío", "environment": "experimental",
    })
    pid = created["project_id"]
    assert created["assets"] == [] and created["sensors"] == []
    assert created["counts"] == {
        "assets": 0, "sensors": 0, "readings": 0, "reports": 0, "captures": 0,
    }
    assert created["revision"] == 1
    assert created["role"] == "admin"
    assert already_active_absent(service.list_projects(engine, user))

    updated = add_fixture_config(engine, user, pid, created["revision"])
    assert updated["revision"] == 2
    assert len(updated["assets"]) == 1 and len(updated["sensors"]) == 1
    assert updated["updated_at"] >= created["updated_at"]

    with pytest.raises(service.ProjectConflict):
        service.update_project(engine, user, pid, {
            "name": "Otro", "revision": created["revision"],
        })

    # Persistencia confirmada: nueva conexion/motor sobre el mismo fichero.
    engine2 = get_engine_for_user(1, url)
    reparsed = service.get_project(engine2, user, pid)
    assert reparsed["name"] == "Planta Norte"
    assert reparsed["assets"][0]["asset_id"] == "fan-01"
    assert reparsed["revision"] == 2

    activated = service.activate_project(engine, user, pid)
    assert activated["active_project_id"] == pid
    assert service.list_projects(engine, user)["active_project_id"] == pid
    assert service.list_projects(engine, user)["projects"][0]["active"] is True
    assert service.deactivate_project(engine, user)["active_project_id"] is None

    # No se puede eliminar un activo/sensor con lecturas.
    insert_fixture_reading(engine, pid)
    with pytest.raises(service.ProjectValidationError):
        service.update_project(engine, user, pid, {"assets": [], "sensors": []})


def already_active_absent(payload):
    assert payload["projects"][0]["active"] is False
    return True


def test_aislamiento_entre_proyectos_y_usuarios(tmp_path):
    engine, url = new_engine(tmp_path, "iso")
    u1 = make_user(10, ["read", "write", "admin"])
    u2 = make_user(20, ["read", "write", "admin"])
    u3 = make_user(30, ["read"])
    p1 = service.create_project(engine, u1, {"name": "Proyecto 1"})
    p2 = service.create_project(engine, u2, {"name": "Proyecto 2"})
    pid1, pid2 = p1["project_id"], p2["project_id"]
    add_fixture_config(engine, u1, pid1, 1)
    add_fixture_config(engine, u2, pid2, 1)
    insert_fixture_reading(engine, pid1, reading_id="r-p1", recorded_at="2026-12-01T00:00:00+00:00")
    insert_fixture_reading(engine, pid2, reading_id="r-p2", recorded_at="2026-12-02T00:00:00+00:00")

    # Mismo asset_id en dos proyectos con datos independientes.
    repo1 = PlatformRepository.for_project(pid1, user_id=10, url=url)
    repo2 = PlatformRepository.for_project(pid2, user_id=20, url=url)
    assert {item["reading_id"] for item in repo1.query_readings()["items"]} == {"r-p1"}
    assert {item["reading_id"] for item in repo2.query_readings()["items"]} == {"r-p2"}
    assert repo1.get_asset("fan-01")["name"] == "Ventilador"

    # u2 no puede ver ni operar el proyecto de u1.
    with pytest.raises(service.ProjectNotFound):
        service.get_project(engine, u2, pid1)
    with pytest.raises(service.ProjectNotFound):
        service.activate_project(engine, u2, pid1)
    with pytest.raises(service.ProjectNotFound):
        service.duplicate_project(engine, u2, pid1)

    # Autorizacion por proyecto: viewer lee, no escribe; operator escribe, no elimina.
    service.set_member(engine, u1, pid1, 20, "viewer")
    assert service.get_project(engine, u2, pid1)["role"] == "viewer"
    with pytest.raises(service.ProjectForbidden):
        service.update_project(engine, u2, pid1, {"name": "Cambio no autorizado"})
    service.set_member(engine, u1, pid1, 20, "operator")
    edited = service.update_project(engine, u2, pid1, {"name": "Editado por operador"})
    assert edited["name"] == "Editado por operador"
    with pytest.raises(service.ProjectForbidden):
        service.delete_project(engine, u2, pid1, confirm=True)
    # Permisos globales limitados: viewer global no puede crear.
    service.set_member(engine, u1, pid1, 30, "viewer")
    with pytest.raises(service.ProjectForbidden):
        service.create_project(engine, u3, {"name": "No permitido"})
    assert service.get_project(engine, u3, pid1)["project_id"] == pid1
    with pytest.raises(service.ProjectForbidden):
        service.update_project(engine, u3, pid1, {"name": "X"})

    removed = service.remove_member(engine, u1, pid1, 20)
    assert removed["removed"] is True
    with pytest.raises(service.ProjectNotFound):
        service.get_project(engine, u2, pid1)
    # No se puede dejar el proyecto sin administradores.
    with pytest.raises(service.ProjectValidationError):
        service.remove_member(engine, u1, pid1, 10)


def test_duplicacion_eliminacion_y_copias_independientes(tmp_path):
    engine, url = new_engine(tmp_path, "dup")
    user = make_user(1, ["read", "write", "admin"])
    p = service.create_project(engine, user, {"name": "Original"})
    pid = p["project_id"]
    add_fixture_config(engine, user, pid, 1)
    insert_fixture_reading(engine, pid)
    repo = PlatformRepository.for_project(pid, user_id=1, url=url)
    sha = insert_capture_reading(repo, "cap-dup")
    report = reports.build_report(repo, title="T", author="A", asset_ids=["fan-01"], metrics=["rms_dbfs"])

    copy = service.duplicate_project(engine, user, pid)
    cid = copy["project_id"]
    assert cid != pid
    assert copy["counts"] == {"assets": 1, "sensors": 1, "readings": 2, "reports": 1, "captures": 1}
    copy_repo = PlatformRepository.for_project(cid, user_id=1, url=url)
    assert copy_repo.get_reading("cap-dup")["signal_sha256"] == sha
    assert copy_repo.capture_pcm("cap-dup") is not None
    assert copy_repo.reports()[0]["content_sha256"] == report["content_sha256"]

    # Editar la copia no altera el original.
    service.update_project(engine, user, cid, {"name": "Copia editada"})
    assert service.get_project(engine, user, pid)["name"] == "Original"
    assert service.get_project(engine, user, cid)["name"] == "Copia editada"

    with pytest.raises(service.ProjectValidationError):
        service.delete_project(engine, user, pid, confirm=False)
    deleted = service.delete_project(engine, user, pid, confirm=True)
    assert deleted == {"deleted": True, "project_id": pid}
    with pytest.raises(service.ProjectNotFound):
        service.get_project(engine, user, pid)
    with pytest.raises(LookupError):
        PlatformRepository.for_project(pid, user_id=1, url=url)
    # La copia permanece intacta.
    assert PlatformRepository.for_project(cid, user_id=1, url=url).count("readings") == 2


def build_rich_project(tmp_path, name="aus-src"):
    engine, url = new_engine(tmp_path, name, uid=1)
    user = make_user(1, ["read", "write", "admin"])
    p = service.create_project(engine, user, {
        "name": "Proyecto .aus", "company": "ACME", "plant": "P1",
        "description": "Origen", "environment": "experimental",
    })
    pid = p["project_id"]
    add_fixture_config(engine, user, pid, 1)
    rid, sha = insert_fixture_reading(engine, pid)
    repo = PlatformRepository.for_project(pid, user_id=1, url=url)
    report = reports.build_report(repo, title="Informe .aus", author="A", asset_ids=["fan-01"], metrics=["rms_dbfs"])
    cap_sha = insert_capture_reading(repo, "cap-1")
    # Lectura real externa: su ruta no debe exportarse ni redistribuirse.
    base = next(r for r in generate_readings() if r.asset_id == "fan-01" and r.sensor_id == "fan-01-mic")
    meta = dict(base.metadata)
    meta.pop("scenario_id", None)
    meta.update({
        "signal_path": "/Volumes/corpus/privado/reference.wav",
        "data_class": "reference_recording",
    })
    with engine.begin() as conn:
        conn.execute(insert(readings_table).values(
            project_id=pid, reading_id="ext-1", asset_id="fan-01", sensor_id="fan-01-mic",
            recorded_at="2026-12-21T00:00:00+00:00", condition="reference",
            provenance="real", signal_seed=0, signal_sha256="a" * 64,
            indicators=canon(base.indicators), acquisition_health=canon(base.acquisition_health),
            metadata=canon(meta),
        ))
    # Otro proyecto ajeno que nunca debe aparecer en el archivo.
    other_engine_owner = service.create_project(engine, user, {"name": "Ajeno"})
    add_fixture_config(engine, user, other_engine_owner["project_id"], 1)
    insert_fixture_reading(engine, other_engine_owner["project_id"], reading_id="ajeno-reading")
    return engine, url, user, pid, rid, sha, report, cap_sha, other_engine_owner["project_id"]


def test_export_import_aus_autonomo_en_instancia_independiente(tmp_path):
    engine, url, user, pid, rid, sha, report, cap_sha, other_pid = build_rich_project(tmp_path)
    archive = make_archive(engine, user, pid)
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        names = set(zf.namelist())
        assert {"manifest.json", "manifest.sha256", "project.json", "readings.jsonl",
                "reports.jsonl", "captures.jsonl", "signals/cap-1.pcm"} <= names
        project_doc = json.loads(zf.read("project.json"))
        assert set(project_doc) == {
            "format_version", "name", "company", "plant", "description",
            "environment", "capture_scope", "assets", "sensors",
        }
        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["format_id"] == "audiosense-aus"
        assert manifest["format_version"] == 1
        assert manifest["signals"] == {
            "capture_pcm": 1, "synthetic_reconstructible": 1,
            "excluded_external": 1, "excluded_unavailable": 0,
        }
        assert manifest["counts"] == {
            "assets": 1, "sensors": 1, "readings": 3, "reports": 1, "captures": 1,
        }
        reading_lines = [json.loads(line) for line in zf.read("readings.jsonl").decode().splitlines()]
        assert {item["reading_id"] for item in reading_lines} == {rid, "cap-1", "ext-1"}
        external = next(item for item in reading_lines if item["reading_id"] == "ext-1")
        assert "signal_path" not in external["metadata"]
        assert "ajeno-reading" not in zf.read("readings.jsonl").decode()
        assert b"password" not in archive and b"token" not in archive.lower()

    # Instancia independiente: otra base y otro usuario.
    engine2, url2 = new_engine(tmp_path, "aus-dst", uid=2)
    user2 = make_user(2, ["read", "write", "admin"])
    imported = aus.import_project_aus(engine2, user2, io.BytesIO(archive))
    new_pid = imported["project_id"]
    assert new_pid != pid and imported["counts"] == {
        "assets": 1, "sensors": 1, "readings": 3, "reports": 1, "captures": 1,
    }
    repo2 = PlatformRepository.for_project(new_pid, user_id=2, url=url2)
    assert repo2.get_reading(rid)["signal_sha256"] == sha
    assert repo2.get_reading("cap-1")["signal_sha256"] == cap_sha
    assert repo2.reports()[0]["content_sha256"] == report["content_sha256"]
    dash = dashboard.build_dashboard(repo2)
    assert dash["kpis"]["assets_total"] == 1
    synth_signal = dashboard.build_signal(repo2, asset_id="fan-01", sensor_id="fan-01-mic", reading_id=rid)
    assert synth_signal["signal_sha256"] == sha
    cap_signal = dashboard.build_signal(repo2, asset_id="fan-01", sensor_id="fan-01-mic", reading_id="cap-1")
    assert cap_signal["signal_sha256"] == cap_sha
    # Otra importacion del mismo .aus crea otra identidad unica.
    again = aus.import_project_aus(engine2, user2, io.BytesIO(archive))
    assert again["project_id"] not in (pid, new_pid)
    # No accesible desde el proyecto/instancia originales.
    with pytest.raises(service.ProjectNotFound):
        service.get_project(engine, user, new_pid)


def _rewrite_archive(archive: bytes, changes: dict, *, fix_manifest=True) -> bytes:
    import hashlib
    source = zipfile.ZipFile(io.BytesIO(archive), "r")
    entries = {name: source.read(name) for name in source.namelist() if name not in ("manifest.sha256",)}
    source.close()
    entries.update(changes)
    if fix_manifest:
        if "manifest.json" in changes:
            manifest_bytes = entries["manifest.json"]
            if not manifest_bytes.endswith(b"\n"):
                manifest_bytes += b"\n"
        else:
            manifest = json.loads(entries["manifest.json"])
            for item in manifest["files"]:
                data = entries[item["path"]]
                item["sha256"] = hashlib.sha256(data).hexdigest()
                item["size"] = len(data)
            manifest_bytes = canon(manifest).encode() + b"\n"
        entries["manifest.json"] = manifest_bytes
        entries["manifest.sha256"] = (hashlib.sha256(manifest_bytes).hexdigest() + "\n").encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return out.getvalue()


def test_aus_rechaza_corrupcion_incompatibilidad_incompletos_y_secretos(tmp_path):
    engine, url, user, pid, *_ = build_rich_project(tmp_path)
    archive = make_archive(engine, user, pid)
    engine2, url2 = new_engine(tmp_path, "reject", uid=2)
    user2 = make_user(2, ["read", "write", "admin"])
    before = service.list_projects(engine2, user2)["projects"]

    with pytest.raises(aus.AusFormatError):
        aus.import_project_aus(engine2, user2, io.BytesIO(b"no es un zip"))
    with pytest.raises(aus.AusFormatError):
        aus.import_project_aus(engine2, user2, io.BytesIO(archive[:-20]))
    # Corrupcion de contenido sin actualizar manifiesto.
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        project = zf.read("project.json")
        raw = {name: zf.read(name) for name in zf.namelist()}
    corrupted = dict(raw)
    corrupted["project.json"] = project.replace(b"Origen", b"Manipu")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in corrupted.items():
            zf.writestr(name, data)
    with pytest.raises(aus.AusFormatError, match="SHA-256|corrup"):
        aus.import_project_aus(engine2, user2, io.BytesIO(out.getvalue()))

    # Version incompatible.
    manifest = json.loads(raw["manifest.json"])
    manifest_v2 = dict(manifest, format_version=2)
    bad_version = _rewrite_archive(archive, {"manifest.json": canon(manifest_v2).encode()})
    with pytest.raises(aus.AusFormatError, match="version de formato incompatible"):
        aus.import_project_aus(engine2, user2, io.BytesIO(bad_version))

    # Incompleto: eliminar una entrada declarada.
    incomplete = dict(raw)
    incomplete.pop("captures.jsonl")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in incomplete.items():
            zf.writestr(name, data)
    with pytest.raises(aus.AusFormatError, match="incompleto"):
        aus.import_project_aus(engine2, user2, io.BytesIO(out.getvalue()))

    # Ruta traversal.
    traversal = dict(raw)
    traversal["../evil.txt"] = b"x"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in traversal.items():
            zf.writestr(name, data)
    with pytest.raises(aus.AusFormatError, match="ruta no permitida"):
        aus.import_project_aus(engine2, user2, io.BytesIO(out.getvalue()))

    # Secreto/campo no permitido en project.json y metadata.
    project_doc = json.loads(raw["project.json"])
    project_doc_bad = dict(project_doc, password="secreto")
    bad_secret = _rewrite_archive(archive, {"project.json": canon(project_doc_bad).encode()})
    with pytest.raises(aus.AusFormatError, match="no permitidos|campos sensibles"):
        aus.import_project_aus(engine2, user2, io.BytesIO(bad_secret))

    # Límite de tamaño.
    os.environ["AUS_MAX_BYTES"] = "10"
    try:
        with pytest.raises(aus.AusFormatError, match="tamano maximo"):
            aus.import_project_aus(engine2, user2, io.BytesIO(archive))
    finally:
        os.environ.pop("AUS_MAX_BYTES", None)

    # Ninguna importacion fallida crea proyecto (atomicidad).
    after = service.list_projects(engine2, user2)["projects"]
    assert [item["project_id"] for item in before] == [item["project_id"] for item in after]


def api_client(monkeypatch, url):
    monkeypatch.setenv("AUDIOSENSE_F10_DB", url)
    monkeypatch.delenv("AUDIOSENSE_AUTH_DISABLED", raising=False)
    app = FastAPI()

    @app.middleware("http")
    async def inject_user(request, call_next):
        uid = request.headers.get("x-test-user")
        if uid:
            perms = request.headers.get("x-test-perms", "read,write,admin").split(",")
            request.state.user = make_user(int(uid), perms)
        return await call_next(request)

    app.include_router(projects_router.router)
    app.include_router(industrial.router)
    return TestClient(app)


def test_api_autorizacion_por_proyecto_aislamiento_y_flujo_aus(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'api.db'}"
    client = api_client(monkeypatch, url)
    u1 = {"x-test-user": "1", "x-test-perms": "read,write,admin"}
    u2 = {"x-test-user": "2", "x-test-perms": "read,write,admin"}
    viewer = {"x-test-user": "3", "x-test-perms": "read"}

    created = client.post("/v3/projects", json={
        "name": "API Project", "company": "ACME", "plant": "P1",
        "description": "", "environment": "experimental",
    }, headers=u1)
    assert created.status_code == 201
    pid = created.json()["project_id"]
    assert created.json()["assets"] == [] and created.json()["counts"]["readings"] == 0

    # Sin proyecto activo la plataforma exige seleccion.
    assert client.get("/v3/platform/dashboard", headers=u1).status_code == 400
    assert client.post(f"/v3/projects/{pid}/activate", headers=u1).status_code == 200
    dash = client.get("/v3/platform/dashboard", headers=u1)
    assert dash.status_code == 200
    assert dash.json()["kpis"]["assets_total"] == 0
    # Configuracion via PATCH con revision.
    patched = client.patch(f"/v3/projects/{pid}", headers=u1, json={
        "revision": 1,
        "assets": [{"asset_id": "fan-01", "name": "Fan", "family": "fan",
                    "zone": "Z", "x": 10, "y": 10, "width": 96, "height": 64}],
        "sensors": [{"sensor_id": "fan-01-mic", "asset_id": "fan-01", "kind": "microphone",
                     "sample_rate_hz": 16000, "channels": 1, "bandwidth_hz": 8000,
                     "calibration_status": "uncalibrated", "provenance": "synthetic"}],
    })
    assert patched.status_code == 200 and patched.json()["revision"] == 2
    assert client.get("/v3/platform/catalog", headers=u1).json()["assets"][0]["asset_id"] == "fan-01"
    assert client.get("/v3/platform/plan", headers=u1).status_code == 200

    # Otro usuario y otro proyecto no pueden cruzar datos.
    p2 = client.post("/v3/projects", json={"name": "Ajeno"}, headers=u2).json()
    pid2 = p2["project_id"]
    assert client.get("/v3/platform/dashboard", headers={**u1, "X-Project-Id": pid2}).status_code == 404
    assert client.get("/v3/platform/dashboard", headers={**u2, "X-Project-Id": pid}).status_code == 404
    assert client.get(f"/v3/projects/{pid}", headers=u2).status_code == 404
    assert client.post(f"/v3/projects/{pid}/activate", headers=u2).status_code == 404
    assert client.post("/v3/projects", headers=viewer, json={"name": "No"}).status_code == 403
    assert client.delete(f"/v3/projects/{pid}", headers=u1).status_code == 400
    assert client.delete(f"/v3/projects/{pid}?confirm=true", headers=u2).status_code == 404

    # Exportacion HTTP y reimportacion atomica confirmada.
    exported = client.get(f"/v3/projects/{pid}/export.aus", headers=u1)
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    imported = client.post(
        "/v3/projects/import",
        headers=u2,
        files={"file": ("api.aus", exported.content, "application/vnd.audiosense.aus+zip")},
    )
    assert imported.status_code == 201
    new_pid = imported.json()["project_id"]
    assert new_pid != pid and imported.json()["role"] == "admin"
    bad = client.post(
        "/v3/projects/import",
        headers=u2,
        files={"file": ("bad.aus", b"corrupto", "application/octet-stream")},
    )
    assert bad.status_code == 400
    # No aparecio un proyecto parcial tras el rechazo.
    names_u2 = [p["project_id"] for p in client.get("/v3/projects", headers=u2).json()["projects"]]
    assert set(names_u2) == {pid2, new_pid}
