# AS-VAL-03-D · Validación dinámica independiente

| Campo | Estado |
|---|---|
| Tipo | Protocolo de validación dinámica |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 4 |
| Ejecución | Ninguna en esta fase |
| Herramientas previstas | GNU Octave, SoX, FFmpeg, R; PostgreSQL 16 como contraste de persistencia |

## 1. Objetivo e independencia

El objetivo es comprobar que los cálculos de AudioSense coinciden con oráculos externos y con identidades de fórmula cerrada, sin comparaciones circulares. La regla central es que **la referencia nunca se deriva de la salida de AudioSense**.

Controles de independencia:

- El oráculo se ejecuta en un proceso separado, fuera de la cadena AudioSense.
- No comparte rutinas DSP, cachés, resultados intermedios ni estado con la aplicación.
- Las entradas se hashean antes de cualquier mezcla, remuestreo o conversión.
- La ventana, rejilla, fase, normalización, filtros, tratamiento de extremos y redondeo se congelan antes de abrir la comparación.
- No se alinea la referencia por el resultado que se pretende verificar.
- SciPy no es oráculo único ni autoridad científica; solo contraste secundario.
- No se usan bancos, particiones ni derivados de F04–F06.
- No se usan mocks de infraestructura como evidencia.

Auditoría de dependencias: AudioSense usa `librosa` y `soundfile` para carga y análisis. Por ello, para PCM el oráculo primario de decodificación será la biblioteca estándar (`wave`/`struct`), no FFmpeg, SoX, `librosa` ni `soundfile`. FFmpeg y SoX quedan como contraste de formato; en códec con pérdida no se compara muestra a muestra y se declara la dependencia. `librosa`, `soundfile`, SciPy y FFmpeg no se usan como verdad única.

## 2. Papel de cada herramienta

| Herramienta | Uso admisible | Límite |
|---|---|---|
| GNU Octave | Suma directa de DFT, fórmulas cerradas, respuesta de filtros, remuestreo de referencia, cálculo de identidades | No es verdad física; su implementación también se declara |
| SoX | Contrato de formatos, `stat`, conversión de tasa, canales, recorte, concatenación, cuantización | Su remuestreador es una implementación, no un patrón absoluto |
| FFmpeg | Decodificación, formatos, `astats`, mezcla de canales, remuestreo | No se usa como único oráculo de DSP |
| R | Estimadores, percentiles, bootstrap, contrastes y potencia | No sustituye la instrumentación física |
| PostgreSQL 16 | Agregados, ventanas, transacciones e instantáneas | No sustituye la API ni el navegador |
| Chromium | DOM, SVG, consola y tiempos de interfaz | Pertenece a G3, no a esta compuerta |

La versión exacta de cada herramienta se fija antes de G1 y se registra en el manifiesto. Una actualización posterior invalida la comparación correspondiente.

## 3. Suite de señales

Todas las señales se generan externamente, en PCM canónico, con parámetros y semilla registrados. Cada archivo conserva SHA-256, fs, canales, formato, longitud, índice inicial y origen.

| Señal | Parámetros | Propósito | IDs |
|---|---|---|---|
| Silencio | Ceros exactos, 0,1 s y 1 s | Centinela y denominadores | D01–D04, P01 |
| DC | Amplitud 0, 0,5 y 1 | Detrend, fuga y media | D01, D11–D12 |
| Impulso | Unitario en posiciones 0, centro y final | Respuesta, fase y ventana | D14–D16, D19 |
| Seno en bin | 1000 Hz, fs 16 kHz, N=1024, A=1; 0,5; 0,25 | Nivel, RMS, pico y cresta | D01–D03 |
| Seno fuera de bin | 1000,5 Hz y 1234,5 Hz | Fuga y pico espectral | D03, D20 |
| Nyquist par e impar | N par e impar; componente en fs/2 | Borde espectral | D03, D20 |
| Dos tonos | 1000 Hz y 2000 Hz, amplitudes distintas | Separación y dominancia | D03, D11 |
| AM | Portadora 1000 Hz, moduladora 50 Hz, índice 0,5 | Laterales y envolvente | D17–D18, D23 |
| Chirp | 100 Hz a 7000 Hz, 1 s, fase congelada | Tiempo-frecuencia y remuestreo | D26, E17 |
| Ruido blanco | Semilla registrada, varianza conocida | Piso, SNR y densidad | D04–D06, D13 |
| Ruido coloreado | Pendiente declarada, semilla registrada | Bandas y falsos avisos | D05–D09 |
| Escalón | Amplitud y tiempo conocidos | Detección de cambio | D07, D09 |
| Recorte | Seno con pico 1,5 FS | Saturación declarada | E11 |
| Pérdida y duplicado | Bloque omitido y repetido por cada 1000 | Integridad | E16, H10 |
| Matriz de formato | PCM16/24/32, float32, mono/estéreo, 16/44,1/48 kHz | Decodificación y forma canónica | A02–A03, D24 |

La suite no se limita a señales favorables. Incluye ceros, DC, Nyquist, tonos desplazados, impulsos, AM, ruido con semilla y un fallo inducido de integridad. La captura industrial independiente se añadirá solo tras la admisión documental de un banco elegible en [`AS-VAL-03_CORPORA.md`](AS-VAL-03_CORPORA.md).

## 4. Matriz de comparación

| Ruta AudioSense | Oráculo independiente | Comparación | Clave |
|---|---|---|---|
| DFT/FFT | Suma directa en Octave | Complejos, índices y longitud | X + N |
| Nivel, RMS, pico, cresta | Fórmula cerrada; `sox stat` y `ffmpeg astats` como contraste secundario | Magnitudes y dBFS | N + V |
| Pico espectral | Búsqueda directa sobre DFT de Octave | Bin y frecuencia | `≤fs/(2N_fft)` con argmax; tono aislado noiseless |
| Parseval y densidad | Identidad de `FOUNDATIONS.md` y suma independiente | Energía e integral con Δf | N |
| Filtros | Respuesta calculada en Octave | Coeficientes y magnitud | N; sin umbral adicional |
| Remuestreo | Octave y SoX con la misma entrada | Pico y RMS relativo | N; F09.8 |
| Desfase y deriva | Retardo/deriva programados | Muestras y ppm | ≤1 muestra; ≤1 ppm |
| Características | Suma o fórmula independiente | Vector de rasgos | N |
| Estadística | R | AUC, PR-AUC, IC, percentiles | F + N |
| Persistencia | SQL directo en PostgreSQL 16 | Conteos, bytes, hashes y agregados | X + N |

La comparación se hace primero sobre elementos discretos —IDs, conteos, máscaras, bytes, decisiones— y solo después sobre números. Un fallo discreto invalida la comparación numérica de esa ruta.

## 5. Tolerancias y justificación

| Aspecto | Tolerancia | Origen |
|---|---|---|
| Números float64 | `≤10⁻⁹ + 10⁻⁶·\|referencia\|` | Clave N de AS-VAL-02 |
| P21 con el mismo oráculo | `≤10⁻⁸` absoluto | AS-VAL-01.3 |
| Pico aislado | `≤fs/(2N_fft)` con argmax | Cota de cuantización de rejilla; solo tono aislado noiseless |
| Niveles definidos | `≤0,05 dB` si `\|δ\|≤0,0114` | Requisito de proyecto para RMS temporal noiseless; no aplica a espectro off-bin ni ruido |
| Retardo entero | `≤1 muestra` | AS-VAL-02 E18–E19 |
| Deriva programada | `≤1 ppm` | AS-VAL-02 E18–E19 |
| Remuestreo | Pico `<10 Hz`; RMS relativo `<0,02` | F09.8, validado en su alcance |
| Correlación con proceso | `\|r\|>0,98`; error de retardo `<0,02 s` | F09.8 |
| Detección | ROC-AUC ≥0,75; PR-AUC ≥0,65; sensibilidad ≥0,60; especificidad ≥0,80 | Clave F de AS-VAL-02 |
| Presentación | Media unidad de la última cifra publicada | Clave V de AS-VAL-02 |

“0,5 bin” se conserva solo como abreviatura cuando `N_fft=N`; el criterio es `fs/(2N_fft)`. El nivel `0,05 dB` no es una tolerancia espectral general: se limita a RMS temporal noiseless con `|δ|≤0,0114`, y para pico/cresta exige muestreo coherente o interpolación validada. Fuera de ese dominio se reporta la diferencia con N o con IC. Ver [`AS-VAL-03.2`](AS-VAL-03.2.md) §2.

No se añaden tolerancias nuevas. Si una comparación requiere una tolerancia física T inexistente, el resultado es **indeterminado** y se documenta la brecha. La equivalencia numérica no se presenta como validación metrológica.

## 6. Procedimiento

1. Congelar SHA de AudioSense, versiones de herramientas, parámetros, semillas y tolerancias.
2. Generar la suite externa y calcular SHA-256 de cada entrada.
3. Ejecutar el oráculo independiente y conservar comandos, salida y versión.
4. Ejecutar la ruta AudioSense sobre la misma entrada, sin modificar la configuración.
5. Comparar primero lo discreto y luego lo numérico.
6. Registrar cumple, incumple, indeterminado o fuera de alcance.
7. Detenerse en la primera divergencia y conservarla con evidencia mínima.
8. No repetir hasta obtener un resultado favorable ni ajustar parámetros después de ver la salida.

## 7. Repeticiones

- Señales deterministas: una ejecución y un oráculo. Solo se repite si aparece no determinismo.
- Señales estocásticas: el número de realizaciones se fija por precisión del IC o potencia antes de abrir. No se usa una convención fija como sustituto del cálculo.
- Una repetición invalidada por reloj, hash o versión no cuenta como resultado; se documenta la invalidación.
- No se promedian fallos con éxitos.

## 8. Criterio de detención y corrección

Un fallo bloqueante detiene G1. La corrección solo procede después de demostrar la causa, autorizar el cambio mínimo y registrar nueva versión. Quedan prohibidos los ciclos reiterativos de diagnóstico y las correcciones especulativas. Si la causa exige ampliar el alcance, la fase se detiene.

## 9. Evidencia

Cada comparación produce un registro con: caso, entrada y SHA, oráculo y versión, comando, salida, resultado AudioSense, tolerancia aplicada, dictamen, hora UTC y responsable por código de rol. La custodia se rige por [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md).

## 10. Estado

Protocolo dinámico diseñado, no ejecutado. No se generaron señales, no se invocaron herramientas y no se emitió dictamen.
