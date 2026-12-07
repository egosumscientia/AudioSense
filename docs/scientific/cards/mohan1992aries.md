# mohan1992aries — ARIES

| Campo | Valor |
|---|---|
| Autor | Mohan, Haderle, Lindsay, Pirahesh, Schwarz |
| Título | ARIES: A Transaction Recovery Method Supporting Fine-Granularity Locking and Partial Rollbacks Using Write-Ahead Logging |
| Año | 1992 |
| Licencia | ACM; todos los derechos reservados |
| Redistribución | Solo ficha; no se incluye copia |

## Aporta

Principios de registro previo a la confirmación, número de secuencia de registro y recuperación tras fallo. AudioSense Edge aplica el principio de append-only con CRC/SHA-256, truncado de cola inválida y replay idempotente.

## No aporta

No se implementa ARIES completo ni transacciones con deshacer/rehacer. No se afirma durabilidad transaccional ACID.
