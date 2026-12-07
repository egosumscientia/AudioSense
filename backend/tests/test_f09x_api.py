"""F09.8: integracion F10 para dispositivos, canales, senales y variables."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import f09x

app = FastAPI()
app.include_router(f09x.router)
client = TestClient(app)


def test_dispositivos_y_canales():
    response = client.get("/v3/f09x/devices")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert body["not_a_diagnosis"] is True
    device_id = body["devices"][0]["device_id"]
    channels = client.get(f"/v3/f09x/devices/{device_id}/channels")
    assert channels.status_code == 200
    assert len(channels.json()["channels"]) >= 1
    assert client.get("/v3/f09x/devices/no-existe/channels").status_code == 404


def test_configuracion_versionada():
    body = client.get("/v3/f09x/devices").json()
    device_id = body["devices"][0]["device_id"]
    before = body["devices"][0]["version"]
    response = client.patch(
        f"/v3/f09x/devices/{device_id}",
        json={"state": "degraded", "firmware": "demo-2"},
    )
    assert response.status_code == 200
    device = response.json()["device"]
    assert device["version"] == before + 1
    assert device["state"] == "degraded"
    assert client.patch(f"/v3/f09x/devices/{device_id}", json={}).status_code == 400


def test_descubrimiento_sin_registro_automatico():
    response = client.get("/v3/f09x/discovery")
    assert response.status_code == 200
    body = response.json()
    assert len(body["candidates"]) == 3
    assert body["auto_registered"] == 0
    assert body["requires_explicit_registration"] is True


def test_senal_con_unidades_procedencia_y_calibracion():
    response = client.get("/v3/f09x/signals/mic-esp32-01/signals", params={"max_points": 64})
    assert response.status_code == 200
    body = response.json()
    assert body["device_id"] == "mic-esp32-01"
    assert body["units"] == ["amplitud digital (FS=1.0)"] * 2
    assert body["provenance"] == "synthetic"
    assert body["calibration_status"] == "uncalibrated_simulation"
    assert body["not_a_diagnosis"] is True and body["not_spl"] is True
    assert len(body["time_s"]) == body["points"] == 64
    assert len(body["series"]) == 2
    assert client.get("/v3/f09x/signals/nope").status_code == 404


def test_variables_solo_lectura():
    response = client.get("/v3/f09x/variables", params={"device_id": "plc-s7-01"})
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 30
    assert body["read_only"] is True
    assert body["not_a_diagnosis"] is True
    assert all(row["provenance"] == "synthetic" for row in body["variables"])


def test_health_invariante_de_perdida():
    body = client.get("/v3/f09x/health").json()
    assert body["status"] == "ok"
    assert body["loss_invariant_holds"] is True
    assert body["unaccounted_loss_blocks"] == 0
