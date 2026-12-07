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

- Backend: `app/industrial/` (dominio, fixtures, repositorio SQLAlchemy, dashboard, comparación, informes, exportación, plano) y `app/routers/industrial.py` bajo `/v3/platform`.
- Núcleo científico reutilizado: `app.core.dsp`, `spectral`, `signatures`, `app.lab` y contratos F09. No se duplica lógica DSP.
- Frontend: Next.js/React/Recharts con estilos Tailwind; componentes en `frontend/app/components/industrial/`.
- Almacenamiento: PostgreSQL para catálogo, lecturas, informes y posiciones; SQLite solo en pruebas; exportaciones y evidencias voluminosas en `/Volumes/ADATA-1TB/audiosense/f10/`.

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
| Pruebas focalizadas | 38/38 |
| Comprobaciones de subfases | 6/6 evidencias |
| Persistencia PostgreSQL | 8/8 comprobaciones |
| Build y flujos de navegador | Next 15.5.29; 6/6 flujos; 0 errores |
| Fidelidad PDF/CSV | 23/23 comprobaciones |
| Seguridad de dependencias | 0 altas y 0 críticas (npm audit) |
| PDF Unicode | Noto Sans/Math (SIL OFL 1.1); 0,6–1,2 MB |
| Comprobaciones integrales | 23/23 |
| Dashboard p50/p95 | 1,608 / 1,786 ms |
| Histórico p50/p95 | 6,998 / 7,705 ms |
| Informe p50/p95 | 3,992 / 4,230 ms |
| CSV / PDF p50 | 0,040 / 3,108 ms |
| Plano p50/p95 | 1,703 / 1,782 ms |
| CSV / PDF del informe | 2.452 / 612.819 bytes |

Los tiempos son de software en memoria y no representan latencia de red ni de un despliegue industrial.

## 5. Evidencia

- `docs/evidence/f10/f10_1_dashboard.json` … `f10_6_plan.json`.
- `docs/evidence/f10/f10_validation.json`: flujo integrado, métricas y límites.
- `docs/evidence/f10/f10_frontend_build.json`: build y seis flujos en navegador.
- `docs/evidence/f10/f10_security.json`: auditoría de dependencias.
- `docs/evidence/f10/f10_pdf_fidelity.json`: fidelidad PDF/CSV y Unicode.
- `docs/evidence/f10/f10_manifest.json`: SHA-256 de cada evidencia y commits.
- `/Volumes/ADATA-1TB/audiosense/f10/`: resultados, manifiestos y exportaciones.
- Reproducción: `.venv/bin/python scripts/f10_validate.py --wave N` y `--final`.

## 6. Limitaciones

1. Datos sintéticos de laboratorio; no son mediciones de campo.
2. Sensores simulados sin calibración metrológica; sin validación instrumental.
3. Las alarmas y comparaciones no son diagnóstico ni predicción.
4. PostgreSQL local; sin despliegue distribuido, multiusuario ni alta disponibilidad.
5. Build de producción y seis flujos verificados en Chromium headless; sin auditor axe/WAVE ni prueba en Safari/Firefox/móvil.
6. El PDF usa Noto Sans/Math (SIL OFL 1.1), gráficos vectoriales de una señal por activo y no está firmado digitalmente.
7. La latencia medida no incluye red ni hardware.
8. Next 15.5.29 es rama de mantenimiento/backport; no se migró a Next 16 porque no era necesario para eliminar las vulnerabilidades.

## 7. Fuera de alcance

No se inicia F11, F12, F13, F14 ni F15. F06/F07/F14 permanecen como línea de investigación independiente, sin entrenamientos ni modificaciones.
