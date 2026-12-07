# Rutas de integración con buses de campo

| Bus | Soporte directo | Ruta disponible | Estado F09.5 |
|---|---|---|---|
| Modbus TCP | **Sí**, FC3/FC4 de solo lectura | Adaptador nativo | Implementado y validado con servidor simulado |
| Modbus RTU | **Sí**, FC3/FC4 de solo lectura | Adaptador nativo sobre pyserial o transporte inyectado | Implementado y validado con servidor simulado |
| OPC UA | **Sí**, lectura de nodos | Adaptador nativo con `asyncua` | Implementado y validado con servidor local y autenticación |
| PROFINET | No | Gateway OPC UA/Modbus o desarrollo pendiente | No implementado |
| EtherNet/IP | No | Gateway OPC UA/Modbus o desarrollo pendiente | No implementado |
| EtherCAT | No | Maestro EtherCAT + gateway o desarrollo pendiente | No implementado |
| CANopen | No | Interfaz CAN + gateway o desarrollo pendiente | No implementado |
| IO-Link | No | Maestro IO-Link + gateway o desarrollo pendiente | No implementado |

## Reglas

1. Un gateway debe exponer las variables por un protocolo implementado y verificable; no se declara compatibilidad por la mera existencia del gateway.
2. Las rutas pendientes permanecen en C0/C1 del inventario.
3. Toda integración es de solo lectura. No se implementan escrituras, comandos de actuación ni modificaciones de maquinaria.
4. El mapa de registros o NodeIds es específico del equipo y debe documentarse y validarse antes de atribuir C4/C5.
5. La seguridad (autenticación, cifrado, segmentación) se valida en F09.8 y no se presume por el protocolo.

## Referencias

- Modbus Application Protocol V1.1b3; Modbus over Serial Line V1.02.
- IEC 62541 (OPC UA).
- IEC 61158/61784 (fieldbus), IEC 61131-9 (IO-Link).
- Documentación oficial de cada fabricante para mapas de registros y NodeIds.
