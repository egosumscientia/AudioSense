# Acta de aceptación — F10.3 Análisis comparativo

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `e309299` |
| Dependencia | F10.2 aceptada |
| Evidencia | `docs/evidence/f10/f10_3_analysis.json` |
| Pruebas | 20/20 acumuladas |
| Decisión | **Aceptada en alcance software** |

## Criterios verificados

| Criterio del Plan Maestro | Resultado |
|---|---|
| Comparación entre activos, periodos y condiciones | Activos y condiciones con filtros explícitos |
| Comparación de señales, espectros, bandas e indicadores | 5 bandas, espectros superpuestos y formas de onda |
| Base explícita | Activo/condición/sensor y periodo declarados |
| Incertidumbre | IC95 de medias y de la diferencia |
| Suficiencia muestral | Criterio n≥3 y semiancho relativo ≤0,20 |
| Sin conclusiones sin muestra | n=2 declarado insuficiente |
| Fundamento externo | Student 1908; Welch 1947; Cohen 1988; NIST/SEMATECH |
| Validación numérica independiente | Contraste analítico y con SciPy; 13/13 comprobaciones |
| No diagnóstico | `is_diagnosis=false`; resultado `heuristic_estimate` |

## Limitaciones

Datos sintéticos, independencia no garantizada entre ventanas, sin corrección por comparaciones múltiples, sin validación instrumental. Los resultados son descriptivos y no causales.

## Decisión

F10.3 cumple los criterios de la sección 4.1 y habilita F10.4. Se declara **aceptada**.
