idf_component_register(SRCS "app.c" "board.c" "motion.c" "protocol.c"
    INCLUDE_DIRS "."
    REQUIRES esp_driver_gpio esp_driver_gptimer esp_driver_pcnt esp_driver_ledc
             esp_driver_uart esp_timer)
