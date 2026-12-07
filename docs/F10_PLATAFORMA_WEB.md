# F10 — Plataforma web industrial

| Campo | Valor |
|---|---|
| Estado | Completada; aceptación integral en `docs/ACEPTACION_F10.md` |
| Fecha | 2026-12-07 |
| Línea base | `9d87e29` |
| Dependencias | F08 y F09 aceptadas |
| Evidencia | `docs/evidence/f10/f10_validation.json`, `/Volumes/ADATA-1TB/audiosense/f10/` |

## 1. Subfases

| Subfase | Alcance | Aceptación | Pruebas acumuladas |
|---|---|---|---|
| F10.1 | Dashboard, activos, KPIs, salud, alarmas, señal y espectro | `docs/ACEPTACION_F10.1.md` | 7 |
| F10.2 | Históricos filtrables, paginados y deterministas | `docs/ACEPTACION_F10.2.md` | 12 |
| F10.3 | Comparación de firmas, señales, bandas e indicadores | `docs/ACEPTACION_F10.3.md` | 20 |
| F10.4 | Informes técnicos reproducibles | `docs/ACEPTACION_F10.4.md` | 25 |
| F10.5 | Exportación CSV y PDF fiel | `docs/ACEPTACION_F10.5.md` | 29 |
| F10.6 | Plano industrial 2D accesible | `docs/ACEPTACION_F10.6.md` | 33 |
| Integral | Flujo completo, contratos y aislamiento | `docs/ACEPTACION_F10.md` | 36 |

## 2. Arquitectura

- Backend: `app/industrial/` (dominio, fixtures, repositorio SQLite, dashboard, comparación, informes, exportación, plano) y `app/routers/industrial.py` bajo `/v3/platform`.
- Núcleo científico reutilizado: `app.core.dsp`, `spectral`, `signatures`, `app.lab` y contratos F09. No se duplica lógica DSP.
- Frontend: Next.js/React/Recharts con estilos Tailwind; componentes en `frontend/app/components/industrial/`.
- Almacenamiento: SQLite local para catálogo, lecturas, informes y posiciones; exportaciones y evidencias voluminosas en `/Volumes/ADATA-1TB/audiosense/f10/`.

## 3. Contratos verificados

1. Procedencia `real/synthetic/unknown` explícita; el conjunto actual es 100 % sintético.
2. Unidades declaradas por indicador; dBFS no se presenta como SPL.
3. Alarmas `measurement_change` con `is_diagnosis=false`.
4. Consultas históricas con filtros validados, paginación y `result_sha256`.
5. Comparaciones con IC95, Welch, `d` de Cohen y suficiencia muestral.
6. Informes con SHA-256 canónico, evidencia, versiones, limitaciones y fuentes.
7. Exportación CSV/PDF determinista y fiel al informe.
8. Plano SVG propio con teclado, puntero, estados y alternativa textual.
9. Aislamiento: `app/industrial` no importa FastAPI, SQLAlchemy, Docker ni `app.reference`.
10. Sin hardware, Docker, Colima, datasets nuevos ni dependencias entre repositorios.

## 4. Métricas finales

| Elemento | Valor |
|---|---|
| Activos / sensores / lecturas | 4 / 8 / 144 |
| Alarmas activas | 11 |
| Pruebas focalizadas | 36/36 |
| Comprobaciones de subfases | 6/6 evidencias |
| Comprobaciones integrales | 14/14 |
| Dashboard p50/p95 | 0,348 / 0,385 ms |
| Histórico p50/p95 | 6,592 / 6,972 ms |
| Informe p50/p95 | 2,212 / 2,315 ms |
| CSV / PDF p50 | 0,035 / 0,183 ms |
| Plano p50/p95 | 0,360 / 0,374 ms |
| CSV / PDF del informe | 1.892 / 2.740 bytes |

Los tiempos son de software en memoria y no representan latencia de red ni de un despliegue industrial.

## 5. Evidencia

- `docs/evidence/f10/f10_1_dashboard.json` … `f10_6_plan.json`.
- `docs/evidence/f10/f10_validation.json`: flujo integrado, métricas y límites.
- `docs/evidence/f10/f10_manifest.json`: SHA-256 de cada evidencia y commits.
- `/Volumes/ADATA-1TB/audiosense/f10/`: resultados, manifiestos y exportaciones.
- Reproducción: `.venv/bin/python scripts/f10_validate.py --wave N` y `--final`.

## 6. Limitaciones

1. Datos sintéticos de laboratorio; no son mediciones de campo.
2. Sensores simulados sin calibración metrológica; sin validación instrumental.
3. Las alarmas y comparaciones no son diagnóstico ni predicción.
4. SQLite local; sin despliegue distribuido ni multiusuario.
5. Sin compilador TypeScript instalado ni auditor automatizado de accesibilidad; la interfaz se valida por contratos y revisión estática.
6. El PDF usa Helvetica estándar y texto ASCII, sin gráficos ni firma digital.
7. La latencia medida no incluye red ni hardware.

## 7. Fuera de alcance

No se inicia F11, F12, F13, F14 ni F15. F06/F07/F14 permanecen como línea de investigación independiente, sin entrenamientos ni modificaciones.
