# Acta de aceptación formal — F10

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación integral de F10 |
| Fecha | 2026-12-07 |
| Línea base verificada | `f0fbf76` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.4.2 |
| Evidencia | `docs/evidence/f10/`, `docs/F10_VERIFICACION_CONSOLIDACION.md`, `/Volumes/ADATA-1TB/audiosense/f10/` |
| Pruebas | **38/38** focalizadas (37 de plataforma + 1 de PostgreSQL) |
| Decisión | **Aceptada técnica y científicamente en alcance software** |
| Modalidad | Datos sintéticos; sin hardware, Docker ni validación instrumental |

## 1. Alcance aceptado

Se acepta F10 — Plataforma web industrial: dashboard, históricos, comparación de firmas, informes técnicos, exportación CSV/PDF y plano 2D, con alarmas deterministas, trazabilidad, unidades y procedencia explícitas.

## 2. Subfases aceptadas

| Subfase | Acta | Resultado |
|---|---|---|
| F10.1 Dashboard | `docs/ACEPTACION_F10.1.md` | 7/7 pruebas; 12/12 comprobaciones |
| F10.2 Históricos | `docs/ACEPTACION_F10.2.md` | 12/12; 10/10 comprobaciones |
| F10.3 Análisis | `docs/ACEPTACION_F10.3.md` | 20/20; 13/13 comprobaciones |
| F10.4 Informes | `docs/ACEPTACION_F10.4.md` | 25/25; 15/15 comprobaciones |
| F10.5 Exportación | `docs/ACEPTACION_F10.5.md` | 29/29; 13/13 comprobaciones, PDF con gráficos verificado después |
| F10.6 Plano 2D | `docs/ACEPTACION_F10.6.md` | 33/33; 14/14 comprobaciones |
| Integral | Este acto | 38/38; 23/23 comprobaciones |

No se aceptó ninguna subfase con comprobaciones fallidas. F10.3 se aceptó antes de implementar F10.4.

## 3. Verificación integral

| Elemento | Resultado |
|---|---|
| Flujo dashboard → histórico → señal → comparación → informe → CSV/PDF → plano | completo y coherente |
| Identificadores y SHA-256 | señal, lectura, informe y exportaciones consistentes |
| Histórico determinista | `result_sha256` reproducible |
| Comparación | IC95, Welch, `d` de Cohen y suficiencia; sin diagnóstico |
| Informe | SHA-256 canónico; 24 lecturas y digest de evidencia |
| Exportación | CSV/PDF deterministas; PDF 1.4 con xref válido |
| Plano | 4 activos, 2 zonas, movimiento validado, teclado y alternativa textual |
| Aislamiento | `app/industrial` sin FastAPI, SQLAlchemy, Docker ni `app.reference` |
| Dependencias | Sin CAD, sin hardware, sin datasets nuevos, sin repositorios externos |
| Alarmas | 11 activas; todas `measurement_change`, `is_diagnosis=false` |
| Procedencia | 144/144 lecturas `synthetic`; 0 reales; 0 desconocidas |
| Unidades | dBFS declarado como no SPL; calibración física pendiente |

## 4. Fundamento científico

- Intervalo de confianza: Student (1908), NIST/SEMATECH.
- Comparación de medias: Welch (1947).
- Tamaño de efecto: Cohen (1988).
- Percentiles y métodos DSP: NIST/SEMATECH, Smith, Harris, Welch (1967).
- Edge: RFC 5905, RFC 3550, RFC 9110, ARIES, CRC32 y FIPS 180-4.
- Trazabilidad completa en `docs/scientific/TRACEABILITY.md`; validación numérica en `docs/scientific/VALIDATION_REPORT.md`.

Las fuentes son externas e independientes; no se usan documentos generados por agentes como autoridad. Las publicaciones no redistribuibles se registran solo como ficha y referencia.

## 5. Limitaciones declaradas

1. Datos y sensores sintéticos; no son mediciones de campo ni SPL calibrado.
2. Sin validación instrumental, industrial ni de campo.
3. Las comparaciones y alarmas son descriptivas; no son diagnóstico, pronóstico ni probabilidad de fallo.
4. PostgreSQL local; sin despliegue distribuido, multiusuario ni alta disponibilidad.
5. Build y seis flujos verificados en Chromium headless; sin auditor axe/WAVE ni prueba en otros navegadores.
6. `next@14.2.35` mantiene una vulnerabilidad crítica de paquete; la corrección requiere Next 16.5.1 (migración mayor no autorizada). Impacto efectivo limitado a DoS/caché en despliegues expuestos.
7. PDF con fuentes Noto Sans/Math embebidas, gráficos vectoriales de señal y sin firma digital.
7. Los tiempos medidos no incluyen red ni hardware.

## 6. Ratificación posterior

La verificación del 2026-12-07 corrigió cinco limitaciones: el frontend no compilado, el uso indebido de SQLite en runtime, el PDF sin señal fuente ni evidencia explícita, la falta de Unicode en el PDF y la vulnerabilidad alta de PostCSS. Se instalaron las dependencias declaradas, se generó el build de producción, se verificaron los seis flujos en Chromium headless, se migró el adaptador de persistencia a PostgreSQL y se añadieron al PDF evidencia, forma de onda y espectro por activo.

| Verificación | Resultado |
|---|---|
| Build de producción | correcto, Next.js 14.2.35 |
| Flujos en navegador | 6/6, 0 errores de consola, 0 peticiones fallidas |
| PostgreSQL | 8/8 comprobaciones; persistencia tras reapertura |
| Fidelidad PDF/CSV | 23/23 comprobaciones; 4 páginas, PDF Unicode de 0,6–1,2 MB |
| Pruebas | 38/38 |
| Comprobaciones finales | 23/23 |
| Seguridad de dependencias | 1 alta resuelta; 1 crítica residual documentada |
| PDF Unicode | tildes, `µ`, `±`, `≤`, `≈`, `Δ` y unidades verificadas |

Se **ratifica la aceptación de F10**. Las limitaciones residuales se registran en la sección 5, `docs/F10_SEGURIDAD_DEPENDENCIAS.md`, `docs/F10_PDF_UNICODE.md` y `docs/F10_VERIFICACION_CONSOLIDACION.md`.

## 7. Decisiones

F10 cumple los criterios de las secciones 4.1 y 5.2 del Plan Maestro para alcance software: subfases completas, contratos estables, evidencia reproducible, trazabilidad científica y ausencia de pérdida o invención de datos.

Se declara **F10 aceptada**. Esto habilita F11, F12 y F13 según el grafo de dependencias. **No se inicia F11 ni ninguna fase posterior en este acto.** F06/F07/F14 permanecen como línea de investigación independiente y no se modifican.
