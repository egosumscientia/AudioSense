# Aceptación de alcance — F09.2 Arquitectura e ingesta

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `502bd70` (`main`) |
| Plan rector | v0.7.0, secciones 3.5 y 5.7 |
| Evidencia | `docs/evidence/f09_expanded/f09_2_acquisition.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_acquisition.py`: **11/11**; inventario **6/6**; regresión F09.0 **15/15** |
| Decisión | **F09.2 aceptada en alcance software** |

## 1. Alcance entregado

- `app/acquisition/contracts.py`: contratos diferenciados de señal muestreada, variable operativa y evento; calibración, calidad, unidades, procedencia, timestamps, capacidades y descriptores de dispositivo/canal/adaptador.
- `app/acquisition/registry.py`: registro versionado de dispositivos y canales, registro extensible de adaptadores independiente de fabricante y descubrimiento con registro explícito.
- `app/acquisition/ingestion.py`: ingesta concurrente sobre `BlockEnvelope`, `SegmentStore`, buffer acotado y `SequenceTracker`; sidecar de calidad; variables y eventos idempotentes; recuperación y contabilidad de pérdida.
- `app/acquisition/stores.py`: registro JSONL append-only con SHA-256 por línea, deduplicación y truncado de cola corrupta.
- `app/acquisition/adapters/`: contrato de adaptador de solo lectura y simulador multisensor.
- `app/acquisition/fixtures.py`: tres dispositivos simulados para registro, ingesta e integración F10.

## 2. Integración con F09.0

Se reutilizan sin modificar `BlockEnvelope`, `AcquisitionSource`, `BoundedBlockBuffer`, `SequenceTracker`, `SegmentStore` y `recover`. No se duplica el motor DSP ni se sustituye la infraestructura F09.0. Las pruebas de F09.0 siguen superándose (15/15).

## 3. Verificación

| Elemento | Resultado |
|---|---|
| Contratos y rechazo de unidades heterogéneas | Correcto |
| Rechazo de canal o unidad desconocida | Correcto |
| Versionado y snapshot del registro | Correcto |
| Descubrimiento sin registro automático | Correcto |
| Adaptador de escritura rechazado | Correcto |
| Huecos, duplicados, variables y eventos | Correcto |
| Recuperación y sidecar de calidad | 0 faltantes, 0 huérfanos |
| Buffer con descarte explícito | Pérdida contabilizada, invariante 0 |
| Integración con `AcquisitionSource` | Pérdida contabilizada, invariante 0 |
| Ingesta concurrente | 4 flujos, 100 bloques, 0 pérdida no contabilizada |
| Aislamiento | Sin FastAPI, SQLAlchemy ni `app.lab.safety` |
| Pruebas focalizadas | 11/11 |

## 4. Limitaciones

1. Todos los dispositivos y señales son simulados; no hay hardware ni validación metrológica.
2. El simulador descubre un dispositivo por adaptador.
3. Las variables no se contrastan con mapas de registros reales.
4. No se implementan aún MQTT, TCP, Modbus, OPC UA ni USB Audio.
5. La persistencia es local; no hay transacción atómica entre segmento y sidecar. La recuperación detecta faltantes y huérfanos, pero no los repara.
6. No se declara compatibilidad C2/C3 adicional en el inventario.

## 5. Decisión

F09.2 cumple su alcance software con contratos diferenciados, registro extensible, descubrimiento, ingesta, recuperación y contabilidad de pérdida. Se acepta y habilita F09.3.
