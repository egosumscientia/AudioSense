# nist_sematech_percentiles — Percentiles (NIST/SEMATECH)

| Campo | Valor |
|---|---|
| Autor | NIST/SEMATECH |
| Título | e-Handbook of Statistical Methods, sección 1.3.5.6 Percentiles |
| Año | 2012 |
| Licencia | NIST/SEMATECH; referencia |
| Redistribución | Solo ficha; no se incluye copia |

## Aporta

Definición de percentil por rango cercano: para `n` valores ordenados, el percentil `p` es `x(k)` con `k = ceil(p/100 · n)`. AudioSense Edge la usa para latencias p50/p95/p99 sin interpolación.

## No aporta

No define umbrales de aceptación de latencia ni garantiza comportamiento en hardware real. Los valores son de simulación con reloj virtual.
