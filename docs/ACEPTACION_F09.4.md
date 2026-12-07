# Aceptación de alcance — F09.4 Comunicaciones distribuidas

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `ef2638e` (`main`) |
| Plan rector | v0.7.0, secciones 3.5 y 5.7 |
| Evidencia | `docs/evidence/f09_expanded/f09_4_transports.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_transports.py`: **7/7**; suite focalizada F09: **45/45** |
| Decisión | **F09.4 aceptada en alcance software** |

## 1. Alcance entregado

- **TCP/ASF1:** recepción de marcos del firmware ESP32, lectura por prefijos, límite de marco, TLS con verificación de certificado, token de sesión, reconexión con retroceso exponencial, deduplicación por `block_id`, timeout y contrapresión.
- **MQTT 3.1.1:** cliente mínimo en biblioteca estándar con CONNECT, SUBSCRIBE, PUBLISH QoS 0/1, PUBACK, PINGREQ/PINGRESP; usuario/contraseña, TLS, límites de paquete y cola, contrapresión sin confirmar QoS 1 cuando la cola está llena, reconexión y deduplicación.
- **Contrato MQTT** `audiosense.mqtt.block/1`: identificación, secuencia, tiempo, canales, unidades, calidad, procedencia, calibración, payload float32 base64 y SHA-256.
- **Publicador MQTT** para productores simulados y pruebas.
- **Validación con servicios locales nativos:** broker Mosquitto 2.1.4, servidor TCP/TLS local, autenticación correcta e incorrecta, TLS en ambos transportes, reconexión y duplicados.

## 2. Verificación

| Elemento | Resultado |
|---|---|
| TCP: 5 bloques, 1 duplicado | 5 aceptados, 1 descartado |
| TCP: reconexión en dos segmentos | Secuencia 0–4 conservada |
| TCP: token y TLS | Correcto; TLS sin CA rechazado por configuración |
| TCP: límite de marco | Marco excesivo rechazado |
| MQTT: QoS 1 y duplicado | 3 bloques, duplicado descartado, 4 PUBACK |
| MQTT: autenticación | Contraseña incorrecta rechazada; correcta aceptada |
| MQTT: TLS | Correcto con CA local |
| Cola y paquete acotados | Configuración rechaza límites inválidos |
| Idempotencia | Por `block_id` en ambos transportes |
| Pruebas focalizadas | 7/7; suite F09 45/45 |

## 3. Seguridad

- TLS 1.2 o superior con `create_default_context`, verificación de certificado y nombre.
- Autenticación MQTT por usuario/contraseña; TCP por token de aplicación sobre TLS.
- Límites de marco, paquete, cola, tiempo de conexión y lectura.
- Sin operaciones de escritura, publicación de comandos ni actuación.
- Secretos no se versionan; la configuración los recibe en tiempo de ejecución.

## 4. Limitaciones

1. Validación con Mosquitto y servidores simulados; no con broker, gateway o PLC industrial.
2. El firmware ESP32 no implementa TLS ni token. Para un enlace cifrado se requiere un gateway TLS o una versión futura del firmware.
3. QoS 2, sesiones persistentes, clustering MQTT y autenticación mutua de cliente no están implementados.
4. El contrato MQTT es propio de AudioSense, no un estándar industrial.
5. No se miden latencia, throughput, pérdida ni estabilidad en red industrial real.
6. No se atribuyen niveles C2–C5 a modelos concretos por estas pruebas.

## 5. Decisión

F09.4 cumple los contratos de mensaje, autenticación, cifrado, límites, reconexión, flujo e idempotencia con servicios locales. Se acepta y habilita F09.5. No se declara compatibilidad con equipos industriales concretos.
