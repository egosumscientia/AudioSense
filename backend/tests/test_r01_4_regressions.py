"""Regresiones focalizadas R01.4.

Cubren solo los hallazgos R01-17, R01-29, R01-30, R01-56, R01-57.
"""

from __future__ import annotations

import os
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.acquisition import ChannelQuality, IngestionService, SampledSignal
from app.acquisition.fixtures import demo_registry
from app.db import Base, get_db, init_db
from app.edge.contracts import make_block
from app.edge.storage import SegmentStore, recover
from app.industrial.repository import PlatformRepository
from app.main import app
from app.models import Measurement

PG_URL = os.getenv("F10_TEST_POSTGRES_URL")


def signal(sequence: int, start: int, value: float) -> SampledSignal:
    return SampledSignal(
        device_id="mic-esp32-01",
        stream_id="signals",
        sequence=sequence,
        start_sample=start,
        sample_rate_hz=16000.0,
        channel_ids=("ch0", "ch1"),
        acquired_monotonic_ns=start * 1_000_000,
        device_time_ns=int(start / 16000.0 * 1e9),
        payload=np.full((64, 2), value),
        units=("amplitud digital (FS=1.0)",) * 2,
        quality=(ChannelQuality("ch0"), ChannelQuality("ch1")),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )


def test_reinicio_crea_sesion_y_conserva_bloques(tmp_path):
    service = IngestionService(demo_registry(), tmp_path)
    service.open()
    assert service.ingest_signal(signal(0, 0, 0.1)).written
    assert service.ingest_signal(signal(1, 64, 0.1)).written

    reboot = service.ingest_signal(signal(0, 0, 0.9))
    assert reboot.written and not reboot.duplicate
    assert reboot.record_id.endswith(":s1:0")
    totals = service.status()["totals"]
    assert totals["persisted"] == 3
    assert totals["unaccounted"] == 0
    service.close()

    reopened = IngestionService(demo_registry(), tmp_path)
    reopened.open()
    try:
        assert reopened.status()["totals"]["persisted"] == 3
        report = reopened.stores.sampled.recovery
        assert report.recovered_count == 3
        assert len(report.sessions) == 2
        assert reopened.ingest_signal(signal(0, 0, 0.1)).duplicate
        assert reopened.ingest_signal(signal(0, 0, 0.9)).duplicate
    finally:
        reopened.close()


def test_bloque_esquema_1_0_legible_y_recuperacion_sin_payloads(tmp_path):
    block = make_block(
        device_id="dev",
        stream_id="s",
        sequence=0,
        start_sample=0,
        sample_rate_hz=16000.0,
        acquired_monotonic_ns=0,
        payload=np.zeros((8, 1)),
        schema_version="1.0",
    )
    store = SegmentStore(tmp_path)
    store.open()
    assert store.append(block).written
    store.close()

    report = recover(tmp_path)
    legacy = report.recovered_blocks[0]
    assert legacy.schema_version == "1.0"
    assert legacy.session_id is None
    assert legacy.block_id == "dev:s:0"

    reopened = SegmentStore(tmp_path)
    compact = reopened.open()
    assert compact.recovered_count == 1
    assert compact.recovered_blocks == ()
    assert reopened.block_ids() == {"dev:s:0"}
    reopened.close()


def test_migracion_source_idempotente(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'legacy.db'}")
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE measurements "
                    "(id INTEGER PRIMARY KEY, value FLOAT NOT NULL)"
                )
            )
            conn.execute(text("INSERT INTO measurements (value) VALUES (1.0)"))
        init_db(engine)
        init_db(engine)
        columns = {c["name"] for c in inspect(engine).get_columns("measurements")}
        assert "source" in columns
        with engine.connect() as conn:
            assert (
                conn.execute(text("SELECT source FROM measurements")).scalar()
                == "unknown"
            )
    finally:
        engine.dispose()


def test_regeneracion_laboratorio_atomica(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'lab.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    db = session_factory()
    db.add(Measurement(value=1.0, status="OK", source="synthetic"))
    db.add(Measurement(value=2.0, status="OK", source="real"))
    db.commit()

    def override_db():
        try:
            yield db
        finally:
            pass

    def fallo(db, n=10_000, *, commit=True):
        raise RuntimeError("fallo simulado de generacion")

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setenv("ALLOW_LAB_OPERATIONS", "1")
    monkeypatch.setattr("app.lab.synthetic.populate_measurements", fallo)
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post("/v2/generate")
        assert response.status_code == 500
        counts = dict(
            db.execute(
                text("SELECT source, COUNT(*) FROM measurements GROUP BY source")
            ).all()
        )
        assert counts == {"synthetic": 1, "real": 1}
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


@pytest.mark.skipif(not PG_URL, reason="F10_TEST_POSTGRES_URL no configurada")
def test_move_asset_concurrente_postgres():
    repo = PlatformRepository(PG_URL)
    original = repo.get_asset("fan-01")
    errors = []

    def mover(x: float) -> None:
        try:
            repo.move_asset("fan-01", x, 56, bounds=(640, 420))
        except Exception as exc:  # pragma: no cover - solo fallo real
            errors.append(exc)

    threads = [
        threading.Thread(target=mover, args=(x,)) for x in (48, 60, 72, 84)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    try:
        final = repo.get_asset("fan-01")
        assert not errors
        assert final["x"] in {48.0, 60.0, 72.0, 84.0}
        assert final["y"] == 56.0
    finally:
        repo.move_asset(
            "fan-01", original["x"], original["y"], bounds=(640, 420)
        )
        repo.close()
