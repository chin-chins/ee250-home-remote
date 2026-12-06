/*
 * app_json.h - allocation-free helpers for building compact JSON payloads.
 *
 * The motion window payload is several kilobytes and is produced once per
 * window on a small heap, so the firmware formats numbers with integer math
 * into a caller-supplied buffer instead of calling snprintf("%f") per value.
 *
 * AI-assisted implementation (see README).
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* A bounded append-only text buffer. Once an append would overflow, the
 * buffer is marked and every later append is a no-op, so callers only have
 * to check for truncation once at the end. */
typedef struct {
    char  *data;
    size_t cap;       /* usable bytes, excluding the terminating NUL */
    size_t len;
    bool   overflow;
} app_json_buf_t;

void app_json_init(app_json_buf_t *b, char *storage, size_t storage_size);

/* Appends a NUL-terminated literal. */
void app_json_raw(app_json_buf_t *b, const char *text);

void app_json_char(app_json_buf_t *b, char c);

/* Appends a signed integer. */
void app_json_int(app_json_buf_t *b, long long value);

/* Appends a float with exactly `decimals` digits after the point, using
 * integer math and round-half-away-from-zero. Non-finite values are written
 * as 0 with the chosen precision so the payload stays valid JSON. */
void app_json_fixed(app_json_buf_t *b, float value, int decimals);

/* Appends a JSON string literal with the mandatory escapes applied. */
void app_json_string(app_json_buf_t *b, const char *text);

/* True when every append so far fit in the buffer. */
bool app_json_ok(const app_json_buf_t *b);

#ifdef __cplusplus
}
#endif
