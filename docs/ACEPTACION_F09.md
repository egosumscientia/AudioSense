# Acta de aceptación formal — F09

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación de F09 |
| Fecha | 2026-12-07 |
| Línea base verificada | `010f93d` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.2.1 |
| Evidencia | `docs/evidence/f09/`, `/Volumes/ADATA-1TB/audiosense/f09/` |
| Decisión | **Aceptada técnica y científicamente en alcance software** |
| Modalidad | Validación exclusivamente software; fuente simulada y reloj virtual |

## 1. Alcance aceptado

Se acepta F09 — AudioSense Edge: adquisición continua por bloques con fuentes simuladas y adaptadores desacoplados, buffer acotado con desbordamiento explícito, sincronización NTP/RTP, secuenciación y discontinuidades, salud de dispositivo, persistencia temporal, recuperación tras interrupción, integridad CRC32/SHA-256 e idempotencia de replay.

## 2. Verificación realizada

| Elemento | Resultado |
|---|---|
| Pruebas focalizadas F09 | **15/15 aprobadas** (`pytest tests/test_f09_edge.py -q`) |
| Comprobaciones de escenarios | **17/17 verdaderas** |
| Escenarios reproducibles | **5/5** (`normal`, `disconnect`, `reconnect`, `saturation`, `recovery`) |
| Repetibilidad | 2 ejecuciones por escenario con proyección determinista idéntica |
| Pérdida no contabilizada | **0 bloques** en todos los escenarios |
| Invariante | `esperados = persistidos + perdidos_contabilizados` |
| Saturación | 54 descartes de buffer registrados, no silenciosos |
| Reconexión | hueco de 3 bloques detectado y 1 duplicado rechazado |
| Recuperación | prefijo íntegro recuperado, cola corrupta truncada, replay idempotente |
| Aislamiento | `app/edge` no importa FastAPI, SQLAlchemy, Docker ni `app.lab.safety` |
| Contratos | `BlockEnvelope`, `AcquisitionSource`, `block_id` estable, CRC32/SHA-256 |
| Datos | segmentos y resultados en `/Volumes/ADATA-1TB/audiosense/f09/`; fuera del repositorio |

El registro está en `docs/evidence/f09/f09_acceptance_verification.json`, con el SHA-256 de la evidencia original.

## 3. Fundamento científico

- NTPv4, RFC 5905 §8: offset y retardo.
- RTP, RFC 3550 §6.4.1 y A.8: jitter de interarribo.
- RFC 9110 §9.2.2: definición de idempotencia.
- ARIES, Mohan et al. (1992): principio de registro previo y recuperación; no se implementa el algoritmo transaccional completo.
- NIST/SEMATECH §1.3.5.6: percentil por rango cercano.
- Peterson & Brown (1961): CRC32; FIPS 180-4: SHA-256.

Las tarjetas y la trazabilidad están en `docs/scientific/`. La validación numérica se ejecutó con vectores conocidos (CRC32 `0xCBF43926`, SHA-256 de `abc`) y cálculos NTP/jitter analíticos.

## 4. Limitaciones declaradas

1. Fuente y reloj simulados; no se prueba hardware, driver ni temporización del sistema operativo.
2. Consumidor cooperativo; un despliegue real requiere hilos/procesos y latencia medida.
3. No se implementa NTP completo, ARIES completo ni transacciones ACID.
4. Recuperación local; sin replicación ni almacenamiento distribuido.
5. La aceptación es de alcance software, no instrumental.

## 5. Decisión

F09 cumple los criterios de la sección 5.2 del Plan Maestro para alcance software: escenarios de operación, desconexión, reconexión, saturación y recuperación; pérdida explícita; contratos estables; evidencia reproducible; trazabilidad científica. Se declara **aceptada** y habilita F10.1.
