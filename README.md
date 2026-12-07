# AI-AudioSense

Demo/MVP para analisis rapido de audio industrial con IA. Incluye backend FastAPI con procesamiento (librosa/NumPy) y frontend Next.js 15.5.29 con graficos en Recharts. Corre sobre PostgreSQL (aiaudiosense / audiouser / audiopwd) y puede orquestarse con Docker cuando haga falta.

## Normativa vigente

- Plan Maestro: `docs/PLAN_MAESTRO_AUDIOSENSE.md` (v0.7.0).
- Seis pilares permanentes de calidad: `docs/PILARES_CALIDAD.md`.
- Revisión integral R01, obligatoria antes de F13: `docs/REVISION_INTEGRAL_R01.md`.
- F09 ampliada: `docs/F09_EXPANDED.md`; inventario industrial: `docs/industrial/README.md`.
- Biblioteca científica autorizada y trazabilidad: `docs/scientific/`.

## Stack
- Backend: Python 3.10, FastAPI, SQLAlchemy, librosa, NumPy.
- Base de datos: Postgres (via `DATABASE_URL`), BD `aiaudiosense` usuario `audiouser` pwd `audiopwd`.
- Frontend: Next.js 15.5.29 (React 18), TailwindCSS, Recharts.
- Android: Kotlin + Jetpack Compose (F11), emulador API 35; consume `/v3/platform`.
- Contenedores opcionales: Docker/Docker Compose (backend, frontend, Postgres).

## Estructura
- `backend/app/main.py`: entry FastAPI, CORS, routers (`/analyze` u otros endpoints).
- `backend/app/core/`: nucleo independiente de FastAPI/DB (`dsp`, `features`, `heuristics`, `anomaly`, `training`, `ports`, `audio`).
- `backend/app/adapters/`: implementaciones de infraestructura, p. ej. `SqlMeasurementSource`.
- `backend/app/lab/`: generacion sintetica, simulador y guardas de laboratorio (no es flujo industrial).
- `backend/app/utils/audio_processing.py`: adaptador UploadFile -> nucleo acustico.
- `backend/app/utils/units.py`, `utils/features.py`: shims de compatibilidad hacia `app.core`.
- `backend/app/lab/synthetic.py`: datos sinteticos para mediciones y analisis (laboratorio).
- `backend/app/routers/analysis.py`: `GET /analyses` (dashboard de mediciones).
- `backend/app/routers/developer.py`: `/v2/generate|train|update|clear` para poblar/entrenar/testear.
- `backend/app/models.py`: tablas `Analysis`, `Measurement`, `Model`, `Machine`.
- `frontend/app/page.tsx`: landing + toggle modo dev, dashboard, charts, cards.
- `frontend/app/components/*`: `DashboardView`, `ChartView`, `ResultCard`.
- `android/`: aplicacion Android nativa F11 (Kotlin/Compose), pruebas y contratos F09.
- `docker-compose.yml`: orquesta backend, frontend (3001->3000) y Postgres.

## Como correr en local (sin Docker)
### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # en Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# configura tu Postgres local:
echo DATABASE_URL=postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense > .env
uvicorn app.main:app --reload --port 8000
# pruebas unitarias con senales sinteticas (no requieren base de datos):
pytest -q
```

### Frontend
```bash
cd frontend
npm install
# en bash: export NEXT_PUBLIC_API_URL=http://localhost:8000
# en PowerShell: $env:NEXT_PUBLIC_API_URL="http://localhost:8000"
npm run dev  # http://localhost:3000
```

## Como correr con Docker (opcional)
```bash
docker-compose up --build
# backend: http://localhost:8000
# frontend: http://localhost:3001
```

## Simulador de datos en tiempo real (laboratorio)
- Genera mediciones **sinteticas** (`source='synthetic'`) cada 5 s. Al llegar a 10 000 filas sinteticas, limpia solo esas filas; nunca toca datos reales.
```bash
cd backend
# activa el entorno virtual si no lo hiciste:
#   PowerShell: .\.venv\Scripts\Activate.ps1
#   bash: source .venv/bin/activate
# instala deps si falta psycopg: pip install -r requirements.txt
python -m app.lab.simulator
```
- Variables opcionales: `SIM_INTERVAL_SECONDS` (segundos entre muestras), `SIM_ANOMALY_RATE` (0-1). Ejemplo: `SIM_INTERVAL_SECONDS=2 SIM_ANOMALY_RATE=0.1 python -m app.lab.simulator`.
- El dashboard ahora se refresca solo cada 5 s; basta con dejarlo abierto para ver los datos llegar.

## Endpoints principales
- `GET /analyses`  
  - Query: `skip`, `limit` (por defecto 0/10000).  
  - Devuelve filas de `measurements` para el dashboard (`timestamp`, `value` como amplitud lineal, `frequency`, `dominant_freq_hz`, `status`) mas `rms_dbfs` (conversion explicita) y `level_flatness_index` (indicador temporal, no flatness espectral).

- Modo desarrollador (`/v2/*`, laboratorio)  
  - Requiere `ALLOW_LAB_OPERATIONS=1`; sin el flag responden 403 y no modifican nada.  
  - `POST /v2/generate`: reemplaza solo mediciones sintéticas por 10k nuevas.  
  - `POST /v2/train`: entrena y guarda IsolationForest (modelo único) e indica la procedencia usada.  
  - `POST /v2/update`: compat, responde que uses `/anomaly/stream`.  
  - `POST /v2/clear`: borra solo `measurements.source='synthetic'`; `include_model=true` es opt-in para borrar además `models`/`model_if.pkl`.

- Modelado de anomalías (`/anomaly/*`)  
  - `POST /anomaly/train`: entrena IsolationForest con ventana/percentil opcionales.  
  - `GET /anomaly/stream`: puntúa la última ventana y entrega estado/score/umbral.

## Notas de datos/modelo
- Procesamiento: FFT basica, calculo de RMS/crest y energia por bandas 0-12 kHz. **No se normaliza** la senal antes de medir nivel.
- Unidades: niveles en **dBFS relativos a escala completa digital** (no dB SPL calibrados). `value` en la BD es amplitud lineal (escala completa = 1.0). `rms_dbfs = 20*log10(value)`.
- `flatness` es un indicador adimensional 0..1; para ruido blanco finito ronda 0.56 (mediana exponencial), no 1.0.
- `snr_db` es una **estimacion** por piso de ruido espectral; devuelve `None` si no hay piso medible (tono puro).
- Heuristica de tamizaje (no diagnostico): nivel > -3 dBFS, dominante > 8500 Hz, flatness > 0.25, crest > 6, SNR < 3 dB. Umbrales documentados en `audio_processing.HEURISTIC_THRESHOLDS`.
- Generador sintetico: `app.lab.synthetic.populate_measurements` produce amplitud lineal 0-1 y frecuencia 100-5000 Hz; status simulado "OK"/"Anomalo" y `source='synthetic'`.
- Procedencia: `measurements.source` distingue `real`, `synthetic` y `unknown` (filas legadas). Las migraciones solo agregan la columna y etiquetan lo existente como `unknown`.
- Resultados de modelo: `/anomaly/*` y los campos `model_*` de `/analyses` llevan `result_type='model_estimate'`; `/analyze` lleva `result_type='heuristic_estimate'`.

## UI rapida
- Toggle "Modo desarrollador": dispara generate/train/update/clear y refresca dashboard.  
- Dashboard: grafica todas las claves numericas de `GET /analyses`.  
- Sin uploader: el dashboard consume solo `measurements` generadas/simuladas.

## Entornos
- Desarrollo y produccion: Postgres (local o contenedor) con `DATABASE_URL=postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense` (ajusta host si usas Docker).

## Pruebas
- Unitarias con senales sinteticas de resultado conocido: `cd backend && pytest -q`.
- Cubren RMS/dBFS, frecuencia dominante, flatness, SNR estimado, bandas/Nyquist, validacion de archivos y features.
- Cubren independencia del nucleo (sin FastAPI/SQLAlchemy/psycopg), entrenamiento con fuente en memoria e inferencia.
- No requieren PostgreSQL ni levantar servidores; la app se importa sin abrir conexiones (el esquema se crea en el startup).

## Proximos pasos sugeridos
- Tests de integracion (flujo `/v2/*` y consultas del dashboard) y CI simple.
- Calibracion con un microfono/ruido de referencia si se requieren dB SPL absolutos.
