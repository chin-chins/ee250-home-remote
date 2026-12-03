/* AI-assisted implementation (see README). */
#include "window_json.h"

#include "app_json.h"

#define DECIMALS 4

size_t window_json_serialize(char *out, size_t out_size,
                             const char *device_id, const char *boot_id,
                             uint32_t seq, int64_t t0_ms, int sample_rate_hz,
                             const float *samples, size_t n_samples, size_t axes)
{
    app_json_buf_t b;
    app_json_init(&b, out, out_size);

    app_json_raw(&b, "{\"schema_version\":1,\"device_id\":");
    app_json_string(&b, device_id);
    app_json_raw(&b, ",\"boot_id\":");
    app_json_string(&b, boot_id);
    app_json_raw(&b, ",\"seq\":");
    app_json_int(&b, (long long)seq);
    app_json_raw(&b, ",\"t0_ms\":");
    app_json_int(&b, (long long)t0_ms);
    app_json_raw(&b, ",\"sample_rate_hz\":");
    app_json_int(&b, sample_rate_hz);
    app_json_raw(&b, ",\"units\":{\"accel\":\"m/s^2\",\"gyro\":\"rad/s\"}");
    app_json_raw(&b, ",\"samples\":[");

    for (size_t i = 0; i < n_samples; i++) {
        if (i != 0) {
            app_json_char(&b, ',');
        }
        app_json_char(&b, '[');
        for (size_t axis = 0; axis < axes; axis++) {
            if (axis != 0) {
                app_json_char(&b, ',');
            }
            app_json_fixed(&b, samples[i * axes + axis], DECIMALS);
        }
        app_json_char(&b, ']');
    }
    app_json_raw(&b, "]}");

    return app_json_ok(&b) ? b.len : 0;
}
