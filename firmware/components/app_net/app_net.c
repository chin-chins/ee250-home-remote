/* AI-assisted implementation (see README). */
#include "app_net.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "esp_event.h"
#include "esp_idf_version.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs_flash.h"

#if ESP_IDF_VERSION < ESP_IDF_VERSION_VAL(5, 0, 0)
#error "This firmware needs ESP-IDF v5.0 or later. Run idf.py --version."
#endif

/* The remote node's status reaches 419 bytes once every counter is at
 * its maximum, and the light node's 364. At 320 both silently truncated
 * and published nothing, so this is sized with real headroom. */
#define STATUS_BUF_BYTES   640
#define RECONNECT_MIN_US   (1000 * 1000)
#define RECONNECT_MAX_US   (30 * 1000 * 1000)

static const char *TAG = "app_net";

static app_net_config_t      s_cfg;
static esp_mqtt_client_handle_t s_client;
static esp_timer_handle_t    s_reconnect_timer;
static SemaphoreHandle_t     s_publish_lock;

static char s_device_id[32];
static char s_boot_id[17];
static char s_ip[16] = "0.0.0.0";
static char s_lwt[192];

static volatile bool s_wifi_up;
static volatile bool s_mqtt_up;
static int64_t s_reconnect_delay_us = RECONNECT_MIN_US;

/* ---------------------------------------------------------------- identity */

static void build_identity(const char *role)
{
    uint8_t mac[6] = {0};
    esp_err_t err = esp_read_mac(mac, ESP_MAC_WIFI_STA);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "Could not read station MAC: %s", esp_err_to_name(err));
    }
    snprintf(s_device_id, sizeof(s_device_id), "%s-%02x%02x%02x",
             role, mac[3], mac[4], mac[5]);

    /* Two 32-bit draws give the server a boot identifier it can treat as
     * unique without needing a clock on the device. */
    snprintf(s_boot_id, sizeof(s_boot_id), "%08" PRIx32 "%08" PRIx32,
             esp_random(), esp_random());
}

static void build_lwt(void)
{
    app_json_buf_t b;
    app_json_init(&b, s_lwt, sizeof(s_lwt));
    app_json_raw(&b, "{\"schema_version\":1,\"online\":false,\"device_id\":");
    app_json_string(&b, s_device_id);
    app_json_raw(&b, ",\"boot_id\":");
    app_json_string(&b, s_boot_id);
    app_json_raw(&b, ",\"reason\":\"last_will\"}");
    if (!app_json_ok(&b)) {
        ESP_LOGE(TAG, "Last-will payload truncated");
    }
}

/* ------------------------------------------------------------------- Wi-Fi */

static void reconnect_cb(void *arg)
{
    (void)arg;
    esp_err_t err = esp_wifi_connect();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "Reconnect attempt failed: %s", esp_err_to_name(err));
    }
}

static void schedule_reconnect(void)
{
    esp_timer_stop(s_reconnect_timer);
    ESP_LOGW(TAG, "Wi-Fi down, retrying in %lld ms", s_reconnect_delay_us / 1000);
    esp_timer_start_once(s_reconnect_timer, s_reconnect_delay_us);

    s_reconnect_delay_us *= 2;
    if (s_reconnect_delay_us > RECONNECT_MAX_US) {
        s_reconnect_delay_us = RECONNECT_MAX_US;
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t id, void *data)
{
    (void)arg;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        s_wifi_up = false;
        strcpy(s_ip, "0.0.0.0");
        schedule_reconnect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *event = (const ip_event_got_ip_t *)data;
        snprintf(s_ip, sizeof(s_ip), IPSTR, IP2STR(&event->ip_info.ip));
        s_wifi_up = true;
        s_reconnect_delay_us = RECONNECT_MIN_US;
        ESP_LOGI(TAG, "Wi-Fi up, address %s", s_ip);
    }
}

static esp_err_t wifi_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));

    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        IP_EVENT, IP_EVENT_STA_GOT_IP, wifi_event_handler, NULL, NULL));

    wifi_config_t wifi_config = {0};
    strlcpy((char *)wifi_config.sta.ssid, CONFIG_APP_WIFI_SSID,
            sizeof(wifi_config.sta.ssid));
    strlcpy((char *)wifi_config.sta.password, CONFIG_APP_WIFI_PASSWORD,
            sizeof(wifi_config.sta.password));

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
    /* Power save adds tens of milliseconds of latency to each publish, which
     * shows up directly as gesture-to-action delay. */
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    ESP_ERROR_CHECK(esp_wifi_start());
    return ESP_OK;
}

/* --------------------------------------------------------------------- MQTT */

static void mqtt_event_handler(void *arg, esp_event_base_t base,
                               int32_t id, void *data)
{
    (void)arg;
    (void)base;
    const esp_mqtt_event_handle_t event = (esp_mqtt_event_handle_t)data;

    switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED:
        s_mqtt_up = true;
        ESP_LOGI(TAG, "MQTT connected to %s", CONFIG_APP_MQTT_URI);
        if (s_cfg.subscribe_topic != NULL) {
            esp_mqtt_client_subscribe(s_client, s_cfg.subscribe_topic,
                                      s_cfg.subscribe_qos);
        }
        app_net_publish_status();
        if (s_cfg.on_mqtt_up != NULL) {
            s_cfg.on_mqtt_up(s_cfg.ctx);
        }
        break;

    case MQTT_EVENT_DISCONNECTED:
        s_mqtt_up = false;
        ESP_LOGW(TAG, "MQTT disconnected");
        break;

    case MQTT_EVENT_DATA:
        if (s_cfg.on_data != NULL) {
            s_cfg.on_data(event->topic, event->topic_len,
                          event->data, event->data_len, s_cfg.ctx);
        }
        break;

    case MQTT_EVENT_ERROR:
        ESP_LOGE(TAG, "MQTT error, transport_sock_errno=%d",
                 event->error_handle ? event->error_handle->esp_transport_sock_errno : 0);
        break;

    default:
        break;
    }
}

static esp_err_t mqtt_start(void)
{
    esp_mqtt_client_config_t cfg = {
        .broker.address.uri = CONFIG_APP_MQTT_URI,
        .credentials.client_id = s_device_id,
        .session.keepalive = 15,
        .session.last_will.topic = s_cfg.status_topic,
        .session.last_will.msg = s_lwt,
        .session.last_will.msg_len = (int)strlen(s_lwt),
        .session.last_will.qos = 1,
        .session.last_will.retain = true,
        .network.reconnect_timeout_ms = 2000,
        .network.timeout_ms = 8000,
        .buffer.size = 2048,
        .buffer.out_size = CONFIG_APP_MQTT_OUT_BUFFER,
    };

    s_client = esp_mqtt_client_init(&cfg);
    if (s_client == NULL) {
        return ESP_FAIL;
    }
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(
        s_client, ESP_EVENT_ANY_ID, mqtt_event_handler, NULL));
    return esp_mqtt_client_start(s_client);
}

/* ------------------------------------------------------------------- status */

void app_net_publish_status(void)
{
    if (!s_mqtt_up) {
        return;
    }

    char storage[STATUS_BUF_BYTES];
    app_json_buf_t b;
    app_json_init(&b, storage, sizeof(storage));

    app_json_raw(&b, "{\"schema_version\":1,\"online\":true,\"device_id\":");
    app_json_string(&b, s_device_id);
    app_json_raw(&b, ",\"boot_id\":");
    app_json_string(&b, s_boot_id);
    app_json_raw(&b, ",\"ip\":");
    app_json_string(&b, s_ip);
    app_json_raw(&b, ",\"rssi_dbm\":");
    app_json_int(&b, app_net_rssi());
    app_json_raw(&b, ",\"uptime_s\":");
    app_json_int(&b, esp_timer_get_time() / 1000000);
    app_json_raw(&b, ",\"free_heap\":");
    app_json_int(&b, (long long)esp_get_free_heap_size());

    if (s_cfg.on_status != NULL) {
        s_cfg.on_status(&b, s_cfg.ctx);
    }
    app_json_char(&b, '}');

    if (!app_json_ok(&b)) {
        ESP_LOGW(TAG, "Status payload truncated, not publishing");
        return;
    }
    app_net_publish(s_cfg.status_topic, storage, (int)b.len, 1, true);
}

static void status_task(void *arg)
{
    (void)arg;
    const TickType_t period = pdMS_TO_TICKS(CONFIG_APP_STATUS_PERIOD_S * 1000);
    TickType_t last = xTaskGetTickCount();
    while (true) {
        vTaskDelayUntil(&last, period);
        app_net_publish_status();
    }
}

/* ---------------------------------------------------------------- interface */

int app_net_publish(const char *topic, const char *payload, int len,
                    int qos, bool retain)
{
    if (!s_mqtt_up || s_client == NULL) {
        return -1;
    }
    /* esp_mqtt_client_publish is thread safe, but serializing keeps a large
     * window publish from interleaving with a status publish in the outbox. */
    if (xSemaphoreTake(s_publish_lock, pdMS_TO_TICKS(2000)) != pdTRUE) {
        ESP_LOGW(TAG, "Publish lock busy, dropping message on %s", topic);
        return -1;
    }
    int id = esp_mqtt_client_publish(s_client, topic, payload, len, qos, retain);
    xSemaphoreGive(s_publish_lock);
    return id;
}

const char *app_net_device_id(void) { return s_device_id; }
const char *app_net_boot_id(void)   { return s_boot_id; }
bool app_net_wifi_up(void)          { return s_wifi_up; }
bool app_net_mqtt_up(void)          { return s_mqtt_up; }

int app_net_rssi(void)
{
    wifi_ap_record_t ap;
    if (!s_wifi_up || esp_wifi_sta_get_ap_info(&ap) != ESP_OK) {
        return 0;
    }
    return ap.rssi;
}

esp_err_t app_net_start(const app_net_config_t *config)
{
    s_cfg = *config;

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    s_publish_lock = xSemaphoreCreateMutex();
    if (s_publish_lock == NULL) {
        return ESP_ERR_NO_MEM;
    }

    build_identity(config->role);
    build_lwt();
    ESP_LOGI(TAG, "device_id=%s boot_id=%s", s_device_id, s_boot_id);

    const esp_timer_create_args_t timer_args = {
        .callback = reconnect_cb,
        .name = "wifi_retry",
    };
    ESP_ERROR_CHECK(esp_timer_create(&timer_args, &s_reconnect_timer));

    ESP_ERROR_CHECK(wifi_start());
    ESP_ERROR_CHECK(mqtt_start());

    if (xTaskCreate(status_task, "status", 3072, NULL, 3, NULL) != pdPASS) {
        return ESP_ERR_NO_MEM;
    }
    return ESP_OK;
}
