"""El nucleo debe funcionar sin FastAPI, PostgreSQL ni frontend."""

import os
from pathlib import Path
import subprocess
import sys

BACKEND = Path(__file__).resolve().parents[1]


def run_python(code: str, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        env=env,
    )


def test_nucleo_importa_sin_frameworks_ni_db():
    code = """
import sys
import app.core.audio
import app.core.anomaly
import app.core.detection
import app.core.dsp
import app.core.envelope
import app.core.evaluation
import app.core.features
import app.core.features_advanced
import app.core.filters
import app.core.heuristics
import app.core.ports
import app.core.provenance
import app.core.signatures
import app.core.spectral
import app.core.synthetic
import app.core.timefreq
import app.core.training

# Nota: sklearn/numpy/scipy/librosa son dependencias del DSP, no del
# framework web ni de la base de datos.
forbidden = {"fastapi", "starlette", "sqlalchemy", "psycopg", "psycopg2"}
loaded = forbidden & set(sys.modules)
assert not loaded, sorted(loaded)
"""
    result = run_python(code)
    assert result.returncode == 0, result.stderr


def test_app_fastapi_importa_sin_conectar_a_la_base():
    code = """
import app.main
assert app.main.app is not None
print("ok")
"""
    # Driver en memoria: demuestra que importar no abre conexion alguna.
    env = os.environ.copy()
    env["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
    result = run_python(code, env=env)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_nucleo_no_importa_adaptadores_ni_routers():
    code = """
import sys
import app.core.audio
assert "app.routers.analysis" not in sys.modules
assert "app.utils.model_loader" not in sys.modules
assert "app.adapters.measurements" not in sys.modules
assert "app.datasets" not in sys.modules
assert "app.lab" not in sys.modules
"""
    result = run_python(code)
    assert result.returncode == 0, result.stderr
