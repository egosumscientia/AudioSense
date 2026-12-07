# Rutas de instrumentación acústica, vibratoria y DAQ

| Familia | Ruta implementada | Estado | Limitación |
|---|---|---|---|
| USB Audio Class (UAC 1.0/2.0) | Parser de descriptores, fuente virtual y backend opcional `sounddevice` | Software implementado; virtual validado | Sin dispositivo USB real; no valida eléctrica ni metrológicamente |
| NI-DAQmx (NI cDAQ, PXIe) | No | Pendiente; requiere NI-DAQmx | No implementado |
| Dewesoft (SIRIUS, IOLITE) | No | Pendiente; SDK/API propietaria | No implementado |
| HBK (QuantumX, LAN-XI) | No | Pendiente; API/SDK del fabricante | No implementado |
| Advantech (PCIE, USB) | No | Pendiente; DAQNavi/driver | No implementado |
| MCC (USB-1608) | No | Pendiente; MCC DAQami/UL | No implementado |
| Brüel & Kjær (LAN-XI) | No | Pendiente; BK Connect/API | No implementado |
| PCB Piezotronics (IEPE, acondicionadores) | No | Pendiente; acondicionamiento y DAQ | No implementado |
| GRAS (CCP/IEPE, 12BA) | No | Pendiente; acondicionamiento y DAQ | No implementado |

## Cadena de señal contemplada

Cada perfil DAQ declara:

- **Acondicionamiento y acoplamiento:** AC, DC, IEPE o carga.
- **Ganancia:** factor de amplificación declarado, sin confundirlo con sensibilidad.
- **Rango de entrada:** mínimo y máximo en unidades de ingeniería.
- **Resolución:** bits efectivos configurados; la resolución nominal no garantiza ENOB.
- **Ancho de banda:** debe ser menor o igual a Nyquist.
- **Antialiasing:** frecuencia de corte declarada; debe cubrir el ancho de banda y no superar Nyquist.
- **Unidades:** cada flujo tiene una unidad homogénea; unidades heterogéneas exigen flujos separados.
- **Calibración:** estado, sensibilidad, unidad de sensibilidad e incertidumbre cuando exista.

## Reglas

1. La compatibilidad de software no demuestra compatibilidad eléctrica, de acondicionamiento, de aislamiento ni metrológica.
2. Un valor en `V` no es un valor en `g`, `Pa` ni `dB SPL` sin sensibilidad y calibración trazables.
3. La saturación se marca como calidad `suspect`; el clip digital no se presenta como medición válida.
4. La resolución nominal no sustituye la validación de ruido, ENOB, linealidad ni respuesta en frecuencia.
5. Los adaptadores reales futuros deben implementar los mismos contratos y conservar unidades, calibración, saturación y procedencia.
6. No se atribuyen niveles C4/C5 sin hardware real y ensayo metrológico.

## USB Audio

El parser UAC reconoce interfaces de audio, formatos tipo I, canales, subframe, bits y lista de frecuencias. El backend `sounddevice` es opcional (`pip install sounddevice`) y no se incluye en las dependencias base. La fuente virtual valida cuantización, ganancia, saturación, ancho de banda y reproducibilidad, no un dispositivo físico.

## Referencias

- USB 2.0 Specification; USB Audio Device Class 2.0 Specification.
- IEEE 1451.4 (TEDS), ISO 16063-1 (calibración de vibración).
- Documentación oficial de NI, Dewesoft, HBK, Advantech, MCC, Brüel & Kjær, PCB y GRAS.
