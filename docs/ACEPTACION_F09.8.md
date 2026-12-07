# Aceptación de alcance — F09.8 Validación integral

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `09351e9` (`main`) |
| Plan rector | v0.7.0, secciones 3.5 y 5.7 |
| Evidencia | `docs/evidence/f09_expanded/f09_8_validation.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Criterios | `docs/industrial/F09.8_CRITERIA.md` (pre-registrados) |
| Pruebas | Suite focalizada F09: **78/78**; API F10: **6/6**; frontend build: **OK** |
| Decisión | **F09.8 aceptada y F09 ampliada aceptada en alcance software** |

## 1. Validación integral

Ejecución concurrente de seis flujos: TCP/ASF1, MQTT 3.1.1, USB Audio virtual, DAQ virtual, Modbus TCP y OPC UA. Servicios locales: Mosquitto 2.1.4, servidores Modbus/OPC UA simulados y fuente USB virtual.

| Criterio | Resultado |
|---|---|
| Flujos concurrentes | 6 |
| Errores de adaptador | 0 |
| Bloques muestreados | 45 esperados, 45 persistidos |
| Variables operativas | 25 persistidas |
| Pérdida no contabilizada | 0 |
| Invariante | esperados = persistidos + huecos |
| Duplicado | 1 rechazado idempotentemente |
| Recuperación | 45 bloques y 25 variables recuperados; 0 sidecars faltantes/huérfanos |
| Latencia de ingesta p50/p95/p99 | 0,55 / 26,2 / 39,8 ms |
| Memoria pico trazada | 675 KB |
| CPU | 0,08 s |
| Datos escritos | 106.841 B |
| Integración F10 | 3 dispositivos, señal de 32 puntos, 30 variables; sin diagnóstico |

Todos los criterios pre-registrados se cumplen (`all_criteria_met = true`).

## 2. Seguridad e interoperabilidad

- TLS con verificación de certificado en TCP y MQTT; autenticación MQTT y token TCP validados en F09.4.
- Guardas `write`/`command`/`set_value` con `PermissionError`.
- Modbus FC3/FC4 y OPC UA de lectura; 0 peticiones de escritura.
- Límites de marco, paquete, cola, tiempo y memoria.
- No se declara autenticación mutua, rotación de secretos, despliegue industrial ni seguridad de red real.

## 3. Matriz de compatibilidad

Tras `backend/scripts/f09x_compat.py`, solo con evidencia demostrada:

| Nivel | Elementos |
|---|---:|
| C0 | 2 |
| C1 | 182 |
| C2 | 1 |
| C3 | 11 |
| C4 | 0 |
| C5 | 0 |

C3 cubre perfiles de software y simulación: ESP32/ASF1, I²S, Ethernet, RS-485, USB, MQTT, TCP, Modbus TCP/RTU, OPC UA y NTP. C2: ADC. No se atribuye compatibilidad eléctrica, metrológica, de mapas de registros ni de hardware real.

## 4. Integración F10

- Endpoints `/v3/f09x/devices`, canales, configuración versionada, descubrimiento, señales y variables.
- Panel «Dispositivos» con registro, estados, canales, gráfica de señal y variables; build Next 15.5.29 correcto.
- Respuestas rotulan `not_a_diagnosis` y `not_spl`; los datos son sintéticos y no se presentan como medición calibrada.

## 5. Limitaciones y riesgos residuales

1. Sin hardware físico, PLC, variador, DAQ, micrófono ni red industrial.
2. Sin validación metrológica ni valores dB SPL.
3. Firmware sin TLS; el cifrado requiere gateway o versión futura.
4. PROFINET, EtherNet/IP, EtherCAT, CANopen e IO-Link no implementados.
5. La latencia es de ingesta en proceso, no de red.
6. Recuperación local, sin replicación ni transacciones entre segmento y sidecar.
7. OPC UA validado con `NoSecurity` y usuario/contraseña; no con certificados.
8. C4/C5 permanecen en 0.

## 6. Decisión

F09.8 cumple los criterios pre-registrados de integridad, concurrencia, eficiencia, seguridad, interoperabilidad, recuperación, sincronización e integración F10. Se acepta y se declara **F09 ampliada aceptada en alcance software**. La siguiente puerta obligatoria es **R01**, antes de F13. Las validaciones físicas, metrológicas e industriales quedan registradas como pendientes y no se presentan como realizadas.
