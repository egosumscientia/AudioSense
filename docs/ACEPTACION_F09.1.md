# Aceptación de alcance — F09.1 Inventario industrial

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `2cc3858` (`main`) |
| Plan rector | v0.6.0, sección 3.5 |
| Evidencia | `docs/evidence/f09_expanded/f09_1_inventory.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_inventory.py`: **6/6**; regresión F09.0: **15/15** |
| Decisión | **F09.1 aceptada en alcance de inventario software** |

## 1. Alcance entregado

- Reapertura formal de F09 y preservación de la implementación y aceptación originales como F09.0 (`docs/ACEPTACION_F09.0.md`), con SHA-256 de los artefactos preservados.
- Plan Maestro v0.6.0: desarrollo móvil suspendido; F11 preservada, F12 aplazada, F10 como interfaz principal; F13 condicionada a F09 ampliada; aplicaciones móviles no obligatorias para la línea comercial.
- Inventario industrial legible por software: **196 elementos** (84 sensores, 17 microcontroladores, 10 computadores embebidos, 22 PLC, 12 variadores, 16 sistemas DAQ, 17 interfaces y 18 protocolos), con esquema JSON 2020-12, generador reproducible y resumen derivado.

## 2. Cobertura

El inventario incluye todas las familias solicitadas: micrófonos MEMS, electret, dinámicos, piezoeléctricos, de contacto y de medición; ultrasonido; acelerómetros MEMS, IEPE y piezoeléctricos; velocidad, desplazamiento, encoders, tacómetros, temperatura, corriente, tensión, potencia, presión, caudal, nivel, torque, esfuerzo y variables ambientales; ESP32, STM32, RP2040/RP2350, Arduino y Nordic; Raspberry Pi, BeagleBone y Jetson; Siemens, Rockwell, Schneider, ABB, Mitsubishi, Omron, Beckhoff, WAGO y Delta; variadores de las seis marcas exigidas; NI, Dewesoft, HBK, Advantech, MCC, Brüel & Kjær, PCB y GRAS; interfaces y protocolos listados.

## 3. Clasificación

- **C0:** 2 elementos.
- **C1:** 193 elementos con documentación de interfaz/protocolo registrada.
- **C3:** 1 protocolo (NTP), heredado de la validación F09.0.
- **C2, C4 y C5:** 0 en esta oleada. No se atribuye adaptador implementado antes de existir código y prueba; no se atribuye hardware ni validación industrial.

C1 no demuestra compatibilidad: acredita documentación de la interfaz o protocolo. Los mapas de registros, requisitos eléctricos y metrología quedan pendientes.

## 4. Limitaciones

1. Inventario de modelos representativos, no catálogo exhaustivo.
2. Especificaciones de referencia; debe consultarse el datasheet vigente.
3. Sin hardware real, banco de ensayo ni validación metrológica.
4. Los niveles C2/C3 se actualizarán solo con adaptadores y simulaciones demostradas en F09.2–F09.8.
5. No se acepta todavía la F09 ampliada completa.

## 5. Decisión

F09.1 cumple su alcance: inventario estructurado, completo en familias exigidas, con evidencia, validador y límites declarados. Se acepta y habilita F09.2.
