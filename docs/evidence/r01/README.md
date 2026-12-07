# Evidencia R01 — índice y reproducción

Directorio de evidencia pequeña de la revisión integral R01. Los volúmenes grandes
(manifiesto SHA-256 de línea base, volcado PostgreSQL) residen en
`/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/`.

## Archivos

| Archivo | Contenido |
|---|---|
| `baseline.json` | HEAD, rama, árbol limpio y hash del manifiesto de 434 archivos |
| `routes.txt`, `routes_after.txt` | Manifiesto de 32 rutas HTTP antes/después |
| `pytest.log`, `pytest_after.log`, `pytest_final.log` | Suite backend antes, tras correcciones y final |
| `focused_f09.log` | Pruebas F09.3/F09.7/F09.8 con nombres |
| `f09x_validate_final.json` | Validación F09.8: pérdida 0, p95 31,09 ms, 16/16 criterios |
| `api_latency.json` | p50/p95/p99 de cuatro rutas, 100 solicitudes cada una |
| `frontend_build_final.log` | `next build` exit 0 |
| `android_test.log` | `testDebugUnitTest` BUILD SUCCESSFUL |
| `firmware_test.log` | 6/6 pruebas host del protocolo ASF1 |
| `postgres_test_final.log` | Prueba PostgreSQL 1/1 |
| `deps_audit.log` | pip-audit y npm audit |
| `security_audit.md` | Hallazgos, causas, correcciones y riesgos VI/II/V |
| `science_audit.md` | Trazabilidad, independencia numérica y correcciones IV |
| `git_diff.txt` | 0 cambios en documentos/evidencias F06 |
| `science_tests_after.log` | 15/15 pruebas científicas e inventario |
| `summary.json` | Resultados consolidados y SHA-256 de la evidencia |
| `r01_4_*` | Evidencia R01.4: suite final, PostgreSQL, memoria de recuperación, F09.8, build de firmware, build/auditoría frontend, aislamiento local y `lsof` |

## Reproducción mínima

```bash
cd backend
.venv/bin/python -m pytest -q
F10_TEST_POSTGRES_URL="postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense" \
  .venv/bin/python -m pytest -q tests/test_f10_postgres.py
.venv/bin/python ../backend/scripts/f09x_validate.py /tmp/f09x.json
cd ../frontend && npm run build
cd ../android && ./gradlew testDebugUnitTest
cd ../firmware/esp32
export IDF_PYTHON_ENV_PATH="$HOME/.espressif/python_env/idf5.4_py3.12_env"
source ~/esp/esp-idf/export.sh && idf.py -B build build
```

El acta y la decisión están en `docs/ACEPTACION_R01.md`; la matriz en
`docs/R01_MATRIZ.csv`; el prerregistro en `docs/R01_PREREGISTRO.md`.
