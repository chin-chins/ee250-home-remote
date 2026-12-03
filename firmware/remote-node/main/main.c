/*
 * Remote node: samples the IMU at a fixed rate, groups samples into motion
 * windows, and publishes each window as JSON on ee250/v1/remote/motion.
 *
 * Three tasks share the work. An esp_timer fires at the sample period and
 * wakes the sampler, which does one I2C burst read and appends to a ring
 * buffer. Every hop the sampler copies the newest window into a queue. The
 * publisher drains that queue, serializes, and hands the payload to MQTT.
 * Splitting it this way keeps the several-millisecond publish off the
 * sampling cadence, so a slow network shows up as dropped windows rather
 * than as a distorted signal.
 *
 * AI-assisted implementation (see README).
 */
#include <inttypes.h>
#include <stdbool.h>
#include <string.h>

#include "app_json.h"
#include "app_net.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "mpu6050.h"
#include "window_json.h"

#define TOPIC_MOTION  "ee250/v1/remote/motion"
#define TOPIC_STATUS  "ee250/v1/remote/status"

#define SAMPLE_RATE_HZ    CONFIG_REMOTE_SAMPLE_RATE_HZ
#define WINDOW_SAMPLES    CONFIG_REMOTE_WINDOW_SAMPLES
#define HOP_SAMPLES       CONFIG_REMOTE_WINDOW_HOP_SAMPLES
#define SAMPLE_PERIOD_US  (1000000 / SAMPLE_RATE_HZ)
#define AXES              6

/* Worst case per value is "-1234.5678," at 11 bytes; the header and the
 * brackets add a few hundred more. */
#define PAYLOAD_BYTES     (WINDOW_SAMPLES * AXES * 12 + 512)

static const char *TAG = "remote";

typedef struct {
    uint32_t seq;
    int64_t  t0_ms;
    float    samples[WINDOW_SAMPLES][AXES];
} motion_window_t;

/* Windows are 2.4 kB each, so they move between the tasks as pointers into
 * a fixed pool rather than by value through the queue. A slot is on exactly
 * one of the two queues at any time, which also caps total memory use. */
#define POOL_SLOTS CONFIG_REMOTE_PUBLISH_QUEUE_DEPTH

static motion_window_t  s_pool[POOL_SLOTS];
static QueueHandle_t    s_free_queue;
static QueueHandle_t    s_ready_queue;
static TaskHandle_t     s_sampler_task;
static esp_timer_handle_t s_sample_timer;

/* Ring buffer written only by the sampler task. */
static float    s_ring[WINDOW_SAMPLES][AXES];
static int64_t  s_ring_t0_us[WINDOW_SAMPLES];
static size_t   s_ring_head;
static uint64_t s_samples_taken;
static uint64_t s_samples_since_hop;

static uint32_t s_seq;
static char     s_payload[PAYLOAD_BYTES];

/* Counters reported in the status message. */
static volatile uint32_t s_windows_published;
static volatile uint32_t s_windows_dropped_queue;
static volatile uint32_t s_windows_dropped_mqtt;
static volatile uint32_t s_imu_errors;
static volatile uint32_t s_late_samples;
static bool s_imu_ready;

/* ----------------------------------------------------------- sampling path */

static void sample_timer_cb(void *arg)
{
    (void)arg;
    /* Just a wakeup. The I2C transfer itself must not run in the timer
     * dispatch task, which other components also use. */
    xTaskNotifyGive(s_sampler_task);
}

static void emit_window(void)
{
    motion_window_t *window = NULL;
    if (xQueueReceive(s_free_queue, &window, 0) != pdTRUE) {
        s_windows_dropped_queue++;
        ESP_LOGW(TAG, "Publisher behind, dropped window %" PRIu32, s_seq);
        s_seq++;
        return;
    }

    window->seq = s_seq++;

    /* The ring holds WINDOW_SAMPLES entries and head points at the next slot
     * to write, so the oldest sample of the window sits at head. */
    size_t oldest = s_ring_head;
    window->t0_ms = s_ring_t0_us[oldest] / 1000;

    for (size_t i = 0; i < WINDOW_SAMPLES; i++) {
        memcpy(window->samples[i], s_ring[(oldest + i) % WINDOW_SAMPLES],
               sizeof(float) * AXES);
    }

    if (xQueueSend(s_ready_queue, &window, 0) != pdTRUE) {
        /* Cannot happen while both queues are the same depth, but returning
         * the slot keeps a future change from leaking the pool. */
        s_windows_dropped_queue++;
        xQueueSend(s_free_queue, &window, 0);
    }
}

static void sampler_task(void *arg)
{
    (void)arg;
    mpu6050_sample_t reading;
    int64_t previous_us = 0;

    while (true) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);

        int64_t now_us = esp_timer_get_time();
        if (previous_us != 0 && (now_us - previous_us) > (SAMPLE_PERIOD_US * 3 / 2)) {
            s_late_samples++;
        }
        previous_us = now_us;

        esp_err_t err = mpu6050_read(&reading);
        if (err != ESP_OK) {
            s_imu_errors++;
            /* Hold the previous value rather than injecting a zero, which
             * would look like a real motion edge to the recognizer. The
             * error count tells the server how much of the window is held. */
            if (s_samples_taken == 0) {
                continue;
            }
            size_t previous = (s_ring_head + WINDOW_SAMPLES - 1) % WINDOW_SAMPLES;
            memcpy(s_ring[s_ring_head], s_ring[previous], sizeof(float) * AXES);
        } else {
            s_ring[s_ring_head][0] = reading.accel[0];
            s_ring[s_ring_head][1] = reading.accel[1];
            s_ring[s_ring_head][2] = reading.accel[2];
            s_ring[s_ring_head][3] = reading.gyro[0];
            s_ring[s_ring_head][4] = reading.gyro[1];
            s_ring[s_ring_head][5] = reading.gyro[2];
        }

        s_ring_t0_us[s_ring_head] = now_us;
        s_ring_head = (s_ring_head + 1) % WINDOW_SAMPLES;
        s_samples_taken++;
        s_samples_since_hop++;

        /* Wait for one full window before the first publish, then emit
         * every hop. */
        if (s_samples_taken >= WINDOW_SAMPLES && s_samples_since_hop >= HOP_SAMPLES) {
            s_samples_since_hop = 0;
            emit_window();
        }
    }
}

/* ---------------------------------------------------------- publishing path */

static size_t serialize_window(const motion_window_t *window)
{
    size_t len = window_json_serialize(s_payload, sizeof(s_payload),
                                       app_net_device_id(), app_net_boot_id(),
                                       window->seq, window->t0_ms, SAMPLE_RATE_HZ,
                                       &window->samples[0][0], WINDOW_SAMPLES, AXES);
    if (len == 0) {
        ESP_LOGE(TAG, "Window %" PRIu32 " did not fit in %d bytes",
                 window->seq, (int)sizeof(s_payload));
    }
    return len;
}

static void publisher_task(void *arg)
{
    (void)arg;
    motion_window_t *window = NULL;

    while (true) {
        if (xQueueReceive(s_ready_queue, &window, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        if (!app_net_mqtt_up()) {
            s_windows_dropped_mqtt++;
        } else {
            size_t len = serialize_window(window);
            if (len == 0) {
                s_windows_dropped_mqtt++;
            } else if (app_net_publish(TOPIC_MOTION, s_payload, (int)len, 1, false) < 0) {
                s_windows_dropped_mqtt++;
                ESP_LOGW(TAG, "Publish failed for window %" PRIu32, window->seq);
            } else {
                s_windows_published++;
                ESP_LOGD(TAG, "Published window %" PRIu32 " (%u bytes)",
                         window->seq, (unsigned)len);
            }
        }

        /* The slot goes back on every path, including the failures. */
        xQueueSend(s_free_queue, &window, portMAX_DELAY);
    }
}

/* -------------------------------------------------------------------- setup */

static void status_extra(app_json_buf_t *b, void *ctx)
{
    (void)ctx;
    app_json_raw(b, ",\"role\":\"remote\",\"sample_rate_hz\":");
    app_json_int(b, SAMPLE_RATE_HZ);
    app_json_raw(b, ",\"window_samples\":");
    app_json_int(b, WINDOW_SAMPLES);
    app_json_raw(b, ",\"hop_samples\":");
    app_json_int(b, HOP_SAMPLES);
    app_json_raw(b, ",\"windows_published\":");
    app_json_int(b, s_windows_published);
    app_json_raw(b, ",\"windows_dropped_queue\":");
    app_json_int(b, s_windows_dropped_queue);
    app_json_raw(b, ",\"windows_dropped_offline\":");
    app_json_int(b, s_windows_dropped_mqtt);
    app_json_raw(b, ",\"imu_errors\":");
    app_json_int(b, s_imu_errors);
    app_json_raw(b, ",\"late_samples\":");
    app_json_int(b, s_late_samples);
    app_json_raw(b, ",\"imu_ready\":");
    app_json_raw(b, s_imu_ready ? "true" : "false");
}

void app_main(void)
{
    ESP_LOGI(TAG, "Gesture remote node starting");

    /* A disabled Kconfig bool is left undefined rather than set to 0. */
#ifdef CONFIG_REMOTE_IMU_AD0_HIGH
    const bool ad0_high = true;
#else
    const bool ad0_high = false;
#endif

    /* An IMU fault is reported and survived rather than fatal. Rebooting in
     * a loop hides the problem; coming up on Wi-Fi with imu_errors climbing
     * puts it on the dashboard where it can be diagnosed. */
    s_imu_ready = (mpu6050_init(CONFIG_REMOTE_I2C_SDA_GPIO,
                                CONFIG_REMOTE_I2C_SCL_GPIO,
                                CONFIG_REMOTE_I2C_CLK_HZ,
                                ad0_high) == ESP_OK);
    if (!s_imu_ready) {
        ESP_LOGE(TAG, "IMU unavailable. Check wiring; the node will still "
                      "join the network so status is visible.");
    } else if (mpu6050_check_stationary(25) != ESP_OK) {
        /* Hold the remote still for the first half second after reset. */
        ESP_LOGW(TAG, "Continuing despite the stationary check");
    }

    s_free_queue = xQueueCreate(POOL_SLOTS, sizeof(motion_window_t *));
    s_ready_queue = xQueueCreate(POOL_SLOTS, sizeof(motion_window_t *));
    ESP_ERROR_CHECK((s_free_queue != NULL && s_ready_queue != NULL)
                    ? ESP_OK : ESP_ERR_NO_MEM);
    for (size_t i = 0; i < POOL_SLOTS; i++) {
        motion_window_t *slot = &s_pool[i];
        ESP_ERROR_CHECK(xQueueSend(s_free_queue, &slot, 0) == pdTRUE
                        ? ESP_OK : ESP_FAIL);
    }

    const app_net_config_t net = {
        .role = "remote",
        .status_topic = TOPIC_STATUS,
        .subscribe_topic = NULL,
        .on_status = status_extra,
    };
    ESP_ERROR_CHECK(app_net_start(&net));

    ESP_ERROR_CHECK(xTaskCreate(publisher_task, "publisher", 4096, NULL, 4, NULL)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreate(sampler_task, "sampler", 4096, NULL, 6,
                                &s_sampler_task) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);

    const esp_timer_create_args_t timer_args = {
        .callback = sample_timer_cb,
        .name = "imu_tick",
        .dispatch_method = ESP_TIMER_TASK,
    };
    ESP_ERROR_CHECK(esp_timer_create(&timer_args, &s_sample_timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(s_sample_timer, SAMPLE_PERIOD_US));

    ESP_LOGI(TAG, "Sampling at %d Hz, %d-sample windows, %d-sample hop",
             SAMPLE_RATE_HZ, WINDOW_SAMPLES, HOP_SAMPLES);
}
