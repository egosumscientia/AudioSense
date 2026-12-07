# Plan Maestro AudioSense Industrial

| Campo | Valor |
|---|---|
| Versión | 0.8.0 (F09 ampliada aceptada; R01 aceptada; F13 aceptada con alcance limitado; F15 aceptada en software con riesgos residuales; F13.5/F14 no iniciadas) |
| Fecha | 2026-12-07 |
| Línea base | `3e3ae8e` (rama `main`; referencia verificada por R01.0) |
| Estado | Documento rector vigente |
| Alcance | AudioSense Industrial, todas las fases C01–C03 y F04–F15, exclusivamente software |
| Autoridad | Este documento prevalece sobre planes parciales; los cambios requieren control de versiones |

> **Adenda prevalente — desarrollo exclusivamente software.** Todo el desarrollo actual es de software. No se dispone de sensores físicos ni de maquinaria de ensayo; ninguna fase puede exigirlos como condición de ejecución o aceptación. Las limitaciones de validación física se registran y comunican, pero no bloquean el desarrollo.

> **Adenda F09 ampliada (v0.6.0).** F09 se reabre como infraestructura abierta, extensible y verificable de adquisición industrial multisensor, independiente de fabricantes. La implementación y el acta originales se preservan sin cambios como **F09.0**. La ampliación se ejecuta en las subfases F09.1–F09.8 de la sección 3.5. El desarrollo móvil queda **suspendido**: F11 Android se preserva como aceptada y F12 iOS como aplazada, sin modificar sus aplicaciones ni instalar Xcode. F10 se mantiene como interfaz operativa principal. Completar aplicaciones móviles deja de ser obligatorio para la línea comercial. F13 queda condicionada a la aceptación de F09 ampliada. F06/F07/F14 se preservan como línea de investigación y no bloquean la línea comercial.

> **Adenda de calidad (v0.7.0).** Se incorporan seis pilares permanentes y no negociables: corrección técnica y funcional; eficiencia computacional; calidad arquitectónica; validación científica integral; integridad, persistencia y gestión de datos; y seguridad integral y resiliencia. Son transversales desde el diseño hasta la operación comercial. Ninguna fase puede aceptarse con incumplimientos bloqueantes de los pilares aplicables. Se formaliza **R01 — Revisión integral de pilares**, etapa independiente y obligatoria posterior a la aceptación de F09 ampliada y anterior a F13. R01 evaluará todo el software, incluidos núcleo, laboratorio, Edge, firmware, adaptadores, backend, PostgreSQL, plataforma web, aplicaciones móviles existentes e infraestructura. F15 consolida y verifica la seguridad incorporada durante el desarrollo; no es su primera implementación. La revisión no se ejecuta en esta intervención.

---

## 1. Visión

AudioSense Industrial será una plataforma modular de **inteligencia acústica y vibratoria** para la adquisición, el procesamiento, la detección de anomalías, el diagnóstico y la predicción de fallos en maquinaria industrial, sustentada en evidencia verificable.

Principios rectores:

1. **Evidencia antes que afirmación.** Ninguna capacidad diagnóstica o predictiva se declara disponible sin validación científica documentada.
2. **Separación de magnitudes y resultados.** Se distinguen datos reales, datos sintéticos, mediciones físicas, inferencias de modelos y predicciones.
3. **Núcleo independiente.** El procesamiento acústico y vibratorio no depende del framework web, de la base de datos ni de la interfaz.
4. **Monolito modular.** Se conserva una arquitectura de monolito modular mientras sea técnicamente suficiente; no se introducen microservicios sin justificación medida.
5. **Autonomía del producto.** AudioSense no depende de otros repositorios ni incorpora referencias, identificadores, paquetes o rutas de otros productos.
6. **Trazabilidad.** Cada dato, modelo, resultado e informe conserva su procedencia, versión y condiciones de obtención.
7. **Implementación propia.** Los componentes de interfaz y visualización industrial se desarrollan dentro de AudioSense, sin copiar código externo ni incorporar motores CAD innecesarios.
8. **Desarrollo exclusivamente software.** En la etapa actual no existen sensores físicos ni banco de ensayo. El producto se desarrolla y valida con simulaciones, señales sintéticas, grabaciones industriales públicas y conjuntos de datos reproducibles.
9. **Jerarquía de validación.** Se distinguen expresamente la validación algorítmica, la validación con grabaciones reales y la validación física instrumental; ninguna se presenta como si fuera otra.
10. **Seis pilares permanentes.** Corrección técnica y funcional; eficiencia computacional; calidad arquitectónica; validación científica integral; integridad, persistencia y gestión de datos; y seguridad integral y resiliencia. Son obligatorios y transversales; su cumplimiento se verifica antes de aceptar cualquier fase (sección 5.7).

### 1.1 Alcance inicial

- Adquisición multisensor de audio, vibración, variables operativas y eventos en entorno industrial, con fuentes simuladas y adaptadores desacoplados e independientes de fabricante (F09 ampliada).
- Procesamiento DSP, extracción de características y firmas acústicas.
- Detección de anomalías y diagnóstico por familias de maquinaria, condicionados a validación.
- Plataforma web industrial F10 como interfaz operativa principal. Aplicaciones nativas F11 Android (aceptada) y F12 iOS (aplazada), preservadas y sin desarrollo activo.
- Operación Edge con fuentes simuladas y preparación para hardware futuro.
- Validación algorítmica independiente; ensayos instrumentales e industriales quedan pendientes.
- Pronóstico de degradación solo con evidencia longitudinal suficiente.

### 1.2 Metodología de validación

| Nivel | Qué demuestra | Evidencia | Estado actual |
|---|---|---|---|
| Validación algorítmica | Correctitud del software y de los estimadores con verdad conocida | Señales sintéticas, datos reproducibles, pruebas focalizadas | Disponible |
| Validación con grabaciones reales | Comportamiento con señales industriales no sintéticas | Grabaciones públicas y conjuntos reproducibles con procedencia | Disponible sin verdad instrumental |
| Validación física instrumental | Correspondencia con magnitudes calibradas y maquinaria real | Sensores calibrados, banco de ensayo, protocolo de campo | Pendiente; no bloqueante |

La validación algorítmica no sustituye a la validación física. Las afirmaciones del producto deben indicar el nivel de validación alcanzado.

### 1.3 Dos líneas complementarias

AudioSense se organiza en dos líneas que comparten núcleo DSP, datos gobernados y trazabilidad, pero tienen criterios de aceptación distintos:

| Línea | Alcance | Estado |
|---|---|---|
| **Tecnológica y comercial** | Adquisición multisensor F09 ampliada, DSP, instrumentación, laboratorio virtual, monitorización, históricos, comparación de firmas, **alarmas deterministas configurables** y plataforma web. Aplicaciones móviles preservadas pero suspendidas | Desarrollo independiente de F06/F07/F14; aceptación por fase técnica; F10 es la interfaz operativa principal |
| **Investigación científica permanente** | F06 detección inteligente, F07 diagnóstico por familia, F14 pronóstico de degradación | Línea de I+D de makeAutomatic; F06 **no aceptada**; sin bloquear la línea comercial |

La línea comercial no presenta alarmas deterministas como diagnóstico. Una alarma determinista indica un **cambio medible** respecto a un umbral configurable; no identifica causa, fallo ni gravedad. Las capacidades de detección/diagnóstico/pronóstico solo se anuncian si la línea científica las acepta con evidencia suficiente.

La línea permanente de investigación se documenta en `docs/F06_LINEA_INVESTIGACION.md`; conserva resultados negativos, datasets, modelos, referencias y evidencias sin reentrenamientos.

### 1.4 Fuera del alcance inicial

- Análisis estructural y ambiental avanzados (reservados como extensión futura, sección 6).
- Funcionalidades comerciales no sustentadas por evidencia.
- Motores CAD o dependencias de visualización externas.
- Cualquier integración con productos de terceros no aprobada formalmente.

---

## 2. Arquitectura

### 2.1 Vista general

```text
Sensores (audio, vibración, otros)
        |
        v
[Adquisición multisensor] -> [Edge: buffer, sincronización, salud]
        |                              |
        v                              v
[Núcleo DSP independiente]      [Backend / API]
        |                              |
        v                              v
[Extracción de características]  [PostgreSQL + almacenamiento de señales]
        |                              |
        v                              v
[Modelos especializados]  <---->  [Plataforma web industrial]
        |                              |
        v                              v
[Inferencia / diagnóstico / pronóstico]  [Android nativo] [iOS nativo]
```

### 2.2 Componentes

| Componente | Responsabilidad | Restricción |
|---|---|---|
| Adquisición multisensor | Simuladores e interfaces para audio, vibración y señales auxiliares; metadatos de sensor, canal y calibración | Soporte extensible sin hardware obligatorio; no mezclar canales ni unidades sin declararlo |
| Núcleo DSP independiente | Filtrado, niveles, espectros, estimadores y validación de magnitudes y límites | Sin dependencia de framework web, base de datos o interfaz |
| Extracción de características | Features de ventana, bandas, firmas y estadísticos | Unidades y ventanas documentadas; sin features fabricadas |
| Modelos especializados (investigación) | Detección inteligente, diagnóstico por familia y pronóstico | Línea científica; registro versionado; sin afirmaciones fuera de validación |
| Alarmas deterministas (comercial) | Comparación configurable de magnitudes/features medidas contra umbrales | Resultado `measurement_change`; nunca diagnóstico ni probabilidad de fallo |
| Backend / API | Contratos, orquestación, validación de entrada, autorización | Actúa como adaptador del núcleo, no como sede de la lógica DSP |
| PostgreSQL | Persistencia de mediciones, activos, eventos, modelos y trazabilidad | Procedencia explícita por registro |
| Almacenamiento de señales | Señales crudas y procesadas de volumen industrial | Fuera del repositorio; referencias y manifiestos versionados |
| Edge | Fuentes simuladas, buffering, sincronización horaria, operación degradada y adaptadores para dispositivos futuros | Sin pérdida silenciosa de datos; sin hardware obligatorio |
| Plataforma web industrial | Dashboard, históricos, reportes, informes, exportación y plano 2D | Contratos estables y accesibilidad |
| Aplicaciones nativas | Android e iOS para operación y consulta | Paridad funcional con los flujos aprobados |
| Laboratorio aislado | Simulación, generación sintética y herramientas de desarrollo | Solo datos sintéticos; nunca altera producción |

### 2.3 Invariantes arquitectónicas

1. **Núcleo autónomo.** Los módulos de DSP, características, heurísticas, inferencia y entrenamiento deben importarse y probarse sin framework web ni base de datos.
2. **Adaptadores en los bordes.** La API, la persistencia y la lectura de archivos son adaptadores sustituibles.
3. **Procedencia explícita.** Todo registro declara `real`, `synthetic` o `unknown`; los resultados declaran `heuristic_estimate`, `model_estimate` o `prediction`. Las predicciones no se almacenan como mediciones.
4. **Datos fuera del repositorio.** No se incorporan volúmenes industriales al repositorio; se usan manifiestos, huellas y referencias controladas.
5. **Laboratorio aislado.** Las operaciones experimentales requieren habilitación explícita y solo pueden borrar o modificar datos sintéticos.
6. **Compatibilidad contractual.** Los endpoints válidos y los contratos de interfaz se conservan o se versionan con migración documentada.
7. **Sin dependencias entre repositorios.** Todo el código necesario para AudioSense reside y se versiona en su propio repositorio.
8. **Hardware opcional.** El soporte para micrófonos, acelerómetros, transductores externos y dispositivos Edge es extensible y desacoplado; ninguna dependencia de hardware es obligatoria para desarrollar, probar o aceptar una fase.
9. **Realidad de validación declarada.** Donde no exista validación física instrumental, la interfaz, la API y la documentación deben indicarlo sin ambigüedad.
10. **Independencia de la línea comercial.** F10, F13 y F15 no dependen de la aceptación de F06, F07 o F14; las alarmas deterministas y la monitorización son funcionalidades técnicas, no diagnósticos.
11. **Línea científica permanente.** F06, F07 y F14 conservan criterios científicos, evidencia y resultados negativos; su falta de aceptación no bloquea la línea comercial ni autoriza a presentar sus resultados como validados.
12. **Calidad verificable.** Los seis pilares de la sección 5.7 se aplican desde el diseño. Ninguna fase se acepta con incumplimientos bloqueantes; toda limitación o riesgo residual se documenta y justifica. R01 verifica transversalmente el software antes de F13.

### 2.4 Mapa con la línea base actual

| Elemento actual | Rol en el plan |
|---|---|
| `backend/app/core/` | Núcleo independiente: DSP, features, heurísticas, inferencia, entrenamiento, puertos y procedencia |
| `backend/app/adapters/` | Implementaciones de infraestructura, incluida la fuente SQL de mediciones |
| `backend/app/routers/` | Adaptadores de API; conservan los endpoints válidos |
| `backend/app/lab/` | Simulación, generación sintética y guardas de laboratorio |
| `measurements.source` | Distinción `real` / `synthetic` / `unknown` |
| `result_type` | Distinción entre estimación heurística, estimación de modelo y futura predicción |

---

## 3. Roadmap y dependencias

### 3.1 Estados

- **Completado técnico:** implementación y pruebas focalizadas verificadas; falta aceptación formal.
- **Planificado:** alcance definido, sin implementación iniciada.
- **Aceptado:** evidencia revisada y acta de aceptación registrada.

C01–C03 están **aceptados formalmente** (`docs/ACEPTACION_C01_C03.md`), F04 está **aceptada** (`docs/ACEPTACION_F04.md`) y F05 está **aceptada** (`docs/ACEPTACION_F05.md`). F06 está **completado técnicamente**, pero sus criterios pre-registrados de detección no se cumplen y **no se declara aceptada**. F06.1 completó la investigación de causas y la alternativa tiempo-frecuencia. F06.2 amplió el banco con MIMII DUE/MIMII DG y preparó un protocolo confirmatorio con conjuntos reservados; su alcance de datos fue aceptado (`docs/ACEPTACION_F06.2.md`). F06.3 desarrolló y congeló un detector personalizado y ejecutó una única confirmación en MIMII DG: **0/5 familias cumplen los criterios**, por lo que F06 sigue no aceptada (`docs/F06.3_DETECCION_PERSONALIZADA.md`). F06.4 ejecutó una única comparación con el autoencoder oficial DCASE 2022: **0/4 familias cumplen** y no supera a F06.3 (`docs/F06.4_EVALUACION_AUTOENCODER_DCASE.md`). F08 está **aceptada** (`docs/ACEPTACION_F08.md`). La implementación y el acta originales de F09 se preservan como **F09.0 aceptada** (`docs/ACEPTACION_F09.0.md`); F09 se reabrió y amplió como infraestructura multisensor abierta (F09.1–F09.8, sección 3.5) y **F09 ampliada está aceptada en alcance software** (`docs/ACEPTACION_F09_AMPLIADA.md`). F10 se ejecuta por subfases: **F10 aceptada** (`docs/ACEPTACION_F10.md`), con sus seis subfases aceptadas, y se mantiene como interfaz operativa principal. **F11 está aceptada** en alcance software (`docs/ACEPTACION_F11.md`) y se preserva sin modificación. **F12 no está aceptada** y queda aplazada: el entorno carece de Xcode y SDK de simulador iOS (`docs/F12_IOS.md`). El desarrollo móvil está suspendido y su finalización no bloquea la línea comercial. F13 queda condicionada a F09 ampliada, F10 y **R01** (revisión integral de pilares); F14–F15 permanecen planificadas. La línea científica F06/F07/F14 no bloquea la línea comercial.

### 3.2 Fases

| ID | Fase | Objetivo | Depende de |
|---|---|---|---|
| C01 | Saneamiento científico | Corregir magnitudes, unidades, estimadores y validaciones; eliminar afirmaciones sin respaldo | — |
| C02 | Desacoplamiento del núcleo | Separar DSP, features, detección e inferencia; entrenamiento independiente de la fuente | C01 técnicamente completado |
| C03 | Aislamiento del laboratorio | Separar simulación y herramientas; impedir afectación de datos de producción | C02 técnicamente completado |
| F04 | Banco de señales industriales reales y sintéticas | Dataset gobernado, trazable y reproducible para desarrollo y validación | C03 aceptado formalmente |
| F05 | Procesamiento DSP avanzado | Filtrado, espectros, demodulación, características robustas y validación de magnitudes | F04 aceptado |
| F06 | Firmas acústicas y detección de anomalías | Firmas por condición y detección con métricas calibradas | F05 aceptado |
| F06.1 | Investigación de causas y alternativa tiempo-frecuencia | Diagnóstico agrupado, representación T-F y protocolo confirmatorio | F06 no aceptada |
| F06.2 | Ampliación del banco experimental independiente | Datos MIMII DUE/DG, integridad, independencia y particiones reservadas | F06.1 completado |
| F06.3 | Detección personalizada y validación independiente | Referencias normales del activo, configuración congelada y confirmación única | F06.2 aceptada en datos |
| F06.4 | Evaluación acotada del autoencoder DCASE | Baseline oficial DCASE 2022, una ejecución y comparación con F06.3 | F06.3 completado |
| F07 | Diagnóstico por familias de maquinaria | Clasificación de fallos por familia, solo con validación independiente | F06 aceptado (línea científica) |
| F08 | Laboratorio virtual e interfaces de adquisición | Simulación, modelos de sensor y diseño de interfaces para hardware futuro | F05 aceptado (línea comercial) |
| F09 | AudioSense Edge ampliado (F09.0–F09.8) | F09.0 preservada; F09.1–F09.8: inventario, registro multisensor, firmware de referencia, MQTT/TCP, Modbus/OPC UA, USB Audio/DAQ, sincronización y validación integral | F08 aceptado; F09.0 aceptada |
| F10 | Plataforma web industrial | Dashboard, históricos, reportes, informes, exportación, comparación de firmas, alarmas deterministas y plano 2D; interfaz operativa principal | **F10 aceptada**; integra F09.0 y F09 ampliada |
| R01 | Revisión integral de los seis pilares | Evaluación transversal de núcleo, laboratorio, Edge, firmware, adaptadores, backend, persistencia, web, móviles existentes e infraestructura; matriz requisito-prueba-evidencia, correcciones mínimas y verificación | **F09 ampliada aceptada**; obligatoria antes de F13 |
| F11 | Aplicación Android nativa (preservada) | Operación y consulta con pruebas software; adquisición física cuando existan dispositivos | F10 aceptado; **desarrollo suspendido** |
| F12 | Aplicación iOS nativa (aplazada) | Operación y consulta con pruebas software; adquisición física cuando existan dispositivos | F10 aceptado; **desarrollo suspendido; no bloquea** |
| F13 | Validación algorítmica independiente (comercial) | Validación del software con conjuntos retenidos y grabaciones reales; ensayos instrumentales e industriales pendientes | **F09 ampliada aceptada**, F10 aceptada y **R01 aceptada** |
| F14 | Pronóstico de degradación (investigación) | Capacidad predictiva condicionada a evidencia longitudinal suficiente, sin afirmar validación física inexistente | F13 completado y datos longitudinales suficientes |
| F15 | Seguridad y preparación comercial del software | Endurecimiento, recuperación, privacidad y preparación de despliegue; sin afirmar validación física | F13 aceptado; integra F11/F12 cuando estén disponibles, sin exigir su finalización |

### 3.3 Grafo de dependencias

```text
LINEA COMERCIAL
C01 -> C02 -> C03 -> F04 -> F05
F05 -> F08 -> F09.0 -> F09 ampliada (F09.1..F09.8)
F08 + F09 -> F10
F10 -> F11 (preservada) ; F10 -> F12 (aplazada)
F09 ampliada + F10 -> R01 (revision integral de pilares)
R01 -> F13
F13 -> F15  (integra F11/F12 cuando existan; no las exige)

LINEA DE INVESTIGACION (no bloquea la comercial)
F05 -> F06 -> F07
F13 + evidencia longitudinal -> F14
```

Reglas de secuencia:

1. La aceptación formal de C01–C03 habilita F04.
2. La secuencia vigente es F04 → F05 → F08 → F09; no hay paralelismo F05/F08. F08 requiere F05 aceptada y F09 requiere F08 aceptada.
3. F10 no inicia desarrollo funcional sin contratos estables de F08 y F09; **no requiere F06 ni F07**.
4. F11 y F12 quedan suspendidas. F11 se preserva aceptada; F12 aplazada. Ninguna de las dos se modifica ni bloquea la línea comercial.
5. F13 requiere **F09 ampliada aceptada**, F10 aceptada y **R01 aceptada**, además de un protocolo de validación algorítmica independiente; **no requiere F07 ni las aplicaciones móviles**. Los ensayos instrumentales e industriales quedan pendientes.
6. F14 es línea de investigación: requiere F13 completado y datos longitudinales suficientes; **no es requisito de F15**.
7. F15 requiere F13; no requiere F14 ni la finalización de F11/F12. La seguridad y preparación comercial no dependen de la aceptación científica de F06/F07/F14.
8. F06/F07/F14 conservan sus criterios y evidencias; su avance o aceptación no bloquea F10, F13 ni F15.
9. F15 integra F11/F12 cuando estén disponibles; no sustituye validaciones científicas pendientes ni puede afirmar validación física inexistente.
10. Ninguna fase se bloquea por ausencia de sensores, banco de ensayo, maquinaria o aplicaciones móviles. La falta de validación física se registra como limitación, no como impedimento de ejecución o aceptación.

### 3.4 Hitos verificables

Cada fase se cierra con un **acto de aceptación** que registra: alcance entregado, evidencia, métricas, pruebas, riesgos residuales y decisión. No se fijan cronogramas arbitrarios; los hitos se definen por condiciones verificables.

---

## 3.5 Descomposición de F09 ampliada

F09 se reabre como infraestructura de adquisición industrial multisensor, abierta, extensible y verificable, independiente de fabricantes. F09.0 conserva la implementación y aceptación originales sin modificación.

| ID | Subfase | Objetivo | Evidencia de cierre |
|---|---|---|---|
| F09.0 | Preservación | Implementación y acta F09 originales | `docs/ACEPTACION_F09.0.md`; código `app/edge/` intacto |
| F09.1 | Inventario industrial | Familias, modelos representativos, interfaces, protocolos y niveles C0–C5, legible por software | `docs/industrial/inventory.json`, esquema y validador |
| F09.2 | Arquitectura e ingesta | Registro, descubrimiento, configuración, contratos de señal/variable/evento, ingesta multisensor y adaptadores extensibles | `app/acquisition/`, pruebas focalizadas |
| F09.3 | Microcontroladores | Firmware de referencia ESP32 (I²S/ADC), protocolo de bloques, simulador e interoperabilidad | `firmware/esp32/`, núcleo de protocolo compilado y probado |
| F09.4 | Comunicaciones distribuidas | Adaptadores MQTT y TCP/IP con seguridad, límites, reconexión, flujo e idempotencia | adaptadores y pruebas con servicios locales |
| F09.5 | Automatización industrial | Modbus TCP/RTU y OPC UA de solo lectura; rutas documentadas para buses de campo | adaptadores, servidores simulados y auditoría de no escritura |
| F09.6 | Instrumentación acústica y DAQ | USB Audio, descriptores UAC y arquitectura de adaptadores acústicos/vibratorios/DAQ | adaptador, fuente virtual y pruebas de señal |
| F09.7 | Sincronización multisensor | Alineación temporal, remuestreo, correlación con variables, incertidumbre, deriva y pérdida | métodos contrastados numéricamente con referencias independientes |
| F09.8 | Seguridad e interoperabilidad | Validación integral, criterios cuantitativos pre-registrados, matriz de compatibilidad e integración F10 | evidencia consolidada y acta de aceptación |

Reglas de F09 ampliada:

1. No se duplica el motor DSP ni se sustituye la infraestructura F09.0; se reutilizan `BlockEnvelope`, `AcquisitionSource`, buffer, persistencia y recuperación.
2. Ninguna compatibilidad se declara sin evidencia. Los niveles C2/C3 solo se asignan tras implementación o validación demostrada; C4/C5 requieren hardware real y no se atribuyen por simulación.
3. Los adaptadores son genéricos y extensibles; un adaptador de protocolo no implica compatibilidad eléctrica, metrológica ni de mapa de registros de un modelo concreto.
4. Las operaciones industriales son estrictamente de solo lectura. No se implementan escrituras, comandos de actuación ni modificaciones de maquinaria.
5. Datos, capturas y evidencias voluminosas residen en `/Volumes/ADATA-1TB/audiosense/f09_expanded/`; el repositorio conserva manifiestos y evidencias pequeñas.
6. Cada subfase exige pruebas focalizadas, evidencia, documentación, aceptación explícita de alcance y commit independiente con push a `main`.
7. La aceptación final de F09 ampliada exige demostrar las capacidades software y registrar por separado las validaciones físicas, metrológicas e industriales pendientes.
8. Tras aceptar F09 ampliada se ejecuta **R01**, revisión integral de los seis pilares (sección 5.8), antes de iniciar F13. R01 no sustituye las pruebas de fase ni la validación científica; las consolida y verifica transversalmente.

---

### 3.6 Línea permanente de investigación científica

F06 (detección inteligente), F07 (diagnóstico) y F14 (pronóstico) forman la línea permanente de I+D de makeAutomatic. Su pregunta central es cómo distinguir anomalías mecánicas de variaciones acústicas normales bajo distintas condiciones operativas y ambientales.

- F06 **no está aceptada**; se conservan íntegramente algoritmos, modelos, datasets, referencias y resultados negativos.
- F07 y F14 no se inician mientras F06/F13 no aporten la evidencia requerida.
- La línea científica no bloquea la línea comercial F08–F13/F15.
- Los criterios científicos no se flexibilizan; cualquier aceptación requiere validación independiente y trazabilidad de la sección 5.6.
- El estado, hipótesis, resultados F06–F06.4, patrimonio y protocolos se documentan en `docs/F06_LINEA_INVESTIGACION.md`.

## 4. Descomposición obligatoria de F10

F10 se ejecuta como una secuencia de subfases con contratos estables y pruebas focalizadas.

| ID | Subfase | Objetivo | Depende de |
|---|---|---|---|
| F10.1 | Dashboard industrial | Estado operativo, KPIs, salud de activos, alarmas y procedencia de datos | F09 |
| F10.2 | Históricos y consultas cronológicas | Consulta filtrable por activo, sensor, rango temporal y procedencia | F10.1 |
| F10.3 | Reportes y análisis comparativos | Comparación entre periodos, activos y condiciones, con criterios explícitos | F10.2 |
| F10.4 | Informes técnicos con evidencias y trazabilidad | Informe reproducible con señales, métricas, modelo, versión y limitaciones | F10.3 |
| F10.5 | Exportación CSV y PDF | Exportación verificable, con metadatos de procedencia y unidades | F10.2, F10.4 |
| F10.6 | Plano industrial 2D interactivo | Ubicación, movimiento, selección, estados y navegación a activos | F10.1, F10.2 |

### 4.1 Criterios específicos de F10

- **F10.1:** cada tarjeta y serie declara procedencia y unidad; no se presentan inferencias como mediciones.
- **F10.2:** consultas paginadas y validadas; resultados deterministas para el mismo filtro y versión de datos.
- **F10.3:** comparaciones con base explícita, intervalos o incertidumbre cuando corresponda; sin conclusiones sin muestra suficiente.
- **F10.4:** todo informe enlaza activo, ventana temporal, señal fuente, versión de modelo y limitaciones conocidas.
- **F10.5:** CSV conserva unidades y procedencia; PDF reproduce el informe aprobado.
- **F10.6:** implementación propia, sin copiar código externo ni motores CAD; el plano admite ubicación, movimiento, selección, estados y navegación a activos; accesible por teclado y con alternativa textual.

---

## 5. Criterios de aceptación

### 5.1 Modelo general

Una fase se acepta solo si cumple simultáneamente:

1. **Entregables completos:** alcance definido, código y documentación correspondientes.
2. **Evidencias verificables:** pruebas, reportes, manifiestos, actas o registros de campo según la fase.
3. **Métricas apropiadas:** definidas antes de la validación y adecuadas al problema.
4. **Pruebas focalizadas:** cubren los riesgos propios de la fase, sin sustituir la validación científica.
5. **Condiciones de cierre:** sin defectos críticos abiertos; riesgos residuales declarados; documentación operativa actualizada.
6. **Trazabilidad:** cada resultado puede vincularse a datos, código, configuración y versión de modelo.
7. **Fundamentación científica externa:** toda ecuación, estimador, característica, heurística o convención de unidades requiere fuente externa registrada y fila de trazabilidad en `docs/scientific/TRACEABILITY.md`; las capacidades sin evidencia se marcan como no validadas.
8. **Cumplimiento de pilares:** los seis pilares de la sección 5.7 están evaluados para el alcance de la fase; no existen incumplimientos bloqueantes sin corregir, y toda limitación o riesgo residual está documentado y justificado.

Tipos de evidencia admitidos: commit y revisión, reporte de pruebas, manifiesto de dataset, informe de validación algorítmica o con grabaciones reales, análisis de seguridad o acta de aceptación. La evidencia física instrumental es bienvenida cuando exista, pero no es requisito de aceptación en la etapa actual.

**Regla de verificabilidad software:** cada fase debe tener entregables y evidencias verificables exclusivamente mediante software, sin exigir sensores, banco de ensayo ni maquinaria.

### 5.2 Criterios por fase

| Fase | Evidencia mínima | Métricas apropiadas | Condición de cierre |
|---|---|---|---|
| C01 | Pruebas con señales sintéticas de resultado conocido; documentación de unidades | Error de magnitudes dentro de tolerancia declarada; cobertura de validaciones | Sin porcentajes de confianza arbitrarios; revisión técnica aprobada |
| C02 | Pruebas de independencia del núcleo y de contratos de API | Núcleo importable sin framework web ni base de datos; endpoints válidos conservados | Sin dependencias nuevas injustificadas; revisión aprobada |
| C03 | Pruebas de aislamiento y seguridad de datos; trazas de procedencia | Cero afectación de datos reales por operaciones de laboratorio; procedencia completa | Operaciones sintéticas aisladas; contratos de interfaz preservados |
| F04 | Manifiesto de dataset, procedencia, licencias/consentimientos, política de partición | Cobertura por familia y condición; reproducibilidad; calidad y etiquetado | Dataset versionado y reproducible; datos sensibles fuera del repositorio |
| F05 | Señales de referencia, comparación con soluciones analíticas e implementaciones independientes, pruebas de rendimiento, matriz de trazabilidad bibliográfica e informe de discrepancias | Error de nivel/frecuencia/banda dentro de tolerancia declarada; latencia; cobertura; discrepancias corregidas o declaradas | Unidades, ventanas y supuestos documentados; fuentes externas registradas; sin features sin sustento; capacidades no validadas marcadas |
| F06 | Detección sobre conjunto retenido; línea base; calibración; criterios cuantitativos pre-registrados | ROC-AUC/PR-AUC, sensibilidad/especificidad, tasa de falsos positivos en punto operativo, calibración, incertidumbre | Reproducible en datos no usados en ajuste; limitaciones declaradas; si los criterios no se cumplen, no se declara detección |
| F07 | Validación independiente por familia; revisión de expertos | Matriz de confusión, sensibilidad/especificidad por familia, cobertura | Diagnóstico solo para familias validadas; sin extrapolación |
| F08 | Laboratorio virtual, modelos de sensor, pruebas de simulación e interfaces documentadas | Cobertura de escenarios simulados, repetibilidad, contratos de interfaz | Interfaces extensibles documentadas; sin certificados físicos requeridos |
| F09 ampliada | Pruebas por subfase: inventario validado, registro e ingesta, firmware, MQTT/TCP, Modbus/OPC UA, USB Audio, sincronización y consolidación; fuentes simuladas y servicios locales | Completitud, pérdida contabilizada, latencia, recursos, integridad, idempotencia, solo lectura, error de sincronización y remuestreo | Sin pérdida silenciosa; adaptadores desacoplados; criterios cuantitativos pre-registrados; niveles C2–C5 solo con evidencia; hardware no requerido |
| F10 | Pruebas por subfase y contratos de interfaz; alarmas deterministas rotuladas | Exactitud de consultas, tiempos de respuesta, exportación íntegra, accesibilidad, alarma como cambio medible | F10.1–F10.6 aceptadas con evidencias y trazabilidad; sin diagnóstico implícito |
| F11 | Pruebas software en emulador y dispositivos disponibles; paridad de flujos | Cobertura funcional, estabilidad, accesibilidad, operación offline | Pruebas software aprobadas; adquisición física cuando existan dispositivos |
| F12 | Pruebas software en emulador y dispositivos disponibles; paridad de flujos | Cobertura funcional, estabilidad, accesibilidad, operación offline | Pruebas software aprobadas; adquisición física cuando existan dispositivos |
| R01 | Matriz de seis pilares sobre todo el software; pruebas focalizadas, evidencia y correcciones mínimas verificadas | Cobertura de requisitos, criterios cuantitativos, resolución de bloqueantes, no regresión | Sin incumplimientos bloqueantes abiertos; limitaciones y riesgos residuales declarados; acta R01 |
| F13 | Protocolo de validación algorítmica independiente (línea comercial); conjuntos retenidos y grabaciones reales | Métricas estadísticas y de software; reproducibilidad | Resultados reproducibles; ensayos instrumentales e industriales registrados como pendientes; no requiere F07 |
| F14 | Datos longitudinales suficientes; validación prospectiva de software | Error de pronóstico, incertidumbre, anticipación, deriva | Solo si la evidencia longitudinal lo sustenta; sin afirmar validación física |
| F15 | Modelo de amenazas, análisis de seguridad, recuperación y privacidad del software | Cobertura de controles, recuperación verificada, dependencias revisadas | Riesgos críticos mitigados; limitaciones físicas declaradas; preparación comercial documentada; no requiere F14 |

### 5.3 Reglas de afirmación pública

1. Una capacidad de **detección** puede anunciarse cuando F06 esté aceptada.
2. Una capacidad de **diagnóstico** puede anunciarse solo para las familias y condiciones aceptadas en F07.
3. Una capacidad de **pronóstico** puede anunciarse solo tras F14 aceptada con validación prospectiva.
4. Los resultados heurísticos o de modelo deben rotularse como estimaciones, nunca como mediciones ni diagnósticos.
5. Las **alarmas deterministas comerciales** se rotulan `measurement_change`: indican que una magnitud medida superó un umbral configurable. No identifican causa, fallo, gravedad ni probabilidad; no sustituyen F06/F07/F14.
6. Las métricas deben declarar conjunto de evaluación, partición, versión de modelo y condiciones de operación.
7. No se afirmará validación física instrumental mientras no existan sensores calibrados, banco de ensayo o registros de campo con trazabilidad metrológica. Las afirmaciones actuales se limitan a validación algorítmica y, cuando corresponda, con grabaciones reales.
8. La línea comercial puede anunciar monitorización, históricos, comparación de firmas y alarmas deterministas con las limitaciones declaradas, sin presentarlas como detección inteligente, diagnóstico o pronóstico validado.

### 5.4 Condiciones de no-regresión

- No se acepta una fase que degrade una capacidad previamente aceptada sin análisis y aprobación explícita.
- Toda migración de datos debe ser no destructiva o contar con respaldo y reversión verificados.
- Los contratos de interfaz solo cambian con versionado y periodo de compatibilidad documentado.
- La ausencia de hardware no autoriza a omitir trazabilidad ni a presentar simulaciones como mediciones.
- Las alarmas deterministas no se presentan como detección inteligente, diagnóstico ni pronóstico; su salida es `measurement_change`.
- La línea comercial no puede usar resultados negativos de F06 como si fueran validación, ni omitir las limitaciones de la línea científica.

### 5.5 Registro de limitaciones de validación física

| Limitación | Estado | Efecto |
|---|---|---|
| Sin sensores físicos ni banco de ensayo | Vigente | La validación es algorítmica y con grabaciones reales; no instrumental |
| Sin calibración metrológica | Vigente | Los niveles son relativos (dBFS), no dB SPL calibrados |
| Sin ensayos industriales en campo | Vigente | No se afirman capacidades diagnósticas o predictivas validadas en planta |
| Hardware Edge no disponible | Vigente | F09 se valida con fuentes simuladas y adaptadores desacoplados |

Estas limitaciones se documentan en cada entrega y no bloquean la ejecución o aceptación software. Se actualizarán cuando exista evidencia física verificable.

---

### 5.6 Requisito permanente de fundamentación científica externa

Todas las fases posteriores deben cumplir:

1. **Fuente externa:** cada ecuación, algoritmo, estimador, característica, heurística y convención de unidades se contrasta con literatura revisada por pares, normas técnicas, documentación institucional o libros académicos reconocidos.
2. **Prioridad:** IEEE, NIST, AES, Stanford y organismos equivalentes; SciPy y otra documentación de software solo como contraste numérico complementario.
3. **Biblioteca:** registro en `docs/scientific/sources.json`, bibliografía BibTeX, fichas por fuente y documentos completos solo cuando la redistribución esté autorizada, con SHA-256.
4. **Trazabilidad:** matriz fuente → ecuación/sección → implementación → prueba → resultado, y informe de discrepancias.
5. **Independencia numérica:** los valores esperados no pueden derivarse del mismo código evaluado; se usan soluciones analíticas, valores publicados o implementaciones independientes.
6. **Honestidad:** no se inventan referencias, ecuaciones, resultados ni validaciones; la documentación generada por agentes no es autoridad científica independiente; las capacidades sin evidencia se marcan como no validadas.
7. **Bloqueo:** una fase que introduzca métodos sin fundamentación externa o sin trazabilidad no puede aceptarse.

La biblioteca expresamente autorizada reside en `docs/scientific/`; su consulta y utilización son obligatorias. No se sustituyen las fuentes autorizadas por conocimiento generado por el agente, no se inventan referencias y no se incorpora literatura no autorizada. Ante insuficiencia documental, la tarea afectada se detiene y se solicita autorización expresa para ampliar la biblioteca.

### 5.7 Seis pilares permanentes de calidad

Los siguientes pilares son transversales, permanentes y no negociables. Se aplican desde el diseño hasta la operación comercial, sin excepciones. Cada fase documenta su aplicabilidad, evidencia y riesgos residuales. Un incumplimiento bloqueante impide la aceptación.

| Pilar | Alcance mínimo | Evidencia verificable |
|---|---|---|
| **I. Corrección técnica y funcional** | Integridad, exactitud funcional, robustez, requisitos y tratamiento de condiciones normales, excepcionales y límites operativos | Pruebas de contrato, límites, errores, concurrencia y regresión focalizada |
| **II. Eficiencia computacional** | CPU, memoria, almacenamiento, comunicaciones, consumo energético y costos operativos | Umbrales pre-registrados de latencia, memoria, tamaño, rendimiento y recursos |
| **III. Calidad arquitectónica** | Rendimiento, mantenibilidad, modularidad, reutilización, extensibilidad, interoperabilidad, desacoplamiento y escalabilidad | Pruebas de aislamiento, contratos estables, revisión de dependencias y análisis de acoplamiento |
| **IV. Validación científica integral** | Fundamentación física, matemática, numérica, estadística y de ingeniería; exactitud, reproducibilidad, trazabilidad y validación independiente | `docs/scientific/`, matriz de trazabilidad, contraste numérico externo y declaración de límites |
| **V. Integridad, persistencia y gestión de datos** | Atomicidad, consistencia, concurrencia, integridad referencial, auditoría, migraciones, retención, respaldo y recuperación | Pruebas de corrupción, recuperación, idempotencia, concurrencia, migración y respaldo/restauración |
| **VI. Seguridad integral y resiliencia** | Ciberseguridad, protección de infraestructura, dispositivos y comunicaciones, autenticación, autorización, mínimo privilegio, secretos, aislamiento, vulnerabilidades, dependencias, cadena de suministro, amenazas y recuperación ante incidentes | Modelo de amenazas, pruebas de autenticación/autorización, auditoría de dependencias, revisión de secretos y recuperación |

Reglas:

1. Los pilares se incorporan durante el desarrollo; F15 consolida y verifica la seguridad, no la implementa por primera vez.
2. Cada criterio no aplicable se documenta con justificación; no se omite silenciosamente.
3. Las limitaciones científicas, los resultados experimentales negativos y las validaciones físicas pendientes se distinguen de los defectos de implementación.
4. No se alteran criterios científicos para obtener resultados favorables.
5. La revisión integral R01 (sección 5.8) verifica los seis pilares sobre todo el software antes de F13.

### 5.8 R01 — Revisión integral de pilares

R01 es una etapa independiente y obligatoria, posterior a la aceptación de F09 ampliada y anterior a F13. Evalúa todo el software desarrollado: núcleo científico, matemático y DSP; laboratorio virtual y señales sintéticas; AudioSense Edge, adquisición y conectividad industrial; firmware, adaptadores, dispositivos y protocolos; backend, API, PostgreSQL y persistencia; plataforma web, visualización, informes y exportaciones; aplicaciones móviles existentes, respetando la suspensión de su desarrollo; e infraestructura, dependencias, configuración y seguridad.

La matriz verificable tiene las columnas:

```text
Pilar → componente → requisito → criterio cuantitativo o verificable
      → prueba → evidencia → resultado → deficiencia → corrección
```

Procedimiento obligatorio:

1. Pre-registrar requisitos y criterios antes de ejecutar las pruebas.
2. Ejecutar pruebas focalizadas y conservar evidencia reproducible.
3. Identificar incumplimientos y demostrar su causa.
4. Aplicar correcciones mínimas y verificar su resolución.
5. Clasificar hallazgos: defecto de implementación, limitación científica, resultado negativo o validación física pendiente.
6. Declarar riesgos residuales y criterios no aplicables con justificación.
7. No aceptar R01 si subsisten incumplimientos bloqueantes.

El plan, la matriz y los criterios se detallan en `docs/REVISION_INTEGRAL_R01.md`; la definición normativa de los pilares reside en `docs/PILARES_CALIDAD.md`. R01 no se ejecuta en esta intervención.

## 6. Extensibilidad futura

Se reservan puntos de extensión, sin implementarlos en el alcance industrial inicial:

1. **Análisis estructural:** extensión del modelo de activos, sensores y firmas para vibración estructural, con validación propia.
2. **Análisis ambiental:** ruido ambiental, condiciones de proceso y contexto operativo, con gobernanza de datos específica.
3. **Nuevos tipos de sensores:** la adquisición y el núcleo deben admitir canales adicionales mediante interfaces declaradas.
4. **Nuevos modelos:** registro versionado de modelos con procedencia, métricas y condiciones de uso.
5. **Nuevos informes y exportaciones:** contratos de reporte reutilizables.

Estas extensiones no forman parte de F04–F15 y no deben introducir dependencias externas ni ampliar el alcance sin una fase formalmente aprobada.

---

## 7. Gobernanza y control de cambios

- **Prevalencia de la adenda software:** el desarrollo es exclusivamente software; ninguna condición de hardware puede impedir ejecutar o aceptar una fase.
- **Versión del plan:** incremento documentado ante cambios de alcance, dependencias o criterios de aceptación.
- **Aceptación formal:** acta por fase con evidencia enlazada y riesgos residuales.
- **Trazabilidad:** datos, código, configuración, modelo y resultados vinculados por identificadores versionados.
- **Trazabilidad científica:** toda capacidad del núcleo requiere fuente externa registrada, matriz de trazabilidad y declaración explícita de lo no validado, conforme a la sección 5.6.
- **Calidad por pilares:** los seis pilares de la sección 5.7 se verifican en cada fase y de forma integral en R01; sus hallazgos se clasifican y corrigen con criterio de mínima intervención.
- **Biblioteca autorizada:** `docs/scientific/` es la biblioteca científica y técnica autorizada; su consulta es obligatoria y toda ampliación requiere autorización expresa.
- **Datos:** separación obligatoria entre reales, sintéticos, mediciones físicas, inferencias y predicciones; sin mezcla silenciosa en entrenamiento o reportes.
- **Seguridad y privacidad:** controles proporcionales al despliegue; datos industriales sensibles fuera del repositorio.
- **Limitaciones de validación:** se registran de forma explícita y se actualizan solo con evidencia física verificable; no se convierten en bloqueos del desarrollo software.
- **Eficiencia de ejecución:** se exigen diagnósticos focalizados, causas demostradas y cambios mínimos. Se prohíben exploraciones indiscriminadas, inspecciones masivas de logs, operaciones repetitivas, pruebas redundantes, regresiones generales, refactorizaciones innecesarias, ampliaciones de alcance, correcciones especulativas y ciclos reiterativos de diagnóstico.
- **Detención por bloqueo:** si una fase requiere ampliar alcance, cambiar dependencias o asumir capacidades no validadas, el trabajo se detiene y se escala para decisión formal.

---

## 8. Estado del plan

| Fase | Estado técnico | Aceptación formal | Observación |
|---|---|---|---|
| C01 | Completado | Aceptado | Saneamiento científico y pruebas sintéticas (`docs/ACEPTACION_C01_C03.md`) |
| C02 | Completado | Aceptado | Núcleo independiente y adaptadores (`docs/ACEPTACION_C01_C03.md`) |
| C03 | Completado | Aceptado | Laboratorio aislado y procedencia (`docs/ACEPTACION_C01_C03.md`) |
| F04 | Completado | Aceptado | Banco de señales y validación experimental MIMII 12/12 (`docs/ACEPTACION_F04.md`) |
| F05 | Completado | Aceptado | DSP avanzado, auditoría científica y trazabilidad (`docs/ACEPTACION_F05.md`) |
| F06 | Completado | No declarada | Firmas y detectores reproducibles; 0/4 familias cumplen criterios de detección; detección no validada (`docs/F06_DETECCION_ANOMALIAS.md`) |
| F06.1 | Completado | No aplica | Causas cuantificadas: desplazamiento entre activos; alternativa T-F intra-activo prometedora, sin confirmación por falta de activos no vistos (`docs/F06.1_INVESTIGACION.md`) |
| F06.2 | Completado | Aceptada (datos) | Banco independiente MIMII DUE/DG, integridad y protocolo confirmatorio reservado (`docs/ACEPTACION_F06.2.md`) |
| F06.3 | Completado | No declarada | Detector personalizado congelado; confirmación única en MIMII DG: 0/5 familias cumplen criterios; F06 no aceptada (`docs/F06.3_DETECCION_PERSONALIZADA.md`) |
| F06.4 | Completado | No aplica | Autoencoder oficial DCASE 2022: 0/4 familias cumplen; no supera a F06.3 (`docs/F06.4_EVALUACION_AUTOENCODER_DCASE.md`) |
| F08 | Completado | Aceptado | Laboratorio virtual, sensores simulados, adquisición y alarmas deterministas (`docs/ACEPTACION_F08.md`) |
| F09.0 | Completado | Aceptado | Edge original preservado: buffer acotado, secuenciación, salud, persistencia y recuperación; 5 escenarios y 15 pruebas (`docs/ACEPTACION_F09.0.md`) |
| F09.1 | Completado | Aceptado | Inventario industrial: 196 elementos, esquema JSON, 6 pruebas; C0=2, C1=193, C3=1 (`docs/ACEPTACION_F09.1.md`) |
| F09.2 | Completado | Aceptado | Contratos de señal/variable/evento, registro versionado, descubrimiento e ingesta sobre F09.0; 11 pruebas (`docs/ACEPTACION_F09.2.md`) |
| F09.3 | Completado | Aceptado | Firmware ESP32-S3 I²S/ADC compilado (ESP-IDF 5.4.5), protocolo ASF1, buffer y reconexión; 6 pruebas (`docs/ACEPTACION_F09.3.md`) |
| F09.4 | Completado | Aceptado | MQTT 3.1.1 y TCP/ASF1 con TLS, autenticación, límites, reconexión, flujo e idempotencia; 7 pruebas (`docs/ACEPTACION_F09.4.md`) |
| F09.5 | Completado | Aceptado | Modbus TCP/RTU y OPC UA de solo lectura; servidores simulados; rutas de buses; 7 pruebas (`docs/ACEPTACION_F09.5.md`) |
| F09.6 | Completado | Aceptado | USB Audio/UAC, fuente virtual, calidad y arquitectura DAQ; 8 pruebas (`docs/ACEPTACION_F09.6.md`) |
| F09.7 | Completado | Aceptado | Remuestreo, alineación, retardo, deriva, pérdida y correlación; error de retardo 0,0019 muestras; 8 pruebas (`docs/ACEPTACION_F09.7.md`) |
| F09.8 | Completado | Aceptado | Validación integral: 6 flujos, 45 bloques, 25 variables, pérdida 0, p95 26,2 ms; F10 integrada (`docs/ACEPTACION_F09.8.md`) |
| F09 ampliada | Completado | Aceptado (software) | F09.1–F09.8 aceptadas; C4/C5=0; validaciones físicas pendientes (`docs/ACEPTACION_F09_AMPLIADA.md`) |
| F10 | Completado | Aceptado y ratificado | Plataforma web completa; Next 15.5.29; PostgreSQL; PDF Unicode con señales; 38 pruebas; 0 vulnerabilidades altas/críticas (`docs/ACEPTACION_F10.md`) |
| F11 | Completado | Aceptado | Android nativo Kotlin/Compose; 6/6 flujos, 16 pruebas, adquisición F09 y offline (`docs/ACEPTACION_F11.md`) |
| F12 | Bloqueado | No aceptada | iOS nativo no compilado: sin Xcode ni SDK de simulador; paridad no establecida (`docs/F12_IOS.md`) |
| R01 | Completado | Aceptada | Revisión integral de los seis pilares; 69 filas (58 pass, 11 partial, 0 fail); R01.4 resolvió 7 hallazgos focalizados; riesgos residuales declarados (`docs/ACEPTACION_R01.md`) |
| F13 | Completado | **Aceptada con alcance limitado** | 26/26 revalidación, 20/20 deterministas exactos; excepción documentada por falta de snapshot REP; sin independencia confirmatoria nueva (`docs/ACEPTACION_F13.md`) |
| F14 | Planificado (investigación) | No iniciada | Línea científica; requiere F13 y evidencia longitudinal; no bloquea F15 |
| F15 | Completado (seguridad software básica) | Aceptada con riesgos residuales | Argon2id, persistencia PostgreSQL, roles/permisos, sesiones, bloqueos, auditoría, TLS local, secretos y despliegue estático; 8/8 pruebas PG y 320 suite; residuales declarados (`docs/ACEPTACION_F15.md`) |

**Línea comercial:** F08, F09.0 y F10 aceptadas; F09 ampliada aceptada en alcance software; F11 aceptada y suspendida; F12 bloqueada por entorno y aplazada; **R01 aceptada el 2026-12-07; F13 habilitada y F13.0 prerregistrado**; F13 y F15 planificadas sin depender de F06/F07/F14. F10 implementa monitorización, históricos, comparación de firmas y alarmas deterministas rotuladas como cambio medible; F11 traslada operación y consulta a Android nativo. Los seis pilares de calidad son obligatorios en todas las fases; R01 los verificará transversalmente antes de F13.

**Línea de investigación:** F06 no aceptada; F07 y F14 permanecen planificadas como I+D. La pregunta, resultados negativos, hipótesis y patrimonio se conservan en `docs/F06_LINEA_INVESTIGACION.md`. Su aceptación no bloquea la línea comercial.

La aceptación formal de C01–C03 habilitó F04, la de F04 habilitó F05 y la de F05 habilitó F08 y F06. F08 y F09 quedaron aceptadas y F09 habilitó F10. F10 está aceptada y ratificada tras la verificación de frontend, PostgreSQL, migración de seguridad a Next 15.5.29 y PDF Unicode; habilitó F11 y F12. F09 ampliada está aceptada y habilitó R01; R01 fue aceptada el 2026-12-07 y habilita F13, con riesgos residuales asignados a F15 y a una versión futura del contrato Edge. F11 quedó aceptada tras compilar y ejecutar la app Android en emulador con seis flujos y recuperación F09 (`docs/F11_ANDROID.md`). F12 no puede ejecutarse sin Xcode/iOS SDK y no se declara paridad (`docs/F12_IOS.md`). F13.0 quedó prerregistrado y congelado (`docs/F13_PROTOCOLO.md`, `docs/F13_MATRIZ.csv`, `docs/F13_PLAN.md`); F13.1 completó la materialización e integridad (960/960 hashes, 0 solapamiento por contenido, 12/12 archivos oficiales); F13.2 validó 27/27 criterios sintéticos primarios y 6/6 prechecks con oráculos independientes, sin usar las grabaciones retenidas (`docs/evidence/f13/f13_2_gate.json`). F13.3 procesó los 960 clips retenidos: 23/26 criterios aprobados y 3 parciales; informes/exportaciones reales quedaron bloqueados porque el constructor F10 hardcodeaba procedencia sintética y no ingestaba WAV real (`docs/evidence/f13/f13_3_gate.json`). La corrección focalizada autorizada añadió la ruta real por metadatos con SHA-256, derivó procedencia/limitaciones de los readings y preservó el hash sintético anterior; REP-01..03 se revalidaron en cuatro clips reales (`docs/F13.3_CORRECCION_REP.md`, `docs/evidence/f13/f13_3_rep_gate.json`). La revalidación integral autorizada sobre `8c516ce` procesó los 960 clips y **superó 26/26 criterios**, incluidos REP-01..03 reales, en 130 s y 254 MB (`docs/F13.3_REVALIDACION.md`, `docs/evidence/f13/f13_3_revalidation_gate.json`). Se trata de datos previamente usados: **no se atribuye independencia confirmatoria nueva**. F13.4 se ejecutó documentalmente y su cierre focalizado quedó **parcial/bloqueado**: 20/20 criterios deterministas exactos y contenido/exportaciones REP verificados; falta el snapshot de 960 lecturas para la comprobación independiente del constructor (`docs/F13.4_CIERRE_ADENDA.md`, `docs/evidence/f13/f13_4_repro.json`). F13 se **acepta con alcance limitado y excepción metodológica documentada** (`docs/ACEPTACION_F13.md`): 26/26 de revalidación, 20/20 deterministas exactos y excepción REP por falta de snapshot de lecturas; no se declara independencia confirmatoria nueva. La aceptación formaliza el avance a F15. La instrucción directa autorizó Argon2id y la persistencia de autenticación; F15 implementó autenticación, roles/permisos, sesiones persistentes, revocaciones, bloqueos, auditoría encadenada, secretos, TLS local, dependencias fijadas y despliegue estático, y se **acepta en alcance software con riesgos residuales** (`docs/ACEPTACION_F15.md`, `docs/F15_AUTORIZACION_AUTH.md`). La falta de fuentes generales de sesiones/autorización, la prueba de penetración externa y la seguridad física/operativa quedan declaradas. F13.5 y F14 no se inician. F06 no se declara aceptada porque sus criterios pre-registrados de detección no se cumplieron; F06.1 documenta causas, F06.2 aporta un banco independiente, F06.3 ejecuta la confirmación personalizada y F06.4 compara el AE oficial, sin que ninguna alcance los criterios. F07 no se inicia. Ninguna fase posterior puede declararse iniciada por conveniencia de calendario; solo por cumplimiento de dependencias y criterios verificables, incluida la trazabilidad científica de la sección 5.6.

Todas las fases se ejecutan en modalidad **exclusivamente software**. Las limitaciones de validación física de la sección 5.5 se mantienen vigentes y no bloquean la ejecución ni la aceptación. La validación instrumental e industrial podrá incorporarse cuando existan sensores, banco de ensayo o dispositivos disponibles, sin alterar las dependencias ni los criterios de aceptación software aquí definidos. La fundamentación científica externa y la trazabilidad bibliográfica de la sección 5.6 son requisitos permanentes de aceptación.
