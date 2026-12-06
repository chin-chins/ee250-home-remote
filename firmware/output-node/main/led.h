/*
 * led.h - PWM brightness control for the output node's LED.
 *
 * AI-assisted implementation (see README).
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t led_init(void);

/* Applies an on/off state and a 0 to 100 brightness. The brightness is
 * clamped to the configured limits first, then mapped through the gamma
 * curve. Returns the brightness actually applied. */
int led_apply(bool on, int brightness);

bool led_is_on(void);
int  led_brightness(void);
uint32_t led_duty(void);
uint32_t led_duty_max(void);

#ifdef __cplusplus
}
#endif
