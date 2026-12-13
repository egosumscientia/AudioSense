# AS-VAL-04 · Validación estática matemática y física

| Campo | Resultado |
|---|---|
| Tipo | Resultado de validación estática, G0 |
| Estado | **RESULTADO LOCAL, PENDIENTE DE APROBACIÓN**; no consolidado |
| Base de software | `ce8fc41` más parche local de AS-VAL-05, no consolidado |
| Protocolo aplicado | AS-VAL-03 v1.0 congelado; G0 |
| Campañas ejecutadas | Ninguna; solo inspección y pruebas focalizadas |
| Tolerancias modificadas | Ninguna |

## 1. Alcance y método

Se contrastaron las formulaciones de [`FOUNDATIONS.md`](FOUNDATIONS.md) con la implementación efectiva de `backend/app/core/`, `backend/app/acquisition/sync.py` y `backend/app/industrial/statistics.py`, y con las referencias científicas de `sources.json` y `cards/`.

Controles aplicados:

1. Lectura focalizada del código que calcula cada magnitud.
2. Contraste con DFT directa, fórmulas de ventana publicadas, Parseval, respuesta Butterworth prewarped, Welch directo y fórmulas ajustadas de asimetría/curtosis.
3. Revisión dimensional y de convenciones: amplitud lineal, potencia, dBFS legado, AES17, PSD, Hz, muestras, segundos y radianes.
4. Revisión de hipótesis, singularidades, condiciones de borde y dominio de validez.
5. Pruebas focalizadas: **90 pruebas DSP/estadísticas y 23 de sincronización**, sin campaña experimental.

Las 8 pruebas PostgreSQL de F15 no afectan las formulaciones matemáticas de esta fase; su ejecución y cierre se documentan en [`AS-VAL-05.md`](AS-VAL-05.md) §1.

El detalle individual por ID está en [`AS-VAL-04_05_VERDICTS.csv`](AS-VAL-04_05_VERDICTS.csv). Este documento explica los dictámenes y las condiciones.

## 2. Convenciones y análisis dimensional

| Magnitud | Unidad implementada | Referencia | Límite |
|---|---|---|---|
| Amplitud, RMS, pico | lineal, FS digital = 1,0 | [nist_sp811e2008], [smith2007dft] | No es presión ni tensión calibrada |
| Potencia media | amplitud² | [smith2007dft] | No es potencia acústica W |
| dBFS legado | `20·log10(A_rms/1,0)` | convención AudioSense | No es AES17; no es dB SPL |
| dBFS AES17 | `20·log10(A_rms/(1/√2))` | [aes17_2020] | Solo digital; no SPL |
| PSD | amplitud²/Hz | [welch1967] | Requiere estacionariedad aproximada |
| Frecuencia | Hz | [smith2007dft] | Resolución `fs/N`; no interpolación |
| Tiempo | s | [smith2007dft] | Reloj digital; no trazabilidad metrológica |
| THD | amplitud/adimensional | [ieee519_2022] | Solo definición conceptual; no límites normativos |

La separación `dBFS ≠ dB SPL` se mantiene en todo el núcleo. D27 queda fuera de alcance: no existe sensibilidad, ganancia, escala del ADC, respuesta frecuencial ni calibración trazable. [ISO 80000-8], [ISO 1683], [IEC 61672-1] e [ISO 11201] se usan como marco, no como certificación.

## 3. Auditoría de ecuaciones D01–D26

| ID | Formulación verificada | Implementación | Referencia | Dominio | Dictamen |
|---|---|---|---|---|---|
| D01 | `RMS = sqrt(mean(x²))` | `dsp.rms_amplitude` | [smith2007dft], [nist_sp811e2008] | Señal real finita | Conforme con condición: convención lineal |
| D02 | `20·log10(RMS/1,0)`; AES17 separado | `dsp.amplitude_to_dbfs`, `rms_to_dbfs_aes17` | [aes17_2020] | Digital, no SPL | Conforme con condición: dos referencias declaradas |
| D03 | DFT con ventana Hann, argmax sin DC, centro de bin | `dsp.dominant_frequency` | [smith2007dft], [harris1978] | Tono aislado; error `≤fs/(2N)` | Conforme |
| D04 | `exp(mean(log P))/mean(P)`, sin DC | `dsp.spectral_flatness` | [johnston1988] | Estacionario; piso `1e-20` | Conforme |
| D05 | Piso de ruido por mediana/ln2 | `dsp.estimate_snr_db` | [nist_handbook151] | Ruido aditivo de banda ancha | Conforme con condición |
| D06 | `P_banda = Σ P[k]`; nivel `10·log10(P_banda)` | `dsp.band_power_levels_dbfs` | [smith2007dft] | Bandas disjuntas; recorte a Nyquist | Conforme |
| D07 | Tendencia y cambio por ventanas | `industrial/alarms.py`, `industrial/statistics.py` | [nist_handbook151] | Cambio medible, no diagnóstico | Conforme con condición |
| D08 | Butterworth pasa-banda, orden 5, SOS | `audio.apply_band_filter` | [butterworth1930] | Régimen tras transitorio causal | Conforme con condición |
| D09 | Umbrales heurísticos de cambio | `industrial/alarms.py` | AS-VAL-02 | Sin calibración por familia | Conforme con condición |
| D10 | Ventanas Hann/Hamming/Blackman periódicas | `spectral.get_window_values` | [harris1978] | Fuga reducida, no eliminada | Conforme |
| D11 | `A[k]=2·abs(X)/Σw`; `P[k]=2·abs(X)²/(NΣw²)` | `spectral.fft_spectrum` | [smith2007dft] | Tono alineado a bin; DC/Nyquist sin duplicar | Conforme |
| D12 | `Σabs(X)² = N·Σ(wx)²` | `spectral.parseval_energy_error` | [smith2007dft] | Identidad exacta salvo redondeo | Conforme |
| D13 | Welch, `scaling="density"`, `Δf=fs/nperseg` | `spectral.welch_psd` | [welch1967] | Estacionariedad aproximada | Conforme |
| D14 | Centroide, ancho y rolloff ponderados por magnitud | `features_advanced.spectral_features` | [tzanetakis2002] | Descriptor tímbrico, no perceptual | Conforme |
| D15 | Butterworth SOS con corte validado | `filters.design_sos`, `apply_filter` | [butterworth1930], [smith2007filters] | `0<f<fs/2`; orden 1–12 | Conforme |
| D16 | Fase cero `sosfiltfilt`; causal declarado si no hay padlen | `filters.apply_filter` | [smith2007filters] | Señal suficientemente larga | Conforme |
| D17 | Envolvente `abs(hilbert(x-mean))` | `envelope.envelope` | [smith2007dft] | AM; bordes excluidos | Conforme con condición |
| D18 | Frecuencia instantánea `diff(unwrap(phase))·fs/(2π)` | `envelope.instantaneous_frequency` | [smith2007dft] | Banda estrecha; borde | Conforme con condición |
| D19 | Cresta, curtosis, asimetría y tiempos de impacto | `features_advanced.time_features` | [nist_handbook151] | Indicador heurístico | Conforme con condición |
| D20 | Forma espectral por descriptores | `features_advanced.spectral_features` | [tzanetakis2002] | Sin validación perceptual | Conforme |
| D21 | Comparación de potencia por bandas | `features_advanced.band_features` | [smith2007dft] | No es filtro de octava IEC 61260-1 | Conforme con condición |
| D22 | THD por amplitudes de bin | `features_advanced.harmonic_features` | [ieee519_2022] | Sin RMS, interarmónicos ni orden 50 | Conforme con condición |
| D23 | Laterales AM `(A_lsb+A_usb)/A_c` | `features_advanced.sideband_features` | [smith2007dft] | AM; bin más cercano | Conforme con condición |
| D24 | Canales separados explícitamente | `features_advanced.channel_matrix` | contrato interno | Sin mezcla implícita | Conforme |
| D25 | Vector de firma reproducible | `signatures.extract_signature` | [tzanetakis2002] | 17 features; sin modelo | Conforme |
| D26 | STFT `Z=X/Σw`, sin duplicar bins | `spectral.stft_spectrogram` | [smith2011sasp] | No es PSD; `A/2` para tono real | Conforme |

## 4. Auditoría M01–M12

| ID | Método | Implementación | Referencia | Condición | Dictamen |
|---|---|---|---|---|---|
| M01 | Tendencia lineal por mínimos cuadrados | `features._slope` | [nist_handbook151] | Ventana suficiente | Conforme |
| M02 | Isolation Forest y estandarización | `training.train_model` | [liu2008] | Fallback declarado si no hay ventanas limpias | Conforme con condición |
| M03 | `score_samples` menor = más anómalo | `anomaly.score_window` | [liu2008] | Dirección explícita | Conforme |
| M04 | Mediana/IQR; desviación si IQR nulo | `detection.RobustStandardizer` | [nist_handbook151] | Features no constantes | Conforme |
| M05 | Mahalanobis con Ledoit-Wolf | `detection.MahalanobisModel` | [mahalanobis1936], [ledoit2004] | `n≥5`; contracción | Conforme |
| M06 | Isolation Forest no supervisado | `detection.fit_detector` | [liu2008] | Solo clase normal | Conforme |
| M07 | Umbral en cuantil de validación | `detection.calibrate_threshold` | [nist_sematech_percentiles] | Especificidad objetivo | Conforme con condición |
| M08 | Calibración Platt | `detection.fit_probability_calibration` | [niculescu2005] | Requiere ambas clases | Conforme con condición |
| M09 | ROC-AUC y precisión media | `evaluation.binary_metrics` | [fawcett2006], [saito2015] | Clase positiva declarada | Conforme |
| M10 | Bootstrap percentil | `evaluation.bootstrap_ci` | [efron1979] | Estratificado por clase; F06 exige agrupación | Conforme con condición |
| M11 | Autoencoder de referencia | `reference/dcase_ae.py` | [dcase2021_baseline_ae] | Investigación; no aceptación | Conforme con condición |
| M12 | Reconstrucción y umbral | `reference/dcase_ae.py` | [dcase2021_baseline_ae] | Investigación; no aceptación | Conforme con condición |

## 5. Hipótesis, singularidades y dominios

- **Estacionariedad:** Welch, PSD y bandas suponen señal aproximadamente estacionaria. Una señal transitoria produce una PSD descriptiva, no una estimación estable.
- **Tono aislado:** la cota `fs/(2N_fft)` aplica a un tono noiseless con argmax y ventana declarada. Con ruido, dos tonos próximos o modulación, el error de frecuencia no está acotado por esa expresión.
- **Tono entre bins:** la amplitud de un tono no alineado sufre scalloping; la energía integrada se conserva, la amplitud del pico no.
- **Nivel:** `0,05 dB` solo aplica a RMS temporal noiseless con `abs(δ)≤0,0114`. No aplica a picos espectrales entre bins ni a señales con ruido.
- **SNR:** el estimador presupone ruido de banda ancha y estacionario. Con ruido coloreado, líneas tonales dominantes o no estacionariedad, el valor es descriptivo.
- **Filtro causal:** `audio.apply_band_filter` usa `sosfilt`; el régimen estacionario es correcto, pero el inicio contiene transitorio. Para nivel de banda en señales cortas debe usarse `filters.apply_filter` con fase cero o descartar el transitorio.
- **Hilbert:** la envolvente y la frecuencia instantánea tienen efectos de borde; se excluyen en la validación.
- **Bandas:** `band_features` no exige bandas disjuntas. Si se solapan, `relative_power` no es aditivo y no debe interpretarse como reparto de potencia.
- **THD:** la implementación usa hasta `n_harmonics` (5 por defecto) y amplitudes de bin; no es el procedimiento normativo completo de IEEE 519.
- **Silencio:** el núcleo devuelve `None` para dBFS de potencia nula y ceros para espectros; el adaptador industrial usa `−120 dBFS` como centinela de representación. No es un nivel físico.
- **dBFS:** la convención legada y AES17 difieren 3,0103 dB para una sinusoide. Toda comparación debe declarar cuál usa.

## 6. Hallazgos y correcciones

No se demostró error en las identidades matemáticas centrales: RMS, Parseval, normalización FFT, Welch, Butterworth prewarped, Hilbert, Mahalanobis, ROC-AUC/PR-AUC ni intervalos t.

Se demostraron discrepancias documentales o de contrato, corregidas en AS-VAL-05:

| Hallazgo | ID afectado | Corrección |
|---|---|---|
| STFT rotulaba «amplitud» sin declarar que `scaling="spectrum"` no duplica el bin unilateral | D26 | Unidad explícita: `A/2` para tono real alineado |
| `training.train_model` decía entrenar solo con ventanas limpias, pero aplicaba fallback | M02 | Docstring corregido y campo `training_quality` |
| `estimate_phase_delay` se denominaba «pendiente de fase» y usaba un solo bin | E18 | Método renombrado a `dft_phase_single_bin_narrowband` |
| `estimate_delay` atribuía la incertidumbre a bootstrap/jackknife | E18 | Documentado como error estándar entre segmentos |
| `correlate_variable` no validaba tiempos crecientes | E20 | `ValueError` si `diff(times)≤0` |

Ninguna corrección alteró una tolerancia congelada, un umbral F o un presupuesto H.

## 7. Resultado por ID

El CSV [`AS-VAL-04_05_VERDICTS.csv`](AS-VAL-04_05_VERDICTS.csv) contiene 206 filas: 103 IDs × 2 fases.

| Dictamen AS-VAL-04 | Registros |
|---|---:|
| Conforme | 20 |
| Conforme con condición | 27 |
| No aplica (sin formulación matemática) | 43 |
| Condición pendiente (G4) | 10 |
| Exclusión justificada | 3 |
| **No conformidad matemática demostrada** | **0** |

Los 43 «no aplica» no son exclusiones: son capacidades de adquisición, integración, persistencia o interfaz sin ecuación propia, verificadas en AS-VAL-05. Los 10 H quedan pendientes de G4. D27, M13 y P20 conservan su exclusión justificada.

## 8. Conclusión

**AS-VAL-04: conforme en el alcance estático matemático y físico, con condiciones declaradas.** No se encontró defecto en las ecuaciones centrales ni se modificó el protocolo congelado. Las limitaciones de dominio (estacionariedad, tono aislado, dBFS, filtro causal, bandas disjuntas, THD no normativo, bootstrap no agrupado) quedan explícitas y no se convierten en aceptación física.

La aceptación de una capacidad requiere además AS-VAL-05, la cadena real G3 y, para H, G4. Este documento no declara conformidad instrumental, metrológica ni industrial.

## 9. Referencias

[smith2007dft], [harris1978], [welch1967], [butterworth1930], [smith2007filters], [smith2011sasp], [tzanetakis2002], [johnston1988], [aes17_2020], [ieee519_2022], [ieee1057], [ieee1241], [ieee754_2019], [nist_handbook151], [nist_sematech_percentiles], [mahalanobis1936], [ledoit2004], [liu2008], [fawcett2006], [saito2015], [efron1979], [student1908], [welch1947], [cohen1988], [niculescu2005], [iso80000_8], [iso1683], [iec61672_1], [iso11201], [iso17025], [gum100], [iso5725_1], [shannon1949].
