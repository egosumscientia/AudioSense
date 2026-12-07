# Informe de validación científica y discrepancias (F05–F06)

Fecha: 2026-12-07. Alcance: núcleo DSP, detección de anomalías, laboratorio virtual y Edge. No se declara validación física, diagnóstica ni predictiva.

## 1. Método

1. Contraste de ecuaciones con fuentes externas registradas en `sources.json`.
2. Pruebas con soluciones analíticas y DFT/Welch directos, sin derivar los valores esperados del mismo código evaluado.
3. SciPy como contraste complementario de implementación, nunca como autoridad única.
4. Muestras reales MIMII de la partición `train`, sin tocar `evaluation`.
5. Revisión de unidades, normalizaciones, hipótesis y afirmaciones.

## 2. Resultados numéricos

| Verificación | Resultado | Tolerancia |
|---|---|---|
| Amplitud de tono 1000 Hz, 0,5 | 0,5000000000000001 | 1e-12 rel. |
| Error de Parseval enventanado | 0,0 | 1e-12 |
| Integral PSD vs potencia media | error relativo 2,22e-16 | 1e-12 |
| Welch vs implementación directa | error relativo 1e-11 | 1e-11 |
| Welch: integral PSD | error relativo 6,66e-16 | 5e-2 |
| STFT primer frame vs DFT directa | error relativo 1e-12 | 1e-12 |
| Butterworth vs analítico prewarped | error relativo 1e-12 | 1e-12 |
| Butterworth en corte | -3,0103 dB | ±1e-4 dB |
| Envolvente AM, interior 80 % | error máximo 4,07e-12 | 0,02 |
| Frecuencia instantánea de tono | 1 Hz | 1 Hz |
| THD de armónicos 0,5/0,25/0,1 | 0,5385164807 | 1e-9 rel. |
| Bandas laterales AM | 0,25 / 0,25; índice 0,5 | 1e-12 |
| Asimetría/curtosis vs fórmulas ajustadas | error relativo 1e-12 | 1e-12 |
| Ventanas periódicas vs fórmula | error <= 1e-12 | 1e-12 |

## 3. Validación con MIMII real

Pruebas: **56 F05 aprobadas**; **93 focalizadas aprobadas** (F05 + unidades + núcleo/features afectados). No se ejecutaron regresiones generales.

- 24 archivos: 4 familias × 3 SNR × 2 condiciones, seleccionados de `train`.
- 192 análisis de canal (8 canales por archivo), 16 kHz, 10 s.
- SHA-256 verificado en 24/24; `evaluation` no utilizado (0 entradas).
- Todos los valores finitos; filtros de fase cero en 24/24.
- STFT: forma `[257, 624]`, resolución 31,25 Hz, paso 16 ms.
- Tiempo total 5.285,5 ms; media 220,2 ms por archivo; máximo 1.156,2 ms.
- Evidencia: `docs/evidence/f05/f05_dsp_validation.json`.

La validación demuestra procesamiento estable de grabaciones reales multicanal con canal explícito. **No** demuestra detección, diagnóstico ni correspondencia física calibrada.

## 4. Discrepancias encontradas y correcciones

1. **`_one_sided_psd` no era una PSD.** Devolvía potencia media por bin, no densidad por Hz, y frecuencias normalizadas sin uso. Se renombró a `_one_sided_power`, se corrigió la documentación y se eliminaron las frecuencias engañosas. Sin cambio numérico.
2. **Bandas vacías con dBFS arbitrario.** El ruido numérico (~1e-27) producía dBFS finito (~-277,7). Se aplicó el piso `1e-20`: potencia nula, `rms_dbfs=None`. Corregido y probado.
3. **Mezcla implícita de canales.** `dsp.as_signal` aplicaba `ravel()` a matrices. Ahora rechaza cualquier arreglo no 1D; el análisis multicanal exige `channel_matrix`/`analyze_channels`. Corregido y probado.
4. **Convención dBFS no AES17.** `amplitude_to_dbfs` referencia la muestra a escala completa, no la sinusoide AES17; para sinusoides difiere 3,0103 dB. Se conservó el contrato legado, se documentó y se añadió `rms_to_dbfs_aes17`. No es un error de cálculo bajo la convención declarada, pero sí una discrepancia de etiqueta estándar.
5. **Centroide/rolloff ponderados por potencia.** Se alinearon a la convención de magnitud de Tzanetakis & Cook (2002). El ancho de banda es una extensión de segundo momento y no se declara validado perceptual.
6. **Umbrales heurísticos sin respaldo.** `HEURISTIC_THRESHOLDS` no tiene calibración publicada. Se marcó `HEURISTIC_VALIDATION.validated=False`; no se modificaron valores sin evidencia.
7. **Estimador de SNR sin calibración.** `estimate_snr_db` asume ruido de banda ancha y usa mediana/ln2; no se declara medición calibrada.
8. **Downmix en el adaptador de subida.** `analyze_audio_bytes` usa `librosa.load(mono=True)`. Se identifica como política de adaptador; no se cambió para preservar el contrato. Debe revisarse al exponer audio multicanal en API.
9. **Flatness de banda completa.** Johnston define la medida en bandas perceptuales; AudioSense usa una simplificación de banda completa. Declarado, no equivalente.

No se encontraron errores dimensionales en RMS, potencia media, integral PSD, Parseval ni en la respuesta Butterworth prewarped.

## 5. Capacidades no validadas

- Detección de anomalías y cualquier umbral heurístico.
- Diagnóstico por familia, severidad o causa.
- Pronóstico y degradación.
- Calibración dB SPL, sensibilidad de sensor o cadena física.
- Procesamiento de arreglo, beamforming o localización.
- Rendimiento en hardware distinto al equipo de validación.

## 6. Licencias y redistribución

- Welch (1967), Harris (1978), Tzanetakis & Cook (2002), Johnston (1988), AES17-2020 e IEEE 519-2022: protegidos; solo ficha y enlace.
- Smith (2007, 2011): permiso limitado a copias privadas no comerciales; no se redistribuye el libro.
- NIST SP 811e2008: obra del Gobierno de EE. UU. en dominio público en EE. UU.; copia local autorizada con SHA-256 y atribución.
- SciPy: BSD 3-Clause; documentación usada como contraste, no como autoridad primaria.
- NIST Handbook 151: referencia institucional; no se incluye copia.

## 7. F06 — Detección de anomalías

- **Datos:** 3.840 clips MIMII (1.920 normal/1.920 anormal), 16 activos, 4 familias × 3 SNR; particiones 1.920/960/960; 8/4/4 grupos; validación de importación correcta.
- **Métodos:** Mahalanobis con covarianza Ledoit-Wolf e Isolation Forest, seleccionados por PR-AUC de validación; umbral a especificidad 0,90; calibración Platt.
- **Sin fuga:** ajuste solo con normales de `train`; selección/umbral/calibración en `validation`; `evaluation` solo para medición final.
- **Resultado MIMII (ROC-AUC / PR-AUC / sens. / espec.):** fan 0,318/0,435/0,058/0,975; pump 0,339/0,411/0,175/0,575; slider 0,603/0,658/0,200/0,967; valve 0,296/0,378/0,175/0,592.
- **Criterios:** 0/4 familias cumplen detección; solo fan cumple calibración secundaria. No se declara detección validada.
- **Desglose SNR:** ninguna combinación familia × SNR cumple los cuatro criterios; el mejor punto aislado es slider +6 dB (ROC-AUC 0,767, sensibilidad 0,45).
- **Sintético:** ROC-AUC 0,998 [0,994–1,000], PR-AUC 0,998, sensibilidad 1,0, especificidad 0,907, Brier 0,0083, ECE 0,0084. Confirma el pipeline, no el dominio MIMII.
- **Interpretación:** el desplazamiento entre activos domina; más clips del mismo activo no sustituyen activos independientes. No se corrigió usando evaluación. La detección cross-asset no queda validada con estas firmas y métodos.
- **Rendimiento:** extracción de 3.840 firmas en 116 s; recálculo con caché 32,9 s; evaluación con 1.000 remuestras bootstrap por grupo.
- **Pruebas:** 21 F06 aprobadas; 24 focalizadas (F06 + independencia del núcleo).

## 8. F06.1 — causas y alternativa tiempo-frecuencia

- **Protocolo:** solo `train` + `validation`; `evaluation` de F06 no se reutiliza. Evidencias F06 originales preservadas.
- **Causa principal:** varianza media explicada por activo 0,394 vs condición 0,005 y SNR 0,093; clasificador de dominio train vs validation AUC 0,825; clasificador de SNR exactitud 0,783.
- **Separabilidad:** mejor discriminabilidad univariada fan 0,801, pump 0,713, slider 0,865, valve 0,715; AUC firmada baja para fan (0,199) y valve (0,285), indicando inversión entre activos.
- **Agregación temporal:** submuestra 216 clips; mejor AUC clip 0,581 vs ventana 1 s 0,607; no se demuestra pérdida dominante.
- **Canales:** discriminabilidad máxima 0,57–0,63; canal 1 0,627, canal 0 0,581; correlaciones 0,80–0,98; no es la causa principal.
- **Alternativa T-F (64 bandas log, Mahalanobis por fotogramas):** intra-activo AUC mediana 0,900/0,789/0,930/0,522 (media 0,785); sensibilidad al 90 % de especificidad 0,467/0,633/0,033/0,033. Entre activos AUC media 0,539.
- **Decisión:** F06 sigue no aceptada; no hay activos no vistos para confirmación. Bloqueo documentado; no se inicia F07.
- **Pruebas:** 3 nuevas pruebas de representación T-F; 6 focalizadas con independencia.

## 9. F06.2 — banco independiente

- **Adquisición:** MIMII DUE 10 archivos (9.428.046.039 bytes) y MIMII DG 5 archivos (4.386.241.602 bytes); 13,81 GB totales; 15/15 con tamaño oficial, MD5 verificado y SHA-256.
- **Cobertura:** 36.433 WAV DUE (5 familias, secciones 00–05, source/target), 17.999 WAV DG (5 familias, secciones 00–02, source/target); 45 activos; familias nuevas gearbox y bearing.
- **Independencia:** 0 candidatos CRC32+tamaño frente a MIMII original y entre DUE/DG; 0 solapamientos SHA-256 de 40 muestras DUE frente al banco F06 de 3.840 hashes. DG no se extrae.
- **Particiones:** DUE 00 fit, 01 validation, 02 y DG confirmatorios reservados; criterios F06 sin relajación; sin entrenamiento.
- **Licencias:** DUE CC BY-NC-SA 4.0 (no comercial); DG CC BY 4.0 según registro oficial.
- **Limitación:** identidad física de secciones aproximada; SHA señal a señal de DG se difiere para preservar el conjunto confirmatorio.

## 10. F06.3 — detección personalizada y confirmación independiente

- **Desarrollo:** MIMII original train+validation, 12 activos, 4 familias; 60 normales de ajuste, 30 de calibración y 30 de test por activo; sin usar la evaluación previa. Configuración congelada antes de DG.
- **Método:** STFT 512/256 + 64 bandas log + 64 deltas (128 dims), canal 0; Mahalanobis Ledoit-Wolf por activo/SNR; agregación y cuantil de referencia congelados.
- **Desarrollo (ROC-AUC / PR-AUC / sens. / espec.):** fan 0,770/0,893/0,617/0,867 (cumple); pump 0,965/0,980/0,683/0,833 (cumple); slider 1,000/1,000/1,000/0,800 (cumple); valve 0,850/0,927/0,550/0,833 (falla sensibilidad).
- **Confirmación MIMII DG, escenario primario personalizado mismo dominio (ROC-AUC / PR-AUC / sens. / espec.):** bearing 0,432/0,474/0,540/0,293; fan 0,607/0,677/0,627/0,507; gearbox 0,624/0,588/0,280/0,847; slider 0,622/0,729/0,567/0,673; valve 0,496/0,495/0,113/0,887.
- **Criterios:** 0/5 familias cumplen; escenarios target few-shot, cross-domain y adapted tampoco cumplen. No se declara detección.
- **Costo:** 223,3 s en CPU; 5 familias × 3 secciones × 4 escenarios; lectura directa desde ZIP.
- **Licencias:** MIMII DUE no usado; MIMII DG CC BY 4.0 usado solo en confirmación.
- **Pruebas:** componentes reutilizados cubiertos por 22 pruebas focalizadas (T-F, detección, evaluación e independencia).

## 11. F06.4 — autoencoder oficial DCASE 2022

- **Implementación:** arquitectura oficial `640 → 4×128 → 8 → 4×128 → 640`, log-mel 128×5, MSE, Adam 1e-3, batch 512, semilla 42; canal 0 explícito.
- **Entrenamiento:** solo MIMII original train+validation normales; `evaluation`, DG y DUE excluidos; 100 épocas máx., parada temprana, presupuesto 30 min; una sola ejecución.
- **Resultados (ROC-AUC / PR-AUC / sens. / espec.):** fan 0,740/0,837/0,728/0,644; pump 0,755/0,838/0,583/0,778; slider 0,889/0,943/0,861/0,667; valve 0,510/0,673/0,317/0,711.
- **Criterios:** 0/4 familias; el AE no supera a F06.3 en la misma partición de test y falla especialmente en valve.
- **Costo:** 326,1 s de pared; 219,1 s de entrenamiento; 11,7 s de inferencia; modelos 3,2 MB; sin GPU.
- **Pruebas:** 4 focalizadas de features, arquitectura, umbral y entradas inválidas.

## 12. F08 — laboratorio virtual y adquisición

- **Modelos:** sensor con ganancia, ancho de banda causal, ruido gaussiano, cuantización y saturación; fuentes con tono, armónicos, AM, impulsos, resonancia y ruido; contratos de adquisición por bloques y alarmas deterministas.
- **Validación:** 5 escenarios; frecuencia dominante dentro de 2 bins (error 0 en los cinco); armónicos dentro del 10 %; modulación 0 Hz de error; ruido del sensor 0,43 % de error; repetibilidad 5/5; reconstrucción de adquisición 5/5; alarmas `measurement_change` sin diagnóstico.
- **Unidades y aislamiento:** procedencia `synthetic`, unidades y sensores declarados, calibración física pendiente; sin DB, framework web, Docker, hardware ni nuevas descargas.
- **Pruebas:** 10 focalizadas.
- **Limitación:** sensores simulados no calibrados; no sustituyen instrumentación física.

## 13. F09 — AudioSense Edge

- **Alcance:** adquisición continua por bloques, buffer acotado, secuenciación, sincronización, salud, persistencia append-only y recuperación idempotente.
- **Sincronización:** offset/retardo NTP (RFC 5905 §8) verificados con un intercambio analítico: offset 3.950 ns, retardo 100 ns. Jitter RTP (RFC 3550 §6.4.1/A.8): 0; 0; 0,625; 0,5859375.
- **Percentiles:** rango cercano (NIST/SEMATECH 1.3.5.6); p50=5 y p95=10 sobre 1..10, sin interpolación.
- **Integridad:** CRC32 con vector conocido 0xCBF43926 y SHA-256 con vector de "abc"; una corrupción de payload se detecta y la recuperación trunca la cola inválida.
- **Pérdida:** invariante `esperados = persistidos + perdidos` en los cinco escenarios; 0 bloques no contabilizados. El desbordamiento expulsa y registra 54 bloques en saturación.
- **Escenarios:** normal 63/63; desconexión con estado offline; reconexión con hueco de 3 y 1 duplicado rechazado; saturación 9/63 persistidos; recuperación 23/24 con replay idempotente.
- **Repetibilidad:** 2 ejecuciones por escenario con proyección determinista idéntica; 5/5.
- **Recursos:** 0,005–0,145 s de pared; CPU 0,002–0,010 s; memoria trazada 25–42 KB; 21–155 KB escritos por escenario.
- **Pruebas:** 15 focalizadas.
- **Limitación:** fuente y reloj virtuales; no se mide hardware, driver ni temporización real del sistema operativo. No se implementa NTP ni ARIES completos.

## 14. F10.3 — Comparación e incertidumbre

- **Intervalo de confianza:** t de Student (Student 1908) con media 3, `s=√2,5`, `EE=0,7071`, `t(0,975;4)=2,776445` y semiancho 1,963243 sobre 1..5; contraste analítico exacto.
- **Welch:** sobre [1..5] y [2,4,6,8,10] se obtiene `t=-1,897367`, `p=0,107531`, `gl=5,882353` y `d=-1,2`; coincide con la referencia independiente de SciPy (`docs/evidence/f10/f10_3_analysis.json`).
- **Suficiencia:** n=2 se declara insuficiente; la conclusión no se emite. El criterio es n≥3 y semiancho relativo ≤0,20.
- **Comparación:** activos con n=6 y muestra suficiente; condición nominal vs carga alta con diferencia medible en nivel.
- **Espectros y bandas:** cinco bandas relativas y similitud coseno en [0,1]; señales reconstruidas y verificadas por SHA-256.
- **Informes F10.4:** contenido canónico reproducible; dos ejecuciones producen el mismo SHA-256 e idempotencia; incluye 24 señales, unidades, IC95, suficiencia, limitaciones y fuentes.
- **Exportación F10.5:** CSV y PDF deterministas, valores idénticos al informe (1e-12), unidades y procedencia conservadas; PDF 1.4 con xref válido.
- **Pruebas:** 29 focalizadas acumuladas; 13/13 comprobaciones numéricas, 15/15 de informe y 13/13 de exportación.
- **Limitación:** datos sintéticos, independencia de ventanas no garantizada, sin corrección por comparaciones múltiples y sin validación instrumental. No es diagnóstico.

## 15. F10 — aceptación integral

- **Subfases:** F10.1–F10.6 aceptadas con 7, 12, 20, 25, 29 y 33 pruebas acumuladas; integral con 38 (37 de plataforma + 1 de PostgreSQL).
- **Flujo completo:** dashboard → histórico → señal → comparación → informe → CSV/PDF → plano verificado extremo a extremo.
- **Contratos:** procedencia sintética, unidades dBFS no SPL, alarmas `measurement_change`, consultas deterministas, informes reproducibles y exportación fiel.
- **Aislamiento:** el dominio e informes de `app/industrial` no importan FastAPI, SQLAlchemy, Docker ni `app.reference`; el adaptador `repository.py` usa SQLAlchemy y PostgreSQL. Sin CAD, hardware ni dependencias entre repositorios.
- **Métricas:** 4 activos, 8 sensores, 144 lecturas, 11 alarmas; dashboard p95 1,755 ms; histórico p95 7,870 ms; informe p95 4,281 ms.
- **Verificación posterior:** build Next 15.5.29 y seis flujos en Chromium sin errores; persistencia PostgreSQL 8/8; PDF Unicode con señal y evidencia 23/23. No se introducen nuevos estimadores; los gráficos son visualización determinista y las fuentes Noto Sans/Math se usan bajo SIL OFL 1.1.
- **Limitación:** datos sintéticos, sin calibración instrumental; comparaciones descriptivas, no diagnóstico.

## 16. F11 — aplicacion Android nativa

- **Compilacion y ejecucion:** Kotlin 2.0.21, Compose BOM 2024.12.01, Gradle 8.9, AGP 8.7.3, JDK 17.0.21; APK de 11.032.704 bytes ejecutado en Android 15 API 35 arm64.
- **Flujos:** panel, senal, historico, comparacion, adquisicion con analisis remoto y operacion offline; 6/6 verificados contra PostgreSQL con esquema f10.1.
- **Adquisicion:** 42 bloques simulados y 19 de microfono; almacen F09 con 61 bloques recuperados, 3 segmentos, 2 gaps, 0 duplicados, 0 corruptos y 0 bytes truncados; conserva datos tras force-stop.
- **Integridad:** SHA-256(abc) y CRC32("123456789") contra vectores publicados; payload float64 little-endian contrastado con Python; recuperacion truncada y replay idempotente probados.
- **Pruebas:** 16/16 unitarias; lint 0 errores y 4 avisos de versiones; 0 errores AndroidRuntime; PSS 87 MB y CPU 0 % en reposo.
- **Politica cientifica:** no se anaden estimadores; la app consume `/v3/platform` y `/analyze`. `dBFS != SPL`; el analisis heuristico se rotula `unvalidated` y no es diagnostico.
- **F12:** no aceptada. No hay Xcode ni SDK de simulador iOS; no se declara paridad Android/iOS.
- **Limitacion:** sin dispositivo fisico, calibracion ni senal acustica real; sin endpoint de ingesta F09/F10 para audio.

## 17. Conclusión

Las capacidades DSP de F05 están numéricamente verificadas contra soluciones analíticas e implementaciones independientes. F06 tiene implementación y protocolo reproducibles, pero **no cumple los criterios pre-registrados de detección en MIMII**; el autoencoder oficial DCASE 2022 tampoco los cumple ni supera a F06.3. F08 fue aceptada en alcance software y F09 demuestra adquisición, pérdida explícita y recuperación con fuentes simuladas. F10 valida la plataforma web completa con 38 pruebas, comparaciones con incertidumbre, informes reproducibles, exportación determinista y plano accesible, sin diagnóstico. F11 valida la aplicación Android nativa con 16 pruebas y seis flujos en emulador, sin nuevos estimadores. F12 no se acepta por ausencia de Xcode/iOS SDK y no se declara paridad. No existe validación física ni autorización para afirmar detección, diagnóstico, pronóstico o generalización industrial.

## F09 ampliada — validación integral software

| Elemento | Resultado | Evidencia |
|---|---|---|
| Suite focalizada F09.0–F09.8 | 78/78 | `backend/tests/test_f09*.py` |
| Flujos concurrentes | 6 (TCP, MQTT, USB Audio, DAQ, Modbus, OPC UA) | `docs/evidence/f09_expanded/f09_8_validation.json` |
| Bloques / variables | 45 / 25 persistidos | Igual |
| Pérdida no contabilizada | 0 | Igual |
| Recuperación | 45 bloques y 25 variables; 0 sidecars faltantes u huérfanos | Igual |
| Latencia de ingesta p95 | 26,2 ms | Igual |
| Memoria pico | 675 KB | Igual |
| Compatibilidad | C0=2, C1=182, C2=1, C3=11, C4=0, C5=0 | `docs/industrial/COMPATIBILITY.md` |
| F10 | 3 dispositivos, señal de 32 puntos, 30 variables | `docs/evidence/f09_expanded/f09_8_validation.json` |
| Sincronización | Error de retardo 0,0019 muestras; fase 1,1e-10 | `docs/evidence/f09_expanded/f09_7_sync.json` |

Sin hardware, banco de ensayo ni validación metrológica. C4/C5 no atribuidos. R01 es la siguiente etapa obligatoria antes de F13.

## 16. Adenda R01 — correcciones de trazabilidad y fuentes

- Se completó la cobertura de funciones públicas del núcleo en `TRACEABILITY.md`: 0 símbolos públicos sin fila o declaración de no validación.
- Se corrigió la independencia numérica de las pruebas Welch/STFT: los valores esperados usan la fórmula Hann publicada, no `spectral.get_window_values`.
- Se corrigieron valores obsoletos de Welch (t=-1,897367; p=0,107531) y la ruta de evidencia F05 (`f05_dsp_validation.json`).
- Se actualizó el alcance de NIST Handbook 151, se añadieron fichas de IEEE 754, RIFF/WAVE e IEC 61131-9, se registró el dataset MIMII y se documentaron localizadores no verificados (Butterworth 1930, ISO 16063-1, USB UAC2).
- Se corrigió el DOI roto de IEEE 1241 en el inventario industrial F09.1.
- Limitaciones conservadas: política no unificada de bins nulos en flatness; log-mel y agregación log-banda sin contraste numérico independiente; enlace USB-IF 404; resultados F06–F06.4 sin cambios y no presentados como validación.
