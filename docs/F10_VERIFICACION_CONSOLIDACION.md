# F10 — Verificación y consolidación posterior a la aceptación

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `f0fbf76` |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.4.2 |
| Evidencia | `docs/evidence/f10/f10_frontend_build.json`, `f10_persistence.json`, `f10_security.json`, `f10_pdf_fidelity.json`, `f10_validation.json` |
| Resultado | **F10 ratificada** en alcance software |

## 1. Hallazgos y correcciones

| Hallazgo | Causa demostrada | Corrección |
|---|---|---|
| Frontend no compilado ni ejecutado | `node_modules` y lock de frontend ausentes; el `package-lock.json` raíz solo cubría Tailwind | `npm install` con las dependencias declaradas, build de producción y verificación en Chromium |
| Persistencia SQLite sustituía a PostgreSQL | El repositorio F10 usaba `sqlite3` aunque el Plan exige PostgreSQL | Adaptador SQLAlchemy con PostgreSQL en runtime; SQLite solo en pruebas y modo offline explícito |
| PDF sin señal fuente ni evidencia explícita | El generador solo emitía tablas de texto | Se añadieron evidencia, señales representativas, forma de onda y espectro vectoriales |
| Lock de frontend ausente | `.gitignore` excluía `frontend/package-lock.json` | Se generó y versionó el lock para builds reproducibles |
| Dependencias vulnerables | `next@14.0.0` y `postcss@8.4.31` anidado | Next 14.2.35 y override PostCSS 8.5.34 |
| PDF sin Unicode | Helvetica estándar y normalización ASCII | Fuentes Noto Sans/Math embebidas y ToUnicode |

No se reabrieron funcionalidades ya verificadas ni se cambió el DSP, F06/F07/F14 o los contratos de datos.

## 2. Frontend

- Gestor: npm 11.21.3; manifiesto `frontend/package.json`; lock `frontend/package-lock.json`.
- Instalación: 142 paquetes.
- Build: `npm run build` con Next.js 14.2.35; ruta `/`; 206 kB de First Load JS.
- Verificación en Chromium headless (Playwright), 1440 × 1000:
  - F10.1 dashboard: 4 activos y 2 SVG de señal/espectro.
  - F10.2 históricos: 25 filas y paginación.
  - F10.3 comparación: conclusión y bandas.
  - F10.4 informes: SHA-256 reproducible.
  - F10.5 exportación: descarga CSV y PDF.
  - F10.6 plano: movimiento por teclado y región `aria-live`.
- 0 errores de consola y 0 peticiones fallidas.
- `npm audit` final: 0 altas y 1 crítica residual en Next 14.2.35; detalle en `docs/F10_SEGURIDAD_DEPENDENCIAS.md`.
- Capturas en `/Volumes/ADATA-1TB/audiosense/f10/verification/`.

## 3. Persistencia PostgreSQL

- Base local `aiaudiosense`, rol `audiouser`, sin Docker ni Colima.
- Tablas `f10_assets`, `f10_sensors`, `f10_readings`, `f10_reports`.
- Verificación: 8/8 comprobaciones; 144 lecturas; consulta determinista; informe idempotente; posición e informe persisten tras reabrir la conexión.
- Prueba focalizada: `tests/test_f10_postgres.py` (1/1).
- SQLite se conserva únicamente para pruebas y para `AUDIOSENSE_F10_DB` explícito.

## 4. Fidelidad PDF

- Contraste con el informe canónico: SHA-256, digest de evidencia, 24 señales, unidades, valores medios, procedencia, comparaciones, limitaciones y fuentes.
- 23/23 comprobaciones; PDF Unicode de 4 páginas; 1.239.160 bytes con matemáticas y 613.253 bytes solo texto; CSV de 2.506 bytes.
- Se añadieron gráficos porque F10.4 exige enlazar la señal fuente y el PDF previo no la representaba.
- Se embebieron Noto Sans y Noto Sans Math (SIL OFL 1.1) para conservar tildes, `µ`, `±`, `≤`, `≈`, `Δ` y unidades; detalle en `docs/F10_PDF_UNICODE.md`.
- Los gráficos son vectoriales, deterministas y no introducen nuevas ecuaciones ni estimadores.

## 5. Pruebas y rendimiento

| Elemento | Resultado |
|---|---|
| Pruebas focalizadas | 38/38 (37 plataforma + 1 PostgreSQL) |
| Comprobaciones finales | 23/23 |
| Dashboard p95 | 1,755 ms |
| Histórico p95 | 7,870 ms |
| Informe p95 | 4,281 ms |
| PDF p95 | 3,240 ms |

Los tiempos son de software local y no incluyen red ni hardware.

## 6. Limitaciones residuales

1. Datos y sensores sintéticos; sin calibración ni validación instrumental.
2. PostgreSQL local; sin alta disponibilidad, replicación ni pruebas de carga.
3. Navegador verificado solo en Chromium headless; sin Safari, Firefox, móvil ni auditor axe/WAVE.
4. `npm audit` mantiene 1 vulnerabilidad crítica en Next 14.2.35; la corrección disponible es Next 16.5.1 (migración mayor no autorizada). El impacto efectivo se limita a DoS/caché en despliegues expuestos. La vulnerabilidad alta de PostCSS quedó resuelta.
5. PDF con Helvetica estándar y texto ASCII; sin firma digital.
6. Las alarmas y comparaciones siguen siendo descriptivas, no diagnóstico.

## 7. Ratificación

Las correcciones preservan contratos, datos, unidades, procedencia y trazabilidad científica. Las 23 comprobaciones finales y las 38 pruebas focalizadas confirman que F10 mantiene los criterios de aceptación y mejora la verificabilidad. Se **ratifica la aceptación de F10** en alcance software.

No se inicia F11 ni F12. F06/F07/F14 permanecen intactas.

## 8. Procedimiento local mínimo

```bash
# Backend (PostgreSQL local ya configurado)
cd backend
DATABASE_URL='postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense' \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend
cd frontend
npm install
NEXT_PUBLIC_API_URL='http://localhost:8000' npm run build
npm run start -- -H 127.0.0.1 -p 3000
```

- Interfaz: `http://localhost:3000` (si el puerto está ocupado, use `-p 3100`).
- API: `http://localhost:8000`, salud en `/v3/platform/health`.
- En la verificación se usó el puerto libre `59679` porque `3000` y `3100` estaban ocupados por servicios locales.

## 9. Reproducción de la evidencia

```bash
cd backend
.venv/bin/python scripts/f10_validate.py --final
.venv/bin/python scripts/f10_persistence_check.py
.venv/bin/python scripts/f10_pdf_fidelity.py
# Seguridad: revisar docs/evidence/f10/f10_security.json y npm audit
F10_TEST_POSTGRES_URL='postgresql+psycopg://audiouser:audiopwd@localhost:5432/aiaudiosense' \
  .venv/bin/python -m pytest tests/test_f10_platform.py tests/test_f10_postgres.py -q
```
