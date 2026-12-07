# modbus_serial_v1_02 — Modbus over Serial Line V1.02

| Campo | Valor |
|---|---|
| Autor | Modbus Organization |
| Título | Modbus over Serial Line Specification and Implementation Guide V1.02 |
| Año | 2006 |
| URL | https://modbus.org/docs/Modbus_over_serial_line_V1_02.pdf |
| Licencia | Especificación pública de Modbus Organization |
| Redistribución | Solo ficha y enlace; no se incluye el documento |

## Aporta

Trama RTU, dirección de esclavo, CRC16 y límites de trama. Fundamenta `ModbusRtuAdapter` y el vector CRC16 `01 03 00 00 00 0A -> 0xCDC5`.

## No aporta

No valida niveles RS-485, terminación, aislamiento ni tiempos de un dispositivo concreto.
