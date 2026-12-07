# F09 — AudioSense Edge

| Campo | Valor |
|---|---|
| Estado | Completado técnicamente; aceptación formal pendiente |
| Fecha | 2026-12-07 |
| Línea base | `45fff26` (`main`) |
| Dependencia | F08 aceptada |
| Alcance | Adquisición continua, buffer acotado, sincronización, salud, persistencia y recuperación |
| Fuera de alcance | F10, hardware real, Docker, calibración metrológica |

## 1. Arquitectura

| Módulo | Responsabilidad |
|---|---|
| `app/edge/contracts.py` | `BlockEnvelope`, secuencia, tiempo, unidades, SHA-256, huecos y resultados |
| `app/edge/clock.py` | Offset/retardo NTP, jitter RTP, secuenciación y percentiles |
| `app/edge/buffer.py` | Cola FIFO acotada con políticas `drop_oldest` y `reject_new` |
| `app/edge/monitor.py` | Estados `unknown/online/degraded/offline/reconnecting` |
| `app/edge/storage.py` | Segmentos append-only, CRC32, SHA-256, recuperación y deduplicación |
| `app/edge/simulated.py` | Inyección determinista de desconexión, huecos y duplicados |
| `app/edge/service.py` | Orquestación, métricas, invariante de pérdida y cierre |

El paquete no importa FastAPI, SQLAlchemy, Docker ni `app.lab.safety`. Reutiliza el contrato `AcquisitionSource` de F08 y el núcleo DSP no se modifica.

## 2. Contratos estables

Cada `BlockEnvelope` declara:

- `device_id`, `stream_id`, `sequence`, `start_sample`, `sample_rate_hz` y canales.
- `acquired_monotonic_ns` y `device_time_ns` para orden y latencia.
- `data_sha256`, procedencia, estado de calibración y unidades.
- `block_id = device_id:stream_id:sequence`, usado para idempotencia.

`AcquisitionSource` sigue siendo el punto de extensión para hardware futuro: `open()`, `read(n_samples)` y `close()`. Un adaptador físico solo debe producir `AcquiredFrame`; no requiere cambios en el servicio.

## 3. Algoritmos y fundamento externo

### 3.1 Sincronización temporal

Con intercambio `T1..T4` (RFC 5905, sección 8):

```text
offset = ((T2 - T1) + (T3 - T4)) / 2
delay  = (T4 - T1) - (T3 - T2)
```

La mediana del offset y el mínimo del retardo se calculan sobre una ventana acotada. Un salto superior al umbral se registra como discontinuidad de reloj.

### 3.2 Jitter de interarribo

Con llegada `R` y tiempo de emisión `S` (RFC 3550, sección 6.4.1 y A.8):

```text
D(i-1,i) = (R_i - R_{i-1}) - (S_i - S_{i-1})
J(i)     = J(i-1) + (|D(i-1,i)| - J(i-1)) / 16
```

### 3.3 Percentiles de latencia

Percentil por rango cercano (NIST/SEMATECH, 1.3.5.6): para `n` valores ordenados, el percentil `p` es `x(k)` con `k = ceil(p/100 · n)`. Se reportan p50, p95, p99 y máximo; no se interpola.

### 3.4 Integridad y recuperación

Cada registro contiene cabecera JSON, payload `float64`, CRC32 del registro y SHA-256 del payload. La recuperación:

1. Lee segmentos en orden y valida CRC32 y SHA-256.
2. Trunca únicamente la cola inválida y registra `truncated_bytes` y `corrupt_records`.
3. Deduplica por `block_id` y comprueba orden por flujo.
4. Rechaza replay ya persistido sin reescribir datos.

El principio de registro previo y recuperación sigue ARIES (Mohan et al., 1992); no se implementa el algoritmo transaccional completo. La idempotencia de replay sigue la definición de método idempotente de RFC 9110, sección 9.2.2.

### 3.5 Pérdida explícita

Toda pérdida se emite como `GapEvent` con tipo `source_gap`, `buffer_overflow`, `recovery_loss` o `clock_discontinuity`. La invariante de cierre es:

```text
esperados = persistidos + perdidos_contabilizados
```

`unaccounted_loss_blocks` debe ser 0. Un desbordamiento nunca descarta datos sin registrarlo.

## 4. Escenarios reproducibles

Datos y resultados en `/Volumes/ADATA-1TB/audiosense/f09/`; no se versionan WAVs ni segmentos.

| Escenario | Faltas inyectadas | Resultado |
|---|---|---|
| `normal` | Ninguna | 63/63 bloques, sin pérdida |
| `disconnect` | Corte de fuente y reintentos agotados | Servicio offline; 14 bloques observados persistidos |
| `reconnect` | Corte, reconexión, 3 bloques saltados y 1 duplicado | Hueco de 3 detectado; duplicado rechazado; 60/63 persistidos |
| `saturation` | Consumidor lento y buffer de 2 | 54 bloques expulsados y registrados; 9/63 persistidos |
| `recovery` | Corte tras 24 bloques y cola truncada | 23 recuperados; cola inválida truncada; replay idempotente |

## 5. Métricas

| Escenario | Esperados | Persistidos | Pérdida contabilizada | Duplicados | Completitud | Latencia p50/p95/p99 | Salud final |
|---|---:|---:|---:|---:|---:|---|---|
| normal | 63 | 63 | 0 | 0 | 1,000 | 1,0/1,0/1,0 ms | online |
| disconnect | 14 | 14 | 0 | 0 | 1,000 | 1,0/1,0/1,0 ms | offline |
| reconnect | 63 | 60 | 3 (fuente) | 1 | 0,9524 | 1,0/1,0/1,0 ms | online |
| saturation | 63 | 9 | 54 (buffer) | 0 | 0,1429 | 2,0/2,0/2,0 ms | degraded |
| recovery | 24 | 23 recuperados | 1 bloque truncado | 23 replay rechazados | 0,9583 recuperado | — | — |

- `disconnect` no conoce bloques perdidos después del corte; se declara offline y no se inventa una cifra.
- `saturation` mantiene latencia baja porque `drop_oldest` conserva los bloques recientes; la pérdida se mide por los 54 huecos explícitos.
- `recovery` trunca 2.460 bytes de cola y recupera el prefijo íntegro; el bloque perdido se declara, no se oculta.
- Recursos medidos: 0,005–0,145 s de pared por escenario; CPU 0,002–0,010 s; memoria trazada 25–42 KB; 21–155 KB escritos.
- Repetibilidad: 2 ejecuciones por escenario con proyección determinista idéntica; **5/5**.

## 6. Evidencias y reproducción

- `docs/evidence/f09/f09_validation.json`: comprobaciones, métricas y huecos.
- `/Volumes/ADATA-1TB/audiosense/f09/results/f09_validation.json`: evidencia completa con recursos.
- `/Volumes/ADATA-1TB/audiosense/f09/manifests/f09_manifest.json`: configuración y tamaños.
- `backend/scripts/f09_simulate.py`: reproducción.
- `backend/tests/test_f09_edge.py`: 15 pruebas focalizadas.

```bash
cd backend
.venv/bin/python scripts/f09_simulate.py /Volumes/ADATA-1TB/audiosense/f09
```

## 7. Limitaciones

1. La fuente es simulada; no se prueba hardware, driver ni reloj físico.
2. La latencia usa reloj virtual determinista, no temporización de sistema operativo.
3. El consumidor es cooperativo; un despliegue real requerirá hilos o procesos y medición de latencia real.
4. No se implementa NTP completo, ARIES completo ni transacciones ACID.
5. La recuperación cubre segmentos locales; no hay replicación ni almacenamiento distribuido.
6. No se inicia F10.
