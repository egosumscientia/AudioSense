# Firmware de referencia ESP32-S3 — F09x

| Campo | Valor |
|---|---|
| Fase | F09.3 |
| Target compilado | `esp32s3` |
| ESP-IDF | v5.4.5 |
| Protocolo | F09x/ASF1, cabecera 40 B + float32 LE + CRC32 |
| Fuentes | I²S o ADC de un canal |
| Fuera de alcance | hardware físico, TLS en firmware, escritura/actuación |

## 1. Arquitectura

| Archivo | Responsabilidad |
|---|---|
| `components/f09x_protocol/f09x_protocol.c` | Codec binario, CRC32 y validación; compilable en host |
| `main/f09x_main.c` | Wi-Fi STA, TCP, I²S/ADC, buffer acotado, productor y emisor |
| `main/Kconfig.projbuild` | SSID, servidor, puerto, frecuencia, bloque, buffer y fuente |
| `test_host/test_protocol.c` | Vector CRC32, roundtrip, corrupción y verificación C/Python |

El productor lee bloques, los convierte a `float32` en [-1, 1] y los encola en un buffer acotado. Si el buffer se llena, descarta el bloque más antiguo, incrementa el contador y marca el siguiente marco con `F09X_FLAG_OVERFLOW` y el número de descartes en `reserved`. El emisor reconecta por TCP con espera acotada; un fallo de envío se registra y produce un hueco de secuencia explícito.

No hay descarte silencioso: la secuencia, el flag de overflow y los contadores de firmware permiten al receptor contabilizar la pérdida.

## 2. Protocolo

```text
0   magic "ASF1" (4)
4   version u8 = 1
5   flags u8 (bit0 first_block, bit1 overflow)
6   channels u16 LE
8   sequence u32 LE
12  start_sample u64 LE
20  sample_rate_hz u32 LE
24  format u8 = 0 (float32 LE)
25  source u8 (0 I2S, 1 ADC)
26  payload_bytes u32 LE
30  device_time_ns u64 LE
38  reserved u16 LE (descartes no reportados, saturado a 65535)
40  payload float32 LE intercalado
40+P crc32 u32 LE (IEEE, sobre cabecera+payload)
```

El codec Python equivalente reside en `backend/app/acquisition/firmware_protocol.py`; el simulador y la fuente están en `backend/app/acquisition/adapters/esp32_sim.py`.

## 3. Compilación

Requisitos: ESP-IDF v5.4.5 instalado y exportado. En este equipo se usó Python 3.12 del entorno ESP-IDF.

```bash
cd firmware/esp32
. ~/esp/esp-idf/export.sh
idf.py -B build -DIDF_TARGET=esp32s3 build
```

Variante ADC (sdkconfig separado):

```bash
rm -rf build_adc
idf.py -B build_adc -DIDF_TARGET=esp32s3 \
  -DSDKCONFIG=$PWD/build_adc/sdkconfig \
  -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.adc.defaults" build
```

Configuración de red y servidor:

```bash
idf.py -B build menuconfig   # AudioSense F09x Edge
```

No se versionan credenciales. No se versionan `build/`, `build_adc/` ni `sdkconfig`.

## 4. Pruebas host

```bash
cd backend
.venv/bin/pytest tests/test_f09x_firmware.py -q
```

Las pruebas compilan `components/f09x_protocol` con `clang`, verifican el vector CRC32 `0xCBF43926`, codifican/decodifican marcos y contrastan ambos sentidos C↔Python.

## 5. Pines y fuente

- I²S: BCLK GPIO5, WS GPIO6, DIN GPIO7; MCLK no usado.
- ADC: ADC1 canal 0 (GPIO1 en ESP32-S3), atenuación 12 dB.
- Frecuencia, canales y tamaño de bloque se configuran por Kconfig.

Los pines son de referencia; deben ajustarse al hardware concreto antes de cualquier validación física.

## 6. Limitaciones

1. No se ejecutó en hardware real; solo compilación ESP-IDF y pruebas host/simuladas.
2. El firmware no implementa TLS ni autenticación; el adaptador TCP de F09.4 añade esas capacidades en el extremo servidor.
3. No se implementan PDM, TDM ni ADC multicanal.
4. La calibración es relativa; no hay SPL ni unidades físicas calibradas.
5. Los pines, relojes y consumo no están validados eléctricamente.
6. No se declara compatibilidad C4/C5 para ESP32.

## 7. Extensibilidad documentada

- **STM32:** reutilizar `f09x_protocol` y sustituir la capa de fuente por HAL/LL (I2S/SAI + ADC); la transmisión puede usar lwIP o un módem externo. No implementado.
- **RP2040/RP2350:** usar PIO para I²S y ADC; el codec C es portable. No implementado.
- **Arduino/Nordic:** requieren adaptación de transporte y fuente; no implementado.
- **PDM/TDM:** requieren decimación/multiplexación y configuración de relojes; no implementado.

Cualquier plataforma sin firmware compilado y adaptador verificado permanece en C0/C1, nunca en C2/C3 por analogía.
