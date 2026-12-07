# F11 — Aplicación Android nativa

| Campo | Valor |
|---|---|
| Estado | **Aceptada en alcance software** |
| Fecha | 2026-12-07 |
| Línea base | `7a652d740f381ae92e94e0711d10e6e07f3f44e9` |
| Dependencias | F08, F09 y F10 aceptadas |
| Evidencia | `docs/evidence/f11/f11_build.json`, `f11_emulator.json`, `/Volumes/ADATA-1TB/audiosense/f11/` |
| Aceptación | `docs/ACEPTACION_F11.md` |

## 1. Alcance implementado

Aplicación Android **nativa** en Kotlin y Jetpack Compose, sin WebView ni envoltorio de la plataforma web. Consume los contratos F10 (`/v3/platform`) y el análisis existente (`POST /analyze`); no reimplementa DSP ni estadística.

| Pantalla | Capacidad |
|---|---|
| Panel | KPIs, activos, sensores, salud de adquisición, alarmas deterministas, unidades y procedencia |
| Señal | Forma de onda, espectro, indicadores DSP del backend, condición, SHA-256 y límites |
| Histórico | Filtros por activo/procedencia/condición, paginación y `result_sha256` |
| Comparar | t de Student, Welch, d de Cohen, IC95, conclusión y método |
| Adquisición | Fuente simulada y micrófono desacoplado, buffer, gaps, persistencia F09, recuperación, análisis remoto |
| Ajustes | URL del backend, prueba de conexión y persistencia local |

La barra superior muestra siempre `dBFS ≠ SPL · alarmas = cambio medible`.

## 2. Arquitectura

| Ruta | Responsabilidad |
|---|---|
| `android/app/src/main/java/com/audiosense/industrial/data/ApiClient.kt` | Cliente OkHttp de `/v3/platform` y `/analyze` |
| `.../data/AppState.kt` | Estado, caché offline y selecciones |
| `.../data/SettingsStore.kt` | URL, permiso de micrófono y cachés |
| `.../acquisition/Contract.kt` | Bloque F09, SHA-256, CRC32 y cabecera JSON |
| `.../acquisition/SegmentStore.kt` | Formato `ASB1`, segmentos, recuperación y deduplicación |
| `.../acquisition/Pipeline.kt` | Buffer acotado, secuencias, gaps y persistencia |
| `.../acquisition/Sources.kt` | Fuente simulada, `AudioRecord` y WAV PCM16 |
| `.../acquisition/AcquisitionController.kt` | Ciclo de vida, contadores y análisis remoto |
| `.../ui/` | Pantallas Compose, gráficos y accesibilidad |

No hay dependencia de Docker, Colima, hardware externo, otros repositorios ni servicios de terceros.

## 3. Contratos e integración

| Endpoint | Uso |
|---|---|
| `GET /v3/platform/health` | Prueba de conexión y esquema |
| `GET /v3/platform/dashboard` | Panel y caché offline |
| `GET /v3/platform/signals` | Señal, espectro e indicadores |
| `GET /v3/platform/history` | Histórico paginado |
| `GET /v3/platform/compare` | Comparación estadística |
| `POST /analyze` | Análisis heurístico del bloque adquirido |

Verificación real en emulador: esquema `f10.1`, repositorio PostgreSQL, 4 activos, 8 sensores, 144 lecturas y 11 alarmas.

## 4. Adquisición y contrato F09

- Bloque con `device_id`, `stream_id`, `sequence`, `start_sample`, `sample_rate_hz`, canales, tiempos, `data_sha256`, procedencia, calibración y unidades.
- Formato de registro idéntico a F09: `MAGIC "ASB1" | header_len u32 LE | payload_len u32 LE | header JSON | payload f8 LE | crc32 u32 LE`.
- Persistencia append-only por segmentos, `fsync`, recuperación que trunca solo la cola corrupta y deduplicación por `block_id`.
- Buffer acotado con políticas `drop_oldest` y `reject_new`; todo gap se declara (`source_gap`, `buffer_overflow`).
- Secuencia por flujo: el reinicio continúa desde el último bloque del mismo `stream_id`.
- La app no define ni inventa un endpoint de ingesta. **F09/F10 no especifican transporte de audio al servidor**, por lo que la sincronización implementada es local: persistencia, verificación, recuperación y deduplicación. El audio solo se envía al analizar un bloque mediante `/analyze`.

## 5. Permisos, ciclo de vida y privacidad

- `RECORD_AUDIO` solicitado en tiempo de ejecución; si se deniega, se informa y queda disponible la fuente simulada.
- `ON_STOP` detiene la adquisición y libera `AudioRecord`; al reabrir, el almacén se recupera.
- Almacenamiento en `filesDir`; respaldo y transferencia deshabilitados (`allowBackup=false`, reglas de exclusión).
- HTTP en claro solo para el backend local de desarrollo (`10.0.2.2`); no se probó exposición a Internet.

## 6. Pruebas y verificación

| Elemento | Resultado |
|---|---|
| Pruebas unitarias | **16/16** (`ContractTest`, `SegmentStoreTest`, `BufferAndPipelineTest`) |
| Compilación | APK debug correcto; 11.032.704 bytes; SHA-256 `dbb25d7c…f10c54b` |
| Lint | **0 errores**, 4 avisos de versiones disponibles |
| Emulador | Android 15 / API 35, arm64-v8a, 1080×2400 |
| Flujos | **6/6**: panel, señal, histórico, comparación, adquisición+análisis, offline |
| Adquisición simulada | 42 bloques, 2 gaps, SHA-256 por bloque |
| Micrófono | 19 bloques con `AudioRecord`; permiso concedido; sin señal acústica real |
| Almacén | 61 bloques recuperados, 0 duplicados, 0 corruptos, 0 bytes truncados, 2 gaps, 3 segmentos |
| Persistencia | Conserva 61 bloques tras `force-stop` y reinstalación |
| Offline | Panel, señal e histórico servidos desde caché local |
| Análisis remoto | `result_type=heuristic_estimate`, `unvalidated`, RMS −16,58 dBFS, dominante 200 Hz |
| Estabilidad | 0 errores `AndroidRuntime`; PSS 87 MB; CPU 0 % en reposo |
| Accesibilidad | Escala de fuente 1,3 sin fallo; descripciones en gráficos; rotación 2400×1080 |

## 7. Limitaciones

1. Sin teléfono físico, calibración ni validación instrumental; el micrófono del emulador no aporta señal acústica real.
2. Solo Android 15 API 35 arm64 en emulador; no hay matriz de dispositivos ni pruebas en hardware.
3. No existe contrato de ingesta de audio F09/F10; la sincronización con el servidor es de consulta y la de adquisición es local.
4. dBFS no es SPL; `/analyze` es heurístico no validado y no es diagnóstico.
5. A escala de fuente 130 %, algunas etiquetas de la barra inferior se parten en dos líneas; no se pierde funcionalidad.
6. La app no sustituye la plataforma web ni implementa informes/PDF/plano; su alcance es operación y consulta móvil.

## 8. Reproducción

```bash
export JAVA_HOME=/opt/homebrew/opt/openjdk@17
export ANDROID_HOME=/Volumes/ADATA-1TB/audiosense/android-sdk
cd android
/Volumes/ADATA-1TB/audiosense/tools/gradle-8.9/bin/gradle :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
$ANDROID_HOME/platform-tools/adb install -r app/build/outputs/apk/debug/app-debug.apk
$ANDROID_HOME/platform-tools/adb shell am start -n com.audiosense.industrial/.MainActivity
```

Backend local en `http://127.0.0.1:8000`; desde el emulador, `http://10.0.2.2:8000`. Evidencias voluminosas en `/Volumes/ADATA-1TB/audiosense/f11/`.

## 9. Política científica

No se introducen ecuaciones, estimadores ni características nuevas. La app muestra resultados del núcleo existente y solo implementa integridad y persistencia. La trazabilidad de SHA-256, CRC32, IEEE 754, recuperación idempotente y WAV está en `docs/scientific/TRACEABILITY.md`; las fuentes en `docs/scientific/sources.json`.
