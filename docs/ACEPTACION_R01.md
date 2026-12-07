# Acta de aceptación R01 — Revisión integral de los seis pilares

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Referencia base | `3e3ae8eb9b3d079677f035afb0e6e0c13a000172` (`main`, árbol limpio) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0, §§5.6–5.8 |
| Norma | `docs/PILARES_CALIDAD.md` |
| Prerregistro | `docs/R01_PREREGISTRO.md` (criterios C-01–C-30 congelados antes de probar) |
| Matriz | `docs/R01_MATRIZ.csv` (69 filas) |
| Evidencia | `docs/evidence/r01/` y `/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/` |
| Decisión | **ACEPTADA** con riesgos residuales declarados |

## 1. Alcance ejecutado

R01.0 prerregistró línea base, inventario, contratos y umbrales. R01.1 evaluó los seis
pilares sobre núcleo científico/DSP, datasets, laboratorio, Edge, firmware, adquisición
multisensor, adaptadores industriales, comunicaciones, backend/API, PostgreSQL, plataforma
web, informes, exportaciones, infraestructura, dependencias y móviles existentes. R01.2
aplicó correcciones mínimas con pruebas focalizadas. R01.3 repitió las verificaciones
afectadas y consolidó esta acta.

No se inició F13/F15, no se modificó Android ni el patrimonio F06–F06.4, no se amplió el
alcance funcional y no se alteraron criterios científicos.

## 2. Resultado de la matriz

| Resultado | Filas |
|---|---|
| `pass` | 51 |
| `partial` (riesgo o limitación declarada) | 18 |
| `fail` | 0 |
| `not_applicable` | 0 (justificados en el prerregistro) |

Ningún incumplimiento bloqueante queda abierto. Las 18 filas `partial` corresponden a
riesgos residuales no bloqueantes o a limitaciones científicas/físicas declaradas.

## 3. Estado de los seis pilares

| Pilar | Estado | Evidencia principal |
|---|---|---|
| I. Corrección técnica y funcional | **CUMPLE** | 310 pruebas backend; 6 regresiones R01; suite Android; pruebas de firmware; correcciones de CORS, puerta de laboratorio, cotas y frontend |
| II. Eficiencia computacional | **CUMPLE CON RIESGOS** | p95 ingesta 31,09 ms (≤50); p95 API ≤10,08 ms (≤200); memoria pico F09.8 668 KB; recuperación Edge lineal como riesgo residual |
| III. Calidad arquitectónica | **CUMPLE** | Núcleo independiente; 32 rutas sin cambios; sin duplicación DSP; adaptadores extensibles; accesibilidad del plano corregida |
| IV. Validación científica integral | **CUMPLE** | 0 símbolos públicos sin trazabilidad; 55 fuentes/55 fichas; independencia numérica corregida; valores y rutas saneados; F06 intacto |
| V. Integridad, persistencia y datos | **CUMPLE CON RIESGOS** | Pérdida no contabilizada 0; CRC32/SHA-256; idempotencia; PostgreSQL 1/1; respaldo/restauración verificado; riesgos de sesión de dispositivo y concurrencia declarados |
| VI. Seguridad integral y resiliencia | **CUMPLE CON RIESGOS (F15)** | CORS corregido; solo lectura; sin secretos de producción; 0 vulnerabilidades altas/críticas; autenticación, TLS por defecto y contenedores quedan en F15 |

## 4. Correcciones aplicadas (R01.2)

1. CORS: eliminado `allow_origin_regex=".*"` con credenciales; lista explícita configurable.
2. `POST /anomaly/train`: exigida puerta `ALLOW_LAB_OPERATIONS`; error 500 genérico.
3. `/analyze`: cota de subida de 64 MiB.
4. `/analyses/events?limit=`: cota superior 1000.
5. Segmentos Edge: payload máximo reducido de 1 GiB a 64 MiB.
6. Inicialización del repositorio F10: bloqueo de concurrencia.
7. Frontend: timeout de peticiones, `null` no convertido a cero, descargas con manejo de
   error y foco visible/rol accesible en el plano.
8. Ciencia: independencia de Welch/STFT, valores Welch corregidos, ruta F05 y conteo F10
   corregidos, alcance NIST ampliado, fichas faltantes añadidas, dataset MIMII y preprint
   registrados, DOI IEEE 1241 sustituido.
9. Prueba de doble de subida adaptada a `read(size)`.

Cada corrección tiene prueba focalizada o verificación reproducible en `docs/evidence/r01/`.

## 5. Verificación final

| Verificación | Resultado |
|---|---|
| Suite backend completa | 310 passed, 1 skipped (PostgreSQL se ejecuta aparte) |
| PostgreSQL | 1/1 passed contra servidor local |
| F09.8 integral | `all_criteria_met=true`; pérdida no contabilizada 0; p95 31,09 ms |
| Regresiones R01 | 6/6 passed |
| Frontend | `next build` exit 0 |
| Android | `testDebugUnitTest` BUILD SUCCESSFUL; 16 métodos; sin cambios de código móvil |
| Firmware host | 6/6 passed; sin comandos de escritura |
| Dependencias | pip-audit sin vulnerabilidades conocidas; npm audit 0 |
| Respaldo/restauración | conteos idénticos; hash del volcado registrado |
| Rutas HTTP | 32/32 sin cambios |
| Patrimonio F06 | `git diff` 0 líneas |

## 6. Riesgos residuales

| Riesgo | Impacto | Probabilidad | Mitigación / fase |
|---|---|---|---|
| API sin autenticación | Acceso anónimo si se expone en red | Media en despliegue remoto | F15; despliegue local actual; no presentar como resuelto |
| `block_id` sin epoch de sesión: reinicio reutiliza `sequence=0` | Bloques nuevos rechazados como duplicados; pérdida contabilizada | Baja en fuentes simuladas; media con hardware | Versión de contrato/sesión en F13; `block_id` es contrato congelado F09.0 |
| Dependencias Python sin fijar | Deriva de cadena de suministro | Media | F15; lock completo; pip-audit actual sin hallazgos |
| OPC UA/MQTT/TCP con cifrado opt-in | Credenciales o datos en claro en red no confiable | Media si se despliega sin TLS | F15/hardware; TLS y red aislada |
| Contenedores root y frontend de desarrollo | Mayor superficie si se despliega tal cual | Media | F15 |
| Android cleartext y datos obsoletos en error | Riesgo de seguridad/UX | Baja (desarrollo suspendido) | F15/F11; no se modifica código móvil |
| Flatness con política de bins nulos no unificada | Indicador descriptivo puede diferir | Baja | No se cambia para preservar evidencias F06; revalidación científica futura |
| Log-mel/log-band sin contraste numérico independiente exhaustivo | Menor profundidad de validación | Baja | Declarado en `TRACEABILITY.md`; F06.4 es resultado negativo |
| Enlace USB-IF 404 | Referencia documental incompleta | Baja | Estado declarado; actualizar en mantenimiento |
| Migración/concurrencia menores (`ADD COLUMN`, `move_asset`, laboratorio) | Fallo o pérdida de actualización bajo concurrencia | Baja | F15/Alembic; alcance actual de un worker y datos sintéticos |

## 7. Limitaciones no aplicables o pendientes

- Validación física, metrológica e instrumental: pendiente; no bloquea software.
- F12 iOS: aplazada por falta de Xcode/SDK; no evaluada ni modificada.
- Adquisición móvil física: suspendida; solo contratos y seguridad revisados.
- Niveles C4/C5: requieren hardware real; no atribuidos.
- Datos y resultados F06–F06.4: conservados sin cambios; no se presentan como validación.

## 8. Decisión

**R01 ACEPTADA.** La matriz cubre todos los componentes del alcance, cada fila tiene
criterio, prueba y evidencia, y no subsisten incumplimientos bloqueantes sin corregir y
verificar. Las correcciones son mínimas y tienen regresión focalizada. Los riesgos
residuales y las limitaciones científicas/físicas quedan declarados y asignados. F13 queda
habilitada; los riesgos de seguridad y despliegue se consolidan en F15.

## 9. Índice de evidencia

- `docs/R01_PREREGISTRO.md`, `docs/R01_MATRIZ.csv`, `docs/R01_BACKUP_RESTORE.md`
- `docs/evidence/r01/pytest_final.log`, `pytest_after.log`, `focused_f09.log`
- `docs/evidence/r01/f09x_validate_final.json`, `api_latency.json`
- `docs/evidence/r01/frontend_build_final.log`, `android_test.log`, `firmware_test.log`
- `docs/evidence/r01/postgres_test_final.log`, `deps_audit.log`
- `docs/evidence/r01/security_audit.md`, `science_audit.md`
- `docs/evidence/r01/routes.txt`, `routes_after.txt`, `git_diff.txt`, `baseline.json`
- Manifiesto SHA-256 y volcado PostgreSQL en `/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/`
