idf_component_register(
    SRCS "f09x_main.c"
    INCLUDE_DIRS "."
    REQUIRES f09x_protocol esp_wifi nvs_flash esp_event esp_netif lwip esp_adc
             esp_timer esp_driver_i2s esp_driver_gpio
)
