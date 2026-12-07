# Acta de aceptación — F09 ampliada

| Campo | Valor |
|---|---|
| Documento | Aceptación final de F09 ampliada |
| Fecha | 2026-12-07 |
| Línea base | `09351e9` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0 |
| Subfases | F09.0 preservada; F09.1–F09.8 aceptadas |
| Evidencia | `docs/evidence/f09_expanded/`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/` |
| Decisión | **Aceptada en alcance software**; R01 obligatoria antes de F13 |

## 1. Alcance aceptado

Infraestructura abierta, extensible y verificable de adquisición industrial multisensor: inventario tecnológico, registro y descubrimiento de dispositivos y canales, contratos de señal/variable/evento, ingesta, firmware ESP32, MQTT/TCP, Modbus/OPC UA de solo lectura, USB Audio/DAQ, sincronización y validación integral con integración F10.

## 2. Subfases

| ID | Resultado |
|---|---|
| F09.0 | Implementación y acta originales preservadas; 15 pruebas |
| F09.1 | Inventario de 196 elementos; esquema y 6 pruebas |
| F09.2 | Contratos, registro, descubrimiento e ingesta; 12 pruebas |
| F09.3 | Firmware ESP32-S3 I²S/ADC compilado; protocolo ASF1; 6 pruebas |
| F09.4 | MQTT 3.1.1 y TCP/TLS; 7 pruebas |
| F09.5 | Modbus TCP/RTU y OPC UA de solo lectura; 7 pruebas |
| F09.6 | USB Audio/UAC y arquitectura DAQ; 8 pruebas |
| F09.7 | Sincronización, remuestreo, retardo, deriva y correlación; 8 pruebas |
| F09.8 | Validación integral y F10; 78/78 pruebas focalizadas |

## 3. Evidencia consolidada

- 6 flujos concurrentes; 45 bloques y 25 variables; pérdida no contabilizada 0.
- Recuperación íntegra: 45 bloques, 25 variables, 0 sidecars faltantes u huérfanos.
- Latencia de ingesta p95 26,2 ms; memoria pico 675 KB; CPU 0,08 s.
- Compatibilidad: C0=2, C1=182, C2=1, C3=11, C4=0, C5=0.
- F10: dispositivos, canales, configuración, descubrimiento, señal y variables; build frontend correcto.
- Trazabilidad científica en `docs/scientific/TRACEABILITY.md`; no se introdujeron fuentes no autorizadas para F09.7.

## 4. Limitaciones

1. Sin hardware real, banco de ensayo, PLC, variador, DAQ, micrófono ni red industrial.
2. Sin calibración metrológica ni dB SPL; niveles relativos.
3. Firmware sin TLS; seguridad de enlace requiere gateway o versión futura.
4. PROFINET, EtherNet/IP, EtherCAT, CANopen e IO-Link pendientes.
5. OPC UA validado sin certificados; autenticación mutua y rotación de secretos pendientes.
6. Sin validación eléctrica, de aislamiento, ENOB, linealidad ni respuesta en frecuencia.
7. C4/C5 no atribuidos.

## 5. Decisión

Se acepta **F09 ampliada** en alcance software. La aceptación no sustituye las validaciones físicas, metrológicas e industriales, que se registran por separado como pendientes. Se habilita **R01 — Revisión integral de los seis pilares**; F13 no puede iniciar sin R01 aceptada. Las aplicaciones móviles permanecen suspendidas y no condicionan esta aceptación.
