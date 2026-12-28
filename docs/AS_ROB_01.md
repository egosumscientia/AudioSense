# AS-ROB-01 — Campaña de robustez integral de AudioSense

Línea base: `de7ad79` (`main`). Alcance: 100 % de entradas, controles,
formularios, vistas y operaciones existentes de AudioSense Industrial y su
núcleo, sin reprocesar F13, sin intervenir F06–F06.4, sin cambios móviles ni
despliegue AWS.

## 1. Fundamento autorizado y límites

Solo se emplearon las fichas autorizadas de `docs/scientific/cards/`:

| Ficha | Uso y límite respetado |
|---|---|
| `shannon1949` | Relación muestreo–ancho de banda: se exige `0 < bandwidth_hz <= sample_rate_hz/2` en sensores, contratos y editor; no se afirma rechazo analógico de alias. |
| `ieee754_2019` | Dominios finitos, NaN/Inf, desbordamientos y tipos numéricos; `bool` no se admite como número; no se validan algoritmos DSP. |
| `smith2007dft` | Parseval, frecuencias espectrales acotadas a Nyquist y normalizaciones ya existentes; no se modificaron algoritmos validados. |
| `iso80000_8` | Magnitudes y unidades: amplitud/RMS no negativas, dBFS con signo legítimo, tasas/proporciones en `[0,1]`, frecuencias en Hz. |
| `iso25010` | Atributos de fiabilidad, usabilidad y seguridad del producto; criterios de aceptación de la campaña. No aporta SLA. |
| `iso25012` | Integridad y consistencia de datos en `.aus`, referencias y transacciones lógicas. No garantiza durabilidad SQL. |
| `pg16` | Semántica de transacción/aislamiento como referencia; sin PostgreSQL real disponible en la campaña local (limitación §6). |

Se preservaron los seis pilares de `makeAutomatic` y las declaraciones de
límite existentes (`dBFS no es SPL`, `not_a_diagnosis`, procedencia explícita).

## 2. Metodología

- Inventario por vista/operación/campo y matriz trazable (§3).
- Clases de equivalencia: `V` válido, `F` frontera, `A` adverso (vacío,
  incompleto, duplicado, excesivo, malformado, contradictorio, fuera de rango,
  fecha imposible/invertida, referencia inexistente/ajena, archivo corrupto,
  permisos, concurrencia, respuesta API incompleta/malformada).
- Validación obligatoria en backend (servicio, repositorio, `.aus`, contratos,
  DSP y routers) y comprobación de que no puede eludirse mediante llamadas
  directas a la API; el frontend añade mensajes comprensibles y nunca sustituye
  al backend.
- Solo se corrigieron defectos reproducidos, con cambios mínimos y pruebas
  focalizadas en `backend/tests/test_as_rob_01.py` y
  `frontend/tests/rob.test.mjs`.

## 3. Matriz trazable

Leyenda de resultados: **OK** = caso válido admitido y adverso rechazado de
forma controlada (HTTP 400/404/409/422 o error de dominio), sin excepción no
gestionada, escritura parcial ni resultado falso.

| Vista / módulo | Campo / operación | Restricción comprobada | Clases y casos representativos | Resultado |
|---|---|---|---|---|
| Autenticación (`/auth/login`, `/auth/logout`, `/auth/me`) | username, password, cookie/Bearer, sesión expirada/revocada/inactiva | Longitudes, patrón, credenciales, bloqueo, revocación, CSRF origen | V login/me/logout; F 3/64 car., 1/256 car.; A vacío, tipos, extra, bloqueo, cookie ajena | OK |
| Usuarios (`/auth/users`, `/auth/users/{id}`, `/password`) | username, password, role, is_active, user_id, limit | Patrón, `>=12` y `!=username`, roles declarados, entero positivo 32 bits, bool estricto | V alta/actualización/cambio; F 12 car., roles; A duplicado, rol inválido, `is_active="false"`, id `10**40`/bool | OK |
| Proyectos (`/v3/projects`, `/{id}`, `duplicate`, `activate`, `delete`, `members`, `legacy/assign`) | name, company, plant, description, environment, revision, confirm, payload.name, role, user_id, extra | Texto obligatorio/longitudes, entorno declarado, revisión optimista, borrado con confirmación, rol/ID, campos prohibidos | V CRUD, duplicar, activar/desactivar, miembros; F revisiones 1/actual, límites de plano 640×420; A nombre vacío/123, assets/sensors no lista, duplicados, revisión ausente/bool/obsoleta, id inexistente/ajeno, miembro huérfano/ID gigante, admin único, campos extra | OK |
| Activos y sensores | asset_id, name, family, zone, x, y, width, height, description; sensor_id, asset_id, kind, sample_rate_hz, channels, bandwidth_hz, calibration_status, provenance | ID/texto, finitos, `width/height>0`, plano, `0<sr`, `0<bw<=sr/2` (Nyquist), canales entero `1..1024`, procedencia declarada, sin campos extra, referencia a activo | V config completa; F esquina 544/356, `bw=sr/2`, 1/1024 canales; A bool/str/NaN/Inf/`10**400`, cero/negativo, `bw=8000.1` con 16 kHz, canales 0/1025/1.5/bool, activo inexistente, duplicados, campo extra | OK |
| Captura / alcance | capture_scope.company, provenance, devices; environment | Objeto exacto, empresa/dispositivo/activo con patrón, asignación unívoca, solo `physical_acquisition`, sin cambio con datos | V alcance válido; A claves extra/faltantes, procedencia inválida, dispositivo no texto/lista, dos dispositivos al mismo activo, alcance en experimental/cambio con lecturas | OK |
| Formato `.aus` (export/import) | ZIP, manifest, manifest.sha256, project.json, readings.jsonl, captures.jsonl, reports.jsonl, signals/*.pcm | Rutas seguras, duplicados, cifrado/enlaces, tamaños/límites, SHA-256, JSON finito, UTF-8, claves exactas, versiones enteras (no bool), conteos, referencias, indicadores declarados y dominio, Nyquist, seed/sequence entero 32 bits, condición ≤32, captura con muestras/fs/session/PCM finito, estructura de informe exportable | V ida/vuelta autónoma y reimportación; F límite de tamaño/registros, `format_version=1`; A zip corrupto/truncado/CRC, versión bool o 2, manifiesto incompleto/campos extra, asset `x=true`, `bw>Nyquist`, indicador bool/desconocido/fuera de rango/`>Nyquist`, seed `10**400`, condición excesiva, `asset_id` lista, cabecera de captura incompleta, PCM NaN/incoherente, sensibles, ruta traversal, informe con hash incorrecto o estructura incompleta | OK |
| Señales excluidas | lectura externa/no disponible tras importar | No inventar señal; error controlado; informe fallback a lectura disponible | V lectura sintética/captura; A `ext-1` → `LookupError` y HTTP controlado; informe con `unavailable_signals` si no hay ninguna señal | OK |
| Panel operativo (`/v3/platform/dashboard`, `/catalog`, `/health`) | asset_id, sensor_id, catálogo, KPIs, alarmas | Activo/sensor existentes y pertenecientes, procedencia/unidades, lectura malformada no rompe | V panel/catálogo; A activo/sensor inexistente o ajeno, metadatos no objeto | OK |
| Señales (`/signals`) | asset_id, sensor_id, reading_id, max_waveform_points 32..2048, max_spectrum_bins 16..1024 | Pertenencia lectura–activo–sensor, SHA/captura, metadatos finitos, señal no disponible | V synth/captura; F 32/2048, 16/1024; A IDs cruzados/inexistentes, bounds fuera, captura corrupta/no finita, sintética no reconstruible | OK |
| Históricos (`/history`, `/history/{id}`) | asset_id, sensor_id, from, to, provenance, condition, page, per_page 1..200, order, reading_id | Fechas ISO reales (imposibles rechazadas, rango invertido, desfase normalizado), pertenencia sensor-activo, procedencia declarada, paginación acotada | V filtros/página/detalle; F per_page 1/200, page límite; A fecha 30-feb, invertida, `page=10**30`, sensor ajeno/inexistente, activo inexistente, provenance inventada, order inválido, lectura inexistente/corrupta | OK |
| Comparaciones (`/compare`, `/compare/signals`) | metric, baseline/target asset, sensor, condition, from, to | Indicador declarado, filtros existentes, bandas e indicadores numéricos finitos, grupos constantes no producen falsa conclusión | V comparación entre activos/condiciones/sensores; F muestra mínima; A indicador no declarado, activo/sensor inexistente o ajeno, fecha mala, datos constantes → `reliable=false`, conclusión sin emitir | OK |
| Firmas / espectros / indicadores | Indicadores de lectura, bandas relativas, flatness, ZCR, RMS, pico, dBFS, dominant/centroid Hz | No negativos donde aplica; proporciones `[0,1]`; dBFS/amplitudes instantáneas admiten signo; frecuencias ≤ Nyquist del sensor | V lecturas válidas; F 0/1 y Nyquist; A bool, texto, no finito, negativo en RMS/pico, flatness 2, Hz > Nyquist, indicador desconocido | OK |
| Informes (`/reports`, `/{id}`, `/csv`, `/pdf`) | title, author, asset_ids, from_ts, to_ts, conditions, metrics, report_id | Texto no vacío, activos existentes sin duplicados, condiciones/métricas declaradas sin duplicados, muestra no vacía, estructura exportable | V creación determinista y descargas; F muestra insuficiente; A título blanco, lista vacía/duplicada, métrica no declarada, condición vacía/duplicada, activo inexistente, id inexistente, informe almacenado malformado → 400 | OK |
| Plano 2D (`/plan`, PATCH `/plan/assets/{id}`) | x, y, revision, asset_id | Coordenadas finitas numéricas (no bool), límites 640×420 menos dimensiones, revisión optimista compartida, concurrencia | V movimiento; F 0 y borde; A bool, `10**400`, NaN/Inf, string, extra, fuera de plano, activo inexistente, revisión ausente/obsoleta/bool, carrera de revisión | OK |
| Dispositivos/canales/adquisición (`/v3/f09x/*`) | device_id, state, firmware, metadata, max_points 16..4096, stream_id | Dispositivo existente, estado declarado, metadatos JSON finitos, campos prohibidos, bounds, señal/conocidos | V lectura/configuración/descubrimiento; A dispositivo/stream inexistente, estado inválido, metadata NaN/Inf, extra, sin cambios, max_points fuera, variables de dispositivo inexistente | OK |
| Contratos adquisición | sample_rate_hz, bandwidth_hz, channels, resolution_bits, rangos, quality, payload, secuencia/tiempos, provenance, calibración | Finitos, no bool, enteros declarados, `bw>0`, `bw<=Nyquist`, canales únicos, payload real finito no bool, timestamps/int enteros ≥0, incertidumbre ≥0, factor cobertura >0, rangos coherentes | V bloques/calibración/registro; F Nyquist exacto, 0 incertidumbre; A bool/str/NaN/Inf/overflow, `bw=0` o >Nyquist, canales duplicados, payload bool, secuencia bool, cobertura 0, max_sample_rate 0 | OK |
| Núcleo DSP/estadística | señal, sr, ventana, nperseg/noverlap, cutoff, order, carrier, n_fft/hop/bands, fmin/fmax, band_edges, confianza, muestras | Señal 1D finita no vacía no booleana; `sr>0` finito; ventana válida; cortes `(0,Nyquist)` y orden entero; bandas crecientes no negativas; muestra finita no bool; confianza `(0,1)`; división por cero/constantes controladas | V tono/silencio/ruido/filtros; F Nyquist, bandas fuera → `None`, 2 muestras; A vacío, matriz, bool, NaN/Inf, str, overflow, orden 0/13/bool, cotas invertidas, constante con varianza nula, confianza 0/1/NaN | OK |
| Alarmas y laboratorio | threshold, value, SensorSpec, SourceSpec, ScenarioSpec, CaptureSession | Umbral finito no bool; reglas declaradas; Nyquist/positivos/enteros; origen UTC y periodo entero 0..1000; captura ajena | V evaluación/escenarios/captura; F umbral exacto, `every=0/1000`, `bw=Nyquist`; A bool/NaN/Inf/overflow, negativo, comparador inválido, dispositivo sin asignación, `started_at` no datetime/naive, señal no SampledSignal | OK |
| Interoperabilidad (`/v3/platform/context`, `/ingest`) | source, asset_id, observation_id, observed_at, kind, value, unit; operating_states, acoustic_indicators, events, diagnostic_results | Origen `ma://`, fecha ISO con zona, magnitud/unidad compatible, texto vs número, tiempo/asset válidos, finitos en todo el árbol, campos prohibidos | V contexto e ingesta idempotente; A unidad incompatible, fecha sin zona, presión en dBFS, indicador sin activo/tiempo, tiempo `10**400`, NaN en evento, campo extra, observación corrupta | OK |
| Frontend: login, proyectos, admin, dispositivos, históricos, comparaciones, informes, plano | Todos los campos de formularios y filtros; catálogo/borradores; respuestas API | Fecha/hora real (bisiesto, meses, hora 23:59), rango invertido, pertenencia sensor-activo, duplicados, per_page 1..200, `bw<=sr/2`, límites del plano, respuestas incompletas/no JSON | V formularios válidos; F 29-feb bisiesto, 30/31 días, límites; A 29-feb no bisiesto, 30-feb, hora 24/60, catálogo no array, campos no numéricos/bool, NaN/Inf/overflow en plano, JSON malformado → `ApiError` legible, respuestas de panel incompletas → error visible | OK |
| Persistencia y concurrencia | revisiones de proyecto/plano, transacciones de importación, páginas offline | Actualización condicional por revisión, rollback atómico, sin escrituras parciales, sin desbordar enteros SQL | V move/update/import; A conflicto 409, revisión concurrente, fallo de importación sin proyecto parcial, offset gigante sin error | OK (SQLite/local; PG real en §6) |

## 4. Defectos reproducidos y corregidos

1. Validadores numéricos aceptaban `bool`, cadenas numéricas y enteros gigantes
   (`OverflowError`) en proyectos, contratos, DSP, plano, estadística,
   laboratorio y alarmas; se endureció el tipo/dominio y se evitó 500.
2. `bandwidth_hz` no comprobaba Nyquist ni positividad en sensores de proyecto,
   contratos y editor; se aplicó `0 < bw <= sr/2` en backend y aviso en UI.
3. `capture_scope` con valores no hashables producía `TypeError` no gestionado;
   se validan tipos antes de comprobar unicidad.
4. Filtros de histórico no comprobaban pertenencia sensor↔activo y rozaban
   desbordamiento con `page` enorme; fechas con desfase horario no se
   normalizaban. Corregido con 400/404 controlados.
5. Comparación de grupos constantes lanzaba error interno; ahora devuelve
   estimación estructurada `reliable=false` sin conclusión.
6. `.aus`: versión/conteos `True==1`, campos extra en activos/sensores,
   indicadores booleanos/fuera de dominio/>Nyquist, capturas sin metadatos o
   PCM no finito, informes sin estructura completa, UTF-8 final corrupto y
   errores ZIP no envueltos; todo rechazado con `AusFormatError`/HTTP 400.
7. Lecturas `.aus` con señal externa excluida fallaban con `KeyError` al pedir
   señal o informe; ahora se declara no disponible y el informe usa respaldo.
8. Informes: duplicados, métricas vacías y campos extra no se rechazaban;
   CSV/PDF/JSON ante informe malformado devolvían 500. Corregido.
9. API legacy: `skip`/`page` gigantes, `minutes` overflow, SQL de eventos
   dependiente de PostgreSQL, errores de entrenamiento con parámetros inválidos
   y `NaN` en base pudieron producir 500; corregido a respuestas controladas.
10. Interoperabilidad: indicadores acústicos sin `asset_id`/`time_s`, árboles
    con `NaN`/overflow y observación almacenada corrupta; corregido.
11. Frontend: fechas imposibles se convertían en otra fecha (p. ej. 30-feb),
    catálogo/borradores malformados rompían validadores, `Number(true)`
    contaminaba series/rejillas/plano, y JSON 200 malformado rechazaba con
    `SyntaxError`; corregido con validaciones estrictas, `ApiError` legible y
    guardas de respuesta en todos los paneles.
12. Plano: `x`/`y` booleanos se convertían a 1/0 por Pydantic y una carrera
    podía no verificar `rowcount`; validación estricta y conflicto atómico.

## 5. Resultados de validación

- Backend focalizado (núcleo, contratos, proyectos, `.aus`, API, F09x,
  interop, seguridad/regresiones R01): **182 passed, 1 skipped** en la última
  ejecución combinada de módulos afectados; suite nueva AS-ROB **8 passed**.
  El test PostgreSQL queda omitido por ausencia de `F10_TEST_POSTGRES_URL`.
- Frontend: `node --test tests/*.test.mjs` → **32 passed** (5 nuevos AS-ROB).
- Compilación frontend: `npm run build` → **✓ Compiled successfully** y
  generación estática correcta.
- Llamadas directas a API mediante `TestClient` y servicios/repositorios
  verificaron rechazos 400/404/409/422 sin 500 y controles positivos válidos.

## 6. Limitaciones registradas

- No había PostgreSQL real configurado en esta máquina
  (`F10_TEST_POSTGRES_URL`/`F15_TEST_POSTGRES_URL` ausentes): las pruebas RLS,
  migraciones y concurrencia PostgreSQL existentes se omitieron; la lógica se
  validó con SQLite file/memory y revisión de semántica `pg16`. No se afirma
  durabilidad PostgreSQL ejecutada en esta campaña.
- La comprobación de navegador se realizó mediante compilación de producción,
  pruebas de lógica pura/validadores y cliente HTTP; no se levantó un navegador
  automatizado end-to-end en esta sesión.
- No se reprocesó corpus F13, no se tocaron F06–F06.4, móviles ni AWS.
- Los límites declarados del sistema se conservan; no se impusieron topes
  físicos arbitrarios ni se cambiaron algoritmos DSP validados. Las magnitudes
  con signo legítimo (amplitud instantánea, dBFS, diferencias) no se rechazan
  por su signo.
