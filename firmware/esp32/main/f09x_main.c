/* AudioSense F09x Edge - firmware de referencia ESP32-S3.
 *
 * Adquiere bloques por I2S o ADC, los encola en un buffer acotado con descarte
 * contabilizado y los transmite por TCP con secuencia, integridad CRC32 y
 * reconexion. No implementa escritura ni actuacion sobre maquinaria.
 */

#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>

#include "esp_adc/adc_oneshot.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "driver/i2s_std.h"
#include "driver/gpio.h"
#include "sdkconfig.h"

#include "f09x_protocol.h"

#define F09X_MAX_BLOCK_SAMPLES 1024
#define F09X_LOCAL_MAX_CHANNELS 2
_Static_assert(F09X_LOCAL_MAX_CHANNELS <= F09X_MAX_CHANNELS,
               "canales locales exceden el codec ASF1");
#define F09X_WIFI_BIT BIT0
#define F09X_TAG "f09x_edge"

#if CONFIG_F09X_BLOCK_SAMPLES > F09X_MAX_BLOCK_SAMPLES
#error "CONFIG_F09X_BLOCK_SAMPLES excede el maximo"
#endif
#if CONFIG_F09X_SOURCE_I2S && CONFIG_F09X_I2S_CHANNELS > F09X_LOCAL_MAX_CHANNELS
#error "CONFIG_F09X_I2S_CHANNELS excede el maximo"
#endif

typedef struct {
    float data[F09X_MAX_BLOCK_SAMPLES * F09X_LOCAL_MAX_CHANNELS];
    uint32_t n_samples;
    uint16_t channels;
    uint16_t dropped_before;
    uint32_t sequence;
    uint64_t start_sample;
    uint64_t device_time_ns;
} f09x_block_t;

static EventGroupHandle_t s_wifi_events;
static SemaphoreHandle_t s_ring_mutex;
static SemaphoreHandle_t s_ring_available;
static f09x_block_t s_ring[CONFIG_F09X_BUFFER_BLOCKS];
static size_t s_ring_head;
static size_t s_ring_tail;
static size_t s_ring_count;
static volatile uint32_t s_produced;
static volatile uint32_t s_dropped;
static volatile uint32_t s_sent;
static volatile uint32_t s_send_failures;
static uint32_t s_unreported_drops;
static int s_socket = -1;

static f09x_block_t s_producer_block;
static int32_t s_raw[F09X_MAX_BLOCK_SAMPLES * F09X_LOCAL_MAX_CHANNELS];
static uint8_t s_tx_frame[F09X_FRAME_OVERHEAD + F09X_MAX_BLOCK_SAMPLES * F09X_LOCAL_MAX_CHANNELS * 4];

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data) {
    (void)arg;
    (void)data;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(s_wifi_events, F09X_WIFI_BIT);
        ESP_LOGW(F09X_TAG, "Wi-Fi desconectado; reintentando");
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        xEventGroupSetBits(s_wifi_events, F09X_WIFI_BIT);
        ESP_LOGI(F09X_TAG, "Wi-Fi conectado");
    }
}

static void wifi_start(void) {
    s_wifi_events = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL, NULL));

    wifi_config_t wifi_config = {0};
    snprintf((char *)wifi_config.sta.ssid, sizeof(wifi_config.sta.ssid), "%s",
             CONFIG_F09X_WIFI_SSID);
    snprintf((char *)wifi_config.sta.password, sizeof(wifi_config.sta.password), "%s",
             CONFIG_F09X_WIFI_PASSWORD);
    wifi_config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    if (strlen(CONFIG_F09X_WIFI_PASSWORD) == 0) {
        wifi_config.sta.threshold.authmode = WIFI_AUTH_OPEN;
    }
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_start());
    if (strlen(CONFIG_F09X_WIFI_SSID) == 0) {
        ESP_LOGW(F09X_TAG, "Wi-Fi sin SSID configurado; use menuconfig");
        return;
    }
    EventBits_t bits = xEventGroupWaitBits(
        s_wifi_events, F09X_WIFI_BIT, pdFALSE, pdTRUE, pdMS_TO_TICKS(15000));
    if ((bits & F09X_WIFI_BIT) == 0) {
        ESP_LOGW(F09X_TAG, "Wi-Fi no disponible tras 15 s; se reintentara");
    }
}

static int connect_server(void) {
    struct addrinfo hints = {0};
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    char port[8];
    snprintf(port, sizeof(port), "%d", CONFIG_F09X_SERVER_PORT);
    struct addrinfo *res = NULL;
    if (getaddrinfo(CONFIG_F09X_SERVER_HOST, port, &hints, &res) != 0 || res == NULL) {
        return -1;
    }
    int fd = socket(res->ai_family, res->ai_socktype, res->ai_protocol);
    if (fd < 0) {
        freeaddrinfo(res);
        return -1;
    }
    int flags = fcntl(fd, F_GETFL, 0);
    fcntl(fd, F_SETFL, flags | O_NONBLOCK);
    int rc = connect(fd, res->ai_addr, res->ai_addrlen);
    if (rc != 0 && errno != EINPROGRESS) {
        close(fd);
        freeaddrinfo(res);
        return -1;
    }
    if (rc != 0) {
        fd_set writefds;
        FD_ZERO(&writefds);
        FD_SET(fd, &writefds);
        struct timeval timeout = {.tv_sec = 2, .tv_usec = 0};
        if (select(fd + 1, NULL, &writefds, NULL, &timeout) <= 0) {
            close(fd);
            freeaddrinfo(res);
            return -1;
        }
        int socket_error = 0;
        socklen_t error_len = sizeof(socket_error);
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &socket_error, &error_len) != 0 ||
            socket_error != 0) {
            close(fd);
            freeaddrinfo(res);
            return -1;
        }
    }
    fcntl(fd, F_SETFL, flags);
    freeaddrinfo(res);
    return fd;
}

static int send_all(int fd, const uint8_t *data, size_t len) {
    size_t offset = 0;
    while (offset < len) {
        int sent = send(fd, data + offset, len - offset, 0);
        if (sent <= 0) {
            return -1;
        }
        offset += (size_t)sent;
    }
    return 0;
}

static void ring_push(f09x_block_t *block) {
    xSemaphoreTake(s_ring_mutex, portMAX_DELAY);
    if (s_ring_count == CONFIG_F09X_BUFFER_BLOCKS) {
        s_ring_tail = (s_ring_tail + 1) % CONFIG_F09X_BUFFER_BLOCKS;
        s_ring_count--;
        s_dropped++;
        s_unreported_drops++;
        ESP_LOGW(F09X_TAG, "buffer lleno: bloque descartado (total %lu)",
                 (unsigned long)s_dropped);
    }
    block->dropped_before = (uint16_t)(s_unreported_drops > 0xFFFFu
                                           ? 0xFFFFu
                                           : s_unreported_drops);
    s_unreported_drops = 0;
    s_ring[s_ring_head] = *block;
    s_ring_head = (s_ring_head + 1) % CONFIG_F09X_BUFFER_BLOCKS;
    s_ring_count++;
    xSemaphoreGive(s_ring_mutex);
    xSemaphoreGive(s_ring_available);
}

static int ring_pop(f09x_block_t *block) {
    if (xSemaphoreTake(s_ring_available, pdMS_TO_TICKS(1000)) != pdTRUE) {
        return 0;
    }
    xSemaphoreTake(s_ring_mutex, portMAX_DELAY);
    if (s_ring_count == 0) {
        xSemaphoreGive(s_ring_mutex);
        return 0;
    }
    *block = s_ring[s_ring_tail];
    s_ring_tail = (s_ring_tail + 1) % CONFIG_F09X_BUFFER_BLOCKS;
    s_ring_count--;
    xSemaphoreGive(s_ring_mutex);
    return 1;
}

#if CONFIG_F09X_SOURCE_I2S
static i2s_chan_handle_t s_i2s_rx;

static esp_err_t source_open(uint32_t channels) {
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    esp_err_t err = i2s_new_channel(&chan_cfg, NULL, &s_i2s_rx);
    if (err != ESP_OK) {
        return err;
    }
    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(CONFIG_F09X_SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_32BIT,
            channels == 1 ? I2S_SLOT_MODE_MONO : I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = GPIO_NUM_5,
            .ws = GPIO_NUM_6,
            .dout = I2S_GPIO_UNUSED,
            .din = GPIO_NUM_7,
            .invert_flags = {0},
        },
    };
    err = i2s_channel_init_std_mode(s_i2s_rx, &std_cfg);
    if (err != ESP_OK) {
        return err;
    }
    return i2s_channel_enable(s_i2s_rx);
}

static esp_err_t source_read(int32_t *buffer, size_t samples, size_t channels) {
    size_t wanted = samples * channels * sizeof(int32_t);
    size_t offset = 0;
    while (offset < wanted) {
        size_t got = 0;
        esp_err_t err = i2s_channel_read(
            s_i2s_rx, (uint8_t *)buffer + offset, wanted - offset, &got, portMAX_DELAY);
        if (err != ESP_OK) {
            return err;
        }
        if (got == 0) {
            return ESP_ERR_TIMEOUT;
        }
        offset += got;
    }
    return ESP_OK;
}
#else
static adc_oneshot_unit_handle_t s_adc;

static esp_err_t source_open(uint32_t channels) {
    (void)channels;
    adc_oneshot_unit_init_cfg_t unit_cfg = {.unit_id = ADC_UNIT_1};
    esp_err_t err = adc_oneshot_new_unit(&unit_cfg, &s_adc);
    if (err != ESP_OK) {
        return err;
    }
    adc_oneshot_chan_cfg_t chan_cfg = {
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    return adc_oneshot_config_channel(s_adc, ADC_CHANNEL_0, &chan_cfg);
}

static esp_err_t source_read(int32_t *buffer, size_t samples, size_t channels) {
    (void)channels;
    for (size_t i = 0; i < samples; i++) {
        int value = 0;
        esp_err_t err = adc_oneshot_read(s_adc, ADC_CHANNEL_0, &value);
        if (err != ESP_OK) {
            return err;
        }
        buffer[i] = value;
    }
    return ESP_OK;
}
#endif

static uint32_t source_channels(void) {
#if CONFIG_F09X_SOURCE_I2S
    return CONFIG_F09X_I2S_CHANNELS;
#else
    return 1;
#endif
}

static uint8_t source_kind(void) {
#if CONFIG_F09X_SOURCE_I2S
    return F09X_SOURCE_I2S;
#else
    return F09X_SOURCE_ADC;
#endif
}

static void producer_task(void *arg) {
    (void)arg;
    const uint32_t channels = source_channels();
    const uint32_t samples = CONFIG_F09X_BLOCK_SAMPLES;
    uint64_t start_sample = 0;
    uint32_t sequence = 0;
    ESP_LOGI(F09X_TAG, "productor: %lu Hz, %lu canal(es), %lu muestras/bloque",
             (unsigned long)CONFIG_F09X_SAMPLE_RATE, (unsigned long)channels,
             (unsigned long)samples);
    for (;;) {
        esp_err_t err = source_read(s_raw, samples, channels);
        if (err != ESP_OK) {
            ESP_LOGW(F09X_TAG, "lectura de fuente: %s", esp_err_to_name(err));
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        f09x_block_t *block = &s_producer_block;
        block->n_samples = samples;
        block->channels = (uint16_t)channels;
        block->sequence = sequence++;
        block->start_sample = start_sample;
        block->device_time_ns =
            (uint64_t)((double)start_sample * 1e9 / (double)CONFIG_F09X_SAMPLE_RATE);
        block->dropped_before = 0;
        for (size_t i = 0; i < samples * channels; i++) {
#if CONFIG_F09X_SOURCE_I2S
            float value = (float)((double)s_raw[i] / 2147483648.0);
#else
            float value = (float)(((double)s_raw[i] - 2048.0) / 2048.0);
#endif
            if (value > 1.0f) {
                value = 1.0f;
            } else if (value < -1.0f) {
                value = -1.0f;
            }
            block->data[i] = value;
        }
        start_sample += samples;
        ring_push(block);
        s_produced++;
        if ((s_produced % 100u) == 0u) {
            ESP_LOGI(F09X_TAG, "producidos=%lu enviados=%lu descartados=%lu fallos=%lu",
                     (unsigned long)s_produced, (unsigned long)s_sent,
                     (unsigned long)s_dropped, (unsigned long)s_send_failures);
        }
    }
}

static void sender_task(void *arg) {
    (void)arg;
    f09x_block_t *block = (f09x_block_t *)pvPortMalloc(sizeof(f09x_block_t));
    if (block == NULL) {
        ESP_LOGE(F09X_TAG, "sin memoria para bloque del emisor");
        vTaskDelete(NULL);
        return;
    }
    for (;;) {
        if (!ring_pop(block)) {
            continue;
        }
        if (s_socket < 0) {
            for (int attempt = 0; attempt < 5 && s_socket < 0; attempt++) {
                s_socket = connect_server();
                if (s_socket < 0) {
                    vTaskDelay(pdMS_TO_TICKS(500));
                }
            }
            if (s_socket < 0) {
                s_send_failures++;
                ESP_LOGW(F09X_TAG, "sin servidor; bloque %lu perdido de forma explicita",
                         (unsigned long)block->sequence);
                continue;
            }
        }
        f09x_frame_t frame = {
            .version = F09X_VERSION,
            .flags = (uint8_t)((block->sequence == 0 ? F09X_FLAG_FIRST_BLOCK : 0u) |
                               (block->dropped_before > 0 ? F09X_FLAG_OVERFLOW : 0u)),
            .channels = block->channels,
            .sequence = block->sequence,
            .start_sample = block->start_sample,
            .sample_rate_hz = CONFIG_F09X_SAMPLE_RATE,
            .format = F09X_FORMAT_FLOAT32,
            .source = source_kind(),
            .payload_bytes = block->n_samples * block->channels * 4u,
            .device_time_ns = block->device_time_ns,
            .reserved = block->dropped_before,
        };
        size_t size = f09x_frame_encode(&frame, block->data, s_tx_frame, sizeof(s_tx_frame));
        if (size == 0 || send_all(s_socket, s_tx_frame, size) != 0) {
            s_send_failures++;
            ESP_LOGW(F09X_TAG, "fallo de envio; reconectando (total %lu)",
                     (unsigned long)s_send_failures);
            close(s_socket);
            s_socket = -1;
            continue;
        }
        s_sent++;
    }
}

void app_main(void) {
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    s_ring_mutex = xSemaphoreCreateMutex();
    s_ring_available = xSemaphoreCreateCounting(CONFIG_F09X_BUFFER_BLOCKS, 0);
    if (s_ring_mutex == NULL || s_ring_available == NULL) {
        ESP_LOGE(F09X_TAG, "no se pudo crear el buffer");
        return;
    }
    wifi_start();
    esp_err_t source_err = source_open(source_channels());
    if (source_err != ESP_OK) {
        ESP_LOGE(F09X_TAG, "no se pudo abrir la fuente: %s", esp_err_to_name(source_err));
        return;
    }
    xTaskCreatePinnedToCore(producer_task, "f09x_producer", 8192, NULL, 5, NULL, 0);
    xTaskCreatePinnedToCore(sender_task, "f09x_sender", 8192, NULL, 4, NULL, 1);
    ESP_LOGI(F09X_TAG, "servidor %s:%d", CONFIG_F09X_SERVER_HOST, CONFIG_F09X_SERVER_PORT);
}
