/* Protocolo binario F09x para bloques de adquisicion ESP32.
 *
 * Marco: cabecera de 40 bytes + payload float32 LE + CRC32 de 4 bytes.
 * El mismo codigo se compila en ESP-IDF y en el host para pruebas.
 */
#ifndef F09X_PROTOCOL_H
#define F09X_PROTOCOL_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define F09X_MAGIC "ASF1"
#define F09X_VERSION 1u
#define F09X_HEADER_BYTES 40u
#define F09X_CRC_BYTES 4u
#define F09X_FRAME_OVERHEAD (F09X_HEADER_BYTES + F09X_CRC_BYTES)
#define F09X_MAX_CHANNELS 64u
#define F09X_MAX_PAYLOAD_BYTES (16u * 1024u * 1024u)
#define F09X_FORMAT_FLOAT32 0u
#define F09X_SOURCE_I2S 0u
#define F09X_SOURCE_ADC 1u
#define F09X_FLAG_FIRST_BLOCK 0x01u
#define F09X_FLAG_OVERFLOW 0x02u

typedef struct {
    uint8_t version;
    uint8_t flags;
    uint16_t channels;
    uint32_t sequence;
    uint64_t start_sample;
    uint32_t sample_rate_hz;
    uint8_t format;
    uint8_t source;
    uint32_t payload_bytes;
    uint64_t device_time_ns;
    uint16_t reserved;
} f09x_frame_t;

uint32_t f09x_crc32(const uint8_t *data, size_t len);

/* Devuelve el tamano total o 0 si los parametros no son validos. */
size_t f09x_frame_encode(const f09x_frame_t *frame, const void *payload,
                         uint8_t *out, size_t out_cap);

/* Devuelve 0 si el marco es valido; negativo si no.
 * payload_out apunta al payload dentro de data (no se copia).
 */
int f09x_frame_decode(const uint8_t *data, size_t len, f09x_frame_t *frame,
                      const uint8_t **payload_out);

size_t f09x_frame_size(const f09x_frame_t *frame);

#ifdef __cplusplus
}
#endif

#endif
