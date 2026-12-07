import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.db import init_db
from app.routers import analysis, developer, anomaly, industrial, f09x


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # El esquema se crea al arrancar, no al importar el modulo.
    init_db()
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
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis.router)
app.include_router(developer.router)
app.include_router(anomaly.router)
app.include_router(industrial.router)
app.include_router(f09x.router)

@app.get("/")
def health():
    return {"status": "ok"}

logger = logging.getLogger(__name__)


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

    # Aislamiento local por defecto mientras no exista autenticacion.
    uvicorn.run(
        "app.main:app",
        host=os.getenv("AUDIOSENSE_HOST", "127.0.0.1"),
        port=int(os.getenv("AUDIOSENSE_PORT", "8000")),
        reload=True,
    )
