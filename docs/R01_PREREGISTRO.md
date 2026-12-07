# R01.0 — Prerregistro de la revisión integral

| Campo | Valor |
|---|---|
| Estado | R01.0 completado; criterios congelados antes de ejecutar pruebas |
| Fecha | 2026-12-07 |
| Rama | `main` |
| HEAD verificado | `3e3ae8eb9b3d079677f035afb0e6e0c13a000172` |
| Árbol de trabajo | Limpio al congelar la línea base |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0, §§5.6–5.8 |
| Norma | `docs/PILARES_CALIDAD.md` |
| Plan R01 | `docs/REVISION_INTEGRAL_R01.md` |
| Evidencia voluminosa | `/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/` |
| Manifiesto de línea base | `manifests/baseline_sha256.txt` (434 archivos versionados) |
| Matriz | `docs/R01_MATRIZ.csv` |

## 1. Congelación de la línea base

- Se verificó que `git rev-parse HEAD` devuelve exactamente la referencia autorizada `3e3ae8e…`.
- `git status --short` no reporta cambios.
- Se calcularon SHA-256 de los 434 archivos versionados y se guardaron en
  `/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/manifests/baseline_sha256.txt`.
- Se registraron HEAD y los últimos cinco commits en el mismo directorio de manifiestos.
- No se modificó código funcional durante R01.0. Las únicas ediciones son documentales:
  armonización de referencias normativas desactualizadas y este prerregistro.

## 2. Inventario de componentes y contratos

| Componente | Rutas | Contratos / interfaz | Pruebas existentes |
|---|---|---|---|
| Núcleo científico y DSP | `backend/app/core/` (20 módulos) | Funciones públicas de DSP, features, detección, evaluación, firmas y entrenamiento; puertos `MeasurementSource`/`SignalSource` | `test_core_*`, `test_dsp_*`, `test_units`, `test_features`, `test_signatures`, `test_detection`, `test_evaluation`, `test_timefreq` |
| Datasets | `backend/app/datasets/` (8 módulos) | Manifiesto, catálogo, particiones, métricas, adquisición, CLI | `test_dataset_*` |
| Laboratorio virtual | `backend/app/lab/` (8 módulos) | Guarda `ALLOW_LAB_OPERATIONS`; borrado limitado a `source='synthetic'` | `test_f08_lab`, `test_lab_isolation` |
| Edge F09.0 | `backend/app/edge/` (7 módulos) | `BlockEnvelope`, buffer acotado, segmentos CRC32+SHA-256, recuperación, reloj, salud | `test_f09_edge` |
| Adquisición F09.2/F09.7 | `backend/app/acquisition/` (8 módulos) | Contratos de señal/variable/evento, registro versionado, ingesta, sincronización | `test_f09x_acquisition`, `test_f09x_sync` |
| Adaptadores F09.3–F09.6 | `backend/app/acquisition/adapters/` (10 módulos) | Protocolo ASF1, MQTT, TCP, Modbus TCP/RTU, OPC UA, USB Audio, DAQ, simuladores | `test_f09x_firmware`, `test_f09x_transports`, `test_f09x_industrial`, `test_f09x_audio_daq` |
| API y backend | `backend/app/main.py`, `routers/`, `schemas.py`, `models.py`, `db.py`, `crud/` | 32 rutas HTTP; CORS; ciclo de vida; esquema SQLAlchemy | `test_f10_platform`, `test_f09x_api`, `test_f10_postgres` |
| Persistencia PostgreSQL | `backend/app/industrial/repository.py`, `db.py` | Tablas `f10_*`, `measurements`, `analyses`, `models`, `machines`; migración aditiva de `source` | `test_f10_postgres` |
| Plataforma web F10 | `frontend/app/` (18 archivos TS/TSX) | Cliente API, dashboard, históricos, informes, exportación CSV/PDF, plano 2D | Sin suite automatizada; `next build` |
| Android F11 (preservado) | `android/app/src/` (23 archivos Kotlin) | Contratos de operación/consulta, buffer, almacén de segmentos | 3 pruebas unitarias Kotlin |
| Firmware ESP32 | `firmware/esp32/` (11 archivos versionados) | Protocolo ASF1, I²S/ADC, bloques y reconexión | `firmware/esp32/test_host/test_protocol.c`; artefactos de compilación locales |
| Biblioteca científica | `docs/scientific/` | 54 fuentes, `sources.json`, `TRACEABILITY.md`, `VALIDATION_REPORT.md`, fichas y documentos | `test_dsp_scientific_reference`, verificación SHA-256 de documentos |
| Infraestructura | `docker-compose.yml`, Dockerfiles, `package.json`, `requirements.txt` | Despliegue local, dependencias, secretos de desarrollo | Auditoría estática y de dependencias |

## 3. Criterios cuantitativos pre-registrados

Se congelan antes de ejecutar cualquier prueba. Un umbral no alcanzado se reporta como
`fail` o `partial`; no se ajusta después de observar resultados.

| ID | Criterio de aceptación |
|---|---|
| C-01 | La suite backend completa termina con código 0: 0 fallos y 0 errores; duración ≤ 600 s. |
| C-02 | Las pruebas de PostgreSQL se ejecutan contra el servidor local disponible (no se omiten) y pasan. |
| C-03 | El manifiesto de 32 rutas HTTP se conserva sin eliminaciones ni cambios incompatibles. |
| C-04 | `app.core` se importa con FastAPI y SQLAlchemy bloqueados; 0 dependencias de framework o BD. |
| C-05 | Invariante de pérdida F09: `unaccounted = 0` en los seis flujos de `test_f09x_compatibility`. |
| C-06 | Error de retardo de sincronización ≤ 0,01 muestras (referencia aceptada F09.7: 0,0019). |
| C-07 | Latencia p95 de ingesta ≤ 50 ms (referencia aceptada F09.8: 26,2 ms). |
| C-08 | Latencia p95 de lectura API local ≤ 200 ms (medición reproducible, 100 solicitudes). |
| C-09 | Recuperación de cola corrupta: el registro válido se conserva, la cola se trunca y la pérdida se reporta; 0 pérdidas silenciosas. |
| C-10 | Idempotencia: un bloque o registro duplicado se rechaza y no altera el conteo. |
| C-11 | Laboratorio: 0 filas `real`/`unknown` eliminadas o modificadas por operaciones sintéticas. |
| C-12 | Migraciones: solo operaciones aditivas o con respaldo/reversión; 0 `DROP`/`DELETE` destructivos no justificados. |
| C-13 | Procedencia: 100 % de registros F10 declaran `real`, `synthetic` o `unknown`; 0 predicciones almacenadas como mediciones. |
| C-14 | Informe reproducible: mismo alcance y datos producen el mismo `content_sha256`. |
| C-15 | `next build` termina con código 0 y sin errores de TypeScript. |
| C-16 | Exportación CSV/PDF: contenido íntegro, unidades y procedencia presentes; PDF abre y conserva el SHA-256 declarado. |
| C-17 | Pruebas unitarias Android existentes: 100 % pasan, sin modificar código móvil. |
| C-18 | Protocolo de firmware: la prueba host compila y pasa; 0 comandos de escritura o actuación. |
| C-19 | Ciencia: 100 % de métodos DSP públicos están en `TRACEABILITY.md` o marcados explícitamente como no validados. |
| C-20 | Contraste numérico independiente: las pruebas científicas usan solución analítica, valor publicado o implementación externa; 0 valores esperados derivados del código evaluado. |
| C-21 | Resultados negativos F06–F06.4 preservados: 0 cambios en documentos y evidencias históricas. |
| C-22 | Dependencias: 0 vulnerabilidades altas o críticas en `pip-audit` y `npm audit --omit=dev`. |
| C-23 | Secretos: 0 claves privadas, tokens o contraseñas de producción versionados; credenciales locales documentadas como tales. |
| C-24 | CORS: prohibido `allow_origin_regex=".*"` con `allow_credentials=True`; 0 orígenes arbitrarios con credenciales. |
| C-25 | Autenticación/autorización: evaluada por componente; ausencia declarada como riesgo residual con responsable y fase (F15), no omitida. |
| C-26 | Solo lectura industrial: 0 rutas, adaptadores o firmware que escriban en dispositivos o maquinaria. |
| C-27 | Reproducibilidad de dependencias: lockfiles presentes y coherentes; desviaciones declaradas. |
| C-28 | Contenedores: usuario no root o desviación declarada con impacto y mitigación. |
| C-29 | Frontend: 0 uso de `dangerouslySetInnerHTML` ni interpolación HTML no escapada con datos de API. |
| C-30 | No regresión: toda capacidad aceptada conserva sus pruebas y resultados tras las correcciones R01.2. |

## 4. Métodos de medición

- Backend: `backend/.venv/bin/python -m pytest -q`, con registro íntegro en
  `docs/evidence/r01/pytest.log` y resumen en `docs/evidence/r01/pytest_summary.json`.
- PostgreSQL: mismas pruebas con `DATABASE_URL` apuntando al servidor local; se registra
  si las pruebas se omiten.
- Latencia API: 100 solicitudes GET secuenciales a `/industrial/health` y `/v3/f09x/health`
  mediante `TestClient`, reportando p50/p95/p99.
- Seguridad de dependencias: `pip-audit` sobre el entorno y `npm audit --omit=dev`.
- Frontend: `npm run build` con registro de salida y código de retorno.
- Android: `./gradlew testDebugUnitTest` con el SDK local; si el entorno lo impide, se
  registra como limitación de entorno, no como aprobación.
- Firmware: compilación de `test_host/test_protocol.c` contra `f09x_protocol.c` y ejecución;
  comparación SHA-256 de artefactos locales.
- Ciencia: revisión cruzada `sources.json` → `TRACEABILITY.md` → código → prueba; ejecución de
  `test_dsp_scientific_reference` y verificación de sidecars SHA-256.
- Seguridad estática: búsqueda dirigida de secretos, CORS, TLS, autenticación, escritura
  industrial y HTML inseguro; sin lectura masiva de logs.

## 5. Criterios no aplicables y limitaciones

| Criterio | Justificación |
|---|---|
| Validación física instrumental, metrológica e industrial | Sin sensores ni banco de ensayo; vigente y no bloqueante (Plan §§1.2, 5.5). |
| F12 iOS | Aplazada por ausencia de Xcode/SDK; no se modifica ni se evalúa paridad (Plan §3.1). |
| Adquisición móvil física | Desarrollo móvil suspendido; solo se revisan contratos y seguridad del código existente. |
| C4/C5 de compatibilidad industrial | Requieren hardware real; no se atribuyen por simulación (Plan §3.5). |
| Cifrado en tránsito obligatorio en servicios simulados locales | Los adaptadores soportan TLS; los servidores de prueba son locales. Se evalúa el valor por defecto y se declara el riesgo. |

## 6. Riesgos y limitaciones conocidos antes de las pruebas

1. Ausencia de suite automatizada de frontend: la verificación se limita a compilación,
   revisión estática y contraste con pruebas backend de exportación.
2. Dependencias Python sin versiones fijas en `requirements.txt`.
3. Credenciales de desarrollo repetidas en `docker-compose.yml` y valores por defecto de
   `DATABASE_URL`; no son credenciales de producción.
4. API sin autenticación ni autorización; el endurecimiento corresponde a F15, pero la
   exposición debe declararse y no presentarse como resuelta.
5. Validación científica limitada a contraste algorítmico y grabaciones reales; no física.

## 7. Regla de ejecución

Ninguna prueba se ejecuta antes de este prerregistro. Los resultados se incorporan a
`docs/R01_MATRIZ.csv` sin modificar los criterios C-01–C-30. Las correcciones R01.2 solo se
aplican a defectos demostrados con evidencia y causa; cada una exige prueba focalizada.
