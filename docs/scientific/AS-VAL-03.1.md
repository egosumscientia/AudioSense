# AS-VAL-03.1 · Revisión crítica del diseño experimental

| Campo | Estado |
|---|---|
| Tipo | Revisión crítica y dictamen documental |
| Estado | Dictamen emitido; protocolos **NO CONGELADOS** |
| Línea base | `98e2b0f6dd004b23da1b13841fc07b43832c7a15` |
| Documentos revisados | Los once archivos de AS-VAL-03 |
| Ejecución experimental | Ninguna |
| Cambios de código funcional | Ninguno |
| Commit, push o AS-VAL-04 | No autorizados |

> **Nota de cierre (2026-12-13):** los pendientes C1–C8 se resuelven en [`AS-VAL-03.2`](AS-VAL-03.2.md). Este documento conserva el dictamen histórico de la revisión; no es el estado final de las tolerancias.

## 1. Objeto, método y límite

La revisión verifica suficiencia, coherencia y rigor de AS-VAL-03 antes de aprobar y congelar. Se inspeccionaron de forma focalizada el protocolo maestro, la cobertura de 103 registros, el catálogo de 30 casos y los ocho protocolos específicos. No se ejecutaron campañas, no se descargaron bancos y no se modificó código.

Método: trazabilidad fila a fila de los 103 registros; auditoría de los 30 casos; auditoría de tolerancias, unidades e hipótesis; auditoría de independencia de herramientas y bancos; verificación de la cadena real; y correspondencia de compuertas con fases futuras.

## 2. Resultado por actividad

| Actividad | Resultado | Dictamen |
|---|---|---|
| A1 · 24 condicionados | Identificados individualmente; corregida su clasificación (9 hardware/protocolo, 1 modelo virtual, 2 datos, 2 Android, 10 rendimiento) | Conforme con corrección documental |
| A2 · D27, M13, P20 | Exclusión justificada; no compromete el alcance actual si no se alegan SPL, diagnóstico ni paridad iOS | Conforme condicionado |
| A3 · 30 casos | 103/103 IDs cubiertos exactamente una vez; sin omisiones ni duplicaciones; cinco casos heterogéneos requieren aserciones por ID | Conforme condicionado |
| A4 · Tolerancias | Ancladas en AS-VAL-01/02, AS-VAL-01.3 y F09.8; se rechaza congelar `0,5 bin` y `0,05 dB` por justificación insuficiente; L y H son requisitos de proyecto | Conforme condicionado; dos tolerancias no congelables |
| A5 · G0–G5 | Alcance, secuencia, dependencias, entregables y aceptación especificados; correspondencia con AS-VAL-04–15 propuesta | Conforme como propuesta |
| A6 · Independencia, bancos y simultaneidad | Herramientas independientes confirmadas con matiz de decodificación; exclusión de bancos completa; simultaneidad suficiente para identidad digital, no para metrología | Conforme con correcciones |
| A7 · EXP-01 y cadena real | H01–H10, L y privacidad verificados; PostgreSQL, FastAPI, Next.js y Chromium reales obligatorios | Conforme |
| A8 · Dictamen | **Conformidad condicionada**; sin deficiencia funcional demostrada | Emitido |

## 3. Correcciones documentales aplicadas

| ID | Inconsistencia demostrada | Corrección | Archivos |
|---|---|---|---|
| C-01 | E07 es aplicabilidad M, no C; E17 y E20 son R y dependen de datos, no de hardware | Reclasificados como “modelo virtual” y “fuente de datos”; el total de 24 condicionados se mantiene | `AS-VAL-03_COVERAGE.csv`, `AS-VAL-03.md` |
| C-02 | CASO-06 atribuía E07 solo a hardware | Dependencia ampliada a hardware, adaptador o modelo virtual | `AS-VAL-03_CASES.csv` |
| C-03 | AudioSense usa `librosa`/`soundfile`; FFmpeg podía ser circular en decodificación | Oráculo PCM primario: biblioteca estándar (`wave`/`struct`); FFmpeg/SoX como contraste; pérdida sin comparación muestra a muestra | `AS-VAL-03_DYNAMIC.md` |
| C-04 | La simultaneidad no fijaba cota de entrega ni pérdida/duplicado | Añadidos jitter ≤ un periodo de bloque, orden, pérdida/duplicado y percentiles de jitter | `AS-VAL-03_SIMULTANEOUS.md` |
| C-05 | Rendimiento no repetía explícitamente la prohibición de sustitutos | Añadida cadena real obligatoria: PostgreSQL, FastAPI, Next.js y Chromium; sin SQLite, `TestClient`, render estático ni mock | `AS-VAL-03_PERFORMANCE.md` |

No se reconstruyó AS-VAL-03. Las correcciones son mínimas y conservan los entregables.

## 4. Los 24 registros condicionados

| ID | Capacidad | Restricción | Causa | Requisito pendiente | Validación efectiva | Clase |
|---|---|---|---|---|---|---|
| A09 | Simular transductor | Modelo virtual, sin transductor físico | No hay cadena física ni calibración | Declarar función de transferencia, unidades y ruido; contrastar con modelo analítico | Dinámica digital; no metrología | Experimental |
| E02 | Digitalizar en nodo | Sin nodo/ADC real | Falta hardware de nodo | Nodo con ADC, fs y antialias documentados | Estática ahora; dinámica diferida | Experimental |
| E04 | Recibir flujo TCP | Sin fuente TCP real | Falta endpoint conforme | Fuente TCP real; sin mock como evidencia integral | Dinámica diferida | Experimental |
| E05 | Distribuir telemetría | Sin broker real | Falta endpoint MQTT/telemetría | Broker real y contrato de tema | Dinámica diferida | Experimental |
| E06 | Captar audio USB | Sin dispositivo UAC2 | Falta hardware USB | Dispositivo con fs y canales documentados | Dinámica diferida | Experimental |
| E07 | Representar DAQ virtual | Modelo no declarado como virtual | Aplicabilidad M, no C | Especificar modelo, unidades y límites; no presentarlo como físico | Dinámica digital | Documental |
| E08 | Leer registros de proceso | Sin dispositivo Modbus | Falta endpoint de proceso | Dispositivo Modbus real, solo lectura | Dinámica diferida | Experimental |
| E09 | Leer nodos industriales | Sin servidor OPC UA | Falta endpoint OPC UA | Servidor real, solo lectura | Dinámica diferida | Experimental |
| E10 | Preservar bloque | Sin bloque de adaptador real | Falta adaptador/hardware | Bloque real, hash y cero conversión oculta | Integral diferida | Experimental |
| E12 | Sincronizar y vigilar | Sin reloj de referencia | Falta referencia física | Reloj y plan de deriva | Sintética ahora; física diferida | Experimental |
| E17 | Unificar tasas | Sin fuente multirrate industrial | Aplicabilidad R; dependencia de datos | Fuente sintética multirrate; real solo para alegación industrial | Dinámica sintética | Datos |
| E20 | Relacionar proceso y sonido | Sin variable de proceso real | Aplicabilidad R; dependencia de datos | Variable sintética correlacionada; real solo para alegación industrial | Dinámica sintética | Datos |
| P18 | Consultar Android | Sin cliente/dispositivo Android | Alcance móvil no disponible | Cliente y dispositivo; definir L móvil | Diferida | Alcance |
| P19 | Capturar Android | Sin dispositivo Android | Alcance móvil no disponible | Dispositivo y paridad de captura | Diferida | Alcance |
| H01 | Reserva CPU | Presupuesto y carga no congelados | Falta presupuesto EXP-01 | Congelar CPU y carga | Tras congelación | Presupuesto |
| H02 | Acotar RAM | Cuota no congelada | Falta cuota | Congelar cuota; si no, indeterminado | Tras congelación | Presupuesto |
| H03 | Cumplir plazos | Escenario y frontera no congelados | Falta escenario | Congelar escenario, frontera y percentiles | Tras congelación | Presupuesto |
| H04 | Sostener caudal | Carga nominal no fijada | Falta carga | Congelar oferta y drenaje | Tras congelación | Presupuesto |
| H05 | Procesar en tiempo real | Formato y ruta no fijados | Falta formato | Congelar bloque, formato y frontera de servicio | Tras congelación | Presupuesto |
| H06 | Atender concurrencia | Rutas mixtas no disponibles | Falta mezcla nominal | Congelar mezcla; no sustituir ruta | Tras disponibilidad | Presupuesto |
| H07 | Dimensionar retención | Cuota no congelada | Falta cuota | Congelar cuota, esquema y proyección de 24 h | Tras congelación; si no, indeterminado | Presupuesto |
| H08 | Evitar bloqueo de E/S | Volumen y observador no fijados | Falta volumen dedicado | Volumen dedicado y observador externo | Tras montaje | Presupuesto |
| H09 | Sostener estabilidad | 8 h no disponible | Falta nominal apto | Ejecutar 8 h tras H01–H08 | Tras nominal | Presupuesto |
| H10 | Mantener integridad | Fallo inducido no definido | Falta plan | Bloque omitido y repetido 1/1000, separado del régimen | Tras plan | Presupuesto |

**Distinción exigida.** Ninguna de las 24 se clasifica como deficiencia funcional demostrada. Son limitaciones experimentales, documentales, de datos, de alcance o de presupuesto. Si se pretende una alegación comercial o científica en esos dominios, pasan a ser brechas funcionales hasta demostrar implementación y validación.

## 5. Exclusión de D27, M13 y P20

| ID | Capacidad | Motivo | Efecto sobre la integridad | Condición |
|---|---|---|---|---|
| D27 | Medir presión absoluta/SPL | Faltan sensibilidad, ganancia, V/FS, respuesta, calibrador y trazabilidad | No compromete el alcance actual en dBFS; impediría alegar SPL, Leq o conformidad metrológica | No emitir SPL ni conformidad; reabrir con cadena calibrada |
| M13 | Diagnosticar falla y pronosticar vida | Faltan fallas etiquetadas, verdad de mantenimiento, RUL y modelo validado | No compromete el aviso de cambio; impediría alegar diagnóstico o pronóstico | No emitir diagnóstico ni RUL; ISO 13379/13381 fuera de alcance |
| P20 | Paridad iOS | No existe cliente iOS en el alcance | No compromete web ni Android condicionado; impediría alegar paridad | No alegar paridad iOS; reabrir con cliente |

La exclusión **no compromete la integridad tecnológica o científica del alcance actual**, porque el producto no debe alegar esas capacidades. Si el alcance comercial las exige, la exclusión deja de ser aceptable y debe abrirse una fase autorizada. No se sustituyen por simuladores.

## 6. Cobertura de los 30 casos

Los 103 IDs aparecen exactamente una vez: 27 casos activos y 3 casos fuera de alcance (CASO-28, CASO-29 y CASO-30). No hay omisiones ni duplicaciones.

| Bloque | IDs | Casos | Cobertura |
|---|---:|---|---|
| A · Adquisición y archivo | 11 | CASO-01 a CASO-04 | Completa; 1 condicionado (A09) |
| E · Borde, captura y sincronización | 21 | CASO-05 a CASO-10 | Completa; 11 condicionados |
| D · DSP y descripción | 27 | CASO-11 a CASO-17, CASO-28 | 26 activos; D27 fuera |
| M · Medición y evaluación | 13 | CASO-18 a CASO-20, CASO-29 | 12 activos; M13 fuera |
| P · Persistencia y entrega | 21 | CASO-21 a CASO-25, CASO-30 | 20 activos; 2 condicionados (P18, P19); P20 fuera |
| H · Rendimiento | 10 | CASO-26 y CASO-27 | Completa; 10 condicionados |

**Cobertura nominal completa; cobertura analítica condicionada.** Los casos homogéneos tienen resultado esperado y tolerancia suficientes. Los casos heterogéneos que agrupan varias capacidades necesitan una matriz de aserción por ID antes de ejecutar: CASO-07 (E11–E14), CASO-11 (D01–D04), CASO-13 (D07–D10), CASO-16 (D19–D23 y D26) y CASO-21 (P01–P08). Sin esa matriz, una capacidad del grupo podría quedar sin criterio propio.

No se detectaron generalizaciones injustificadas: D27, M13 y P20 están fuera; E17/E20 solo se validan sintéticamente; F06 no se extrapola desde P21; y los casos digitales no se presentan como metrología.

## 7. Auditoría de tolerancias, unidades, hipótesis y fundamentos

| Familia | Valor y unidad | Origen | Estado | Veredicto |
|---|---|---|---|---|
| N | `≤10⁻⁹ + 10⁻⁶·\|ref\|` | AS-VAL-02 | Consolidada | Aceptada |
| P21 | `≤10⁻⁸` absoluto | AS-VAL-01.3 | Ejecutada | Aceptada |
| Pico | `≤0,5 bin` | AS-VAL-01 | Propuesta | **Rechazada para congelación**; solo reporte provisional |
| Nivel | `≤0,05 dB` | AS-VAL-01 | Propuesta | **Rechazada para congelación**; solo reporte provisional |
| Retardo/deriva | `≤1 muestra`; `≤1 ppm` | AS-VAL-02 | Consolidada | Aceptada |
| F09.8 | `<0,1` y `<0,5` muestra; `0,5 ppm`; `<10 Hz`; `<0,02`; `>0,98` | F09.8 | Validada en su alcance | Aceptada |
| F | AUC ≥0,75; PR ≥0,65; sens ≥0,60; spec ≥0,80 | AS-VAL-02 | Consolidada | Aceptada; sin origen normativo |
| L | 40/80/100; 250/800/1000; 100/250/500; 250/750/1500; 1000/3000/5000 ms | AS-VAL-01 | Requisito de proyecto | Aceptada condicionada a escenario y frontera |
| H | H01–H10 | AS-VAL-01 | Requisito de proyecto | Aceptada condicionada a presupuesto |
| Carga | 64 MiB | AS-VAL-02 A01 | Interna | Aceptada |
| PDF | Seis cifras significativas | AS-VAL-01.3 | Ejecutada | Aceptada como contraste |
| Brier/ECE | 0,25 / 0,10 | AS-VAL-02 | Secundaria | Aceptada |
| Retención/E-S/estabilidad | 110 %; 50 ms; 1 %/h; 99 %; 2 %; 1000 observaciones | AS-VAL-01 | Propuesta | Aceptada como EXP-01 |
| Relojes | 1 ms | AS-VAL-01 | Propuesta | Aceptada |
| Jitter | Un periodo de bloque | AS-VAL-03.1 | Propuesta derivada | Condicionada |

No se encontró una tolerancia arbitraria oculta, pero **se rechaza congelar `0,5 bin` y `0,05 dB`**: `0,5 bin` exige justificar la interpolación y la ventana, y `0,05 dB` (~0,58 % de amplitud) carece de presupuesto de incertidumbre y de resolución de presentación declarados. Ambas quedan solo como objetivos provisionales de reporte, sin valor de aceptación, hasta la condición C3. L, H y jitter son requisitos de proyecto, no tolerancias metrológicas; se congelan solo con escenario, presupuesto y cota aprobados.

| Elemento | Verificación | Veredicto |
|---|---|---|
| Unidades | FS, dBFS, Hz, s/ms, ppm, bytes, muestras, RTF y dimensiones; sin conversión dBFS→SPL ni suma de niveles como Leq | Conforme |
| Hipótesis | Descriptivas: identidad o contrato. Inferenciales (CASO-12, 13 y 18–20): H0/H1 y regla de decisión deben explicitarse | Condicionada a C2 |
| Condiciones iniciales | Presentes en los 30 casos; el manifiesto de ejecución debe registrar SHA, semilla, base y versiones | Conforme condicionado |
| Resultados esperados | Presentes y ligados a tolerancia; los grupos heterogéneos requieren aserción por ID | Condicionada a C1 |
| Fundamentos bibliográficos | Anclados en AS-VAL-01/02, AS-VAL-01.3 y F09.8; sin referencias inventadas; `0,5 bin` y `0,05 dB` son propuestas de ingeniería | Conforme condicionado a C3 |

## 8. G0–G5 y correspondencia con AS-VAL-04 a AS-VAL-15

Correspondencia **propuesta**, no aprobada. Ninguna fase está autorizada.

| Fase | Compuerta | Alcance | Depende de | Entregable | Criterio de aceptación |
|---|---|---|---|---|---|
| AS-VAL-04 | G0 | Estática matemática, dimensional y algorítmica | AS-VAL-03.1 aprobada | Informe de hallazgos por ID | Cero bloqueantes; SHA congelado |
| AS-VAL-05 | G0 | Estática física, normativa y código fuente | AS-VAL-04 | Informe físico/normativo/código | Sin alegación metrológica; cero bloqueantes |
| AS-VAL-06 | G1 | Dinámica DSP núcleo con Octave | AS-VAL-05 | Informe de equivalencia | N; 0,5 bin; 0,05 dB; primera divergencia conservada |
| AS-VAL-07 | G1 | Dinámica de formatos, tasas y E/S con SoX/FFmpeg | AS-VAL-06 | Informe de formatos y tasas | X/N; F09.8; pérdida sin comparación muestra a muestra |
| AS-VAL-08 | G2 | Comparación simultánea | AS-VAL-07 | Informe de identidad y relojes | Bytes, orden y jitter; controles negativos |
| AS-VAL-09 | G2/G3 | Custodia y admisión documental de bancos | Autorización expresa | Expediente de admisión | Licencia, procedencia, independencia y hashes |
| AS-VAL-10 | G3 | Integral adquisición y persistencia | AS-VAL-08 | Informe PostgreSQL/FastAPI | P21 exacto; cero pérdidas/duplicados |
| AS-VAL-11 | G3 | Integral navegador, informes y exportaciones | AS-VAL-10 | Informe Next.js/Chromium/CSV/PDF | DOM/SVG, CSV y PDF conciliados |
| AS-VAL-12 | G3 | Estadística y confirmación F06 | AS-VAL-09 y modelo congelado | Informe F06 | F sin relajación; potencia; sin fuga; negativos conservados |
| AS-VAL-13 | G4 | Rendimiento EXP-01 | AS-VAL-10 y AS-VAL-11 | Informe H01–H10 | Presupuestos congelados; tres repeticiones; 8 h |
| AS-VAL-14 | G5 | Auditoría de custodia y reproducibilidad | Fases ejecutadas | Informe de integridad | Manifiesto, hashes y privacidad |
| AS-VAL-15 | G5 | Dictamen final y publicación | AS-VAL-14 | Dictamen y paquete | Cero bloqueantes abiertos |

Secuencia principal: `04 → 05 → 06 → 07 → 08 → 10 → 11 → 13 → 14 → 15`; `09 → 12 → 15`. AS-VAL-09 puede ejecutarse en paralelo con 10/11, pero AS-VAL-12 no puede cerrar sin banco admitido. Una compuerta posterior no sustituye a una anterior.

## 9. Independencia, bancos y simultaneidad

**Herramientas.** Octave, SoX, FFmpeg y R se ejecutan fuera de AudioSense. `librosa`, `soundfile`, SciPy y FFmpeg forman parte o pueden formar parte de su cadena de decodificación; por ello no se usan como verdad única. Para PCM, el oráculo primario es la biblioteca estándar; FFmpeg y SoX son contraste. Para códec con pérdida no se compara muestra a muestra. Esta corrección evita circularidad en A02.

**Bancos.** La lista de exclusión cubre MIMII original, MIMII DG, MIMII DUE, DCASE 2020–2024 con el mismo linaje, F04–F06, derivados, cachés y el repositorio externo. No hay banco admitido. Sin banco independiente, F06 no puede confirmarse y queda indeterminado; no se usa un banco previo como sustituto.

**Simultaneidad.** El contrato del emisor, el hash por bloque, la verificación previa, las topologías, los relojes, la invalidación por desfase, el análisis congelado y los controles negativos son suficientes para identidad digital y equivalencia. No son suficientes para metrología física. La cota de jitter y la verificación de pérdida/duplicado se añadieron para cerrar la brecha de “mismo instante lógico”.

## 10. EXP-01 y cadena real

Se confirman H01–H10, los escenarios L, las tres repeticiones, el arranque frío, el reposo, el calentamiento, el régimen, la estabilidad de 8 h, el fallo inducido 1/1000, la observación externa y la lista positiva de privacidad. H02 y H07 quedan indeterminados sin cuota congelada.

La validación integral y el rendimiento usan PostgreSQL real, FastAPI, Next.js y Chromium real. No se admite SQLite, `TestClient`, render estático, mock ni servicio sustituto. La validación cubre la cadena digital acotada; no acredita micrófono, calibración, SPL, capacidad universal ni aceptación de F06.

## 11. Dictamen

**Conformidad condicionada.** No se identificó deficiencia funcional demostrada. El diseño es suficiente para el alcance declarado, con las correcciones documentales aplicadas y las condiciones siguientes:

| Condición | Contenido | Evidencia de cierre |
|---|---|---|
| C1 | Matriz de aserción por ID para CASO-07, 11, 13, 16 y 21 antes de ejecutar | Matriz aprobada y vinculada al caso |
| C2 | H0/H1 y regla de decisión explícitas en CASO-12, 13 y 18–20 | Protocolo inferencial congelado |
| C3 | Justificar `0,5 bin` y `0,05 dB` o retirarlos como criterio de aceptación; congelar L, H y jitter con aprobación; sin cambios post hoc | Registro de congelación con SHA-256 |
| C4 | Banco independiente admitido antes de confirmar F06; si no, indeterminado | Expediente AS-VAL-09 |
| C5 | Presupuestos, cuotas y carga de EXP-01 congelados antes de H02/H07 | Presupuesto firmado |
| C6 | No alegar SPL, diagnóstico, pronóstico ni paridad iOS; reabrir si el alcance lo exige | Revisión de alegaciones |
| C7 | Aprobar el mapa G0–G5 → AS-VAL-04–15 y la entrada a cada compuerta | Aprobación expresa |
| C8 | Confirmar oráculo de decodificación independiente y ausencia de `librosa`/`soundfile`/SciPy como verdad única | Informe de independencia |

El dictamen pasaría a **no conformidad** si aparece una brecha funcional en una capacidad alegada, se sustituye la cadena real, se usa un oráculo circular, se introduce una tolerancia sin fundamento o se contamina la evaluación con un banco previo. El dictamen **no congela** protocolos ni autoriza ejecución.

## 12. Estado de salida

Revisión emitida. Sin congelación, commit, push, AS-VAL-04, campañas, descargas ni cambios de código funcional.
