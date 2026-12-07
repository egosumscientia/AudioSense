# Acta de aceptación formal — F05

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación de F05 |
| Fecha | 2026-12-07 |
| Línea base verificada | `2358356` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.1.3 |
| Evidencia principal | `docs/F05_PROCESAMIENTO_DSP.md`, `docs/scientific/`, `docs/evidence/f05/` |
| Decisión | **Aceptada técnica y científicamente** |
| Modalidad | Validación exclusivamente software |

## 1. Alcance aceptado

Se acepta F05 — Procesamiento DSP avanzado: filtros Butterworth, FFT, amplitud/potencia/PSD, Welch, STFT, Hilbert/envolvente, características temporales/espectrales, armónicos, bandas laterales, procesamiento por canal, señales sintéticas de referencia y auditoría científica externa.

## 2. Evidencia verificada

| Elemento | Resultado |
|---|---|
| Pruebas F05 | 56/56 aprobadas |
| Pruebas focalizadas totales | 93/93 aprobadas |
| Amplitud FFT de tono 0,5 | 0,5000000000000001 |
| Parseval enventanado | error 0,0 |
| Integral PSD | error relativo 2,22e-16 |
| Welch vs implementación directa | error relativo 1e-11 |
| STFT primer frame vs DFT directa | error relativo 1e-12 |
| Butterworth vs analítico prewarped | error relativo 1e-12; −3,0103 dB en corte |
| Envolvente AM (interior) | error máximo 4,07e-12 |
| THD de armónicos | 0,5385164807 |
| MIMII real | 24 archivos, 192 análisis de canal, todo finito; partición `train`, 0 usos de `evaluation` |
| Rendimiento | FFT 2,6 ms; Welch 4,6; STFT 1,4; filtro 3,2; 8 canales 86,9 ms (10 s, 16 kHz) |
| Biblioteca científica | `sources.json`, BibTeX, 13 fichas, NIST SP 811 con SHA-256, fundamentos, trazabilidad e informe de discrepancias |

No se repiten validaciones ni se crean procedimientos independientes de aceptación.

## 3. Correcciones y discrepancias declaradas

1. `_one_sided_psd` renombrado a `_one_sided_power`: era potencia por bin, no densidad.
2. Bandas sin energía devuelven `rms_dbfs=None`, sin piso arbitrario.
3. `dsp.as_signal` rechaza matrices 2D; no hay mezcla implícita de canales.
4. Convención dBFS legado documentada; helper `rms_to_dbfs_aes17` añadido.
5. Centroide/rolloff alineados a ponderación por magnitud.
6. Heurísticas y SNR marcados como no validados.

## 4. Limitaciones pendientes

- Heurísticas y estimador de SNR no calibrados.
- Sin dB SPL, sensores físicos ni validación instrumental.
- dBFS legado no es AES17; THD no reproduce IEEE 519 completo.
- Muestra MIMII representativa, no exhaustiva; un solo canal explícito.
- Flatness de banda completa, no perceptual.
- El downmix `librosa.load(mono=True)` del adaptador de subida queda identificado.

## 5. Decisión y efecto

Se declara **F05 aceptada**. Queda habilitada F06 conforme al Plan Maestro y al requisito permanente de fundamentación científica externa (sección 5.6). La aceptación no autoriza detección, diagnóstico, pronóstico ni afirmaciones de validación física.
