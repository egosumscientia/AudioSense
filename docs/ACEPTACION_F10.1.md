# Acta de aceptación — F10.1 Dashboard industrial

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `010f93d` |
| Dependencia | F09 aceptada (`docs/ACEPTACION_F09.md`) |
| Evidencia | `docs/evidence/f10/f10_1_dashboard.json` |
| Pruebas | 7/7 focalizadas |
| Decisión | **Aceptada en alcance software** |

## Criterios verificados

| Criterio del Plan Maestro | Resultado |
|---|---|
| Estado operativo de activos | 4 activos con estado agregado `online/degraded/offline` |
| KPIs | 4 activos, 144 lecturas, 11 alarmas activas, procedencia agregada |
| Salud de adquisición | Derivada de F09; invariante de pérdida declarada |
| Indicadores acústicos | 15 indicadores con unidad y descripción |
| Visualización de señal y espectro | Reconstrucción verificada por SHA-256, ventana Hann |
| Alarmas deterministas | `measurement_change`, `is_diagnosis=false` |
| Procedencia | 100 % `synthetic`; política de datos explícita |
| Unidades | dBFS declarado como no SPL; calibración pendiente |
| Interfaz | Panel industrial con tarjetas, alarmas y navegación accesible |
| Aislamiento | Sin dependencia de F06/F07/F14; sin hardware ni Docker |

## Limitaciones

Datos y sensores sintéticos; sin calibración ni validación instrumental. Las alarmas no son diagnóstico. La interfaz se valida por contratos y revisión estática al no disponer de compilador TypeScript instalado sin descargas nuevas.

## Decisión

F10.1 cumple los criterios específicos de la sección 4.1 del Plan Maestro y habilita F10.2. Se declara **aceptada**.
