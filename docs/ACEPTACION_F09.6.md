# Aceptación de alcance — F09.6 Instrumentación acústica y DAQ

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `b2a9240` (`main`) |
| Plan rector | v0.7.0, secciones 3.5 y 5.7 |
| Evidencia | `docs/evidence/f09_expanded/f09_6_audio_daq.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_audio_daq.py`: **8/8**; suite focalizada F09: **60/60** |
| Decisión | **F09.6 aceptada en alcance software** |

## 1. Alcance entregado

- **USB Audio:** parser de descriptores UAC 1.0/2.0 de interfaces de streaming, formato tipo I, canales, subframe, resolución, frecuencias y endpoint; fuente virtual reproducible con cuantización, ganancia, ruido, saturación y ancho de banda; backend opcional `sounddevice`.
- **Adaptador USB Audio:** señales sobre los contratos F09.2, con unidades, procedencia, calibración, calidad `suspect` y flag `saturated`.
- **Arquitectura DAQ:** perfil de dispositivo y canales con acondicionamiento, acoplamiento, ganancia, rango, resolución, ancho de banda, antialiasing, sensibilidad, unidad y calibración.
- **DAQ virtual:** generación reproducible multicanal, cuantización por rango/resolución, detección de saturación y rechazo de perfiles que violan Nyquist, antialiasing o unidades homogéneas.
- **Documentación:** `docs/industrial/DAQ_ROUTES.md` para NI, Dewesoft, HBK, Advantech, MCC, Brüel & Kjær, PCB y GRAS, diferenciando implementado, pendiente y limitaciones.

## 2. Verificación

| Elemento | Resultado |
|---|---|
| Descriptor UAC | 2 canales, 16 bit, 48000/44100 Hz, endpoint 0x81 |
| Descriptor truncado o vacío | Rechazado |
| Fuente USB virtual | Reproducible; cuantización 2/(2^24−1); tono 1000 Hz |
| Saturación USB | Marcada `suspect`/`saturated` |
| Ingesta USB sobre F09.2 | 1 bloque persistido, loss invariant 0 |
| DAQ: Nyquist y antialiasing | Perfiles inválidos rechazados |
| DAQ: unidades heterogéneas | Rechazado; exige flujos separados |
| DAQ: saturación | Marcada `suspect`/`saturated` |
| DAQ: reproducibilidad | Idéntica con la misma semilla |
| Pruebas focalizadas | 8/8; suite F09 60/60 |

## 3. Limitaciones

1. No hay dispositivo USB Audio, micrófono, acelerómetro, IEPE ni DAQ real.
2. El backend `sounddevice` es opcional y no se probó con hardware.
3. No se valida acondicionamiento analógico, aislamiento, ENOB, linealidad ni respuesta en frecuencia.
4. No hay calibración metrológica ni valores dB SPL.
5. NI, Dewesoft, HBK, Advantech, MCC, Brüel & Kjær, PCB y GRAS no están implementados; solo se documentan rutas.
6. La compatibilidad de software no demuestra compatibilidad eléctrica o metrológica.
7. No se atribuyen niveles C2–C5 a modelos concretos por estas pruebas.

## 4. Decisión

F09.6 cumple la adquisición USB Audio a nivel software, la validación con fuentes virtuales y la arquitectura de adaptadores acústicos, vibratorios y DAQ con acondicionamiento, unidades, saturación y calibración declaradas. Se acepta y habilita F09.7. No se declara validación física ni metrológica.
