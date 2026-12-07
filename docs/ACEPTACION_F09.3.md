# Aceptación de alcance — F09.3 Firmware ESP32

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `83dfee2` (`main`) |
| Plan rector | v0.7.0, sección 3.5 |
| Evidencia | `docs/evidence/f09_expanded/f09_3_firmware.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_firmware.py`: **6/6**; regresión F09.0: **15/15** |
| Decisión | **F09.3 aceptada en alcance software y compilación** |

## 1. Alcance entregado

- Firmware de referencia ESP32-S3 con ESP-IDF v5.4.5, compilado para `esp32s3` en dos variantes: I²S y ADC.
- Adquisición I²S (1–2 canales, 8–96 kHz configurables) y ADC de un canal con atenuación de 12 dB.
- Conversión a `float32` en [-1, 1], secuenciación, `start_sample`, `device_time_ns`, CRC32 IEEE y validación de marco.
- Buffer acotado con descarte del bloque más antiguo, contadores y flag de overflow; reconexión TCP con espera acotada.
- Componente `f09x_protocol` portable, compilable en host y en ESP-IDF.
- Codec Python equivalente, simulador de dispositivo y fuente compatible con `AcquisitionSource`.
- Pruebas de interoperabilidad C↔Python, corrupción, magic y vector CRC32.

## 2. Compilación

| Variante | Resultado | Tamaño | SHA-256 |
|---|---|---|---|
| I²S | **OK** | 723.600 B | `28c4b34d…56390d` |
| ADC | **OK** | 712.608 B | `91fd2f6a…d1681` |

Toolchain: `xtensa-esp32s3-elf-gcc 14.2.0`, ESP-IDF v5.4.5, target `esp32s3`. La variante ADC se verificó con `CONFIG_F09X_SOURCE_ADC=1` y sin `CONFIG_F09X_SOURCE_I2S`.

## 3. Verificación

| Elemento | Resultado |
|---|---|
| Compilación I²S | OK |
| Compilación ADC | OK |
| Vector CRC32 `123456789` | `0xCBF43926` |
| Roundtrip C | OK |
| Decodificación Python de marco C | OK |
| Verificación C de marco Python | OK |
| CRC corrupto, magic inválido y marco truncado | Rechazados |
| Simulador y `AcquisitionSource` | OK |
| Ausencia de escritura/actuación en firmware | Verificada |
| Pruebas focalizadas | 6/6 |

## 4. Limitaciones

1. No se ejecutó en hardware real ni con un dispositivo USB/serial; solo compilación, host y simulación.
2. No hay validación eléctrica de pines, relojes, niveles ni consumo.
3. TLS y autenticación se implementan en el adaptador servidor de F09.4, no en el firmware.
4. PDM, TDM y ADC multicanal no están implementados.
5. STM32, RP2040/RP2350, Arduino y Nordic quedan documentados como extensión, sin firmware ni adaptador verificado.
6. No se declara compatibilidad C4/C5 para ESP32.

## 5. Decisión

F09.3 cumple el alcance de firmware de referencia compilable, protocolo íntegro, buffer acotado, pérdida explícita, reconexión, simulador e interoperabilidad. Se acepta y habilita F09.4. No se declara soporte de hardware físico ni compatibilidad de otros microcontroladores.
