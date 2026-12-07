"""Aislamiento del laboratorio y proteccion de datos reales."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  (registra las tablas)
from app.db import Base
from app.lab import safety, simulator
from app.lab.synthetic import populate_measurements
from app.models import Measurement
from app.routers import developer


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        yield db
    engine.dispose()


def add_measurement(db, source, value=0.3):
    db.add(
        Measurement(
            value=value,
            frequency=1000.0,
            status="OK",
            source=source,
        )
    )
    db.commit()


def count_by_source(db):
    rows = db.execute(
        text("SELECT source, COUNT(*) FROM measurements GROUP BY source")
    ).all()
    return {row[0]: int(row[1]) for row in rows}


def test_delete_synthetic_nunca_borra_reales_ni_desconocidos(session):
    add_measurement(session, "real")
    add_measurement(session, "synthetic")
    add_measurement(session, "unknown")

    deleted = safety.delete_synthetic_measurements(session)

    assert deleted == 1
    assert count_by_source(session) == {"real": 1, "unknown": 1}


def test_populate_measurements_marca_origen_sintetico(session):
    add_measurement(session, "real")
    safety.delete_synthetic_measurements(session)
    populate_measurements(session, n=5)

    counts = count_by_source(session)
    assert counts["real"] == 1
    assert counts["synthetic"] == 5


def test_simulator_solo_limpia_sinteticos_al_llegar_al_limite(session, monkeypatch):
    monkeypatch.setattr(simulator, "MAX_ROWS", 2)
    add_measurement(session, "real")
    add_measurement(session, "synthetic")
    add_measurement(session, "synthetic")

    reset = simulator._ensure_space(session)

    assert reset is True
    assert count_by_source(session) == {"real": 1}


def test_simulator_no_limpia_si_no_alcanza_el_limite(session, monkeypatch):
    monkeypatch.setattr(simulator, "MAX_ROWS", 10)
    add_measurement(session, "synthetic")

    assert simulator._ensure_space(session) is False
    assert count_by_source(session) == {"synthetic": 1}


def test_guardas_de_laboratorio(monkeypatch):
    monkeypatch.delenv(safety.LAB_ENV_VAR, raising=False)
    assert safety.lab_enabled() is False
    with pytest.raises(safety.LabOperationDisabled):
        safety.require_lab_enabled()

    monkeypatch.setenv(safety.LAB_ENV_VAR, "1")
    assert safety.lab_enabled() is True
    safety.require_lab_enabled()


def test_endpoints_v2_rechazan_operaciones_sin_flag(monkeypatch):
    monkeypatch.delenv(safety.LAB_ENV_VAR, raising=False)

    with pytest.raises(HTTPException) as generate_exc:
        developer.generate_data(db=None)
    assert generate_exc.value.status_code == 403

    with pytest.raises(HTTPException) as clear_exc:
        developer.clear_database(include_model=False, db=None)
    assert clear_exc.value.status_code == 403


def test_clear_por_defecto_no_borra_reales_ni_modelo(session, monkeypatch):
    monkeypatch.setenv(safety.LAB_ENV_VAR, "1")
    add_measurement(session, "real")
    add_measurement(session, "synthetic")

    result = developer.clear_database(include_model=False, db=session)

    assert result["deleted_synthetic"] == 1
    assert result["model_deleted"] is False
    assert count_by_source(session) == {"real": 1}


def test_measurement_por_defecto_es_real(session):
    session.add(Measurement(value=0.5, frequency=1000.0, status="OK"))
    session.commit()
    assert session.execute(text("SELECT source FROM measurements")).scalar() == "real"
