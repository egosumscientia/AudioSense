"""Regresiones focalizadas R01.2.

Cubren solo los defectos demostrados y corregidos: CORS, puerta de
laboratorio, cota de subida, cota de paginacion y cota de payload Edge.
"""

from __future__ import annotations

import struct

from fastapi.testclient import TestClient

from app.main import app


def test_cors_rechaza_origen_arbitrario():
    with TestClient(app) as client:
        response = client.get(
            "/v3/f09x/health", headers={"Origin": "http://evil.example"}
        )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") != "http://evil.example"


def test_cors_permite_frontend_local():
    with TestClient(app) as client:
        response = client.get(
            "/v3/f09x/health", headers={"Origin": "http://localhost:3000"}
        )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_anomaly_train_exige_laboratorio(monkeypatch):
    monkeypatch.delenv("ALLOW_LAB_OPERATIONS", raising=False)
    with TestClient(app) as client:
        response = client.post("/anomaly/train")
    assert response.status_code == 403


def test_events_limite_acotado():
    with TestClient(app) as client:
        response = client.get("/analyses/events", params={"limit": 1001})
    assert response.status_code == 422


def test_analyze_rechaza_subida_excesiva(monkeypatch):
    import app.utils.audio_processing as audio_processing

    monkeypatch.setattr(audio_processing, "MAX_UPLOAD_BYTES", 8)
    with TestClient(app) as client:
        response = client.post(
            "/analyze",
            files={"file": ("a.wav", b"0123456789", "audio/wav")},
        )
    assert response.status_code == 400
    assert "limite" in response.json()["detail"]


def test_recuperacion_rechaza_payload_excesivo(tmp_path):
    from app.edge.storage import _MAX_PAYLOAD_BYTES, recover

    raw = struct.pack("<4sII", b"ASB1", 2, _MAX_PAYLOAD_BYTES + 1)
    (tmp_path / "segment-000000.asb").write_bytes(raw)
    report = recover(tmp_path)
    assert report.corrupt_records == 1
    assert report.recovered_blocks == ()
