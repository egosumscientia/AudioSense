# F10 — Seguridad de dependencias frontend

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `303b575` |
| Evidencia | `docs/evidence/f10/f10_security.json`, `f10_frontend_build.json` |
| Comando | `npm audit --json` |
| Resultado final | **0 vulnerabilidades altas y críticas** |

## 1. Estado inicial

`npm audit` reportó 2 vulnerabilidades: 1 alta y 1 crítica.

### 1.1 Alta — PostCSS

| GHSA | Título | CVSS |
|---|---|---|
| GHSA-qx2v-qp2m-jg93 | XSS por `</style>` no escapado | 6.1 |
| GHSA-6g55-p6wh-862q | Lectura arbitraria de archivos vía `sourceMappingURL` | 7.5 |
| GHSA-fxqj-rqcc-2cmp | Corrección incompleta del anterior | Sin CVSS |
| GHSA-r28c-9q8g-f849 | Path traversal en source maps | 7.5 |

Dependencia: `next@14.0.0` anidaba `postcss@8.4.31` (rango vulnerable `<=8.5.22`).

### 1.2 Crítica — Next.js

`next@14.0.0` acumulaba 27 avisos, entre ellos:

| GHSA | Título | CVSS |
|---|---|---|
| GHSA-f82v-jwr5-mffw | Authorization Bypass en Middleware | 9.1 |
| GHSA-p293-qw3h-jr36 | RCE no autenticado en servidores Windows | 9.0 |
| GHSA-c4j6-fc7j-m34r | SSRF con upgrades WebSocket | 8.6 |
| GHSA-h25m-26qc-wcjf | DoS por deserialización HTTP/RSC | 7.5 |
| GHSA-9g9p-9gw9-jx7f | DoS en Image Optimizer | 5.9 |
| GHSA-2xp9-vwfh-vxw4 / GHSA-2464-fhr4-w9xw | RCE en Image Optimization (AVIF/SVG) | Sin CVSS |

El listado completo está en `f10_security.json`.

## 2. Migración autorizada

| Acción | Resultado |
|---|---|
| `next` 14.0.0 → 15.5.29 | Rama estable de mantenimiento/backport; migración mayor autorizada |
| React / React DOM | 18.2.0 sin cambios; compatibles con el peer range de Next 15.5.29 |
| Node.js | 26.14.0; cumple `>=20.0.0` |
| TypeScript | 5.9.3 sin cambios |
| Override PostCSS 8.5.34 | Retenido: `next@15.5.29` sigue declarando `postcss@8.4.31` |
| `next@16.5.1` | **No usado**; no era necesario para eliminar las vulnerabilidades |
| `npm audit fix --force` | **No utilizado** |

Verificación oficial:

- `npm audit` contra GitHub Advisory Database: cero avisos.
- Guía oficial de migración: <https://nextjs.org/docs/app/guides/upgrading/version-15>.
- `npm view next dist-tags`: `latest=16.5.1`, `backport=15.5.29`.
- `engines`: Node `^18.18.0 || ^19.8.0 || >=20.0.0`.
- Peer React: `^18.2.0 || ^19.0.0`.

## 3. Estado final

| Severidad | Inicial | Final |
|---|---:|---:|
| Alta | 1 | **0** |
| Crítica | 1 | **0** |
| Total | 2 | **0** |

No queda vulnerabilidad residual alta ni crítica en `npm audit`.

## 4. Validación

| Elemento | Resultado |
|---|---|
| `npm ci` | correcto con el lock versionado |
| Build de producción | correcto con Next.js 15.5.29; 226 kB First Load JS |
| TypeScript | comprobación de tipos del build correcta |
| Flujos F10.1–F10.6 | 6/6 en Chromium; 0 errores de consola; 0 peticiones fallidas |
| Pruebas Python | 38/38 |
| Contratos API y PostgreSQL | preservados; sin cambios de backend |
| PDF/CSV | preservados; Unicode y gráficos intactos |

## 5. Limitaciones residuales

1. Next 15.5.29 es la rama de mantenimiento/backport, no la `latest` 16.x.
2. No se migró a Next 16; no es necesario para el objetivo de seguridad.
3. `npm audit` no sustituye un análisis formal de seguridad ni una prueba de penetración.
4. No se probó en un entorno expuesto a Internet.
