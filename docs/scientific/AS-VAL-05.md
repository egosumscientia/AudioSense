# AS-VAL-05 · Validación estática del código y estándares internacionales

| Campo | Resultado |
|---|---|
| Tipo | Resultado de validación estática, G0 |
| Estado | **RESULTADO LOCAL, PENDIENTE DE APROBACIÓN**; no consolidado |
| Base de software | `ce8fc41` más parche local, no consolidado |
| Protocolo aplicado | AS-VAL-03 v1.0 congelado; G0 |
| Cadena real G3/G4 | No ejecutada en esta oleada |
| Pruebas PostgreSQL focalizadas | **8/8 aprobadas** el 2026-12-13 en clúster privado |
| Tolerancias modificadas | Ninguna |

## 1. Alcance y método

Se verificó la correspondencia entre código productivo, formulaciones de AS-VAL-04, requisitos tecnológicos y estándares aplicables. La revisión fue focalizada: módulos de adquisición, DSP, detección, persistencia, informes, seguridad y frontend; no se hizo una exploración indiscriminada ni una regresión general.

Evidencia ejecutada:

- **90 pruebas** DSP, unidades, detección, features, tiempo-frecuencia y evaluación.
- **23 pruebas** de sincronización y borde.
- **57 pruebas** de plataforma, API, aislamiento, procedencia y seguridad; las **8 pruebas PostgreSQL de F15** se ejecutaron por separado en la corrida de cierre descrita abajo.
- **1 prueba** nueva de la fachada de persistencia de captura.
- Total local: **179 ejecuciones aprobadas (90 + 23 + 57 + 1 + 8, con solapamiento parcial), 0 omitidas, 0 fallos** tras las correcciones y el cierre PostgreSQL.

**Cierre de las omisiones PostgreSQL (2026-12-13).** La corrida original omitió 8 pruebas de `tests/test_f15_security_pg.py` porque `F15_TEST_POSTGRES_URL` no estaba definida y no se había aprovisionado un servidor PostgreSQL en esa corrida; no hubo fallo ni defecto latente. Se reutilizó el procedimiento de `scripts/as_val_013.sh`: clúster privado temporal con `initdb`, socket Unix aislado, base `f15test` exclusiva y migraciones Alembic sobre PostgreSQL real. Resultado: **8 aprobadas, 0 omitidas, 0 fallos** en 3,10 s. No se requirió corrección de código. La prueba de API usa `TestClient` contra PostgreSQL real; no sustituye la cadena G3 con Next.js y navegador real.

Las pruebas con SQLite se usan solo como verificación unitaria. No sustituyen PostgreSQL, FastAPI, Next.js ni navegador real; G3 sigue pendiente.

## 2. Correcciones aplicadas

### C-05-01 · Aislamiento de la capa industrial

**Defecto demostrado:** `backend/app/industrial/capture.py` importaba `sqlalchemy` y ejecutaba SQL directo. La prueba `test_aislamiento_de_la_plataforma_y_sin_dependencias_externas` fallaba porque el contrato solo exceptúa `repository.py`.

**Corrección mínima:** se añadieron métodos de persistencia en `PlatformRepository` (`latest_capture_header`, `pending_capture_pcm`, `saved_capture_header`, `pending_capture_headers`, `insert_capture_block`, `insert_capture_reading`, `mark_capture_published`) y `capture.py` pasó a usarlos. No cambió el orden de escritura, la idempotencia ni el formato de los datos.

**Verificación:** la prueba de aislamiento pasa; `import app.industrial.capture` funciona; las pruebas de plataforma siguen pasando; `test_as_val_05_capture_repo.py` verifica el ciclo insertar, reanudar y publicar.

### C-05-02 · Fallback de entrenamiento declarado

**Defecto demostrado:** el docstring de `training.train_model` afirmaba entrenar solo con ventanas sin anomalías, pero el código aplicaba dos fallbacks cuando no existían.

**Corrección mínima:** docstring corregido; el bundle expone `training_quality` con valores `clean`, `relaxed_10pct` o `lowest_anom_rate_fallback`. No cambió el algoritmo ni el umbral.

**Verificación:** prueba nueva `test_fallback_de_entrenamiento_se_declara`; la prueba nominal exige `training_quality="clean"`.

### C-05-03 · Sincronización: nombres y validación

**Defectos demostrados:** `estimate_phase_delay` se denominaba «pendiente de fase» pero usaba un único bin; `estimate_delay` atribuía la incertidumbre a bootstrap/jackknife cuando calcula el error estándar entre segmentos; `correlate_variable` no validaba tiempos crecientes y `np.interp` podía devolver un resultado silenciosamente incorrecto.

**Corrección mínima:** método renombrado a `dft_phase_single_bin_narrowband`; docstrings precisos; `correlate_variable` rechaza tiempos no crecientes.

**Verificación:** `test_f09x_sync.py` actualizado y ampliado; 23 pruebas pasan.

### C-05-04 · Procedencia de audio decodificado

**Defecto demostrado:** `analyze_audio_bytes` decodificaba siempre a mono y no declaraba el contenedor ni la posibilidad de pérdida. Un usuario podía interpretar el resultado como análisis multicanal o sin pérdida.

**Corrección mínima:** la respuesta declara `channel_policy="mono_downmix_by_decoder"`, `decoded_container` y `decoded_lossy_possible`. No se alteró el análisis.

**Verificación:** `test_core_audio.py` comprueba los tres campos en un WAV.

### C-05-05 · Unidad del STFT

**Defecto demostrado:** la unidad decía «amplitud (scaling=spectrum de SciPy)» sin explicar que no se duplica el bin unilateral y que un tono real alineado produce `A/2`.

**Corrección mínima:** metadato de unidad explícito. No cambió ningún valor.

### Parche local verificado

| Archivo | SHA-256 |
|---|---|
| `backend/app/industrial/capture.py` | `045d37a48f9cf5846b0c208cdd2b6cd75aefe89499bfc4148fe7cf2235b17708` |
| `backend/app/industrial/repository.py` | `33ade14a3dec75deb89f14a46ca328a0a99bc62cfaae5998753d237936c9593b` |
| `backend/app/acquisition/sync.py` | `d9879c9d06c1ac956b9cc05bd924f0712c40925b8aea5b86911dc2064db8a128` |
| `backend/app/core/training.py` | `c407170d30ceef59e9ac0915d982ce6962fbb59bf259a69cfcd44e18e17b62ab` |
| `backend/app/core/audio.py` | `bc327670c0e85212f01275a7bf45ab41967e16566e8379d0fbc2b9440803a0ec` |
| `backend/app/core/spectral.py` | `5d4c2fc6d2f330f6830ac0d209f1b434feb54bdbcd7468a163ccf11ef47802c4` |
| `backend/tests/test_core_training.py` | `6c13f94b9f9214a96cccc4975ce23bf5c77230d5f24992779a452eaea6053167` |
| `backend/tests/test_core_audio.py` | `25aa4fd28b90240f6ca21bde3956238023b4ad32d22cbf6a05ac4fea0805453a` |
| `backend/tests/test_f09x_sync.py` | `1583c320ab768a618c0eb11cde0d87a1dd44b18bdf7d5a4547fa0c22d55c8bd7` |
| `backend/tests/test_as_val_05_capture_repo.py` | `a831d624388db12805ac5d8e07f6d6b3d6f53448f7ff6a8ec7400dcfb2d17a7f` |

El parche no está consolidado. Cualquier commit posterior debe conservar estos hashes o emitir una versión nueva.

## 3. Correspondencia con estándares

| Estándar o referencia | IDs o ruta | Verificación estática | Límite |
|---|---|---|---|
| [IEEE 754-2019] | DSP, métricas, persistencia | `float64` en el núcleo; NaN/Inf rechazados | No se declara precisión de sensor ni float32 |
| [ISO 80000-8], [ISO 1683] | D01–D02, D27 | Magnitudes y referencias separadas | Sin calibración a Pa ni dB SPL |
| [AES17-2020] | D02 | `rms_to_dbfs_aes17`; convención legada separada | Solo digital |
| [IEEE 1057-2017], [IEEE 1241-2023] | D03, A02 | Se citan como marco de registrador/ADC | No se aplican a PCM ya decodificado |
| [IEC 61260-1] | D06, D21, D26 | Bandas por suma de potencia | No son filtros de octava normalizados |
| [ISO 13374-1/2/3/4] | P01–P15, M01–M12 | Adquisición, procesamiento, comunicación y presentación | No se declara diagnóstico |
| [ISO 17359], [ISO 13373-2] | D07–D09 | Programa de condición y tendencia | No hay equivalencia vibración–presión aérea |
| [ISO/IEC 25010], [25012], [25023], [29119-2] | P16–P17, G0 | Atributos, datos, medidas y proceso de prueba | Sin certificación de producto |
| [ISO 32000-1] | P15 | PDF 1.4 generado con xref y fuente embebida | No se declara PDF 1.7/ISO 32000-1 |
| [RFC 4180] | P14 | CSV con cabecera y secciones | Usa LF y ancho variable; dialecto interno declarado |
| [WCAG 2.2] | P17 | DOM, SVG, etiquetas y contraste revisados | No se declara accesibilidad completa |
| [NIST FIPS 180-4] | P13, custodia | SHA-256 en informes, captura y manifiestos | No es firma digital |
| [PostgreSQL 16] | P01–P15, G3 | SQLAlchemy, migraciones, transacciones | Pruebas PG 8/8 en clúster privado; G3 pendiente |
| [RFC 9110], [RFC 8446] | P16–P17 | HTTP/TLS en el despliegue previsto | No se declara perfil TLS certificado |
| [RFC 5905], [RFC 3550] | E12, E19 | Relojes y marcas temporales | Sin trazabilidad a UTC(NMI) |
| [IEC 62541-4], Modbus, MQTT, USB UAC2 | E01–E10 | Adaptadores y contratos | Sin certificación de protocolo |

La presencia de una norma no acredita conformidad cláusula por cláusula. Se aplica el límite de AS-VAL-02: referencia metodológica, no certificación.

## 4. Revisión por bloque

### A · Adquisición y archivo

| IDs | Dictamen | Evidencia |
|---|---|---|
| A01–A08, A10–A11 | Conforme estático | `audio.py`, `dsp.py`, `industrial/fixtures.py`; pruebas de audio y plataforma |
| A02, A03 | Conforme con condición | Decodificación mono y posible pérdida declaradas; no usar para D24 |
| A09 | Condición pendiente (hardware) | Transductor físico no disponible |

### E · Borde, captura y sincronización

| IDs | Dictamen | Evidencia |
|---|---|---|
| E01, E03, E11, E13–E16, E18, E19, E21 | Conforme estático | Contratos, ingesta, almacenes, sincronización y UI |
| E02, E04–E06, E08–E10, E12 | Condición pendiente (hardware) | Requieren dispositivo, bus o reloj real |
| E07 | Condición pendiente (modelo virtual) | DAQ virtual documentado, no físico |
| E17, E20 | Condición pendiente (fuente de datos) | Falta fuente operativa real para unificar tasas y correlacionar |

### D · DSP y descripción

| IDs | Dictamen | Evidencia |
|---|---|---|
| D01–D26 | Conforme estático o conforme con condición | `dsp.py`, `spectral.py`, `filters.py`, `envelope.py`, `features_advanced.py`, `timefreq.py`; 90 pruebas |
| D05 | Conforme con condición | SNR no calibrado; modelo de ruido |
| D08 | Conforme con condición | Filtro causal con transitorio |
| D19 | Conforme con condición | Métricas de impacto heurísticas |
| D22 | Conforme con condición | THD no normativo |
| D24 | Conforme con condición | Upload mono; canales explícitos por otra ruta |
| D27 | Exclusión justificada | Presión absoluta/SPL |

### M · Medición, aprendizaje y evaluación

| IDs | Dictamen | Evidencia |
|---|---|---|
| M01, M03–M06, M09, M11–M12 | Conforme estático (M11–M12 en investigación) | `features.py`, `detection.py`, `evaluation.py`; pruebas |
| M02 | Conforme con condición | Fallback declarado con `training_quality` |
| M07, M08 | Conforme con condición | Umbral y calibración dependen de validación |
| M10 | Condición pendiente (bootstrap agrupado F06) | `bootstrap_ci` estratifica por clase, no por activo/sesión; AS-VAL-12 debe usar agrupación |
| M13 | Exclusión justificada | Diagnóstico y pronóstico |

### P · Persistencia y entrega

| IDs | Dictamen | Evidencia |
|---|---|---|
| P01–P15, P17 | Conforme estático | Repositorio, informes, CSV/PDF, frontend; pruebas de plataforma |
| P16 | Conforme con condición (CSRF básico) | Argon2id, tokens hash, bloqueo, auditoría; 8 pruebas PostgreSQL aprobadas; CSRF por `Origin`, sin token |
| P18–P19 | Condición pendiente (Android) | Build y emulador no ejecutados en esta oleada |
| P20 | Exclusión justificada | Paridad iOS |
| P21 | Conforme estático; condición G3 | Oráculo AS-VAL-01.3 y cadena real pendientes |

### H · Rendimiento EXP-01

| IDs | Dictamen | Evidencia |
|---|---|---|
| H01–H10 | Condición pendiente (G4) | Presupuestos congelados; ninguna medición ejecutada |

## 5. Integridad, trazabilidad y seguridad

**Fortalezas verificadas:**

- Sin credenciales por defecto: `DATABASE_URL` obligatoria en `db.py`.
- Contraseñas con Argon2id; tokens de sesión SHA-256; bloqueo tras 5 intentos; auditoría encadenada con `FOR UPDATE`.
- Migración no destructiva e idempotente con advisory lock en PostgreSQL.
- Captura con PCM pendiente, reanudación, detección de huecos/solapamientos y claves idempotentes.
- Informes con `content_sha256` reproducible, evidencia por `reading_id` y `signal_sha256`, y exportación CSV/PDF.
- Aislamiento industrial corregido: `capture.py` ya no importa SQLAlchemy.

**Condiciones abiertas:**

- La verificación CSRF es básica (`Origin`); no hay token CSRF ni rate limit adicional al bloqueo de cuenta.
- La cadena de auditoría es SHA-256 encadenada, no HMAC; un acceso de escritura a la base puede recalcularla.
- Las lecturas paginadas de informes no garantizan una instantánea única bajo escritura concurrente; G3 debe probar aislamiento y repetición.
- Las pruebas PostgreSQL de F15 se aprobaron 8/8 en un clúster privado el 2026-12-13 (migraciones, Argon2id, tokens, bloqueo, revocación, cadena de auditoría, restricciones e integración API). G3 sigue pendiente: no se ejecutó la cadena completa con Next.js y navegador real.
- El PDF se declara 1.4, no ISO 32000-1; el CSV usa LF y secciones de ancho variable.

## 6. Resultado por ID

El CSV [`AS-VAL-04_05_VERDICTS.csv`](AS-VAL-04_05_VERDICTS.csv) contiene los 103 IDs × 2 fases.

| Dictamen AS-VAL-05 | Registros |
|---|---:|
| Conforme estático | 62 |
| Conforme estático (investigación) | 2 |
| Conforme estático; condición G3 | 1 |
| Conforme con condición | 9 |
| Conforme con condición (CSRF básico) | 1 |
| Condición pendiente (G4) | 10 |
| Condición pendiente (hardware) | 9 |
| Condición pendiente (fuente de datos) | 2 |
| Condición pendiente (Android) | 2 |
| Condición pendiente (modelo virtual) | 1 |
| Condición pendiente (bootstrap agrupado F06) | 1 |
| Exclusión justificada | 3 |
| **No conformidad de código demostrada y no corregida** | **0** |

## 7. Conclusión

**AS-VAL-05: conforme en el alcance estático, con cinco correcciones mínimas verificadas, 8/8 pruebas PostgreSQL aprobadas y condiciones abiertas.** No se declara conformidad integral, metrológica, instrumental ni de rendimiento. La cadena real PostgreSQL/FastAPI/Next.js/Chromium sigue siendo obligatoria para G3; G4 sigue pendiente.

No se consolidó AS-VAL-04/05, no se hizo commit ni push de estos resultados y no se avanzó a AS-VAL-06. El parche de código queda local, pendiente de aprobación.

## 8. Referencias

[IEEE 754-2019], [ISO 80000-8], [ISO 1683], [AES17-2020], [IEEE 1057-2017], [IEEE 1241-2023], [IEC 61260-1], [ISO 13374-1], [ISO 13374-2], [ISO 13374-3], [ISO 13374-4], [ISO 17359], [ISO 13373-2], [ISO/IEC 25010], [ISO/IEC 25012], [ISO/IEC 25023], [ISO/IEC 29119-2], [ISO 32000-1], [RFC 4180], [WCAG 2.2], [NIST FIPS 180-4], [PostgreSQL 16], [RFC 9110], [RFC 8446], [RFC 5905], [RFC 3550], [IEC 62541-4], [Modbus], [MQTT], [USB UAC2].
