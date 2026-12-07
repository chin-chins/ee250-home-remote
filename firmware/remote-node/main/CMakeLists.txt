# ESP-IDF 6 split the drivers out of the `driver` umbrella component.
set(app_requires app_net app_json esp_timer)
if(IDF_VERSION_MAJOR GREATER_EQUAL 6)
    list(APPEND app_requires esp_driver_i2c esp_driver_gpio)
else()
    list(APPEND app_requires driver)
endif()

idf_component_register(SRCS "main.c" "mpu6050.c" "window_json.c"
                       INCLUDE_DIRS "."
                       REQUIRES ${app_requires})
