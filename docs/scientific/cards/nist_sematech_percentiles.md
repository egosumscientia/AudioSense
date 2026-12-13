# nist_sematech_percentiles — Percentiles (NIST/SEMATECH)

| Campo | Valor |
|---|---|
| Autor | NIST/SEMATECH |
| Título | e-Handbook of Statistical Methods, [§7.2.6.2 Percentiles](https://www.itl.nist.gov/div898/handbook/prc/section2/prc262.htm) de [nist_handbook151](nist_handbook151.md), alias de sección |
| Año | 2012 |
| Licencia | NIST/SEMATECH; referencia |
| Redistribución | Solo ficha; no se incluye copia |

## Aporta

NIST describe varios estimadores. Convención interna de rango cercano en Edge: para `n` valores ordenados, el percentil `p` es `x(k)` con `k = ceil(p/100 · n)`. AudioSense Edge la usa para latencias p50/p95/p99 sin interpolación.

## No aporta

No define umbrales de aceptación de latencia ni garantiza comportamiento en hardware real. Los valores son de simulación con reloj virtual.
