# Seis pilares permanentes de calidad — makeAutomatic / AudioSense

| Campo | Valor |
|---|---|
| Estado | Norma interna vigente y obligatoria |
| Fecha | 2026-12-07 |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0, secciones 5.7–5.8 |
| Revisión integral | `docs/REVISION_INTEGRAL_R01.md` |
| Alcance | Todo el ciclo de vida de AudioSense, desde el diseño hasta la operación comercial |

## 1. Principio

Los seis pilares son transversales, permanentes y no negociables. Se aplican a todo componente, fase, adaptador, documento, dependencia y operación. Ninguna fase puede aceptarse con incumplimientos bloqueantes de los pilares aplicables. Toda limitación, criterio no aplicable o riesgo residual se documenta y justifica.

## 2. Pilares y requisitos verificables

### I. Corrección técnica y funcional

Integridad, exactitud funcional, robustez, cumplimiento de requisitos y tratamiento correcto de condiciones normales, excepcionales y límites operativos.

Requisitos mínimos:

- Pruebas de contrato, límites, entradas inválidas, errores de transporte, desconexión, concurrencia y recuperación.
- Sin pérdida silenciosa de datos ni resultados no finitos no declarados.
- Diferenciación explícita entre datos reales, sintéticos, desconocidos e inferidos.
- Regresión focalizada de las capacidades aceptadas.

### II. Eficiencia computacional

Optimización de CPU, memoria, almacenamiento, comunicaciones, consumo energético y costos operativos.

Requisitos mínimos:

- Umbrales cuantitativos pre-registrados por fase: latencia (percentiles), memoria, tamaño de datos, rendimiento y recursos de red.
- Medición reproducible y declaración del entorno.
- Sin optimizaciones especulativas que degraden corrección o trazabilidad.
- Cotas de buffer, tamaño de mensaje, registros y tiempo de espera.

### III. Calidad arquitectónica

Rendimiento, mantenibilidad, modularidad, reutilización, extensibilidad, interoperabilidad, desacoplamiento y escalabilidad.

Requisitos mínimos:

- Núcleo independiente de framework web y base de datos.
- Adaptadores sustituibles en los bordes; registro extensible sin ramas por fabricante.
- Contratos estables o versionados con migración documentada.
- Pruebas de aislamiento e interoperabilidad.
- Sin duplicación del motor DSP ni de la infraestructura F09.0.

### IV. Validación científica integral

Fundamentación física, matemática, numérica, estadística y de ingeniería; exactitud de los métodos, reproducibilidad, trazabilidad científica y validación independiente.

Requisitos mínimos:

- Uso obligatorio de la biblioteca autorizada en `docs/scientific/`.
- Fuente externa específica por ecuación, algoritmo, estimador, método, hipótesis y decisión de modelado.
- Validación numérica independiente: solución analítica, valor publicado o implementación externa; nunca el mismo código evaluado.
- Fila en `docs/scientific/TRACEABILITY.md` y declaración de lo no validado.
- Prohibido inventar referencias, ecuaciones o resultados; prohibido incorporar literatura no autorizada sin autorización expresa.
- Ante insuficiencia documental: detener la tarea afectada y solicitar ampliación de la biblioteca.

### V. Integridad, persistencia y gestión de datos

Atomicidad, consistencia, concurrencia, integridad referencial, auditoría, migraciones, retención, respaldo y recuperación de información.

Requisitos mínimos:

- Registro con integridad verificable (CRC32/SHA-256 o equivalente) y recuperación de cola corrupta sin ocultar pérdida.
- Idempotencia y deduplicación por identificador estable.
- Concurrencia segura y orden por flujo.
- Migraciones no destructivas o con respaldo y reversión verificados.
- Retención y borrado documentados; datos voluminosos fuera del repositorio.
- Procedimiento de respaldo y restauración probado antes de la aceptación aplicable.

### VI. Seguridad integral y resiliencia

Ciberseguridad, protección de infraestructuras, dispositivos y comunicaciones, autenticación, autorización, mínimo privilegio, gestión de secretos, aislamiento, gestión de vulnerabilidades, seguridad de dependencias, cadena de suministro de software, resistencia ante amenazas y recuperación ante incidentes.

Requisitos mínimos:

- Modelo de amenazas y superficie de ataque por componente.
- Autenticación y autorización cuando exista acceso remoto; mínimo privilegio.
- Cifrado en tránsito para comunicaciones no confiables; gestión de secretos fuera del repositorio.
- Operaciones industriales estrictamente de solo lectura; prohibición de escrituras y actuación.
- Auditoría de dependencias y vulnerabilidades; licencias y cadena de suministro registradas.
- Aislamiento de laboratorio y límites de recursos.
- Procedimiento de recuperación ante incidentes y fallos.
- F15 consolida y verifica la seguridad incorporada; no es su primera implementación.

## 3. Aplicabilidad y bloqueo

1. Cada fase declara qué pilares aplican, con requisitos, criterios, pruebas, evidencia y resultado.
2. Un criterio no aplicable requiere justificación documentada; no se omite en silencio.
3. Un incumplimiento bloqueante impide la aceptación hasta su corrección y verificación.
4. Los riesgos residuales no bloqueantes se registran con impacto, probabilidad y mitigación.
5. No se confunden defectos de implementación con limitaciones científicas, resultados negativos o validaciones físicas pendientes.
6. No se alteran criterios científicos para obtener resultados favorables.

## 4. Matriz de verificación

Cada fila de la matriz debe contener:

```text
Pilar → componente → requisito → criterio cuantitativo o verificable
      → prueba → evidencia → resultado → deficiencia → corrección
```

Campos obligatorios:

| Campo | Contenido |
|---|---|
| `pillar` | I–VI |
| `component` | Ruta, módulo, fase o documento |
| `requirement` | Requisito verificable |
| `criterion` | Umbral o condición de aceptación pre-registrada |
| `test` | Identificador de prueba o procedimiento |
| `evidence` | Ruta de evidencia reproducible |
| `result` | `pass`, `fail`, `partial`, `not_applicable` |
| `deficiency` | Descripción y causa demostrada, si aplica |
| `correction` | Cambio mínimo y verificación, si aplica |
| `classification` | Implementación, limitación científica, resultado negativo o validación física pendiente |

## 5. Etapa R01

La revisión integral R01 es independiente y obligatoria. Se ejecuta después de aceptar F09 ampliada y antes de iniciar F13. Evalúa todo el software y produce la matriz consolidada, las correcciones mínimas y la verificación de su resolución. Su plan está en `docs/REVISION_INTEGRAL_R01.md`.

R01 no se ejecuta en la intervención que formaliza esta norma. Las oleadas F09 en curso se preservan y no se alteran por esta formalización.

> **Ejecución posterior.** R01 se ejecutó sobre `3e3ae8e` y fue **ACEPTADA** el 2026-12-07
> (`docs/ACEPTACION_R01.md`), con 69 filas de matriz y riesgos residuales declarados.
