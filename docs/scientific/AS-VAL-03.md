# AS-VAL-03 · Diseño experimental y criterios cuantitativos de aceptación

| Campo | Estado |
|---|---|
| Tipo | Protocolo experimental maestro, candidato a congelamiento |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución experimental |
| Fecha de diseño | 2026-12-13 |
| SHA base de Git | `98e2b0f6dd004b23da1b13841fc07b43832c7a15` |
| Ejecución experimental | Ninguna en esta fase |
| Cambios de código funcional | Ninguno |
| Descargas de bancos | Ninguna |
| Commit, push o AS-VAL-04 | No autorizados |

## 1. Recuperación y estado de partida

La inspección focalizada encontró el árbol de trabajo limpio, `HEAD` igual a `origin/main` en `98e2b0f6dd004b23da1b13841fc07b43832c7a15`, y **ningún artefacto previo de AS-VAL-03**. No hubo cambios locales que preservar ni actividades completadas que repetir. AS-VAL-01, AS-VAL-01.3 y AS-VAL-02 se usan como referencias consolidadas. Por tanto, los diez entregables de AS-VAL-03 quedaron pendientes y se completan aquí como diseño documental, sin reiniciar fases anteriores ni reconstruir documentación ya consolidada.

Este documento no declara resultados, no ejecuta campañas, no modifica código y no sustituye AS-VAL-01, AS-VAL-02 ni las validaciones ya aceptadas. Su función es fijar qué se medirá, contra qué oráculo, con qué tolerancia, con qué repeticiones y con qué regla de dictamen antes de abrir cualquier prueba.

## 2. Objetivo y límites de la alegación

El objetivo es diseñar la validación de las 103 capacidades inventariadas en AS-VAL-02, separando cuatro planos: identidad matemática, equivalencia entre implementaciones independientes, integración real de la cadena y rendimiento del entorno anonimizado EXP-01.

Límites obligatorios:

- Los resultados futuros corresponderán exclusivamente a EXP-01, al SHA evaluado y a las condiciones declaradas. No serán garantías universales.
- `dBFS` es una magnitud digital relativa a escala completa. No se convierte en `dB SPL`, `Leq` ni presión absoluta sin sensibilidad, ganancia, escala del ADC, respuesta frecuencial, calibración y trazabilidad. D27 queda fuera de alcance.
- La presencia de una norma en la biblioteca no acredita conformidad cláusula por cláusula ni clase instrumental. AS-VAL-02 ya fijó ese límite.
- No se declara utilidad industrial de un detector, diagnóstico o pronóstico sin margen de error, coste de error y población definidos.
- No se autoriza AS-VAL-04.

## 3. Autoridad, claves y jerarquía de tolerancias

Rigen las claves de aceptación de AS-VAL-02: **X** identidad discreta; **N** error numérico en float64 `≤10⁻⁹ + 10⁻⁶·|referencia|`; **V** contraste de presentación contra el valor fuente redondeado; **F** criterios de detección; **L** latencias; **B** bloqueo sin conclusión. Se conserva además la excepción **P21 ≤10⁻⁸ absoluto** de AS-VAL-01.3 para el mismo oráculo.

Jerarquía de aplicación, sin elegir después de ver resultados:

1. Clave X/N/V/F/L/B de AS-VAL-02.
2. Excepción P21 de AS-VAL-01.3.
3. Criterios F09.8 ya validados cuando la condición coincida; si son más estrictos, se conservan además.
4. Criterios resueltos en [`AS-VAL-03.2`](AS-VAL-03.2.md): frecuencia `≤fs/(2N_fft)` para tono aislado noiseless con argmax; nivel `0,05 dB` solo en RMS temporal noiseless con `|δ|≤0,0114`; retardo `≤1 muestra` y deriva `≤1 ppm`.
5. Si un aspecto requiere una tolerancia física T que no existe, se declara **indeterminado**. No se inventa un umbral.

Cada resultado se clasifica como **cumple**, **incumple**, **indeterminado** o **fuera de alcance**. El primer caso divergente se conserva con su evidencia mínima y el alcance afectado; no se promedia con éxitos ni se repite hasta obtener el resultado deseado.

## 4. Secuencia y compuertas

| Compuerta | Contenido | Entrada | Salida |
|---|---|---|---|
| G0 | Validación estática documental, matemática, física, dimensional, algorítmica, normativa y de código | SHA de software y protocolos aprobados | Hallazgos clasificados; código sin modificar |
| G1 | Validación dinámica con herramientas independientes | G0 cerrada; herramientas y versiones fijadas | Equivalencia numérica o divergencia conservada |
| G2 | Comparación simultánea con entradas idénticas y sincronizadas | G1 cerrada; emisor y relojes verificados | Identidad de bytes y validez de alineación |
| G3 | Validación integral PostgreSQL/FastAPI/Next.js/Chromium | G2 cerrada; entorno real disponible | Cadena extremo a extremo conciliada |
| G4 | Rendimiento EXP-01 | G3 cerrada; presupuestos congelados | H01–H10 con dictamen acotado |
| G5 | Custodia, integridad, trazabilidad y publicación | Evidencias de G0–G4 | Manifiesto, hashes y revisión de privacidad |

Ninguna compuerta posterior sustituye a una anterior. Un fallo obligatorio detiene la secuencia; no se compensa con éxitos de otra ruta. Una ruta inexistente no se reemplaza por un simulador para declarar aceptación integral.

## 5. Cobertura de los 103 registros

La cobertura fila a fila está en [`AS-VAL-03_COVERAGE.csv`](AS-VAL-03_COVERAGE.csv), generada desde [`AS-VAL-02.csv`](AS-VAL-02.csv) sin alterar sus estados ni su aplicabilidad. La columna `entregable` usa los códigos de la tabla de la sección 7.

| Bloque | Registros | Modo principal | Casos |
|---|---:|---|---|
| A · Adquisición y archivo | 11 | Integral, dinámico, laboratorio | CASO-01 a CASO-04 |
| E · Borde, captura y sincronización | 21 | Documental, dinámico condicionado, integral | CASO-05 a CASO-10 |
| D · DSP y descripción | 27 | Estático + dinámico; D27 fuera de alcance | CASO-11 a CASO-17, CASO-28 |
| M · Medición, aprendizaje y evaluación | 13 | Estadístico; M13 fuera de alcance | CASO-18 a CASO-20, CASO-29 |
| P · Persistencia y entrega | 21 | Integral; P20 fuera de alcance | CASO-21 a CASO-25, CASO-30 |
| H · Rendimiento EXP-01 | 10 | Rendimiento condicionado a presupuesto | CASO-26 y CASO-27 |

Resumen de disposición: **76** registros con diseño completo, **24** condicionados (9 a hardware o protocolo real, 1 a modelo virtual, 2 a fuente de datos, 2 a Android, 10 a presupuesto o carga de EXP-01) y **3** fuera de alcance documentado (D27 presión absoluta/SPL, M13 diagnóstico/pronóstico, P20 paridad iOS). “Diseño completo” significa que el protocolo está especificado, no que la capacidad esté aceptada. Ningún registro se omite en silencio.

## 6. Catálogo de casos

[`AS-VAL-03_CASES.csv`](AS-VAL-03_CASES.csv) contiene 30 casos y cubre cada uno de los 103 IDs exactamente una vez. Cada fila declara necesidad industrial, hipótesis, entrada, condiciones iniciales, resultado esperado, tolerancia, justificación de la tolerancia, repeticiones, criterio de aceptación, modo, dependencia y `aserciones_por_id`. Las cinco filas heterogéneas (CASO-07, 11, 13, 16 y 21) tienen aserción individual; ninguna conformidad agregada puede ocultar un incumplimiento individual.

Política de repeticiones:

- Casos deterministas: una ejecución y un oráculo independiente. Solo se repite si aparece no determinismo.
- Casos estocásticos: tamaño fijado por precisión del IC o potencia antes de abrir la prueba. Las 1000 réplicas históricas con semilla 42 se conservan como referencia de reproducibilidad, no como prueba de suficiencia.
- Rendimiento: tres repeticiones por escalón, según AS-VAL-01; 8 h solo tras un nominal apto.
- Integral: una ejecución confirmatoria; no se repite para obtener un resultado favorable.
- Fuera de alcance: no se ejecuta ni se simula un sustituto.

## 7. Entregables

| N.º | Entregable | Archivo |
|---:|---|---|
| 1 | Protocolo maestro y cobertura de 103 registros | este documento y `AS-VAL-03_COVERAGE.csv` |
| 2 | Catálogo de casos | `AS-VAL-03_CASES.csv` |
| 3 | Validación estática matemática, física, dimensional, algorítmica, normativa y de código | [`AS-VAL-03_STATIC.md`](AS-VAL-03_STATIC.md) |
| 4 | Validación dinámica con herramientas independientes | [`AS-VAL-03_DYNAMIC.md`](AS-VAL-03_DYNAMIC.md) |
| 5 | Selección documental y registro del banco primario F06 | [`AS-VAL-03_CORPORA.md`](AS-VAL-03_CORPORA.md) |
| 6 | Metodología estadística y validación de F06 | [`AS-VAL-03_STATISTICS.md`](AS-VAL-03_STATISTICS.md) |
| 7 | Comparación simultánea en tiempo real | [`AS-VAL-03_SIMULTANEOUS.md`](AS-VAL-03_SIMULTANEOUS.md) |
| 8 | Validación integral PostgreSQL/FastAPI/Next.js/Chromium | [`AS-VAL-03_INTEGRAL.md`](AS-VAL-03_INTEGRAL.md) |
| 9 | Rendimiento computacional EXP-01 | [`AS-VAL-03_PERFORMANCE.md`](AS-VAL-03_PERFORMANCE.md) |
| 10 | Custodia, integridad, trazabilidad y reproducibilidad | [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md) |

La resolución de los pendientes, la matriz definitiva de tolerancias, los presupuestos EXP-01, la selección del banco F06 y el mapa G0–G5 están en [`AS-VAL-03.2.md`](AS-VAL-03.2.md).

## 8. Independencia y no sustitución

- El oráculo dinámico se ejecuta fuera de la cadena AudioSense y no comparte rutinas, resultados ni cachés con ella.
- SciPy no es oráculo único ni autoridad científica; se admite solo como contraste secundario.
- Prohibidos SQLite, motores sustitutivos, `TestClient`, render estático, mocks de infraestructura y cualquier simulador como evidencia integral.
- Prohibido alinear la comparación por el resultado que se pretende verificar.
- Prohibido reutilizar bancos, particiones, derivados o cachés de desarrollo, entrenamiento, selección, calibración o evaluación previa.
- La validación digital no se extrapola a metrología física.

## 9. Congelación y control de cambios

La aprobación expresa congela el conjunto de protocolos y tolerancias. El registro de congelación incluirá: versión, SHA-256 de cada archivo, fecha UTC, responsable, alcance aprobado, excepciones y claves habilitadas.

Después de la congelación:

- Toda modificación exige nueva versión, justificación y nueva aprobación.
- No se cambia una tolerancia después de observar resultados.
- No se añade un caso confirmatorio después de ver el test.
- Las correcciones especulativas y los ciclos reiterativos de diagnóstico están prohibidos.
- Una ampliación de alcance detiene la fase hasta autorización expresa.

## 10. Evidencia y custodia

Toda observación se vincula a un manifiesto con caso, repetición, entrada, SHA-256, herramienta y versión, entorno EXP-01, hora UTC, resultado y dictamen. La custodia, el tratamiento de divergencias, la privacidad y la reproducibilidad se detallan en [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md).

## 11. Aprobación requerida

- [x] Revisión de los diez entregables y del catálogo de 30 casos.
- [x] Revisión de AS-VAL-03.2 y de la selección del banco F06.
- [x] Aceptación de la jerarquía de tolerancias y de las propuestas pendientes de congelación.
- [x] Confirmación de los presupuestos y cuotas de EXP-01 como requisitos experimentales.
- [ ] Confirmación de la disponibilidad real de hardware, PostgreSQL, FastAPI, Next.js y Chromium.
- [ ] Dictamen de custodia y elegibilidad documental de bancos; admisión de F06 pendiente.
- [ ] SHA de software y versiones de herramientas de la campaña.
- [ ] Registro de responsables y conflicto de interés.
- [x] Aprobación expresa de congelación.

## 12. Estado de salida

AS-VAL-03 queda **congelada en versión 1.0 por aprobación expresa del 2026-12-13**, con las condiciones de admisión experimental pendientes. No hay resultados experimentales ni aceptación de capacidades. La congelación no admite el banco F06 ni confirma disponibilidad de hardware. El registro de hashes y excepciones está en [`AS-VAL-03_FREEZE.md`](AS-VAL-03_FREEZE.md). No se realizó descarga ni modificación de código funcional durante el diseño.
