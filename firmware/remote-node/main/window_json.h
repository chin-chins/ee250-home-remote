/*
 * window_json.h - serializes one motion window into the server's wire format.
 *
 * Kept free of ESP-IDF dependencies so the same code can be compiled and
 * checked against the server's validator on a laptop. See
 * tools/test_window_json.c.
 *
 * AI-assisted implementation (see README).
 */
#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Writes the window as JSON into `out`. `samples` is a flat row-major array
 * of n_samples rows of `axes` values each, ordered accel x, y, z then gyro
 * x, y, z. Returns the number of bytes written, or 0 if the buffer was too
 * small, in which case the contents of `out` are unspecified. */
size_t window_json_serialize(char *out, size_t out_size,
                             const char *device_id, const char *boot_id,
                             uint32_t seq, int64_t t0_ms, int sample_rate_hz,
                             const float *samples, size_t n_samples, size_t axes);

#ifdef __cplusplus
}
#endif
