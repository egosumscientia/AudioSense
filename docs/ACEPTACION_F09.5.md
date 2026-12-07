# Aceptación de alcance — F09.5 Automatización industrial

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `a1321f7` (`main`) |
| Plan rector | v0.7.0, secciones 3.5 y 5.7 |
| Evidencia | `docs/evidence/f09_expanded/f09_5_industrial.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_industrial.py`: **7/7**; suite focalizada F09: **52/52** |
| Decisión | **F09.5 aceptada en alcance software** |

## 1. Alcance entregado

- **Modbus TCP** de solo lectura con FC3/FC4, MBAP, transacciones, límites de 125 registros, reconexión y variables `uint16`, `int16`, `uint32`, `int32`, `float32` con escala, offset, orden de palabras y unidad.
- **Modbus RTU** de solo lectura con trama RTU, CRC16, transporte serial inyectable (socket simulado o `pyserial`), límites y reconexión.
- **OPC UA** de solo lectura con NodeIds, autenticación usuario/contraseña, política `None` o `Basic256Sha256` con certificados, reconexión y variables numéricas con escala y unidad.
- **Guardas de solo lectura:** no se implementan funciones Modbus de escritura, bobinas ni comandos; OPC UA no expone escritura ni métodos. `write`, `command` y `set_value` elevan `PermissionError`.
- **Servidores simulados:** Modbus TCP, Modbus RTU y OPC UA local, con registro de peticiones y contador de escrituras.
- **Rutas de buses de campo:** `docs/industrial/FIELDBUS_ROUTES.md` para PROFINET, EtherNet/IP, EtherCAT, CANopen e IO-Link, diferenciando soporte directo, gateway y pendiente.

## 2. Verificación

| Elemento | Resultado |
|---|---|
| Modbus TCP: uint16, int16, uint32, float32 | 1500, −5, 100000, 12.5 |
| Modbus RTU | 42 con CRC16 `0xCDC5` |
| Funciones de escritura | Rechazadas; 0 peticiones de escritura en servidores |
| OPC UA: Speed y Current | 1500.0 y 12.5 |
| OPC UA: credenciales incorrectas | Rechazadas |
| OPC UA: escritura | Bloqueada |
| Buses de campo | Documentados; no implementados |
| Pruebas focalizadas | 7/7; suite F09 52/52 |

## 3. Dependencias

| Dependencia | Versión | Licencia | Uso |
|---|---|---|---|
| `asyncua` | 2.2.0 | LGPL-3.0-or-later | Cliente OPC UA; no se copia código |
| `pyserial` | 3.5 | BSD-3-Clause | Transporte RTU |

## 4. Limitaciones

1. Servidores Modbus y OPC UA simulados; no se probaron PLC, variadores ni instrumentación real.
2. Los mapas de registros y NodeIds de fabricante no están implementados.
3. Modbus RTU se validó sobre socket simulado, no sobre RS-485 real ni con aislamiento.
4. OPC UA se validó con `NoSecurity` y usuario/contraseña; no se probó `Basic256Sha256` con certificados.
5. PROFINET, EtherNet/IP, EtherCAT, CANopen e IO-Link no están implementados.
6. No se miden latencia, throughput, estabilidad ni comportamiento ante fallos de red industrial.
7. No se atribuyen niveles C2–C5 a modelos concretos por estas pruebas.

## 5. Decisión

F09.5 cumple adquisición de variables de PLC, variadores e instrumentación mediante Modbus TCP/RTU y OPC UA, con acceso estrictamente de solo lectura y validación con servidores simulados. Se acepta y habilita F09.6. No se declara compatibilidad con equipos industriales concretos ni validación física.
