idf_component_register(SRCS "main.c" "mpu6050.c" "window_json.c"
                       INCLUDE_DIRS "."
                       REQUIRES app_net app_json driver esp_timer)
