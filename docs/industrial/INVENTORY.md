# Inventario industrial F09.1

Generado por `backend/scripts/f09x_inventory.py` y actualizado por `backend/scripts/f09x_compat.py` desde evidencia demostrada. La fuente de verdad es `inventory.json`; este resumen es derivado.

## Universo y exclusiones

Familias tecnológicas y modelos representativos de adquisición industrial disponibles en catálogos públicos de fabricante. No es un catálogo exhaustivo de todos los modelos comerciales.

**Incluye:** Sensores acústicos, vibratorios, de proceso y ambientales; Microcontroladores, computadores embebidos, PLC, variadores y DAQ; Interfaces eléctricas/digitales y protocolos de comunicación.

**Excluye:** Equipos de seguridad certificados (SIL/PL) sin documentación pública suficiente; Protocolos propietarios sin especificación pública; Instrumentación médica, aeroespacial y metrología primaria; Modelos descatalogados sin documentación vigente (salvo legado declarado); Compatibilidad eléctrica, metrológica e industrial no demostrada.

## Conteo

| Categoría | Elementos |
|---|---:|
| sensors | 84 |
| microcontrollers | 17 |
| embedded_computers | 10 |
| plcs | 22 |
| drives | 12 |
| daq_instrumentation | 16 |
| interfaces | 17 |
| protocols | 18 |
| **Total** | **196** |

| Nivel | Elementos |
|---|---:|
| C0 | 2 |
| C1 | 182 |
| C2 | 1 |
| C3 | 11 |

## Familias representadas

### sensors

- acelerómetro IEPE: 4
- acelerómetro MEMS: 5
- acelerómetro piezoeléctrico: 2
- calibrador acústico: 2
- caudal: 4
- corriente: 4
- corriente/tensión/potencia: 1
- desplazamiento: 3
- encoder: 4
- esfuerzo: 2
- micrófono MEMS: 6
- micrófono de contacto: 2
- micrófono de medición: 4
- micrófono dinámico: 3
- micrófono electret: 2
- micrófono piezoeléctrico: 2
- nivel: 3
- potencia: 3
- presión: 3
- presión diferencial: 1
- tacómetro: 2
- temperatura: 5
- tensión: 2
- torque: 3
- ultrasonido: 5
- variables ambientales: 4
- velocidad: 3

### microcontrollers

- Arduino: 4
- ESP32: 4
- Nordic: 4
- RP2040: 1
- RP2350: 1
- STM32: 3

### embedded_computers

- BeagleBone: 2
- Jetson: 4
- Raspberry Pi: 4

### plcs

- ABB: 2
- Beckhoff: 2
- Delta: 2
- Mitsubishi: 2
- Omron: 3
- Rockwell: 3
- Schneider: 3
- Siemens: 3
- WAGO: 2

### drives

- ABB: 2
- Danfoss: 2
- Mitsubishi: 2
- Schneider: 2
- Siemens: 2
- Yaskawa: 2

### daq_instrumentation

- Advantech: 2
- Brüel & Kjær: 1
- Dewesoft: 2
- GRAS: 2
- HBK: 2
- MCC: 2
- NI: 4
- PCB Piezotronics: 1

### interfaces

- analog: 5
- digital_audio: 3
- digital_bus: 3
- digital_io: 1
- fieldbus: 1
- network: 2
- serial: 2

### protocols

- Bluetooth / BLE: 1
- CANopen: 1
- EtherCAT: 1
- EtherNet/IP: 1
- HTTP: 1
- IO-Link: 1
- LTE / 5G: 1
- MQTT: 1
- Modbus RTU: 1
- Modbus TCP: 1
- NTP: 1
- OPC UA: 1
- PROFINET: 1
- PTP: 1
- TCP/IP: 1
- UDP: 1
- WebSocket: 1
- Wi-Fi: 1

## Interpretación

C1 acredita documentación de interfaz/protocolo, no compatibilidad probada. C2 acredita que existe un adaptador para la interfaz o protocolo declarado. C3 acredita una validación con perfil simulado o emulado. C4/C5 no se atribuyen sin hardware real y ensayo industrial.
