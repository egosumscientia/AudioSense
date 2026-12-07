# Acta de aceptación — F10.5 Exportación

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `ce4384e` |
| Dependencia | F10.2 y F10.4 aceptadas |
| Evidencia | `docs/evidence/f10/f10_5_export.json` |
| Pruebas | 29/29 acumuladas; verificación posterior 37/37 |
| Decisión | **Aceptada en alcance software** |

## Criterios verificados

| Criterio del Plan Maestro | Resultado |
|---|---|
| CSV conserva unidades | Unidad y descripción por métrica |
| CSV conserva procedencia | `synthetic` por fila y declaración global |
| CSV conserva configuración | Activos, condiciones, métricas, sensores y versiones |
| Fidelidad de datos | Medias idénticas con tolerancia 1e-12 |
| PDF reproduce el informe | Título, métricas, comparaciones, alarmas, limitaciones y fuentes |
| Determinismo | CSV y PDF idénticos en dos exportaciones |
| Integridad | SHA-256 de ambos ficheros registrado |
| Descarga | `Content-Disposition: attachment` y tipos MIME correctos |
| Sin dependencias nuevas | PDF generado con biblioteca estándar |

## Limitaciones

PDF con Helvetica estándar, texto ASCII y gráficos vectoriales de señal; sin firma digital. Los datos son sintéticos. La integridad se declara mediante SHA-256. La verificación posterior de fidelidad está en `docs/evidence/f10/f10_pdf_fidelity.json`.

## Decisión

F10.5 cumple los criterios de la sección 4.1 y habilita F10.6. Se declara **aceptada**.
