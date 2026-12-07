# Acta de aceptación — F10.6 Plano industrial 2D

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `75877b5` |
| Dependencia | F10.1 y F10.2 aceptadas |
| Evidencia | `docs/evidence/f10/f10_6_plan.json` |
| Pruebas | 33/33 acumuladas |
| Decisión | **Aceptada en alcance software** |

## Criterios verificados

| Criterio del Plan Maestro | Resultado |
|---|---|
| Implementación propia | SVG y React propios; sin CAD |
| Ubicación | Posición por activo y dos zonas |
| Movimiento | Puntero y flechas; persistido y validado |
| Selección | Clic, Enter y Espacio |
| Estados de activos | online/degraded/offline con texto y color |
| Navegación a activos | Histórico con activo precargado |
| Accesibilidad por teclado | Flechas, Enter, Espacio, Escape; foco visible |
| Alternativa textual | Tabla equivalente con histórico |
| Sin código externo copiado | Sin dependencias CAD ni librerías de plano |
| Límites | Movimiento fuera del lienzo rechazado |

## Limitaciones

Plano sintético de dos zonas, sin zoom ni capas, persistencia PostgreSQL local y auditoría de accesibilidad estática. No reproduce una planta real.

## Decisión

F10.6 cumple los criterios de la sección 4.1 y completa las subfases funcionales de F10. Se declara **aceptada** y habilita la aceptación integral F10.
