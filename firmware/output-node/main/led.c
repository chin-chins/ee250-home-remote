/* AI-assisted implementation (see README). */
#include "led.h"

#include <math.h>

#include "driver/ledc.h"
#include "esp_log.h"

#define LEDC_MODE        LEDC_LOW_SPEED_MODE
#define LEDC_TIMER       LEDC_TIMER_0
#define LEDC_CHANNEL     LEDC_CHANNEL_0
#define LEDC_RESOLUTION  LEDC_TIMER_13_BIT
#define DUTY_MAX         ((1u << 13) - 1u)

static const char *TAG = "led";

static bool s_on;
static int  s_brightness = 50;

esp_err_t led_init(void)
{
    const ledc_timer_config_t timer = {
        .speed_mode      = LEDC_MODE,
        .timer_num       = LEDC_TIMER,
        .duty_resolution = LEDC_RESOLUTION,
        .freq_hz         = CONFIG_LIGHT_PWM_FREQ_HZ,
        .clk_cfg         = LEDC_AUTO_CLK,
    };
    esp_err_t err = ledc_timer_config(&timer);
    if (err != ESP_OK) {
        return err;
    }

    const ledc_channel_config_t channel = {
        .gpio_num   = CONFIG_LIGHT_LED_GPIO,
        .speed_mode = LEDC_MODE,
        .channel    = LEDC_CHANNEL,
        .timer_sel  = LEDC_TIMER,
        .duty       = 0,
        .hpoint     = 0,
    };
    err = ledc_channel_config(&channel);
    if (err != ESP_OK) {
        return err;
    }

    ESP_LOGI(TAG, "LED on GPIO %d, %d Hz, 13-bit duty",
             CONFIG_LIGHT_LED_GPIO, CONFIG_LIGHT_PWM_FREQ_HZ);
    return ESP_OK;
}

int led_apply(bool on, int brightness)
{
    if (brightness < CONFIG_LIGHT_MIN_BRIGHTNESS) {
        brightness = CONFIG_LIGHT_MIN_BRIGHTNESS;
    }
    if (brightness > CONFIG_LIGHT_MAX_BRIGHTNESS) {
        brightness = CONFIG_LIGHT_MAX_BRIGHTNESS;
    }

    s_on = on;
    s_brightness = brightness;

    uint32_t duty = 0;
    if (on && brightness > 0) {
        float gamma = (float)CONFIG_LIGHT_GAMMA_X10 / 10.0f;
        float normalized = powf((float)brightness / 100.0f, gamma);
        duty = (uint32_t)lroundf(normalized * (float)DUTY_MAX);
        /* Keep any non-zero brightness visible rather than rounding it off. */
        if (duty == 0) {
            duty = 1;
        }
    }

    ledc_set_duty(LEDC_MODE, LEDC_CHANNEL, duty);
    ledc_update_duty(LEDC_MODE, LEDC_CHANNEL);
    return brightness;
}

bool led_is_on(void)        { return s_on; }
int  led_brightness(void)   { return s_brightness; }
uint32_t led_duty_max(void) { return DUTY_MAX; }

uint32_t led_duty(void)
{
    return ledc_get_duty(LEDC_MODE, LEDC_CHANNEL);
}
