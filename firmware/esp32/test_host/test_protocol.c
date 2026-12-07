/* Pruebas del nucleo de protocolo F09x en el host (sin ESP-IDF). */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "f09x_protocol.h"

static int write_file(const char *path, const uint8_t *data, size_t len) {
    FILE *file = fopen(path, "wb");
    if (file == NULL) {
        return -1;
    }
    size_t written = fwrite(data, 1, len, file);
    fclose(file);
    return written == len ? 0 : -1;
}

static int read_file(const char *path, uint8_t *data, size_t cap, size_t *len) {
    FILE *file = fopen(path, "rb");
    if (file == NULL) {
        return -1;
    }
    *len = fread(data, 1, cap, file);
    int error = ferror(file);
    fclose(file);
    return error ? -1 : 0;
}

static int test_roundtrip(uint8_t *encoded, size_t *encoded_len) {
    float payload[32];
    for (size_t i = 0; i < 32; i++) {
        payload[i] = (float)i / 32.0f - 0.5f;
    }
    f09x_frame_t frame = {
        .version = F09X_VERSION,
        .flags = F09X_FLAG_FIRST_BLOCK | F09X_FLAG_OVERFLOW,
        .channels = 2,
        .sequence = 7,
        .start_sample = 1024,
        .sample_rate_hz = 16000,
        .format = F09X_FORMAT_FLOAT32,
        .source = F09X_SOURCE_I2S,
        .payload_bytes = sizeof(payload),
        .device_time_ns = 64000000,
        .reserved = 3,
    };
    *encoded_len = f09x_frame_encode(&frame, payload, encoded, 4096);
    if (*encoded_len != F09X_FRAME_OVERHEAD + sizeof(payload)) {
        fprintf(stderr, "encode: tamano inesperado %zu\n", *encoded_len);
        return -1;
    }
    f09x_frame_t decoded;
    const uint8_t *payload_out = NULL;
    if (f09x_frame_decode(encoded, *encoded_len, &decoded, &payload_out) != 0) {
        fprintf(stderr, "decode fallo\n");
        return -1;
    }
    if (decoded.sequence != 7 || decoded.start_sample != 1024 ||
        decoded.channels != 2 || decoded.payload_bytes != sizeof(payload) ||
        decoded.device_time_ns != 64000000 || decoded.reserved != 3) {
        fprintf(stderr, "campos decodificados incorrectos\n");
        return -1;
    }
    if (memcmp(payload, payload_out, sizeof(payload)) != 0) {
        fprintf(stderr, "payload distinto\n");
        return -1;
    }
    encoded[*encoded_len - 1] ^= 0xFFu;
    if (f09x_frame_decode(encoded, *encoded_len, &decoded, &payload_out) == 0) {
        fprintf(stderr, "CRC corrupto aceptado\n");
        return -1;
    }
    encoded[*encoded_len - 1] ^= 0xFFu;
    return 0;
}

static int verify_file(const char *path) {
    uint8_t data[65536];
    size_t len = 0;
    if (read_file(path, data, sizeof(data), &len) != 0) {
        fprintf(stderr, "no se pudo leer %s\n", path);
        return -1;
    }
    f09x_frame_t frame;
    const uint8_t *payload = NULL;
    if (f09x_frame_decode(data, len, &frame, &payload) != 0) {
        fprintf(stderr, "marco Python invalido\n");
        return -1;
    }
    printf("VERIFY_OK sequence=%u start=%llu channels=%u bytes=%u\n",
           frame.sequence, (unsigned long long)frame.start_sample,
           frame.channels, frame.payload_bytes);
    return 0;
}

int main(int argc, char **argv) {
    if (argc > 2 && strcmp(argv[1], "verify") == 0) {
        return verify_file(argv[2]) == 0 ? 0 : 1;
    }
    if (f09x_crc32((const uint8_t *)"123456789", 9) != 0xCBF43926u) {
        fprintf(stderr, "vector CRC32 incorrecto\n");
        return 1;
    }
    uint8_t encoded[4096];
    size_t encoded_len = 0;
    if (test_roundtrip(encoded, &encoded_len) != 0) {
        return 1;
    }
    if (argc > 1 && write_file(argv[1], encoded, encoded_len) != 0) {
        fprintf(stderr, "no se pudo escribir %s\n", argv[1]);
        return 1;
    }
    printf("HOST_OK crc=0xCBF43926 bytes=%zu\n", encoded_len);
    return 0;
}
