# F10 — Seguridad de dependencias frontend

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `f0fbf76` |
| Evidencia | `docs/evidence/f10/f10_security.json`, `f10_frontend_build.json` |
| Comando | `npm audit --json` |
| Resultado | 1 alta resuelta; 1 crítica residual documentada |

## 1. Estado inicial

`npm audit` reportó 2 vulnerabilidades: 1 alta y 1 crítica.

### 1.1 Alta — PostCSS

| GHSA | Título | Vector |
|---|---|---|
| GHSA-qx2v-qp2m-jg93 | XSS por `</style>` no escapado al serializar CSS | CVSS 6.1 |
| GHSA-6g55-p6wh-862q | Lectura arbitraria de archivos vía `sourceMappingURL` | CVSS 7.5 |
| GHSA-fxqj-rqcc-2cmp | Corrección incompleta del anterior | Sin CVSS |
| GHSA-r28c-9q8g-f849 | Path traversal en carga de source maps | CVSS 7.5 |

Dependencia afectada: `next@14.0.0` anidaba `postcss@8.4.31` (rango vulnerable `<=8.5.22`).

### 1.2 Crítica — Next.js

`next@14.0.0` acumulaba 27 avisos, entre ellos:

| GHSA | Título | CVSS |
|---|---|---|
| GHSA-f82v-jwr5-mffw | Authorization Bypass en Middleware | 9.1 |
| GHSA-p293-qw3h-jr36 | RCE no autenticado en servidores Windows | 9.0 |
| GHSA-c4j6-fc7j-m34r | SSRF con upgrades WebSocket | 8.6 |
| GHSA-9g9p-9gw9-jx7f | DoS en Image Optimizer | 5.9 |
| GHSA-h25m-26qc-wcjf | DoS por deserialización HTTP/RSC | 7.5 |
| GHSA-2xp9-vwfh-vxw4 | RCE en Image Optimization con AVIF | Sin CVSS |
| GHSA-2464-fhr4-w9xw | RCE en Image Optimization con SVG | Sin CVSS |
| GHSA-955p-x3mx-jcvp | Divulgación de endpoints Server Function | Sin CVSS |

El listado completo está en `f10_security.json`.

## 2. Actualizaciones aplicadas

| Acción | Resultado |
|---|---|
| `next` 14.0.0 → 14.2.35 | Última versión 14.x; sin migración mayor |
| Override `postcss` 8.5.34 | Resuelve también el `postcss@8.4.31` anidado de Next |
| `npm audit fix --force` | **No utilizado** |
| Migración mayor a Next 16 | **No realizada**; requiere autorización |

## 3. Estado final

| Severidad | Inicial | Final |
|---|---:|---:|
| Alta | 1 | **0** |
| Crítica | 1 | **1** |

La crítica residual es `next@14.2.35`; `npm audit` indica que la corrección disponible es `next@16.5.1` (`isSemVerMajor=true`). No se aplica por la prohibición expresa de migraciones mayores sin autorización.

## 4. Impacto efectivo

La aplicación usa App Router con una página estática, componentes cliente y `fetch` al backend. **No usa**:

- `next/image` ni el optimizador de imágenes.
- Middleware, `rewrites` ni servidor personalizado.
- Server Actions.
- Enrutado i18n.
- Upgrades WebSocket.

Por ello, los avisos de RCE del optimizador de imágenes, bypass de middleware/i18n y Server Actions no son alcanzables en esta configuración. Persisten vectores de **DoS/cache poisoning** si el servidor Next se expone a una red no confiable. El despliegue previsto es local, sin exposición pública; el riesgo residual se limita a disponibilidad y caché en un autoalojamiento expuesto.

## 5. Verificación

| Elemento | Resultado |
|---|---|
| Build de producción | correcto con Next.js 14.2.35 |
| Flujos afectados | 6/6 en Chromium; 0 errores de consola; 0 peticiones fallidas |
| Pruebas Python | 38/38 |
| `npm audit` final | 0 altas, 1 crítica residual documentada |

## 6. Limitaciones residuales

1. `next@14.2.35` sigue marcado crítico por avisos corregidos solo en Next 16.
2. No se probó el frontend en un entorno expuesto a Internet.
3. `npm audit` no sustituye un análisis formal de seguridad ni una prueba de penetración.
4. No se actualizaron dependencias fuera del alcance ni se usó `--force`.
