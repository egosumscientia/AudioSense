from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from dotenv import load_dotenv
import os

_ADVISORY_LOCK_KEY = 0x41533031  # "AS01": serializa la migracion entre workers

class Base(DeclarativeBase):
    pass

load_dotenv()  # lee las variables del archivo .env

# Sin credenciales por defecto: la URL debe provenir del entorno o de .env.
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL es obligatoria; no se permiten credenciales por defecto"
    )

engine_kwargs = {"pool_pre_ping": True}

engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

from app import models
from app.security import models as _security_models  # noqa: F401  (create_all)


def _ensure_measurement_source_column(bind=None) -> None:
    """Migracion no destructiva e idempotente: agrega ``source`` si falta.

    En PostgreSQL se toma un advisory lock transaccional y se usa
    ``ADD COLUMN IF NOT EXISTS``; dos workers concurrentes no colisionan.
    Las filas previas quedan como 'unknown' (no se puede inferir su origen).
    """
    bind = engine if bind is None else bind
    inspector = inspect(bind)
    if not inspector.has_table("measurements"):
        return
    columns = {c["name"] for c in inspector.get_columns("measurements")}
    if "source" in columns:
        return
    with bind.begin() as conn:
        if bind.dialect.name == "postgresql":
            conn.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": _ADVISORY_LOCK_KEY}
            )
            current = {c["name"] for c in inspect(conn).get_columns("measurements")}
            if "source" in current:
                return
            conn.execute(
                text("ALTER TABLE measurements ADD COLUMN IF NOT EXISTS source VARCHAR(16)")
            )
        else:
            try:
                conn.execute(
                    text("ALTER TABLE measurements ADD COLUMN source VARCHAR(16)")
                )
            except OperationalError as exc:
                if "duplicate column" not in str(exc).lower():
                    raise
                return
        conn.execute(
            text("UPDATE measurements SET source = 'unknown' WHERE source IS NULL")
        )


def init_db(bind=None) -> None:
    """Crea/migra el esquema de forma explicita (startup de FastAPI).

    No se ejecuta al importar el modulo para que el nucleo y los routers
    puedan importarse sin una base de datos disponible.
    """
    bind = engine if bind is None else bind
    models.Base.metadata.create_all(bind=bind)
    _ensure_measurement_source_column(bind)
