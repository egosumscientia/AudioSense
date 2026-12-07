# modbus_v1_1b3 — Modbus Application Protocol V1.1b3

| Campo | Valor |
|---|---|
| Autor | Modbus Organization |
| Título | Modbus Application Protocol Specification V1.1b3 |
| Año | 2012 |
| URL | https://modbus.org/docs/Modbus_Application_Protocol_V1_1b3.pdf |
| Licencia | Especificación pública de Modbus Organization |
| Redistribución | Solo ficha y enlace; no se incluye el documento |

## Aporta

Funciones 3 y 4, formato de PDU, excepciones, límites de 125 registros y semántica de lectura. Fundamenta `adapters/modbus.py`.

## No aporta

No define el mapa de registros de un fabricante, la seguridad de red ni la validación eléctrica. No se implementan funciones de escritura.
