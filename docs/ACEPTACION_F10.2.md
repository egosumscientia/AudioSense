# Acta de aceptación — F10.2 Históricos

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `f9ced49` |
| Dependencia | F10.1 aceptada |
| Evidencia | `docs/evidence/f10/f10_2_histories.json` |
| Pruebas | 12/12 acumuladas |
| Decisión | **Aceptada en alcance software** |

## Criterios verificados

| Criterio del Plan Maestro | Resultado |
|---|---|
| Consulta por activo | 36 lecturas por activo |
| Consulta por sensor | Validada y filtrada |
| Intervalo temporal | 24 lecturas en ventana de 4 h |
| Procedencia | Filtro `real/synthetic/unknown`; 100 % sintético |
| Paginación | 2 páginas, tamaño 4, total y navegación |
| Validación de filtros | Errores 400/422 y 404 demostrados |
| Resultados deterministas | SHA-256 idéntico en consultas repetidas |
| Visualización de tendencias | Gráfica por indicador y tabla con unidades |
| Trazabilidad | Semilla, SHA-256 de señal, condición y procedencia por lectura |

## Limitaciones

Histórico sintético de 34 horas. La aceptación original usó SQLite; la verificación posterior migró el runtime a PostgreSQL. Sin validación de campo. La paginación no usa cursor, por lo que inserciones concurrentes podrían alterar páginas futuras; no aplica al conjunto estático actual.

## Decisión

F10.2 cumple los criterios de la sección 4.1 y habilita F10.3. Se declara **aceptada**.
