# R01 — Plan de revisión integral de los seis pilares

| Campo | Valor |
|---|---|
| Estado | Ejecutada; **ACEPTADA** el 2026-12-07 (`docs/ACEPTACION_R01.md`) |
| Fecha | 2026-12-07 |
| Dependencia | F09 ampliada aceptada; F10 aceptada |
| Sucesora | F13 (no puede iniciar sin R01 aceptada) |
| Norma | `docs/PILARES_CALIDAD.md`; Plan Maestro v0.8.0, sección 5.8 |
| Resultado esperado | Matriz consolidada, correcciones mínimas verificadas y acta R01 |

## 1. Objetivo

Verificar transversalmente los seis pilares sobre todo el software desarrollado, identificar incumplimientos, demostrar sus causas, aplicar correcciones mínimas y verificar su resolución antes de iniciar F13.

## 2. Alcance

| Componente | Qué se revisa |
|---|---|
| Núcleo científico, matemático y DSP | Corrección, límites, unidades, fundamentación, trazabilidad, reproducibilidad |
| Laboratorio virtual y señales sintéticas | Aislamiento, reproducibilidad, ausencia de datos reales, cotas |
| AudioSense Edge, adquisición y conectividad | Pérdida, secuenciación, buffer, persistencia, recuperación, adaptadores, solo lectura |
| Firmware, adaptadores, dispositivos y protocolos | Protocolo, integridad, reconexión, límites, autenticación, simuladores |
| Backend, API, PostgreSQL y persistencia | Contratos, validación, concurrencia, transacciones, migraciones, recuperación |
| Plataforma web, visualización, informes y exportaciones | Exactitud, accesibilidad, integridad de exportaciones, procedencia |
| Aplicaciones móviles existentes | Revisión sin modificar su desarrollo suspendido; contratos y seguridad |
| Infraestructura, dependencias, configuración y seguridad | Vulnerabilidades, licencias, secretos, cadena de suministro, despliegue |

## 3. Exclusiones

- No se adquiere hardware ni se ejecutan ensayos físicos, metrológicos o industriales.
- No se inicia F13, F14 ni F15.
- No se modifica el desarrollo móvil suspendido.
- No se alteran criterios científicos para mejorar resultados.
- R01 no sustituye las pruebas de fase ni la validación científica independiente.

## 4. Fases de ejecución

### R01.0 — Preparación y pre-registro

1. Congelar la línea base y el inventario de componentes.
2. Definir la matriz `Pilar → componente → requisito → criterio → prueba → evidencia`.
3. Pre-registrar criterios cuantitativos y métodos de medición.
4. Registrar riesgos, criterios no aplicables y limitaciones conocidas.
5. Confirmar que no se modifica código durante el pre-registro.

### R01.1 — Revisión por pilares

Ejecutar pruebas focalizadas por pilar y componente. Cada hallazgo debe incluir causa demostrada y evidencia. No se aceptan diagnósticos especulativos ni ciclos reiterativos.

### R01.2 — Correcciones mínimas

Aplicar solo correcciones justificadas por un hallazgo demostrado. Cada corrección conserva o mejora las capacidades aceptadas y se acompaña de prueba de regresión focalizada.

### R01.3 — Verificación y cierre

1. Re-ejecutar la prueba afectada y su regresión focalizada.
2. Actualizar la matriz con resultado final y evidencia.
3. Clasificar cada hallazgo.
4. Declarar riesgos residuales no bloqueantes.
5. Emitir acta R01 con decisión de aceptación o bloqueo.

## 5. Criterios de aceptación

R01 se acepta solo si:

1. La matriz cubre todos los componentes del alcance.
2. Cada fila tiene criterio pre-registrado, prueba y evidencia.
3. No subsisten incumplimientos bloqueantes sin corregir y verificar.
4. Las correcciones son mínimas y tienen regresión focalizada.
5. Los hallazgos están clasificados y los riesgos residuales declarados.
6. La biblioteca científica autorizada y la trazabilidad están actualizadas.
7. Las capacidades aceptadas no se degradaron.
8. Las validaciones físicas, metrológicas e industriales pendientes están registradas como tales.

## 6. Clasificación de hallazgos

| Clase | Tratamiento |
|---|---|
| Defecto de implementación | Corrección mínima obligatoria y verificación |
| Limitación científica | Declarar; no ocultar ni convertir en validación |
| Resultado experimental negativo | Conservar; no alterar criterios ni datos |
| Validación física pendiente | Registrar; no bloquea software, no se presenta como hecha |
| Riesgo residual | Documentar impacto, probabilidad y mitigación |
| Criterio no aplicable | Justificar y registrar |

## 7. Evidencias

- Matriz R01 en formato legible por software.
- Resultados de pruebas y métricas pre-registradas.
- Registro de hallazgos, causas y correcciones.
- Diff acotado de correcciones y pruebas de regresión.
- Acta R01 (`docs/ACEPTACION_R01.md`, a crear al ejecutar).
- Evidencias voluminosas en `/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/`.

## 8. Estado actual

R01 está **planificada y no ejecutada**. Esta intervención solo formaliza los pilares y el plan; no revisa el software ni modifica código funcional.

> **Nota de ejecución (R01.0, 2026-12-07).** La ejecución comenzó sobre la referencia verificada
> `3e3ae8eb9b3d079677f035afb0e6e0c13a000172` (rama `main`, árbol limpio). El prerregistro,
> el inventario y los criterios congelados están en `docs/R01_PREREGISTRO.md`; la matriz
> en `docs/R01_MATRIZ.csv`. La nota anterior se conserva como hecho histórico.
>
> **Cierre (R01.3, 2026-12-07).** R01 fue **ACEPTADA** con 69 filas de matriz
> (58 `pass`, 11 `partial`, 0 `fail`), correcciones mínimas verificadas y riesgos residuales
> declarados. El acta es `docs/ACEPTACION_R01.md`; F13 queda habilitada.
> **R01.4** (referencia `db1e880`) resolvió los siete hallazgos focalizados y mantuvo
> la aceptación; la matriz y el acta se actualizaron sin ocultar riesgos pendientes.
