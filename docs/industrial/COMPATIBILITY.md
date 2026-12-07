# Matriz de compatibilidad F09

Actualizada por `backend/scripts/f09x_compat.py` desde evidencia demostrada. No se edita a mano.

| Nivel | Elementos | Significado |
|---|---:|---|
| C0 | 2 | Inventariado |
| C1 | 182 | Compatibilidad fundamentada documentalmente |
| C2 | 1 | Adaptador implementado |
| C3 | 11 | Validación mediante simulación o emulación |
| C4 | 0 | Validación con hardware real |
| C5 | 0 | Validación industrial |

## Perfiles validados

### profile.esp32_asf1 — C3

- Elementos: `mcu.espressif.esp32s3`
- Alcance: Firmware ESP32-S3 compilado para I2S/ADC y protocolo ASF1 validado con simulador host; no hay hardware.
- Evidencia: docs/evidence/f09_expanded/f09_3_firmware.json; docs/evidence/f09_expanded/f09_8_validation.json

### profile.i2s — C3

- Elementos: `if.i2s`
- Alcance: Ruta I2S del firmware compilada y protocolo simulado; no se validaron relojes ni niveles eléctricos.
- Evidencia: docs/evidence/f09_expanded/f09_3_firmware.json; docs/evidence/f09_expanded/f09_8_validation.json

### profile.ethernet — C3

- Elementos: `if.ethernet`
- Alcance: TCP, MQTT, Modbus TCP y OPC UA sobre sockets locales; no red industrial.
- Evidencia: docs/evidence/f09_expanded/f09_4_transports.json; docs/evidence/f09_expanded/f09_5_industrial.json; docs/evidence/f09_expanded/f09_8_validation.json

### profile.rs485 — C3

- Elementos: `if.rs485`
- Alcance: Modbus RTU sobre socket simulado; no RS-485 físico ni aislamiento.
- Evidencia: docs/evidence/f09_expanded/f09_5_industrial.json

### profile.usb — C3

- Elementos: `if.usb`
- Alcance: USB Audio virtual, parser UAC y backend opcional; no dispositivo USB físico.
- Evidencia: docs/evidence/f09_expanded/f09_6_audio_daq.json

### profile.mqtt — C3

- Elementos: `proto.mqtt`
- Alcance: MQTT 3.1.1 QoS 1 con Mosquitto local, TLS y autenticación; no broker industrial.
- Evidencia: docs/evidence/f09_expanded/f09_4_transports.json

### profile.tcp — C3

- Elementos: `proto.tcp`
- Alcance: TCP/ASF1 con servidor local, TLS, reconexión e idempotencia; no red industrial.
- Evidencia: docs/evidence/f09_expanded/f09_4_transports.json

### profile.modbus_tcp — C3

- Elementos: `proto.modbus_tcp`
- Alcance: FC3/FC4 con servidor Modbus TCP simulado; mapa de registros de fabricante pendiente.
- Evidencia: docs/evidence/f09_expanded/f09_5_industrial.json

### profile.modbus_rtu — C3

- Elementos: `proto.modbus_rtu`
- Alcance: FC3/FC4 y CRC16 sobre socket simulado; no RS-485 ni equipo real.
- Evidencia: docs/evidence/f09_expanded/f09_5_industrial.json

### profile.opcua — C3

- Elementos: `proto.opcua`
- Alcance: Lectura de nodos y autenticación con servidor OPC UA local; NoSecurity; certificados no probados.
- Evidencia: docs/evidence/f09_expanded/f09_5_industrial.json

### profile.ntp — C3

- Elementos: `proto.ntp`
- Alcance: Offset, retardo y percentiles validados con reloj virtual F09.0; no NTP fisico.
- Evidencia: docs/evidence/f09/f09_validation.json

### profile.adc — C2

- Elementos: `if.adc`
- Alcance: Firmware ADC compilado y arquitectura de adquisición; sin validación de señal ADC real.
- Evidencia: docs/evidence/f09_expanded/f09_3_firmware.json

## Regla

C2 acredita adaptador implementado. C3 acredita validación con simulación o emulación. C4 exige hardware real y C5 ensayo industrial; ambos permanecen en 0. La compatibilidad eléctrica, metrológica y de mapas de registros de modelos concretos sigue pendiente.
