/* AI-assisted implementation (see README). */
#include "mpu6050.h"

#include <math.h>
#include <string.h>

#include "esp_idf_version.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 2, 0)
#define USE_I2C_MASTER_DRIVER 1
#include "driver/i2c_master.h"
#else
#define USE_I2C_MASTER_DRIVER 0
#include "driver/i2c.h"
#define LEGACY_I2C_PORT I2C_NUM_0
#endif

#define REG_SMPLRT_DIV    0x19
#define REG_CONFIG        0x1A
#define REG_GYRO_CONFIG   0x1B
#define REG_ACCEL_CONFIG  0x1C
#define REG_ACCEL_XOUT_H  0x3B
#define REG_PWR_MGMT_1    0x6B
#define REG_WHO_AM_I      0x75

#define WHO_AM_I_VALUE    0x68

/* +/-8 g and +/-1000 deg/s full scale. */
#define ACCEL_FS_SEL      0x10
#define GYRO_FS_SEL       0x10
#define ACCEL_LSB_PER_G   4096.0f
#define GYRO_LSB_PER_DPS  32.8f
#define STANDARD_GRAVITY  9.80665f
#define DEG_TO_RAD        0.017453292519943295f

#define I2C_TIMEOUT_MS    100

static const char *TAG = "mpu6050";

static uint8_t s_address = 0x68;

#if USE_I2C_MASTER_DRIVER
static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_dev;
#endif

/* ------------------------------------------------------------ bus wrappers */

static esp_err_t bus_write_reg(uint8_t reg, uint8_t value)
{
    const uint8_t frame[2] = {reg, value};
#if USE_I2C_MASTER_DRIVER
    return i2c_master_transmit(s_dev, frame, sizeof(frame), I2C_TIMEOUT_MS);
#else
    return i2c_master_write_to_device(LEGACY_I2C_PORT, s_address, frame,
                                      sizeof(frame), pdMS_TO_TICKS(I2C_TIMEOUT_MS));
#endif
}

static esp_err_t bus_read_regs(uint8_t reg, uint8_t *dst, size_t len)
{
#if USE_I2C_MASTER_DRIVER
    return i2c_master_transmit_receive(s_dev, &reg, 1, dst, len, I2C_TIMEOUT_MS);
#else
    return i2c_master_write_read_device(LEGACY_I2C_PORT, s_address, &reg, 1,
                                        dst, len, pdMS_TO_TICKS(I2C_TIMEOUT_MS));
#endif
}

static esp_err_t bus_init(gpio_num_t sda, gpio_num_t scl, uint32_t clk_hz)
{
#if USE_I2C_MASTER_DRIVER
    const i2c_master_bus_config_t bus_config = {
        .i2c_port = -1,                 /* let the driver pick a free port */
        .sda_io_num = sda,
        .scl_io_num = scl,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    esp_err_t err = i2c_new_master_bus(&bus_config, &s_bus);
    if (err != ESP_OK) {
        return err;
    }
    const i2c_device_config_t dev_config = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = s_address,
        .scl_speed_hz = clk_hz,
    };
    return i2c_master_bus_add_device(s_bus, &dev_config, &s_dev);
#else
    const i2c_config_t config = {
        .mode = I2C_MODE_MASTER,
        .sda_io_num = sda,
        .scl_io_num = scl,
        .sda_pullup_en = GPIO_PULLUP_ENABLE,
        .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = clk_hz,
    };
    esp_err_t err = i2c_param_config(LEGACY_I2C_PORT, &config);
    if (err != ESP_OK) {
        return err;
    }
    return i2c_driver_install(LEGACY_I2C_PORT, I2C_MODE_MASTER, 0, 0, 0);
#endif
}

/* ------------------------------------------------------------------ driver */

esp_err_t mpu6050_init(gpio_num_t sda, gpio_num_t scl, uint32_t clk_hz,
                       bool ad0_high)
{
    s_address = ad0_high ? 0x69 : 0x68;

    esp_err_t err = bus_init(sda, scl, clk_hz);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "I2C bus init failed: %s", esp_err_to_name(err));
        return err;
    }

    uint8_t who = 0;
    err = bus_read_regs(REG_WHO_AM_I, &who, 1);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "No response at address 0x%02x. Check SDA/SCL, 3V3 and GND.",
                 s_address);
        return err;
    }
    if (who != WHO_AM_I_VALUE) {
        ESP_LOGE(TAG, "WHO_AM_I returned 0x%02x, expected 0x%02x", who, WHO_AM_I_VALUE);
        return ESP_ERR_INVALID_RESPONSE;
    }

    /* Device reset, then wait out the documented startup time. */
    err = bus_write_reg(REG_PWR_MGMT_1, 0x80);
    if (err != ESP_OK) {
        return err;
    }
    vTaskDelay(pdMS_TO_TICKS(100));

    /* Wake up and use the X gyro as the clock reference, which is more
     * stable than the internal oscillator. */
    const struct { uint8_t reg; uint8_t value; } setup[] = {
        {REG_PWR_MGMT_1,   0x01},
        {REG_CONFIG,       0x03},          /* DLPF: 44 Hz accel, 42 Hz gyro */
        {REG_SMPLRT_DIV,   19},            /* 1 kHz / (1 + 19) = 50 Hz internal */
        {REG_GYRO_CONFIG,  GYRO_FS_SEL},
        {REG_ACCEL_CONFIG, ACCEL_FS_SEL},
    };
    for (size_t i = 0; i < sizeof(setup) / sizeof(setup[0]); i++) {
        err = bus_write_reg(setup[i].reg, setup[i].value);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "Write to 0x%02x failed: %s", setup[i].reg, esp_err_to_name(err));
            return err;
        }
    }
    vTaskDelay(pdMS_TO_TICKS(50));

    ESP_LOGI(TAG, "MPU-6050 ready at 0x%02x, +/-8 g, +/-1000 deg/s, 44 Hz filter",
             s_address);
    return ESP_OK;
}

esp_err_t mpu6050_read(mpu6050_sample_t *out)
{
    uint8_t raw[14];
    esp_err_t err = bus_read_regs(REG_ACCEL_XOUT_H, raw, sizeof(raw));
    if (err != ESP_OK) {
        return err;
    }

    /* Registers are big endian and two's complement. */
    int16_t words[7];
    for (int i = 0; i < 7; i++) {
        words[i] = (int16_t)(((uint16_t)raw[i * 2] << 8) | raw[i * 2 + 1]);
    }

    for (int axis = 0; axis < 3; axis++) {
        out->accel[axis] = (float)words[axis] / ACCEL_LSB_PER_G * STANDARD_GRAVITY;
        out->gyro[axis]  = (float)words[axis + 4] / GYRO_LSB_PER_DPS * DEG_TO_RAD;
    }
    out->temp_c = (float)words[3] / 340.0f + 36.53f;
    return ESP_OK;
}

esp_err_t mpu6050_check_stationary(int samples)
{
    if (samples < 1) {
        samples = 1;
    }

    double sum[6] = {0};
    for (int i = 0; i < samples; i++) {
        mpu6050_sample_t s;
        esp_err_t err = mpu6050_read(&s);
        if (err != ESP_OK) {
            return err;
        }
        for (int axis = 0; axis < 3; axis++) {
            sum[axis] += s.accel[axis];
            sum[axis + 3] += s.gyro[axis];
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
    for (int i = 0; i < 6; i++) {
        sum[i] /= samples;
    }

    double magnitude = sqrt(sum[0] * sum[0] + sum[1] * sum[1] + sum[2] * sum[2]);
    ESP_LOGI(TAG, "Stationary accel [%.2f %.2f %.2f] m/s^2, magnitude %.2f",
             sum[0], sum[1], sum[2], magnitude);
    ESP_LOGI(TAG, "Stationary gyro  [%.3f %.3f %.3f] rad/s", sum[3], sum[4], sum[5]);

    if (magnitude < 8.5 || magnitude > 11.0) {
        ESP_LOGE(TAG, "Acceleration magnitude %.2f is not gravity. Check the "
                      "full-scale setting and that the board was still.", magnitude);
        return ESP_ERR_INVALID_STATE;
    }
    ESP_LOGI(TAG, "Axis check passed. The axis reading near %+.1f is vertical.",
             magnitude);
    return ESP_OK;
}
