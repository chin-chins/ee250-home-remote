set(net_requires app_json esp_wifi esp_netif esp_event nvs_flash esp_timer)
if(IDF_VERSION_MAJOR GREATER_EQUAL 6)
    list(APPEND net_requires espressif__mqtt)
else()
    list(APPEND net_requires mqtt)
endif()

idf_component_register(SRCS "app_net.c"
                       INCLUDE_DIRS "include"
                       REQUIRES ${net_requires})
