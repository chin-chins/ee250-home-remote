/*
 * app_net.h - Wi-Fi station plus MQTT client shared by both ESP32 nodes.
 *
 * Both nodes need the same things: join Wi-Fi, reconnect forever with
 * backoff, keep an MQTT session with a retained last-will so the server can
 * see a node drop, and publish a periodic status message. Only the topics
 * and the extra status fields differ, so that part is supplied by the caller.
 *
 * AI-assisted implementation (see README).
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "app_json.h"
#include "esp_err.h"
#include "mqtt_client.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Called from the MQTT event task every time the session comes up, including
 * after a reconnect, so subscriptions and retained state can be restored. */
typedef void (*app_net_up_cb_t)(void *ctx);

/* Called from the MQTT event task for each message on a subscribed topic.
 * `topic` and `data` are not NUL terminated. */
typedef void (*app_net_data_cb_t)(const char *topic, int topic_len,
                                  const char *data, int data_len, void *ctx);

/* Called while a status payload is being built. Append comma-prefixed
 * fields, for example: app_json_raw(b, ",\"windows\":"); */
typedef void (*app_net_status_cb_t)(app_json_buf_t *b, void *ctx);

typedef struct {
    const char         *role;             /* "remote" or "light"; forms the device id */
    const char         *status_topic;     /* retained online/offline status */
    const char         *subscribe_topic;  /* NULL when the node only publishes */
    int                 subscribe_qos;
    app_net_up_cb_t     on_mqtt_up;
    app_net_data_cb_t   on_data;
    app_net_status_cb_t on_status;
    void               *ctx;
} app_net_config_t;

/* Brings up NVS, Wi-Fi and MQTT and starts the status task. Returns once the
 * stack is started; it does not wait for a connection. */
esp_err_t app_net_start(const app_net_config_t *config);

/* "remote-a1b2c3", derived from the station MAC, stable across reboots. */
const char *app_net_device_id(void);

/* Random per-boot identifier, so the server can tell one run from the next. */
const char *app_net_boot_id(void);

bool app_net_wifi_up(void);
bool app_net_mqtt_up(void);

/* Access point signal strength in dBm, or 0 when not associated. */
int app_net_rssi(void);

/* Publishes on the shared client. Returns the message id, or -1 when the
 * session is down or the outbox is full. Safe from any task. */
int app_net_publish(const char *topic, const char *payload, int len, int qos, bool retain);

/* Publishes a status message immediately instead of waiting for the timer. */
void app_net_publish_status(void);

#ifdef __cplusplus
}
#endif
