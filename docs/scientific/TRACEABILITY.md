# Matriz de trazabilidad científica

Cada fila vincula una fuente externa con la ecuación implementada, el código, la prueba y el resultado verificable. Una coincidencia numérica no demuestra validez física ni diagnóstica.

| Fuente | Ecuación / sección | Implementación | Prueba | Resultado |
|---|---|---|---|---|
| [smith2007dft], [welch1967] | DFT y Parseval, `FOUNDATIONS.md` §2 | `core/spectral.py: fft_spectrum, parseval_energy_error` | `test_dft_directa_contra_fft_spectrum`, `test_parseval_exacto_para_ventanas` | Amplitud 0,5000000000000001; error Parseval 0,0 |
| [welch1967] | PSD e integral, §4–§5 | `core/spectral.py: psd_integral` | `test_integral_psd_coincide_con_potencia_media` | Relación 2,22e-16 |
| [harris1978] | Ventanas periódicas, §3 | `core/spectral.py: get_window_values` | `test_ventanas_periodicas_contra_formula` | Error <= 1e-12 |
| [welch1967] | Welch, segmentos y promedio, §5 | `core/spectral.py: welch_psd` | `test_welch_contra_implementacion_directa`, `test_welch_psd_tono_y_resolucion` | PSD vs Welch directo 1e-11; integral 6,66e-16 |
| [smith2011sasp] | STFT y ejes, §6 | `core/spectral.py: stft_spectrogram` | `test_stft_primer_frame_contra_dft_directa`, `test_stft_ejes_y_tono` | Primer frame 1e-12; tiempo inicial 0,008 s |
| [butterworth1930], [smith2007filters] | Butterworth y bilineal, §7 | `core/filters.py: design_sos, apply_filter, frequency_response` | `test_butterworth_contra_analitico_prewarped`, `test_respuesta_en_corte_es_menos_3_db` | Relación 1e-12; corte -3,0103 dB |
| [smith2007dft] | Señal analítica y envolvente, §8 | `core/envelope.py: envelope, demodulate_amplitude` | `test_envolvente_am_coincide_con_teoria`, `test_frecuencia_instantanea_de_tono` | Error máximo interior 4,07e-12; frecuencia 1 Hz |
| [nist_handbook151], [smith2007dft] | RMS, potencia, asimetría y curtosis, §9 | `core/features_advanced.py: time_features` | `test_caracteristicas_temporales_de_tono`, `test_asimetria_y_curtosis_contra_formulas_ajustadas` | RMS 0,353553; crest 1,414214; fórmulas 1e-12 |
| [tzanetakis2002] | Centroide, rolloff y ZCR, §10 | `core/features_advanced.py: spectral_features, time_features` | `test_descriptores_espectrales_de_tono_y_ruido` | Tono: centroide 1000 Hz, rolloff 1000 Hz |
| [johnston1988] | Flatness, §10 | `core/dsp.py: spectral_flatness`; `features_advanced.spectral_features` | `test_flatness_distingue_tono_de_ruido`, `test_descriptores...` | Tono < 0,01; ruido > 0,3 (simplificación de banda completa) |
| [smith2007dft], [welch1967] | Potencia por banda, §10 | `core/features_advanced.py: band_features` | `test_potencia_por_bandas_y_parseval` | Banda 500–1500 Hz: 0,125; suma = media cuadrática |
| [ieee519_2022] | THD conceptual, §11 | `core/features_advanced.py: harmonic_features` | `test_armonicos_y_thd` | Amplitudes 0,5/0,25/0,1; THD 0,538516 (no conformidad normativa) |
| [smith2011sasp] | Bandas laterales AM, §11 | `core/features_advanced.py: sideband_features` | `test_bandas_laterales_am` | Laterales 0,25/0,25; índice 0,5 |
| [aes17_2020], [nist_sp811e2008] | dBFS y unidades, §1 | `core/dsp.py: amplitude_to_dbfs, rms_to_dbfs_aes17` | `test_dbfs_de_referencias`, `test_dbfs_aes17...`, `test_dbfs_aes17_contra_definicion` | Sinusoide FS = 0 dBFS AES17; legado 3,0103 dB menor |
| Política de canales F05 | 1D explícito, §12 | `core/dsp.py: as_signal`; `features_advanced: channel_matrix, analyze_channels` | `test_dsp_basico_rechaza_matriz_sin_canal_explicito`, `test_analyze_channels...` | Matriz 2D rechazada; canales procesados por separado |
| Sin fuente externa | Umbrales heurísticos | `core/heuristics.py: heuristic_reasons` | Pruebas de contrato existentes | **No validado**; solo tamizaje |
| Sin fuente externa | SNR por piso espectral | `core/dsp.py: estimate_snr_db` | Pruebas de contrato existentes | **No validado**; supuestos no calibrados |
| MIMII F04 + AudioSense Core | Validación real | `features_advanced`, `filters`, `spectral`, `envelope` | `docs/evidence/f05/f05_dsp_validation.json` | 24 archivos, 192 análisis de canal, todo finito; partición train, 0 usos de evaluation |
| Benchmark local | Rendimiento indicativo | FFT/Welch/STFT/filtro/envelope/8 canales | `scripts/f05_benchmark.py`; `docs/evidence/f05/benchmark.json` | FFT 2,6 ms; Welch 4,6 ms; STFT 1,4 ms; filtro 3,2 ms; 8 canales 86,9 ms (10 s, 16 kHz; mejor de 3) |

### F06 — detección de anomalías

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [mimii2019] | Dataset, condiciones y familias | `scripts/f06_train_eval.py`; manifiestos F06 | `docs/evidence/f06/f06_import_summary.json` | 3.840 clips, 16 activos, 12 recursos; validación de importación correcta |
| [mahalanobis1936], [ledoit2004] | Distancia y covarianza regularizada, `DETECTION_FOUNDATIONS.md` §3 | `core/detection.py: MahalanobisModel` | `test_mahalanobis_manual_identity`, pipeline F06 | Distancia manual correcta; detección MIMII no cumple criterios |
| [liu2008] | Isolation Forest, §4 | `core/detection.py: IsolationForest` | `test_isolation_forest_es_reproducible`, pipeline F06 | Reproducible; detección MIMII no cumple criterios |
| [saito2015], [fawcett2006] | ROC-AUC y PR-AUC, §8 | `core/evaluation.py: binary_metrics` | `test_metricas_perfectas_e_invertidas` | Perfecto 1,0; invertido 0,0 |
| [efron1979] | Bootstrap, §8 | `core/evaluation.py: bootstrap_ci` | `test_bootstrap_reproducible_y_ordenado` | Reproducible; intervalos ordenados |
| [niculescu2005] | Calibración y Brier, §9 | `core/detection.py: fit_probability_calibration`; `evaluation.calibration_bins` | `test_calibracion_de_probabilidades_es_monotona`, `test_calibracion_y_brier` | Probabilidades monótonas; Brier/ECE calculados |
| [chandola2009] | Separación detección/diagnóstico/pronóstico | Salida `detection_output: anomaly_detection`; documentación | Revisión de contratos | No se emite diagnóstico ni pronóstico |
| MIMII F06 | Evaluación cross-asset retenida | `scripts/f06_train_eval.py`; `docs/evidence/f06/` | 4 familias × 3 SNR, 1.000 bootstrap | **0/4 familias cumplen detección; no se declara detección validada** |
| Sintético F06 | Verdad conocida | Mismos detectores y métricas | `docs/evidence/f06/f06_synthetic_validation.json` | ROC-AUC 0,998; PR-AUC 0,998; pipeline correcto |

### F06.1 — causas y alternativa tiempo-frecuencia

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [mimii2019], [dcase2020_task2] | Referencia normal del activo, §11 | `scripts/f06_1_tf_experiment.py` | `docs/evidence/f06_1/f06_1_tf_experiment.json` | Intra-activo: AUC mediana 0,900/0,789/0,930/0,522; media 0,785 |
| [dcase2021_task2], [mimiidue2021] | Desplazamiento de dominio, §11 | Diagnóstico de varianza y clasificador de dominio | `docs/evidence/f06_1/f06_1_diagnostics.json` | Varianza media por activo 0,394 vs condición 0,005; dominio AUC 0,825 |
| [nist_handbook151] | Varianza entre grupos/ANOVA descriptiva | `scripts/f06_1_diagnose.py: shared_variance` | Evidencia de diagnóstico | Cuotas de varianza por activo/condición/SNR |
| [hosmer2013] | Regresión logística | Clasificadores de dominio/SNR del diagnóstico | Evidencia de diagnóstico | Dominio AUC 0,825; SNR exactitud 0,783 |
| [smith2011sasp] | STFT y bandas, `FOUNDATIONS.md` §6 | `core/timefreq.py: log_band_spectrogram` | `test_timefreq.py` | Forma/ejes/finitud; banda dominante cerca del tono |
| [mahalanobis1936], [ledoit2004] | Mahalanobis sobre fotogramas T-F, §3 | `scripts/f06_1_tf_experiment.py` | Evidencia T-F | Entre activos: AUC media 0,539; alternativa no resuelve dominio |
| Protocolo de F06.1 | Confirmación con activos no vistos | Documento F06.1 | Revisión de particiones | **Bloqueo:** no quedan activos no vistos; no se declara detección |

### F06.2 — banco independiente

| Fuente | Ecuación / sección | Implementación | Evidencia | Resultado |
|---|---|---|---|---|
| [mimiidue_dataset], [mimiidg_dataset] | Registros, licencias y estructura de datos | `scripts/f06_2_download.py`, `scripts/f06_2_inventory.py` | `docs/evidence/f06_2/` | 15/15 archivos, 54.432 WAV inventariados, 45 activos |
| [mimii2019] | Independencia respecto del banco original | Auditoría CRC32+tamaño y SHA-256 de muestras | `archive_inventory.json`, `sample_manifest.json` | 0 candidatos CRC y 0 solapamientos SHA |
| Protocolo F06 | Criterios originales y separación intra/entre activos | `partition_plan.json` | `asset_inventory.json` | DUE 00/01 desarrollo, 02 reservado; DG external confirmatorio |
| Licencias | CC BY-NC-SA 4.0 / CC BY 4.0 | `LICENSES.md` | Registros oficiales de Zenodo | DUE no comercial; DG atribución |

### F06.3 — detector personalizado y confirmación

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [smith2011sasp], [smith2007dft] | STFT log-band + delta temporal | `core/timefreq.py`, `scripts/f06_3_develop.py` | `test_timefreq.py`, desarrollo | Representación finita; configuraciones evaluadas |
| [mahalanobis1936], [ledoit2004] | Mahalanobis por activo/condición | `core/detection.py`, scripts F06.3 | Desarrollo 12 activos | 3/4 familias cumplen en desarrollo; valve no |
| [dcase2021_baseline_ae], [dcase2022_baseline_ae], [dcase2022_task2] | Contraste AE log-mel / domain generalization | Documentación F06.3 | Revisión metodológica | Alternativa lineal eficiente; no equivalencia con AE |
| [saito2015], [fawcett2006], [efron1979] | ROC-AUC, PR-AUC y bootstrap | `core/evaluation.py`, `scripts/f06_3_confirm.py` | Confirmación única | 0/5 familias cumplen criterios primarios |
| Licencias F06.2 | DUE no comercial; DG CC BY 4.0 | `scripts/f06_3_*` | Revisión de datos usados | DUE no usado; DG usado solo en confirmación |

### F06.4 — autoencoder oficial DCASE 2022

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [dcase2022_baseline_ae], [dcase2022_task2] | Arquitectura 640→4×128→8→4×128→640, log-mel 128×5, gamma 0,90 | `app/reference/dcase_ae.py`, `scripts/f06_4_ae.py` | `test_reference_dcase_ae.py` | Arquitectura/forma/umbral verificados; sin contraste numérico independiente del AE — **No validado como estimador** |
| [smith2011sasp] | STFT/mel y ventanas | `app/reference/dcase_ae.py` | Test de features | Vectores 640 finitos; log-mel sin contraste numérico independiente en R01 — limitación declarada |
| [saito2015], [fawcett2006], [efron1979] | ROC/PR/bootstrap | `core/evaluation.py` | `ae_metrics.json` | 0/4 familias cumplen criterios |
| MIMII original F04 | Misma partición de test que F06.3 | `scripts/f06_4_ae.py` | `docs/evidence/f06_4/` | AE 326,1 s; sin superar a F06.3 |

### F08 — laboratorio virtual y sensores

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [nist_sp811e2008], [smith2007filters] | Ganancia, ancho de banda, cuantización y muestreo | `app/lab/sensors.py` | `test_f08_lab.py` | Ganancia exacta; ruido 0,43 % error; cuantización declarada |
| [iso16063_1], [ieee21451_4] | Sensibilidad y metadatos de transductor | `SensorSpec`, metadatos TEDS-like | Evidencia F08 | Sensores sintéticos, calibración pendiente |
| [smith2007dft], [smith2011sasp], [harris1978] | Tono, armónicos, AM, impulsos, resonancia | `app/lab/sources.py`, `scenarios.py` | Tests y `f08_validation.json` | Frecuencia 0 Hz error; armónicos <10 %; modulación 0 Hz error |
| Contratos F08 | Adquisición por bloques y alarmas deterministas | `acquisition.py`, `alarms.py` | `test_f08_lab.py` | 5/5 reconstrucción; alarmas `measurement_change`, no diagnóstico |

### F09 — AudioSense Edge

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [rfc5905] | Offset y retardo NTP, §8 | `app/edge/clock.py: TimeSyncSample, ClockSynchronizer` | `test_ntp_offset_y_retardo_analiticos` | Offset 3.950 ns; retardo 100 ns |
| [rfc3550] | Jitter de interarribo, §6.4.1 y A.8 | `app/edge/clock.py: JitterEstimator` | `test_jitter_rfc3550_valor_calculado` | Secuencia 0; 0; 0,625; 0,5859375 |
| [nist_handbook151] §7.2.6.2 | Percentil por rango cercano, convención interna | `app/edge/clock.py: nearest_rank_percentile` | `test_percentil_rango_cercano_nist` | p50=5; p95=10 sobre 1..10 |
| [peterson1961crc], [nist_fips180_4] | CRC32 y SHA-256 | `app/edge/storage.py: _encode_record, _decode_record` | `test_checksums_vectores_conocidos_y_corrupcion` | CRC32("123456789")=0xCBF43926; corrupción detectada |
| [mohan1992aries], [rfc9110] | Registro previo, recuperación e idempotencia | `app/edge/storage.py: recover, SegmentStore.append` | `test_recuperacion_trunca_cola_y_deduplica` | Cola truncada; replay rechazado; orden preservado |
| [rfc3550] | Secuencia, duplicado y hueco | `app/edge/clock.py: SequenceTracker` | `test_secuenciador_hueco_y_duplicado` | Hueco 2; duplicado rechazado |
| Protocolo F09 | Pérdida explícita y buffer acotado | `app/edge/buffer.py`, `service.py` | `test_servicio_saturacion_sin_perdida_silenciosa` | 54 expulsados; invariante de pérdida verdadera |
| Protocolo F09 | Desconexión, reconexión y salud | `app/edge/monitor.py`, `simulated.py` | `test_servicio_desconexion_reconexion_y_duplicado` | Hueco 3; duplicado 1; estado online |
| Evidencia F09 | Cinco escenarios reproducibles | `scripts/f09_simulate.py` | `docs/evidence/f09/f09_validation.json` | 17/17 comprobaciones; repetibilidad 5/5 |

### F10.3 — comparación e incertidumbre

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [student1908], [nist_handbook151] | IC95 de la media con t | `app/industrial/statistics.py: confidence_interval` | `test_intervalo_de_confianza_analitico` | Media 3; s=√2,5; t=2,776445; semiancho 1,963243 |
| [welch1947] | Diferencia de medias con varianzas desiguales | `statistics.py: welch_test` | `test_welch_contrastado_con_formula_y_referencia` | t=-1,897367; p=0,107531; gl=5,882353; contraste SciPy |
| [cohen1988] | d de Cohen con desviación combinada | `statistics.py: cohen_d` | Test de Welch | d=-1,2; etiqueta descriptiva |
| [nist_handbook151] | Suficiencia por semiancho del IC | `compare_metric` | `test_suficiencia_muestral_se_declara` | n=2 insuficiente; sin conclusión |
| [smith2007dft] para espectro, coseno interno | Comparación de bandas y espectros | `app/industrial/compare.py` | `test_comparacion_de_senales_bandas_y_espectros` | 5 bandas; similitud coseno en [0,1] |
| Evidencia F10.3 | 13 comprobaciones numéricas | `scripts/f10_validate.py --wave 3` | `f10_3_analysis.json` | 13/13 verdaderas |
| F10.4 | Informe reproducible con evidencia, unidades y limitaciones | `app/industrial/reports.py`, `reports.py: report_text_lines` | `test_informe_reproducible_con_evidencias_y_unidades` | SHA-256 estable; 24 señales; idempotente |
| F10.5 | Exportación fiel CSV/PDF | `app/industrial/export.py` | `test_csv_conserva_unidades_procedencia_y_valores`, `test_pdf_estructura_xref_y_contenido` | Bytes deterministas; xref válido; valores 1e-12 |

### F11 — aplicacion Android nativa

| Fuente | Ecuacion / seccion | Implementacion | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [nist_fips180_4] | SHA-256 del payload (FIPS 180-4) | `android/.../acquisition/Contract.kt: Integrity.sha256Hex` | `ContractTest.sha256MatchesFips180PublishedVector` | SHA-256("abc") = `ba7816bf...f20015ad` |
| [peterson1961crc] | CRC32 de registro (codigo ciclico) | `android/.../acquisition/SegmentStore.kt: encodeRecord/recover` | `ContractTest.crc32MatchesPublishedCheckValue` | CRC32("123456789") = 0xCBF43926 |
| [ieee754_2019] | float64 little-endian | `Contract.kt: payloadBytes`; `SegmentStore` | `ContractTest.littleEndianPayloadIsIeee754`; `payloadHashMatchesIndependentPythonVector` | 1.0 -> `00 00 00 00 00 00 F0 3F`; hash independiente coincide |
| [mohan1992aries], [rfc9110] | Recuperacion, registro previo e idempotencia | `SegmentStore.kt: recover, append` | `SegmentStoreTest.duplicateBlockIsRejectedAndIdempotentAfterReopen`, `recoveryTruncatesOnlyCorruptTail` | Duplicado rechazado; cola truncada; 61 bloques recuperados sin perdida ni duplicacion |
| Contrato F09 | Formato `ASB1`, secuencia, gaps y buffer acotado | `Contract.kt`, `Pipeline.kt`, `SegmentStore.kt` | `SegmentStoreTest.writesF09RecordAndRecoversBlocks`, `BufferAndPipelineTest` | Formato compatible; gaps explicitos; politica drop/reject probada |
| [microsoft_riff_wave], [aes17_2020] | WAV PCM16 mono y amplitud digital FS=1.0 | `Sources.kt: WavEncoder` | `ContractTest.wavHeaderIsCanonicalPcm16Mono`; POST /analyze real | Cabecera 16000 Hz, 16 bits, 200 bytes datos; analisis del backend recibido |
| Sin fuente externa | Sincronizacion con servidor | No implementada: F09/F10 no definen ingesta | Revision de contratos | **No validada**; solo persistencia y verificacion local |
| Politica F10 | Unidades y procedencia | Etiquetas `dBFS != SPL`, `synthetic/real`, `heuristic_estimate` | Capturas de emulador; `/analyze` | Sin presentar dBFS como SPL ni heuristica como diagnostico |

## Estado de validación

- **Verificado numéricamente:** DFT/Parseval, normalizaciones, ventanas, Welch, STFT, Butterworth, envolvente Hilbert, métricas temporales, centroide/rolloff, flatness, bandas, armónicos y bandas laterales.
- **Verificado con grabaciones reales:** procesamiento de 24 muestras MIMII (4 familias × 3 SNR × 2 condiciones), 8 canales por archivo; no se usó la partición de evaluación.
- **No validado:** umbrales heurísticos, estimador de SNR, capacidad de detección/diagnóstico, calibración física, procesamiento de arreglo de micrófonos, dB SPL.
- **F06 no validado:** los criterios pre-registrados de detección no se cumplen en MIMII para ninguna familia (0/4); la validación sintética solo demuestra el pipeline.
- **F06.1:** causa demostrada de desplazamiento entre activos; la alternativa T-F intra-activo es prometedora (3/4 familias >0,75 AUC) pero la generalización entre activos falla y no hay activos no vistos para confirmación.
- **F06.2:** banco independiente preparado y auditado; aceptado en alcance de datos.
- **F06.3:** detector personalizado desarrollado y congelado; confirmación única en MIMII DG con 0/5 familias que cumplen criterios; F06 sigue no aceptada.
- **F06.4:** autoencoder oficial DCASE 2022 ejecutado una vez; 0/4 familias cumplen criterios y no supera a F06.3 en la misma partición de test.
- **F08:** laboratorio virtual y adquisición validados en repetibilidad, exactitud numérica, contratos y aislamiento; sensores simulados sin calibración física. **Aceptada** en alcance software.
- **F09:** adquisición continua validada en cinco escenarios; pérdida explícita con invariante `esperados = persistidos + perdidos`; recuperación con truncado de cola y replay idempotente. La latencia usa reloj virtual y no mide el sistema operativo real. **Aceptada** en alcance software.
- **F10.1–F10.6:** dashboard, históricos, comparación, informes, exportación y plano validados con 38 pruebas; unidades y procedencia declaradas; incertidumbre t de Student y Welch contrastadas numéricamente; suficiencia muestral explícita; exportación determinista; sin diagnóstico. **F10 aceptada y ratificada** en alcance software (`docs/ACEPTACION_F10.md`); verificación de frontend, PostgreSQL, seguridad y PDF Unicode en `docs/F10_VERIFICACION_CONSOLIDACION.md`. Las fuentes Noto Sans/Math se usan bajo SIL OFL 1.1 y no introducen estimadores nuevos.
- **F11:** aplicacion Android nativa compilada y ejecutada en emulador API 35; seis flujos, adquisicion simulada y microfono, almacen F09 con recuperacion idempotente y 16 pruebas. No se introducen estimadores; integridad SHA-256/CRC32/IEEE 754/F09 trazada. **Aceptada** en alcance software.
- **F12:** no aceptada; bloqueo de entorno por ausencia de Xcode y SDK de simulador iOS. No se declara paridad Android/iOS.
- **No conformidad normativa:** THD no reproduce IEEE 519 completo; dBFS legado no es AES17.

### F09 ampliada — adquisición, transporte e ingesta

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [rfc5905], [rfc3550], [rfc9110], [mohan1992aries] | Sincronización, jitter, idempotencia y recuperación F09.0 | `edge/clock.py`, `edge/storage.py`, `edge/service.py` | `test_f09_edge.py` | 15/15; pérdida no contabilizada 0 |
| [ieee754_2019], [peterson1961crc], [nist_fips180_4] | Payload float64, CRC32 y SHA-256 | `edge/contracts.py`, `edge/storage.py` | `test_f09_edge.py`; inventario | Vectores CRC/SHA correctos |
| [rfc9110] | Idempotencia por `block_id` | `acquisition/ingestion.py`, `stores.py` | `test_f09x_acquisition.py` | Duplicados rechazados; 0 pérdida |
| [rfc3550] | Intervalos de secuencia y continuidad temporal | `acquisition/ingestion.py`; `edge/clock.py` | `test_f09x_acquisition.py` | 4 flujos, 100 bloques, 0 no contabilizado |
| [oasis_mqtt_311] | CONNECT, SUBSCRIBE, PUBLISH QoS 1, PUBACK | `acquisition/adapters/mqtt.py` | `test_f09x_transports.py` | 3 bloques recibidos; duplicado descartado; 7/7 transportes |
| [rfc8446] | TLS 1.2+ con verificación de certificado | `acquisition/adapters/mqtt.py`, `tcp.py` | `test_f09x_transports.py` | TLS TCP y MQTT con CA local; autenticación rechaza credenciales inválidas |
| [rfc9293] | Transporte fiable y reconexión | `acquisition/adapters/tcp.py` | `test_f09x_transports.py` | Reconexión conserva secuencia; límite de marco rechazado |
| [oasis_mqtt_311], [rfc9110] | Contrapresión y no confirmación de QoS 1 | `acquisition/adapters/mqtt.py` | `test_f09x_transports.py` | Cola acotada; ACK solo tras aceptación |

### F09.5 — automatización industrial de solo lectura

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [modbus_v1_1b3] | FC3/FC4, PDU, excepciones y 125 registros | `adapters/modbus.py` | `test_f09x_industrial.py` | TCP 4 variables, tipos uint16/int16/uint32/float32 correctos |
| [modbus_serial_v1_02] | Trama RTU y CRC16 | `adapters/modbus.py`, `modbus_sim.py` | `test_f09x_industrial.py` | CRC `0xCDC5`; lectura RTU 42; escritura rechazada |
| [iec_62541] | Nodos, sesión y lectura | `adapters/opcua.py`, `opcua_sim.py` | `test_f09x_industrial.py` | Speed 1500, Current 12.5; credenciales inválidas rechazadas |
| [iec_61131_9] | Ruta IO-Link | `docs/industrial/FIELDBUS_ROUTES.md` | Revisión documental | No implementado; ruta por gateway declarada |

### F09.6 — instrumentación acústica y DAQ

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [usb_uac2] | Descriptores AC/AS, formato tipo I | `adapters/usb_audio.py: parse_uac_descriptors` | `test_f09x_audio_daq.py` | 2 canales, 16 bit, 48000/44100 Hz, endpoint 0x81 |
| [smith2011sasp] | Cuantización y frecuencia digital | `adapters/usb_audio.py` | `test_f09x_audio_daq.py` | Paso 2/(2^24−1); tono 1000 Hz dentro de un bin |
| [iso16063_1], [ieee21451_4] | Calibración y unidades de vibración | `adapters/daq.py`; `docs/industrial/DAQ_ROUTES.md` | Revisión documental y pruebas de perfil | Unidades homogéneas; calibración declarada; sin validación metrológica |
| [ieee21451_4] | TEDS y metadatos de transductor | `contracts.Calibration`; perfil DAQ | `test_f09x_audio_daq.py` | Sensibilidad y unidad declaradas; no se infieren |

### F09.7 — sincronización multisensor

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [smith2011sasp], [smith2007filters] | Remuestreo y filtro antialias | `acquisition/sync.py: resample_payload` | `test_f09x_sync.py`; `f09_7_sync.json` | 48→16 kHz: pico 1000,0 Hz (error 0); RMS relativo 2,45e-5 |
| [smith2007dft], [nist_handbook151] | Correlación cruzada normalizada y pico parabólico | `sync.py: estimate_delay` | `test_f09x_sync.py` | Retardo 12,3681 vs 12,37 muestras; error 0,0019 |
| [smith2007dft] | Pendiente de fase DFT (estimador independiente) | `sync.py: estimate_phase_delay` | `test_f09x_sync.py` | Retardo 12,3700; error 1,1e-10 muestras |
| [efron1979] | Incertidumbre empírica por segmentos | `sync.py: estimate_delay` | `test_f09x_sync.py` | Dispersión reportada; no se presenta como CRLB |
| [nist_handbook151] | Regresión lineal y deriva | `sync.py: estimate_drift` | `test_f09x_sync.py` | 25,000 ppm; residual 3,6e-6 ns |
| [rfc5905] | Discontinuidad de reloj y tiempo | `sync.py: detect_discontinuities` | `test_f09x_sync.py` | Hueco de 4 ms detectado; 3 muestras perdidas |
| [nist_handbook151], [student1908], [cohen1988] | Correlación de Pearson y valor p | `sync.py: correlate_variable` | `test_f09x_sync.py` | r=0,9988; retardo 0,2 s; p≈0 |

### Cobertura R01 de funciones públicas del núcleo

[AS-VAL-02](AS-VAL-02.md) amplía la trazabilidad de referencias, límites y contrastes mediante [103 filas enlazadas por ID](AS-VAL-02.csv). Los resultados históricos mantienen su alcance original.

Esta tabla cierra la cobertura exigida por R01: cada símbolo público de `backend/app/core/` queda vinculado a una fuente externa, a una composición de métodos ya fundamentados, a un contrato interno o a una declaración explícita de no validación. No se añaden fuentes nuevas ni se alteran resultados.

| Fuente | Ecuación / sección | Implementación | Prueba / evidencia | Resultado |
|---|---|---|---|---|
| [aes17_2020], [nist_sp811e2008] | Nivel RMS, pico, potencia y factor de cresta | `dsp.py: rms_amplitude, peak_amplitude, power_to_dbfs, crest_factor` | `test_dsp_basic*`, `test_units.py` | Definiciones y referencias FS verificadas |
| [smith2007dft] | Pico espectral y potencia por banda | `dsp.py: dominant_frequency, band_power_levels_dbfs` | `test_core_audio.py`, `test_dsp_spectral.py` | Tono 1000 Hz; banda 500–1500 Hz 0,125 |
| [smith2007dft], [smith2011sasp] | Señal analítica, fase/frecuencia instantánea y espectro de envolvente | `envelope.py: analytic_signal, instantaneous_phase, instantaneous_frequency, envelope_spectrum` | `test_dsp_envelope.py` | Envolvente AM y frecuencia instantánea contrastadas |
| [butterworth1930], [smith2007filters] | Respuesta en frecuencia puntual | `filters.py: response_at` | `test_butterworth_contra_analitico_prewarped` | Relación 1e-12 |
| [smith2007filters] | Filtro de banda del adaptador de audio | `audio.py: apply_band_filter` | `test_audio_processing.py` | Bandas en dBFS; sin invención de nivel |
| [tzanetakis2002], [smith2007dft], [nist_handbook151] | Composición de características y firmas | `features.py: compute_window_features, build_feature_matrix`; `signatures.py: extract_signature, feature_vector, feature_matrix, summarize_signatures` | `test_features.py`, `test_signatures.py` | Composición de métodos ya fundamentados; sin estimador nuevo |
| [liu2008], [ledoit2004], [niculescu2005] | Entrenamiento, puntuación y calibración de detectores | `training.py: train_model, train_from_source`; `detection.py: Detector, fit_detector, validation_scores`; `anomaly.py: score_window` | `test_detection.py`, `test_core_training.py`, F06 | Reproducible; detección MIMII no aceptada (0/4) |
| [nist_handbook151] §7.2.6.2 | Umbral por percentil configurable | `detection.py: calibrate_threshold` | `test_detection.py` | Umbral monótono; no es probabilidad de fallo |
| Sin fuente externa | Estandarización robusta mediana/IQR | `detection.py: RobustStandardizer` | Pruebas de contrato F06 | **No validado**; heurística interna de preprocesado |
| [smith2007dft] | STFT y agregación logarítmica por bandas | `timefreq.py: log_band_spectrogram` | `test_timefreq.py` | STFT fundamentado; agregación por bandas interna, sin fuente externa específica |
| Fuentes del núcleo (composición) | Orquestación del análisis acústico | `audio.py: analyze_window, analyze_signal, analyze_audio_bytes`; `features.py: ensure_feature_vector` | `test_core_audio.py`, `test_audio_processing.py` | No introduce estimador nuevo |
| Contrato / política interna | Validación de señal y procedencia | `dsp.py: as_signal, validate_sample_rate`; `ports.py: MeasurementSource, SignalSource`; `provenance.py: normalize_source, summarize_sources`; `spectral.py: Spectrum, Spectrogram`; `filters.py: FilterResult`; `envelope.py: DemodulationResult` | Pruebas de contrato | No es ecuación científica; interfaz o tipo de datos |
| Herramientas de prueba | Generadores sintéticos | `synthetic.py: tone, harmonics, impulse_train, am_modulated, damped_resonance, white_noise, dc_signal, silence, multichannel` | Pruebas sintéticas | No son estimadores ni capacidades del producto |
| Limitación declarada | Flatness con bins de potencia cero | `features_advanced.spectral_features` excluye bins nulos; `dsp.spectral_flatness` usa piso épsilon | `test_flatness_distingue_tono_de_ruido` | Política no unificada; se conserva para no alterar evidencias F06. Riesgo residual R01. |
