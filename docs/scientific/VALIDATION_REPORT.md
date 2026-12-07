# Informe de validación científica y discrepancias (F05)

Fecha: 2026-12-07. Alcance: núcleo DSP de AudioSense y nuevas capacidades F05. No se declara validación física, diagnóstica ni predictiva.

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
- Evidencia: `docs/evidence/f05/mimii_dsp_validation.json`.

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

## 7. Conclusión

Las nuevas capacidades DSP están numéricamente verificadas contra soluciones analíticas e implementaciones independientes, con discrepancias corregidas o declaradas. La evidencia real cubre las cuatro familias y tres SNR de MIMII en la partición `train`. No existe validación física ni autorización para afirmar detección, diagnóstico o pronóstico.
