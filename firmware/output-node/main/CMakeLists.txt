# ESP-IDF 6 split the drivers out of the `driver` umbrella and dropped the
# bundled cJSON component, so the requirements differ by major version.
set(app_requires app_net app_json)
if(IDF_VERSION_MAJOR GREATER_EQUAL 6)
    list(APPEND app_requires esp_driver_ledc esp_driver_gpio)
else()
    list(APPEND app_requires driver)
endif()

idf_component_register(SRCS "main.c" "led.c" "light_cmd.c"
                       INCLUDE_DIRS "."
                       REQUIRES ${app_requires})
