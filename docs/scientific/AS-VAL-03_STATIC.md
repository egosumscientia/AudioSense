# AS-VAL-03-S · Validación estática

| Campo | Estado |
|---|---|
| Tipo | Protocolo de validación estática |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 3 |
| Ejecución | Ninguna en esta fase |
| Cambios de código | Ninguno |

## 1. Alcance y regla de evidencia

La validación estática examina el código, las ecuaciones, las unidades, los contratos y la normativa **sin ejecutar una campaña experimental**. Comprende seis planos: matemático, físico, dimensional, algorítmico, normativo y de código fuente. No sustituye la validación dinámica, la comparación simultánea, la validación integral ni el rendimiento.

Cada hallazgo se registra con archivo, SHA-256, línea o rango, plano, severidad, causa demostrada y disposición. No se corrige código en esta fase. Una discrepancia de normalización impide decidir sobre las derivaciones afectadas hasta resolverla; no se compensa con otro caso favorable.

## 2. Validación matemática

El oráculo es una identidad de fórmula cerrada o una suma directa calculada fuera de AudioSense, preferentemente en GNU Octave. No se usa la salida de AudioSense para definir su propia referencia.

| Familia | Identidad o señal | Resultado esperado | Tolerancia | IDs |
|---|---|---|---|---|
| DFT/FFT | Suma directa `X[k]=Σ x[n]·e^(−j2πkn/N)` frente a FFT para N=1…4096, potencia de dos y no potencia de dos | Coincidencia compleja | N; X para índices y longitudes | D01, D03, D20, D26 |
| Parseval sin ventana | `Σ\|x[n]\|² = (1/N)·Σ\|X[k]\|²` | Igualdad numérica | N | D12 |
| Parseval con ventana | Convención de `FOUNDATIONS.md` §§3–6; referencia `Σ(w²x²)/Σw²` tras detrend | Igualdad con la convención declarada | N; no imponer Parseval sin ventana | D12, D26 |
| Casos límite | Ceros, DC puro, Nyquist par e impar, tono fuera de bin, impulso, AM, longitudes 0, 1, 2, 3 y 5 | Respuesta definida o rechazo explícito | X para decisión; N para valores | D01–D04, D19–D26 |
| Pico espectral | Tono aislado, noiseless, ventana declarada | Error de frecuencia ≤`fs/(2N_fft)` con estimador argmax | `≤fs/(2N_fft)`; sin interpolación | D03, D20 |
| Nivel | Seno noiseless de pico A | RMS=A/√2, pico=A, cresta=√2, nivel=20·log10(RMS) dBFS | N; `0,05 dB` solo si `\|δ\|≤0,0114` en RMS temporal; pico/cresta solo con muestreo coherente; P21 `≤10⁻⁸` | D01–D02 |
| Filtros | Coeficientes y respuesta en frecuencia | Respuesta equivalente al cálculo independiente; polos estables | N en coeficientes y en magnitud; sin umbral adicional ni clase normativa | D15–D16 |
| Remuestreo | Relación racional conocida; barrido y ruido | Equivalencia con implementación independiente | N; F09.8 donde aplique | E17, D26 |
| STFT | Ventana, salto, fase y normalización congelados | Sin duplicación unilateral indebida | N; X para rejilla y fase | D26 |

Regla de convivencia de tolerancias: se aplica primero la clave N de AS-VAL-02; si el caso es P21 se conserva además `≤10⁻⁸` absoluto de AS-VAL-01.3. La frecuencia se rige por `|f_hat−f0| ≤ fs/(2N_fft)` para tono aislado, noiseless y estimador argmax; la etiqueta “0,5 bin” solo aplica si `N_fft=N`. El nivel `0,05 dB` se limita a RMS temporal noiseless con `|δ|≤0,0114`; no aplica a espectro off-bin ni a señales con ruido. Ver [`AS-VAL-03.2`](AS-VAL-03.2.md) §2.

La validación matemática distingue **precisión del estimador** y **equivalencia entre implementaciones**. Que dos implementaciones coincidan no demuestra que el estimador sea físicamente exacto. Que una identidad se cumpla no demuestra utilidad industrial.

## 3. Validación física

La cadena digital mide amplitud relativa a escala completa. Para obtener presión:

`p_rms = x_rms · (V/FS) / (G · S)`

solo bajo cadena lineal, banda plana, escala coherente y calibración trazable, donde `S` es la sensibilidad del micrófono en V/Pa y `G` la ganancia. Faltan en el alcance actual sensibilidad, ganancia, escala exacta del ADC, respuesta frecuencial, posición, entorno, tiempo de integración y trazabilidad. Por tanto:

- No se convierte `dBFS` en `dB SPL`, `Leq` ni presión absoluta.
- No se atribuye clase de sonómetro, calibrador o laboratorio.
- No se declara conformidad con IEC 61672-1, IEC 60942, ISO 11201 o ISO/IEC 17025.
- D27 queda fuera de alcance hasta disponer de cadena calibrada.
- La incertidumbre física se modelaría según el marco de AS-VAL-02, separando repeticiones, certificados, resolución, deriva y correlaciones. No se fija un presupuesto de incertidumbre sin datos.

La validación física admisible en esta fase es de **coherencia dimensional y de supuestos**, no de exactitud metrológica.

## 4. Validación dimensional

| Magnitud | Unidad | Dimensión | Error que se verifica |
|---|---|---|---|
| Amplitud, pico, RMS | FS | 1 | Mezclar con Pa o con tensión |
| Cresta | 1 | 1 | Presentarla como nivel |
| Nivel digital | dBFS | 1 | Llamarlo dB SPL o Leq |
| Frecuencia | Hz | T⁻¹ | Confundir Hz con bin |
| Periodo, latencia | s o ms | T | Sumar muestras y segundos |
| Desfase | muestras o s | T | Comparar sin declarar unidad |
| Deriva | ppm | 1 | Confundir ppm con muestras |
| Amplitud espectral | FS | 1 | Duplicar magnitud unilateral |
| Potencia espectral | FS² | 1 | Llamarla densidad |
| Densidad espectral | FS²/Hz | T | Integrar sin Δf |
| Energía de banda | FS² | 1 | Sumar densidades sin Δf |
| SNR | dB | 1 | Promediar niveles como Leq |
| RTF | 1 | 1 | Multiplicar por canales sin declararlo |
| Almacenamiento | bytes | — | Mezclar bytes y muestras |

Controles obligatorios:

- Todo campo publicado declara unidad, escala, origen y redondeo.
- La media aritmética de niveles en dB es una media geométrica en amplitud; no se presenta como `Leq` energético.
- El centinela de silencio del núcleo y el `−120` del adaptador industrial se separan antes de estimar sesgo.
- `Δf` se declara en toda densidad e integración de banda.
- Una conversión de tasa o de canal se declara; no se oculta como “forma canónica”.

## 5. Validación algorítmica

Se inspeccionan invariantes, terminación, complejidad, estabilidad numérica y contratos de borde. No se ejecuta una campaña; se verifica el diseño y se preparan casos para G1.

| Aspecto | Invariante o contrato | IDs |
|---|---|---|
| Determinismo | Misma entrada, configuración y semilla producen el mismo resultado | A, D, E15–E16, P21 |
| Terminación | Todo bucle y recursión tiene cota; no hay espera indefinida sin timeout | E, P |
| Complejidad | El coste declarado no se altera por una ruta de datos no prevista | D, H |
| Estabilidad | Filtros con polos dentro del círculo unitario; covarianza invertible o contraída | D15, M05 |
| Borde numérico | N=0, 1, impar, no potencia de dos; NaN/Inf; DC; Nyquist; cero exacto | D |
| Desbordamiento | Índices, muestras, bytes y contadores no desbordan el tipo declarado | A, E, P |
| Percentiles | Se conservan los tres contratos: `ceil(np)` desde 1, `1+ceil((n−1)p)` y percentil interpolado SQL | E12, M07, H03 |
| Dirección de score | La rareza disminuye `score_samples` en SQL y aumenta su negativo en F06; no se intercambian umbrales | M02–M07 |
| Métrica PR | `pr_auc` es precisión media, no integral trapezoidal | M08–M12 |
| Silencio | Nivel indefinido del núcleo y centinela del adaptador no se promedian juntos | D01–D02, P01 |
| Ventanas solapadas | No se cuentan como réplicas independientes | P08–P11 |
| CSV | Se declara dialecto, fin de línea, anchura y relectura por sección | P14 |
| PDF | Se contrasta contenido numérico, no igualdad de archivo ni fidelidad tipográfica | P15 |

Ejemplo de control obligatorio: en `1…10` con `p=0,90`, los contratos históricos entregan `9`, `10` y `9,1`. La validación no los unifica; verifica que cada ruta conserve el suyo.

## 6. Validación normativa

| Fuente | Qué respalda | Qué no respalda | IDs |
|---|---|---|---|
| IEEE 754 | Formato y semántica numérica | Exactitud del algoritmo | D, H |
| IEEE 1057 / IEEE 1241 | Caracterización del registrador/ADC en su ámbito | Conformidad de AudioSense o del micrófono | E02, E06 |
| AES17 | Convención de nivel de escala completa | dB SPL ni calibración | D01–D02 |
| IEC 61260-1 | Bandas de filtro normalizadas | Que D06/D21/D26 sean filtros de clase | D06, D21, D26 |
| IEC 61672-1 | Prestaciones de sonómetro | Clase del sistema sin calibración | D27 |
| IEC 60942 | Calibrador acústico | Uso no realizado | D27 |
| ISO 1683 / ISO 80000-8 | Magnitudes y referencias | Trazabilidad no demostrada | D01–D27 |
| ISO 11201 | Emisión sonora bajo condiciones previstas | Medición no realizada | D27 |
| ISO/IEC 17025 | Competencia de laboratorio | Acreditación no obtenida | Todo el alcance |
| ISO 5725-1 | Precisión y veracidad | Tolerancia numérica automática | M, P08 |
| ISO/IEC 25010 / 25012 / 25023 | Atributos de calidad, datos y medidas | Conformidad automática | P, H |
| ISO/IEC/IEEE 29119-2 | Proceso de prueba | Aceptación del producto | Todos |
| ISO 32000-1 | PDF 1.7 | Fidelidad del PDF 1.4 declarado | P15 |
| RFC 4180 | Formato CSV | Dialecto exacto del exportador | P14 |
| WCAG 2.2 | Accesibilidad | Conformidad por presencia de SVG | P17 |
| ISO 13374 / 13379 / 13381 / 17359 | Condición, diagnóstico y pronóstico | Implementación validada | M13 |
| ISO 13373-2 / ISO 16063-1 | Vibración y transductores | Presión aérea | E, D27 |
| USB Audio 2.0, Modbus, MQTT, OPC UA | Contratos de protocolo | Compatibilidad eléctrica o metrológica | E01–E09 |

AS-VAL-02 ya advirtió que la consulta fue limitada y que no se verificó conformidad cláusula por cláusula. Este protocolo conserva ese límite: ninguna tabla anterior autoriza una declaración contractual.

## 7. Validación del código fuente

Se inspecciona el SHA congelado, no una rama móvil. El registro incluye SHA-256 por archivo, versión de dependencias, licencia, SBOM y herramienta de análisis.

Controles mínimos:

- Inventario de rutas y superficies expuestas; autenticación y autorización en las rutas de plataforma.
- Ausencia de SQLite, motores sustitutivos, `TestClient`, render estático y mocks en la ruta de evidencia integral.
- Consultas SQL parametrizadas; transacciones y claves de idempotencia declaradas.
- Límites de subida, cuotas, tiempo de espera y tamaño de bloque.
- Ausencia de `eval`/`exec`, comandos de shell construidos con entrada, rutas sin normalizar y escritura fuera del almacenamiento previsto.
- Ausencia de secretos, credenciales, nombres de host, rutas personales o identificadores de fabricante en código, configuración y evidencias.
- Codificación de salida, unidades, redondeo y locale declarados.
- Manejo explícito de NaN/Inf, cero, silencio, recorte y formatos no admitidos.
- Dependencias fijadas; ausencia de actualizaciones silenciosas; modelos y parámetros con hash.
- Registro de errores sin volcar PCM crudo ni datos identificativos.
- Separación entre captura, DSP, persistencia, API, interfaz y exportación; sin etapas ocultas.

Cada hallazgo se clasifica como bloqueante, mayor, menor o informativo. Un bloqueante impide abrir G1. No se aplican correcciones especulativas: primero se demuestra la causa y se autoriza la corrección mínima.

## 8. Registro y aceptación

| Campo del registro | Contenido |
|---|---|
| ID | `AS03-S-<plano>-<n>` |
| Archivo y SHA | Ruta y hash del archivo inspeccionado |
| Línea o rango | Ubicación exacta |
| Plano | Matemático, físico, dimensional, algorítmico, normativo o código |
| Hallazgo | Descripción verificable |
| Causa | Demostrada, no supuesta |
| Severidad | Bloqueante, mayor, menor o informativo |
| Disposición | Cumple, incumple, indeterminado o fuera de alcance |
| Evidencia | Cálculo, cita o inspección que lo respalda |

La compuerta G0 se cierra cuando todos los bloqueantes tienen disposición y el SHA inspeccionado coincide con el SHA que se ejecutará en G1. Un cambio posterior de código invalida la inspección y exige nueva versión.

## 9. Estado

Protocolo estático diseñado, no ejecutado. No se modificó código, no se ejecutaron pruebas y no se emitió dictamen de aceptación.
