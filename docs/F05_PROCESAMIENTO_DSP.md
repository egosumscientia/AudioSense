# F05 — Procesamiento DSP avanzado

| Campo | Valor |
|---|---|
| Estado técnico | Completado; aceptación formal registrada (`docs/ACEPTACION_F05.md`) |
| Fecha | 2026-12-07 |
| Línea base | `1571b9b` (`main`) |
| Dependencia | F04 aceptada (`docs/ACEPTACION_F04.md`) |
| Biblioteca científica | `docs/scientific/` |
| Fuera de alcance | F06 (detección), F08 (laboratorio virtual), diagnóstico y predicción |

## 1. Entregables

| Área | Implementación |
|---|---|
| Filtros | `core/filters.py`: Butterworth lowpass/highpass/bandpass/bandstop, SOS, fase cero/causal, respuesta en frecuencia |
| Espectros | `core/spectral.py`: FFT, ventanas, amplitud, potencia, PSD, Parseval, Welch, STFT |
| Envolvente | `core/envelope.py`: Hilbert, envolvente, frecuencia instantánea, demodulación y espectro de envolvente |
| Características | `core/features_advanced.py`: RMS, pico, cresta, curtosis, asimetría, ZCR, energía, bandas, armónicos, bandas laterales |
| Multicanal | `channel_matrix` y `analyze_channels`; canales independientes y explícitos |
| Referencias | `core/synthetic.py`: tonos, armónicos, impulsos, AM, resonancia amortiguada, ruido, DC, silencio, multicanal |
| Auditoría | `docs/scientific/`: bibliografía, fichas, fundamentos, trazabilidad e informe |

`dsp.as_signal` ahora rechaza matrices 2D: no hay aplanado ni mezcla implícita. El contrato de `analyze_signal` y los endpoints existentes se conservan para entradas 1D.

## 2. Fundamentos, unidades y supuestos

Las ecuaciones, normalizaciones, supuestos y tolerancias están en:

- `docs/scientific/FOUNDATIONS.md`
- `docs/scientific/TRACEABILITY.md`
- `docs/scientific/VALIDATION_REPORT.md`

Resumen de unidades:

- amplitud, RMS y pico: lineal, escala completa digital = 1.0;
- potencia media y potencia por banda: amplitud²;
- PSD: amplitud²/Hz;
- dBFS legado: referencia muestra a escala completa; no dB SPL;
- dBFS AES17: referencia sinusoide a escala completa; `rms_to_dbfs_aes17`;
- frecuencia: Hz; resolución FFT `fs/N`, Welch/STFT `fs/nperseg`.

No se afirma calibración física ni dB SPL.

## 3. Validación numérica

| Verificación | Resultado | Tolerancia |
|---|---|---|
| Amplitud FFT de tono 0,5 | 0,5000000000000001 | 1e-12 rel. |
| Parseval enventanado | 0,0 | 1e-12 |
| Integral PSD | 2,22e-16 rel. | 1e-12 |
| Welch vs implementación directa | 1e-11 rel. | 1e-11 |
| STFT primer frame vs DFT directa | 1e-12 rel. | 1e-12 |
| Butterworth vs analítico prewarped | 1e-12 rel. | 1e-12 |
| Corte Butterworth | -3,0103 dB | ±1e-4 dB |
| Envolvente AM (interior) | 4,07e-12 | 0,02 |
| THD de armónicos | 0,5385164807 | 1e-9 rel. |
| Asimetría/curtosis vs fórmulas | 1e-12 rel. | 1e-12 |

Los valores esperados se calcularon con DFT directa, fórmulas de ventana, respuesta Butterworth prewarped, Welch directo y fórmulas estadísticas ajustadas; no se derivaron del código evaluado. Detalle completo en `docs/scientific/VALIDATION_REPORT.md`.

**Pruebas:** 56 pruebas F05 aprobadas; 93 pruebas focalizadas aprobadas (F05 + unidades + núcleo/features afectados).

## 4. Validación con grabaciones reales

Se reutilizaron 24 muestras MIMII de `AUDIOSENSE_DATA_ROOT`, todas de la partición `train`:

- 4 familias (`fan`, `pump`, `slider`, `valve`) × 3 SNR (−6, 0, +6 dB) × 2 condiciones;
- 8 canales por archivo, 16 kHz, 10 s; canal 0 para operaciones globales;
- 192 análisis de canal independientes, todos finitos;
- SHA-256 verificado en 24/24; **evaluation no utilizado**;
- STFT `[257, 624]`, 31,25 Hz, 16 ms;
- tiempo total 5.285,5 ms, media 220,2 ms/archivo, máximo 1.156,2 ms.

Evidencia: `docs/evidence/f05/f05_dsp_validation.json`.

## 5. Rendimiento indicativo

Señal sintética de 10 s a 16 kHz (mejor de 3 ejecuciones, equipo de desarrollo):

| Operación | Mejor (media) |
|---|---|
| FFT + espectro | 2,6 ms (3,4 ms) |
| Welch (nperseg 1024) | 4,6 ms (5,7 ms) |
| STFT (nperseg 1024) | 1,4 ms (1,7 ms) |
| Filtro Butterworth orden 4 | 3,2 ms (3,9 ms) |
| Envolvente Hilbert | 2,7 ms (3,1 ms) |
| Características 8 canales | 86,9 ms (88,6 ms) |

Evidencia: `docs/evidence/f05/benchmark.json`. No son garantías de rendimiento en otro hardware.

## 6. Correcciones demostradas

1. `_one_sided_psd` renombrado a `_one_sided_power`: era potencia/bin, no densidad.
2. Bandas sin energía devuelven `rms_dbfs=None`, sin piso arbitrario.
3. Matrices 2D rechazadas por `as_signal`; canal explícito obligatorio.
4. Convención dBFS legado documentada y helper AES17 añadido.
5. Centroide/rolloff alineados a ponderación por magnitud.
6. Heurísticas y SNR marcados como no validados; la salida de `analyze_signal` incluye `heuristic_validation: "unvalidated"` y declara la convención dBFS legada.

## 7. Capacidades no validadas y limitaciones

- No hay detección, diagnóstico, pronóstico ni umbral calibrado.
- No hay validación física, dB SPL ni sensores.
- La muestra MIMII es representativa, no exhaustiva.
- Solo se usa un canal explícito; no hay beamforming ni arreglo.
- THD no reproduce IEEE 519 completo; dBFS legado no es AES17.
- Flatness es una simplificación de banda completa.
- El downmix `librosa.load(mono=True)` del adaptador de subida queda identificado; no se modificó para preservar el contrato.

## 8. Reproducción

```bash
cd backend
.venv/bin/python -m pytest tests/test_dsp_*.py tests/test_units.py -q

# Validación real (sin descargas; usa el banco F04 en ADATA)
export AUDIOSENSE_DATA_ROOT="<raiz-externa>"
.venv/bin/python scripts/f05_mimii_validate.py
```

La evidencia real versionada evita depender del script temporal; los manifiestos, particiones y métricas F04 están en `docs/evidence/f04/`.
