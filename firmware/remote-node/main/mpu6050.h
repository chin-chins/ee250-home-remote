/*
 * mpu6050.h - minimal I2C driver for the GY-521 (MPU-6050) breakout.
 *
 * Readings come back already converted to SI units, because that is what
 * the server's window schema declares and converting once here keeps the
 * units question out of the sampling path.
 *
 * AI-assisted implementation (see README).
 */
#pragma once

#include <stdbool.h>

#include "driver/gpio.h"
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float accel[3];   /* x, y, z in m/s^2 */
    float gyro[3];    /* x, y, z in rad/s */
    float temp_c;     /* die temperature, useful only as a liveness check */
} mpu6050_sample_t;

/* Configures the I2C bus and the sensor: device reset, PLL clock source,
 * 44 Hz low-pass filter, +/-8 g and +/-1000 deg/s full scale. Those ranges
 * are chosen so a sharp flick does not clip; the 16-bit output still leaves
 * far more resolution than the recognizer needs. */
esp_err_t mpu6050_init(gpio_num_t sda, gpio_num_t scl, uint32_t clk_hz,
                       bool ad0_high);

/* Single burst read of all six axes plus temperature. */
esp_err_t mpu6050_read(mpu6050_sample_t *out);

/* Averages readings while the sensor is held still and logs the result.
 * Reports an error when the acceleration magnitude is far from gravity,
 * which is the usual sign of a wiring or full-scale mistake. */
esp_err_t mpu6050_check_stationary(int samples);

#ifdef __cplusplus
}
#endif
