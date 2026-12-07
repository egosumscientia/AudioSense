#include "f09x_protocol.h"

#include <string.h>

static uint32_t rd_u32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static uint64_t rd_u64(const uint8_t *p) {
    return (uint64_t)rd_u32(p) | ((uint64_t)rd_u32(p + 4) << 32);
}

static void wr_u16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}

static void wr_u32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static void wr_u64(uint8_t *p, uint64_t v) {
    wr_u32(p, (uint32_t)(v & 0xFFFFFFFFu));
    wr_u32(p + 4, (uint32_t)(v >> 32));
}

uint32_t f09x_crc32(const uint8_t *data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int bit = 0; bit < 8; bit++) {
            uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

size_t f09x_frame_size(const f09x_frame_t *frame) {
    if (frame == NULL) {
        return 0;
    }
    return F09X_FRAME_OVERHEAD + (size_t)frame->payload_bytes;
}

static int validate_fields(const f09x_frame_t *frame) {
    if (frame == NULL) {
        return -1;
    }
    if (frame->version != F09X_VERSION) {
        return -2;
    }
    if (frame->channels == 0 || frame->channels > F09X_MAX_CHANNELS) {
        return -3;
    }
    if (frame->sample_rate_hz == 0 || frame->sample_rate_hz > 1000000u) {
        return -4;
    }
    if (frame->format != F09X_FORMAT_FLOAT32) {
        return -5;
    }
    if (frame->payload_bytes == 0 || frame->payload_bytes > F09X_MAX_PAYLOAD_BYTES) {
        return -6;
    }
    if (frame->payload_bytes % ((uint32_t)frame->channels * 4u) != 0) {
        return -7;
    }
    return 0;
}

size_t f09x_frame_encode(const f09x_frame_t *frame, const void *payload,
                         uint8_t *out, size_t out_cap) {
    int check = validate_fields(frame);
    if (check != 0 || payload == NULL || out == NULL) {
        return 0;
    }
    size_t total = f09x_frame_size(frame);
    if (total < F09X_FRAME_OVERHEAD || out_cap < total) {
        return 0;
    }
    memcpy(out, F09X_MAGIC, 4);
    out[4] = frame->version;
    out[5] = frame->flags;
    wr_u16(out + 6, frame->channels);
    wr_u32(out + 8, frame->sequence);
    wr_u64(out + 12, frame->start_sample);
    wr_u32(out + 20, frame->sample_rate_hz);
    out[24] = frame->format;
    out[25] = frame->source;
    wr_u32(out + 26, frame->payload_bytes);
    wr_u64(out + 30, frame->device_time_ns);
    wr_u16(out + 38, frame->reserved);
    memcpy(out + F09X_HEADER_BYTES, payload, frame->payload_bytes);
    uint32_t crc = f09x_crc32(out, F09X_HEADER_BYTES + frame->payload_bytes);
    wr_u32(out + F09X_HEADER_BYTES + frame->payload_bytes, crc);
    return total;
}

int f09x_frame_decode(const uint8_t *data, size_t len, f09x_frame_t *frame,
                      const uint8_t **payload_out) {
    if (data == NULL || frame == NULL || payload_out == NULL) {
        return -1;
    }
    if (len < F09X_FRAME_OVERHEAD) {
        return -2;
    }
    if (memcmp(data, F09X_MAGIC, 4) != 0) {
        return -3;
    }
    frame->version = data[4];
    frame->flags = data[5];
    frame->channels = (uint16_t)(data[6] | (data[7] << 8));
    frame->sequence = rd_u32(data + 8);
    frame->start_sample = rd_u64(data + 12);
    frame->sample_rate_hz = rd_u32(data + 20);
    frame->format = data[24];
    frame->source = data[25];
    frame->payload_bytes = rd_u32(data + 26);
    frame->device_time_ns = rd_u64(data + 30);
    frame->reserved = (uint16_t)(data[38] | (data[39] << 8));
    int check = validate_fields(frame);
    if (check != 0) {
        return check;
    }
    size_t total = f09x_frame_size(frame);
    if (len < total) {
        return -8;
    }
    uint32_t expected = rd_u32(data + F09X_HEADER_BYTES + frame->payload_bytes);
    uint32_t actual = f09x_crc32(data, F09X_HEADER_BYTES + frame->payload_bytes);
    if (expected != actual) {
        return -9;
    }
    *payload_out = data + F09X_HEADER_BYTES;
    return 0;
}
