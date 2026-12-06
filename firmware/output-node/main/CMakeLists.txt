idf_component_register(SRCS "main.c" "led.c"
                       INCLUDE_DIRS "."
                       REQUIRES app_net app_json driver json)
