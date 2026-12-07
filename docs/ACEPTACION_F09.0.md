# Acta de preservación — F09.0 AudioSense Edge original

| Campo | Valor |
|---|---|
| Documento | Preservación de la F09 original como F09.0 |
| Fecha | 2026-12-07 |
| Línea base | `2cc3858` (`main`) |
| Acta original | `docs/ACEPTACION_F09.md` (sin modificar) |
| Implementación original | `backend/app/edge/`, `backend/tests/test_f09_edge.py`, `backend/scripts/f09_simulate.py` |
| Decisión | **F09.0 preservada y aceptada como línea base inmutable** |

## 1. Alcance preservado

Se preservan sin cambios la implementación, las pruebas, la documentación y el acta de la F09 original: adquisición continua por bloques con fuente simulada, buffer acotado con desbordamiento explícito, sincronización NTP/RTP, secuenciación, salud, persistencia append-only, recuperación, integridad CRC32/SHA-256 e idempotencia de replay.

## 2. Integridad de la línea base

| Artefacto | SHA-256 |
|---|---|
| `docs/F09_AUDIOSENSE_EDGE.md` | `019bdfc410438c495082fb87ca00438ad44c472f588c7d68ea6aebea903438e7` |
| `docs/ACEPTACION_F09.md` | `fac591deb6cc3ff43dfe903dd13b0733846800d0c25d81a4a790e394114480df` |
| `backend/tests/test_f09_edge.py` | `642e1f9045ae78f7ac9b5344ea4ba4c7058423259d21a5fc8e59d8c4bc323b96` |
| `backend/app/edge/contracts.py` | `90e9f4a651db25d6db7cb6690119c9258b69fd883d401890c9a035d4fd8a1d8f` |

## 3. Reglas de no regresión

1. La ampliación F09.1–F09.8 no modifica los contratos estables de F09.0: `BlockEnvelope`, `block_id`, `AcquisitionSource`, buffer, segmentos y recuperación.
2. La ampliación no duplica ni sustituye el motor DSP.
3. Las pruebas de F09.0 se conservan y deben seguir superándose al cierre de F09 ampliada.
4. Cualquier cambio incompatible exigirá versionado y migración documentada.

## 4. Decisión

La F09 original queda preservada como **F09.0** y mantiene su aceptación en alcance software. La F09 ampliada se registra por separado y no hereda automáticamente la aceptación de F09.0.
