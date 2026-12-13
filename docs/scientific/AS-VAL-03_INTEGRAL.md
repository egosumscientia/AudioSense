# AS-VAL-03-I · Validación integral PostgreSQL, FastAPI, Next.js y navegador real

| Campo | Estado |
|---|---|
| Tipo | Protocolo de validación integral |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 8 |
| Ejecución | Ninguna en esta fase |
| Sustituciones | Prohibidas: SQLite, `TestClient`, render estático, mocks de infraestructura |

## 1. Objetivo

Verificar la cadena completa de AudioSense sobre infraestructura real: adquisición, procesamiento DSP, persistencia en PostgreSQL, API FastAPI, interfaz Next.js en Chromium, visualizaciones, informes y exportaciones CSV/PDF. La validación debe conciliar la misma señal en la base, la API, el navegador y los archivos.

AS-VAL-01.3 ya aceptó un escenario digital acotado para P21. Este protocolo **no reinterpreta** aquel resultado: define una validación integral más amplia y exige repetir el escenario base como control de continuidad.

## 2. Entorno

| Elemento | Requisito |
|---|---|
| Host | EXP-01, anonimizado; sin fabricante, modelo, serie ni identificadores personales |
| Base | PostgreSQL 16 real, clúster temporal, bases nuevas y separadas |
| API | FastAPI con Uvicorn, autenticación habilitada, un trabajador como base |
| Interfaz | Next.js real, servidor real y Chromium real mediante `BROWSER_BIN` |
| Datos | PCM generado externamente; sin bancos históricos ni micrófono |
| Versiones | SHA de software, dependencias y configuración congelados |
| Limpieza | Solo recursos temporales propios; sin dirigir a producción |

Precondiciones: base vacía, migraciones aplicadas, usuario y alcance sembrados, almacenamiento dedicado, reloj UTC, sin carga ajena, perfil de navegador nuevo y sin caché previa.

## 3. Escenario base de continuidad

Se reutiliza el escenario de AS-VAL-01.3:

- Fuente externa de PCM mono float64, 16 kHz, 1024 muestras por bloque, periodo 64 ms.
- Dos productores y dos sesiones por máquina, separadas un segundo lógico, con dos bloques por sesión.
- Disparo K=2.
- M1 a 1000 Hz con amplitudes 0,5 y 0,25 por sesión; M2 a 2000 Hz con amplitud 0,125.
- Origen UTC fijo, 8192 muestras esperadas, ocho lecturas, cuatro informes automáticos y un informe manual M1 de cuatro lecturas.
- Sin cruce de identificadores entre sesiones, máquinas o poblaciones.

Oráculo: `x[n]=A·sen(2πfn/16000)`, `RMS=A/√2`, `pico=A`, `cresta=√2`, `nivel=20·log10(RMS) dBFS`. Se exige `≤10⁻⁸` absoluto en magnitudes y medias, hashes y claves exactos, panel M1 de −9,03 a −15,05 dBFS sin recarga, media automática final M1 −15,0515 y manual −12,0412 a cuatro decimales, CSV con tolerancia numérica y PDF a seis cifras significativas.

## 4. Cobertura de rutas y vistas

| ID | Ruta o vista | Comprobación principal |
|---|---|---|
| P01 | `GET /v3/platform/signals`, `GET /v3/platform/history` | Mediciones, unidades, procedencia y filtros |
| P02 | `GET /v3/platform/dashboard`, `GET /analyses/kpis` | Incidentes y agregados |
| P03 | `GET /v3/platform/plan`, siembra de demostración | Demo aislada y repetible |
| P04 | `GET /v3/platform/history`, `GET /v3/platform/history/{reading_id}` | Detalle y paginación estable |
| P05 | `GET /v3/platform/dashboard` | Resumen de planta |
| P06 | `GET /v3/platform/signals`, `GET /v3/platform/compare/signals` | Evidencia acústica y SVG |
| P07 | `GET /v3/platform/dashboard`, `GET /analyses/events` | Alertas y variaciones |
| P08 | `GET /v3/platform/history`, `GET /v3/platform/dashboard` | Media, n y suficiencia |
| P09 | `GET /v3/platform/compare` | Contraste de condiciones |
| P10 | `GET /v3/platform/compare` | Tamaño de efecto declarado |
| P11 | `GET /v3/platform/compare/signals` | Mismas frecuencias y canales |
| P12 | `GET /v3/platform/plan`, `PATCH /v3/platform/plan/assets/{asset_id}` | Activos y estados |
| P13 | `POST /v3/platform/reports`, `GET /v3/platform/reports` | Creación, digest y alcance |
| P14 | `GET /v3/platform/reports/{id}/csv` | CSV releíble y completo |
| P15 | `GET /v3/platform/reports/{id}/pdf` | PDF con texto numérico extraíble |
| P16 | `/auth/login`, `/auth/logout`, `/auth/me`, `/auth/users`, `/auth/audit` | 401/403, sesión y auditoría |
| P17 | Interfaz Next.js: dashboard, signals, history, compare, reports | Datos, SVG, consola y navegación |
| P18 | Cliente Android, si existe | Consulta; condicionado a dispositivo |
| P19 | Cliente Android, si existe | Captura; condicionado a dispositivo |
| P20 | — | Fuera de alcance: sin cliente iOS |
| P21 | Captura `python -m app.industrial.capture` + API + informes | Cadena completa |
| Apoyo | `/analyze`, `/v3/f09x/*`, `/anomaly/stream` | Contratos de ruta, no aceptación de F06 |

## 5. Contraste y tolerancias

| Elemento | Criterio |
|---|---|
| Claves, IDs, conteos, bytes, máscaras | X: 100 % exactos |
| Números float64 | N: `≤10⁻⁹ + 10⁻⁶·\|referencia\|` |
| P21 con el mismo oráculo | `≤10⁻⁸` absoluto |
| Valores presentados | V: media unidad de la última cifra publicada |
| Latencias | L de AS-VAL-01/02, solo si el escenario y la frontera temporal coinciden |
| Detección | F, solo si se evalúa F06 con banco independiente; no en esta ruta |
| CSV | 100 % de filas y campos esperados; relectura con biblioteca estándar |
| PDF | Texto extraíble y valores a seis cifras significativas |
| Informes | Alcance exacto, digest idempotente, cero filas ajenas |

No se suma ni se promedia un percentil entre componentes. No se declara igualdad de PDF por igualdad de datos. No se atribuye a CSV un dialecto distinto del declarado.

## 6. Comprobaciones de navegador

- Acceso sin sesión rechazado con 401; acceso con rol insuficiente rechazado con 403.
- Inicio de sesión mediante el formulario real.
- M1 muestra −9,03 y luego −15,05 dBFS, 1000 Hz y el ID final; M2 muestra 2000 Hz.
- Dos gráficos SVG de Recharts antes y después del refresco, con la misma `performance.timeOrigin`, sin recarga ni pulsación de actualización.
- Sin errores de consola no declarados.
- Texto, unidades, orden, etiquetas y datos vinculados al punto coinciden con la API.
- Navegación dashboard, signals, history, compare y reports sin recarga completa.
- WCAG 2.2 se usa como orientación; la presencia de SVG y texto en el DOM no demuestra accesibilidad completa.

## 7. Persistencia, transacciones y aislamiento

- Unión de `f10_capture` y `f10_readings` por `reading_id`: 8192 muestras, ocho bloques, ocho lecturas.
- Bytes de PostgreSQL idénticos al PCM original y ocho SHA-256 correctos.
- Cero pendientes en la población C1.
- Indicadores de la API coinciden con SQL y con la onda visible.
- Reenvío idéntico no cambia conteos; conflicto con el mismo ID y PCM distinto se rechaza.
- Una segunda conexión no ve una actualización sin confirmar; la violación de unicidad revierte y conserva las lecturas originales.
- Lectura concurrente sin datos sucios; instantánea estable para paginación e informes.
- Interrupción de un productor mientras PostgreSQL bloquea el informe; reanudación sin pérdidas ni duplicaciones.
- Aislamiento C1/C2 por base y alcance: 404 para lectura o informe ajeno, 400 para asociación incorrecta, cero cruces.
- La base reservada a procedencia real rechaza la fuente sintética y mantiene cero lecturas e informes.

## 8. Informes y exportaciones

- Cuatro informes automáticos, cada uno con los IDs exactos de su máquina y sesión.
- Un quinto informe manual M1 con cuatro lecturas y media −12,0412.
- Cinco contenidos conciliados contra PostgreSQL y cinco pares CSV/PDF descargados por HTTP.
- Error absoluto máximo en los contrastes numéricos sin redondear: el registrado por AS-VAL-01.3, `5,329070518200751×10⁻¹⁵`; no se generaliza a otros escenarios.
- CSV releído con biblioteca estándar; PDF con extracción de texto del proyecto.
- El PDF se contrasta por contenido numérico, no por fidelidad tipográfica.

## 9. Repeticiones y detención

- Una ejecución confirmatoria del escenario base. No se repite para obtener un resultado favorable.
- Tres repeticiones solo donde EXP-01 ya las exige para latencia, estabilidad o concurrencia.
- Se detiene en la primera divergencia obligatoria y se conserva.
- Una comparación invalidada por reloj, hash o versión no cuenta como resultado.
- No se corrige código en esta fase; una corrección futura exige causa demostrada, autorización y nueva versión.

## 10. Evidencia

Se conservan: SHA de software, configuración, manifiesto de bases, snapshots SQL, respuestas API, capturas DOM y consola, SVG, hashes de informes, CSV/PDF, comandos, versiones, tiempos y dictamen. No se conservan nombres de host, rutas personales, credenciales ni datos identificativos. La custodia se rige por [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md).

## 11. Límites

La validación cubre reproducción digital continua acotada, dos productores y dos sesiones. No cubre micrófono, calibración, SPL, capacidad sostenida, dos servidores de autenticación independientes, fidelidad tipográfica del PDF ni aceptación científica de F06. Los resultados corresponden a EXP-01 y al SHA evaluado.

## 12. Estado

Protocolo integral diseñado, no ejecutado. No se inició PostgreSQL, FastAPI, Next.js ni Chromium; no se creó ningún informe y no se emitió dictamen.
