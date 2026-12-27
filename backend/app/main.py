import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.db import engine, init_db
from app.routers import analysis, developer, anomaly, industrial, f09x, projects
from app.security import router as security_router
from app.security.middleware import install_security_middleware
from app.security.service import SecurityService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # El esquema se crea al arrancar, no al importar el modulo.
    init_db()
    service = SecurityService(engine)
    service.ensure_seed_roles()
    admin_user = os.getenv("AUDIOSENSE_BOOTSTRAP_ADMIN_USERNAME")
    admin_password = os.getenv("AUDIOSENSE_BOOTSTRAP_ADMIN_PASSWORD")
    if admin_user and admin_password:
        try:
            service.bootstrap_admin(admin_user, admin_password)
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo crear el admin inicial: %s", type(exc).__name__)
    yield


app = FastAPI(title="AudioSense API", lifespan=lifespan)

_DEFAULT_ORIGINS = (
    "http://localhost:3000,http://127.0.0.1:3000,"
    "http://localhost:3001,http://127.0.0.1:3001"
)
origins = [
    item.strip()
    for item in os.getenv("AUDIOSENSE_CORS_ORIGINS", _DEFAULT_ORIGINS).split(",")
    if item.strip()
]
install_security_middleware(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(security_router.router)
app.include_router(projects.router)
app.include_router(analysis.router)
app.include_router(developer.router)
app.include_router(anomaly.router)
app.include_router(industrial.router)
app.include_router(f09x.router)

if os.getenv("AUDIOSENSE_CONTEXT_DIR") and os.getenv("AUDIOSENSE_CONTEXT_SOURCES"):
    from app.routers.interop import ingest_router, router as context_router

    app.include_router(context_router)
    app.include_router(ingest_router)


@app.get("/")
def health():
    return {"status": "ok"}

@app.post("/analyze")
async def analyze(file: UploadFile = File(...), machine_type: str = "generic"):
    from app.utils.audio_processing import analyze_audio

    try:
        return await analyze_audio(file, machine_type=machine_type)
    except ValueError as exc:
        # Entrada invalida (formato, senal vacia, parametros fisicos).
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Error interno al procesar el audio")
        raise HTTPException(
            status_code=500, detail="Error interno al procesar el audio"
        )

if __name__ == "__main__":
    import uvicorn

    host = os.getenv("AUDIOSENSE_HOST", "127.0.0.1")
    certfile = os.getenv("AUDIOSENSE_TLS_CERTFILE")
    keyfile = os.getenv("AUDIOSENSE_TLS_KEYFILE")
    if host not in {"127.0.0.1", "localhost", "::1"} and not (certfile and keyfile):
        raise SystemExit(
            "TLS requerido para host no local: define AUDIOSENSE_TLS_CERTFILE y "
            "AUDIOSENSE_TLS_KEYFILE"
        )
    uvicorn.run(
        "app.main:app",
        host=host,
        port=int(os.getenv("AUDIOSENSE_PORT", "8000")),
        reload=True,
        ssl_certfile=certfile,
        ssl_keyfile=keyfile,
    )
