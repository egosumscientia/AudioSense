# Fundamentos matemáticos, unidades y supuestos

Este documento fija las ecuaciones que implementa el núcleo DSP y las separa de lo que no está validado. Las referencias `[id]` remiten a `sources.json` y `cards/`.

## 1. Señal y convenciones

Sea `x[n]`, `n = 0..N-1`, una señal real muestreada a `fs` Hz. La amplitud es lineal y normalizada: escala completa digital = `1.0`. No hay calibración a pascals, m/s² ni dB SPL.

| Magnitud | Unidad | Referencia |
|---|---|---|
| Amplitud, RMS, pico | lineal (FS = 1.0) | [nist_sp811e2008], [smith2007dft] |
| Potencia media | amplitud² | [smith2007dft] |
| PSD | amplitud²/Hz | [welch1967], [scipy_signal_1_18_1] |
| dBFS legado | 20·log10(A_rms/1.0) | convención AudioSense |
| dBFS AES17 | 20·log10(A_rms/(1/√2)) | [aes17_2020] |
| dB SPL calibrado | no disponible | — |

La convención legada de AudioSense (`amplitude_to_dbfs`, `power_to_dbfs`) referencia la muestra a escala completa. Para una sinusoide queda **3,0103 dB por debajo** de AES17. `rms_to_dbfs_aes17` implementa la referencia AES17 sin romper el contrato legado.

## 2. DFT y Parseval

DFT completa:

```text
X[k] = Σ_{n=0}^{N-1} x[n] e^{-j 2π k n / N}
```

Parseval para la señal enventanada `w[n]x[n]`:

```text
Σ_n |w[n]x[n]|² = (1/N) Σ_k |X[k]|²
```

`spectral.parseval_energy_error` calcula el error relativo de esta identidad usando FFT completa. Es una verificación numérica exacta, no una estimación.

## 3. Ventanas

Se usan ventanas periódicas (DFT-even) de SciPy/Harris:

```text
Hann:      w[n] = 0.5  - 0.5  cos(2πn/N)
Hamming:   w[n] = 0.54 - 0.46 cos(2πn/N)
Blackman:  w[n] = 0.42 - 0.5  cos(2πn/N) + 0.08 cos(4πn/N)
```

La elección de ventana cambia la fuga espectral y la resolución efectiva [harris1978]. Las definiciones simétricas usadas en algunos textos no son idénticas a estas variantes periódicas.

## 4. Espectro de amplitud, potencia y PSD

Con `X[k] = Σ w[n]x[n] e^{-j2πkn/N}`, `Δf = fs/N`:

- Amplitud de un solo lado:

```text
A[k] = 2|X[k]| / Σ w[n]        (bins interiores)
A[k] =   |X[k]| / Σ w[n]        (DC y Nyquist)
```

Para un tono en un bin, `A[k]` aproxima su amplitud.

- Potencia media por bin:

```text
P[k] = 2|X[k]|² / (N Σ w[n]²)  (bins interiores)
P[k] =   |X[k]|² / (N Σ w[n]²)  (DC y Nyquist)
```

La identidad exacta salvo redondeo es `Σ_k P[k] = Σ(w²x²)/Σ(w²)`, donde x ya incorpora el detrend seleccionado. Solo con ventana rectangular se garantiza la media cuadrática de esa x para cualquier señal. Con eliminación de media, la componente continua original ya no participa.

- PSD:

```text
PSD[k] = P[k] / Δf             [amplitud²/Hz]
```

`spectral.fft_spectrum` devuelve `amplitude`, `power` y `psd` con estas normalizaciones y metadatos de unidades. [welch1967], [smith2007dft], [scipy_signal_1_18_1].

## 5. Welch

Se divide la señal en segmentos de `nperseg` muestras con solapamiento `noverlap`, se elimina la tendencia constante, se aplica una ventana y se promedian las PSD por segmento [welch1967]. Supuestos:

- señal aproximadamente estacionaria en el intervalo analizado;
- ruido/estacionariedad de banda ancha para interpretar la PSD;
- resolución `fs/nperseg` Hz;
- el promediado reduce varianza, no elimina sesgo de ventana.

`spectral.welch_psd` usa `scaling="density"` y devuelve `amplitud²/Hz`. SciPy es contraste de implementación, no autoridad científica [scipy_signal_1_18_1].

## 6. STFT y espectrograma

Para cada frame `m`, con ventana `w` y salto `H = nperseg - noverlap`:

```text
X[m,k] = Σ_n w[n] x[n + mH] e^{-j2πkn/nperseg}
```

La expresión anterior es la suma sin normalizar, con x tras el detrend por trama. Para las ventanas de suma positiva de esta ruta, `scaling="spectrum"` devuelve `Z = X/Σw`, magnitud `abs(Z)` y `power = abs(Z)²`. No duplicar bins interiores como en §4 ni interpretar el resultado como PSD. Resoluciones: `Δf = fs/nperseg`, paso temporal `H/fs`; el tiempo reportado es el centro de ventana. Existe un compromiso tiempo-frecuencia [smith2011sasp]. `boundary=None` y `padded=False` evitan extensión/padding implícitos.

## 7. Filtros Butterworth

Magnitud analógica de orden `M`:

```text
|H(f)| = 1 / sqrt(1 + (f/fc)^{2M})          (lowpass)
|H(f)| = 1 / sqrt(1 + (fc/f)^{2M})          (highpass, f > 0)
```

El diseño digital usa transformada bilineal con prewarping:

```text
Ω = 2 fs tan(π f / fs)
Ωc = 2 fs tan(π fc / fs)
```

Por eso la respuesta digital no coincide con la fórmula analógica en `f`; coincide al evaluarla en `Ω` [butterworth1930], [smith2007filters]. Se usan secciones SOS para estabilidad numérica.

`apply_filter` usa `sosfiltfilt` (fase cero) cuando la señal supera el `padlen` requerido; si es más corta, usa `sosfilt` causal y lo declara en `FilterResult.zero_phase=False`. `frequency_response`/`response_at` verifican magnitud, dB y fase.

## 8. Señal analítica, envolvente y demodulación

```text
z[n] = x[n] + j H{x}[n]
envolvente[n] = |z[n]|
fase[n] = arg z[n]
f_inst[n] = (fase[n+1]-fase[n]) fs / (2π)
```

La media se elimina antes de Hilbert para no confundir DC con envolvente. Para AM `x(t)=A(1+m cos(2πfm t))cos(2πfc t)`, con `|m|<=1`, la envolvente ideal es `A(1+m cos)`. Los bordes de la señal finita tienen transitorios y se excluyen en la validación [smith2007dft], [scipy_signal_1_18_1]. La demodulación de banda usa filtro pasa-banda + Hilbert + paso bajo opcional.

## 9. Características temporales

```text
RMS = sqrt(mean(x²))
pico = max|x|
crest = pico / RMS
energía = Σ x²
potencia = mean(x²)
ZCR = (1/(N-1)) Σ 1{signo(x[n+1]) != signo(x[n])}
```

Asimetría `G1` y curtosis de exceso `G2` ajustadas:

```text
g1 = m3/m2^{3/2};   G1 = sqrt(N(N-1))/(N-2) · g1
g2 = m4/m2² - 3;    G2 = (N-1)/((N-2)(N-3)) · ((N+1)g2 + 6)
```

con `mk = (1/N)Σ(x-media)^k`. La convención de exceso y la advertencia sobre software están en [nist_handbook151]. La tasa de cruces por cero sigue la convención de [tzanetakis2002].

## 10. Características espectrales

Con magnitud `A[k]` y potencia `P[k]`:

```text
centroide = Σ f[k] A[k] / Σ A[k]
ancho     = sqrt(Σ (f[k]-centroide)² A[k] / Σ A[k])
rolloff85 = f[k*]  tal que Σ_{k<=k*} A[k] = 0.85 Σ A[k]
flatness  = exp(mean(log(P[k])))/mean(P[k])   (k != DC)
```

Centroide y rolloff usan ponderación por magnitud, conforme a [tzanetakis2002]. El ancho es una extensión de segundo momento; no se declara validación perceptual. Flatness es la simplificación de banda completa de [johnston1988].

Potencia por banda: `P_banda = Σ_{f∈banda} P[k]`, con `P[k]` de la PSD normalizada; `RMS_banda = sqrt(P_banda)`. Para bandas disjuntas que cubren todos los bins una vez se recupera la suma ponderada de §4. La suma usa potencia por bin, equivalente a PSD multiplicada por Δf.

## 11. Armónicos y bandas laterales

Armónicos en `k f0` (bin más cercano):

```text
A_k = A[bin(k f0)]
THD_amplitud = sqrt(Σ_{k>=2} A_k²) / A_1
THD_dB = 20 log10(THD_amplitud)
```

La definición conceptual de THD sigue [ieee519_2022]; la implementación usa amplitudes de bins y no reproduce el procedimiento normativo completo (RMS, interarmónicos, orden 50, límites).

Bandas laterales de AM en `fc ± m fm`:

```text
A_lower, A_upper = A[bin(fc - m fm)], A[bin(fc + m fm)]
índice_m = (A_lower + A_upper) / A_c
```

Para AM con profundidad `m`, cada banda lateral vale `m A_c/2`; el estimador devuelve `m`. Es una estimación de bin, no una demodulación óptima.

## 12. Canales

Las funciones públicas de una señal exigen un vector 1D. `dsp.as_signal` rechaza matrices; `features_advanced.channel_matrix` separa columnas y `analyze_channels` procesa cada canal con `channel_index`. No hay promediado ni mezcla implícita. Para MIMII de 8 canales, la validación real usa un único canal explícito (canal 0) y lo declara.

## 13. Límites numéricos y casos especiales

- **Alcance de la política de silencio.** La salida industrial de `industrial/fixtures.indicators_for_signal` sustituye el nivel RMS indefinido por −120 dBFS. Es un valor de representación que puede entrar en medias y reglas. No equivale a presión medida.
- **Silencio del núcleo:** espectros y bandas devuelven ceros; dBFS de potencia nula es `None`, no un piso arbitrario. Potencias de banda `<= 1e-20` se consideran nulas.
- **DC:** la media se elimina por defecto; con `detrend=False` el bin DC se reporta sin duplicar.
- **Nyquist:** el bin de Nyquist no se duplica en amplitud ni potencia.
- **Señales cortas:** FFT exige `N>=2`; filtros de fase cero caen a causales si `N<=padlen`; Welch/STFT reducen `nperseg` al tamaño disponible y lo declaran.
- **Invalidos:** NaN/Inf, `fs<=0`, cortes fuera de `(0, fs/2)`, órdenes no válidos, ventanas desconocidas y matrices sin canal explícito producen `ValueError`.
- **Resolución:** la frecuencia se reporta en el centro del bin; armónicos y bandas laterales usan el bin más cercano. La cuantización es `Δf = fs/N` o `fs/nperseg`.
- **Fuga:** las ventanas reducen pero no eliminan fuga; las amplitudes de tonos alineados a bin son exactas, las de tonos entre bins no.

## 14. Tolerancias de validación

| Verificación | Tolerancia | Justificación |
|---|---|---|
| Amplitud FFT de tono alineado | 1e-12 relativo | aritmética float64 y DFT directa |
| Parseval enventanado | 1e-12 relativo | identidad exacta, solo redondeo |
| Integral PSD rectangular | 1e-12 relativo | Parseval |
| Welch vs implementación directa | 1e-11 relativo | mismo algoritmo, distinta implementación |
| Ventanas vs fórmula | 1e-12 absoluto | definición algebraica |
| Butterworth vs analítico prewarped | 1e-12 relativo | misma transformada bilineal |
| Corte Butterworth | 3,0103 dB ± 1e-4 dB | definición de -3 dB |
| Envolvente AM (interior 80 %) | 0,02 absoluto | transitorios de borde y cuantización; resultado real ~4e-12 |
| Frecuencia instantánea | 1 Hz | resolución y borde |
| RMS/crest | 1e-9 / 1e-6 relativo | fórmulas algebraicas |
| Asimetría/curtosis vs fórmulas ajustadas | 1e-12 relativo | mismas fórmulas independientes |
| Bandas, armónicos y laterales | 1e-12 absoluto en tonos alineados | bins exactos |
| Canales | igualdad por canal, sin mezcla | política explícita |

Las tolerancias son criterios de verificación numérica, no de precisión física.
