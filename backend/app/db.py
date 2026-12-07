from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from dotenv import load_dotenv
import os

class Base(DeclarativeBase):
    pass

load_dotenv()  # lee las variables del archivo .env

# Default a Postgres local si no se define DATABASE_URL en entorno
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense",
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


def init_db() -> None:
    """Crea tablas de forma explicita (llamado desde el startup de FastAPI).

    No se ejecuta al importar el modulo para que el nucleo y los routers
    puedan importarse sin una base de datos disponible.
    """
    models.Base.metadata.create_all(bind=engine)
