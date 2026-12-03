/*
 * Output node: subscribes to light commands, drives the LED, and reports
 * back what it actually did.
 *
 * The server owns mode and gesture logic, so this node deliberately holds no
 * policy of its own. It validates each command, clamps brightness to the
 * configured limits, applies it, and republishes the resulting state as a
 * retained message. The dashboard can therefore show the physical output
 * rather than what the server hoped the output would be.
 *
 * AI-assisted implementation (see README).
 */
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>

#include "app_json.h"
#include "app_net.h"
#include "cJSON.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "led.h"

#define TOPIC_CMD     "ee250/v1/light/cmd"
#define TOPIC_STATE   "ee250/v1/light/state"
#define TOPIC_STATUS  "ee250/v1/light/status"

#define MAX_CMD_BYTES 512
#define STATE_BYTES   384

static const char *TAG = "light";

static volatile uint32_t s_commands_applied;
static volatile uint32_t s_commands_rejected;
static volatile uint32_t s_commands_clamped;
static int64_t  s_last_cmd_seq = -1;
static bool     s_last_clamped;
static int      s_last_requested = -1;

static void publish_state(void)
{
    char storage[STATE_BYTES];
    app_json_buf_t b;
    app_json_init(&b, storage, sizeof(storage));

    app_json_raw(&b, "{\"schema_version\":1,\"device_id\":");
    app_json_string(&b, app_net_device_id());
    app_json_raw(&b, ",\"boot_id\":");
    app_json_string(&b, app_net_boot_id());
    app_json_raw(&b, ",\"on\":");
    app_json_raw(&b, led_is_on() ? "true" : "false");
    app_json_raw(&b, ",\"brightness\":");
    app_json_int(&b, led_brightness());
    app_json_raw(&b, ",\"requested_brightness\":");
    app_json_int(&b, s_last_requested);
    app_json_raw(&b, ",\"clamped\":");
    app_json_raw(&b, s_last_clamped ? "true" : "false");
    app_json_raw(&b, ",\"duty\":");
    app_json_int(&b, (long long)led_duty());
    app_json_raw(&b, ",\"duty_max\":");
    app_json_int(&b, (long long)led_duty_max());
    app_json_raw(&b, ",\"cmd_seq\":");
    app_json_int(&b, s_last_cmd_seq);
    app_json_raw(&b, ",\"applied_ms\":");
    app_json_int(&b, esp_timer_get_time() / 1000);
    app_json_char(&b, '}');

    if (!app_json_ok(&b)) {
        ESP_LOGE(TAG, "State payload truncated");
        return;
    }
    /* Retained, so a dashboard that starts later still sees the real state. */
    app_net_publish(TOPIC_STATE, storage, (int)b.len, 1, true);
}

/* Parses and applies one command. Returns false when the payload is not a
 * command this node is willing to act on. */
static bool handle_command(const char *data, int len)
{
    if (len <= 0 || len > MAX_CMD_BYTES) {
        ESP_LOGW(TAG, "Rejected command of %d bytes", len);
        return false;
    }

    cJSON *root = cJSON_ParseWithLength(data, (size_t)len);
    if (root == NULL || !cJSON_IsObject(root)) {
        ESP_LOGW(TAG, "Rejected command that is not a JSON object");
        cJSON_Delete(root);
        return false;
    }

    bool accepted = false;
    int requested = 0;
    const cJSON *version    = cJSON_GetObjectItemCaseSensitive(root, "schema_version");
    const cJSON *on         = cJSON_GetObjectItemCaseSensitive(root, "on");
    const cJSON *brightness = cJSON_GetObjectItemCaseSensitive(root, "brightness");
    const cJSON *seq        = cJSON_GetObjectItemCaseSensitive(root, "seq");

    if (!cJSON_IsNumber(version) || version->valueint != 1) {
        ESP_LOGW(TAG, "Rejected command with unexpected schema_version");
        goto done;
    }
    if (!cJSON_IsBool(on)) {
        ESP_LOGW(TAG, "Rejected command without a boolean \"on\"");
        goto done;
    }
    if (!cJSON_IsNumber(brightness)) {
        ESP_LOGW(TAG, "Rejected command without a numeric \"brightness\"");
        goto done;
    }

    requested = brightness->valueint;
    if (requested < 0 || requested > 100) {
        /* Out of range is a server bug worth seeing, but the light should
         * still do something sensible, so it is clamped rather than ignored. */
        ESP_LOGW(TAG, "Brightness %d outside 0 to 100, clamping", requested);
    }

    int applied = led_apply(cJSON_IsTrue(on), requested);
    s_last_requested = requested;
    s_last_clamped = (applied != requested);
    s_last_cmd_seq = cJSON_IsNumber(seq) ? (int64_t)seq->valuedouble : -1;
    if (s_last_clamped) {
        s_commands_clamped++;
    }
    s_commands_applied++;
    accepted = true;

    ESP_LOGI(TAG, "Light %s at %d%% (requested %d, duty %" PRIu32 ")",
             led_is_on() ? "on" : "off", applied, requested, led_duty());

done:
    cJSON_Delete(root);
    return accepted;
}

static void on_data(const char *topic, int topic_len,
                    const char *data, int data_len, void *ctx)
{
    (void)ctx;
    if (topic_len != (int)strlen(TOPIC_CMD) ||
        strncmp(topic, TOPIC_CMD, (size_t)topic_len) != 0) {
        return;
    }
    if (handle_command(data, data_len)) {
        publish_state();
    } else {
        s_commands_rejected++;
    }
}

static void on_mqtt_up(void *ctx)
{
    (void)ctx;
    /* Republish state on every reconnect so the retained value cannot go
     * stale while the node was away. */
    publish_state();
}

static void status_extra(app_json_buf_t *b, void *ctx)
{
    (void)ctx;
    app_json_raw(b, ",\"role\":\"light\",\"on\":");
    app_json_raw(b, led_is_on() ? "true" : "false");
    app_json_raw(b, ",\"brightness\":");
    app_json_int(b, led_brightness());
    app_json_raw(b, ",\"commands_applied\":");
    app_json_int(b, s_commands_applied);
    app_json_raw(b, ",\"commands_rejected\":");
    app_json_int(b, s_commands_rejected);
    app_json_raw(b, ",\"commands_clamped\":");
    app_json_int(b, s_commands_clamped);
    app_json_raw(b, ",\"brightness_limits\":[");
    app_json_int(b, CONFIG_LIGHT_MIN_BRIGHTNESS);
    app_json_char(b, ',');
    app_json_int(b, CONFIG_LIGHT_MAX_BRIGHTNESS);
    app_json_char(b, ']');
#if CONFIG_LIGHT_ENABLE_TEMPERATURE
    app_json_raw(b, ",\"temperature_feature\":true");
#else
    app_json_raw(b, ",\"temperature_feature\":false");
#endif
}

void app_main(void)
{
    ESP_LOGI(TAG, "Light output node starting");

    ESP_ERROR_CHECK(led_init());
    led_apply(false, 50);

    const app_net_config_t net = {
        .role = "light",
        .status_topic = TOPIC_STATUS,
        .subscribe_topic = TOPIC_CMD,
        .subscribe_qos = 1,
        .on_mqtt_up = on_mqtt_up,
        .on_data = on_data,
        .on_status = status_extra,
    };
    ESP_ERROR_CHECK(app_net_start(&net));

    ESP_LOGI(TAG, "Listening on %s, reporting on %s", TOPIC_CMD, TOPIC_STATE);
}
