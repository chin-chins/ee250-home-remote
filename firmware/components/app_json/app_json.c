/* AI-assisted implementation (see README). */
#include "app_json.h"

#include <math.h>
#include <string.h>

void app_json_init(app_json_buf_t *b, char *storage, size_t storage_size)
{
    b->data = storage;
    b->cap = (storage_size > 0) ? storage_size - 1 : 0;
    b->len = 0;
    b->overflow = (storage_size == 0);
    if (storage_size > 0) {
        storage[0] = '\0';
    }
}

static void append(app_json_buf_t *b, const char *text, size_t n)
{
    if (b->overflow) {
        return;
    }
    if (b->len + n > b->cap) {
        b->overflow = true;
        return;
    }
    memcpy(b->data + b->len, text, n);
    b->len += n;
    b->data[b->len] = '\0';
}

void app_json_raw(app_json_buf_t *b, const char *text)
{
    append(b, text, strlen(text));
}

void app_json_char(app_json_buf_t *b, char c)
{
    append(b, &c, 1);
}

void app_json_int(app_json_buf_t *b, long long value)
{
    char tmp[24];
    size_t n = 0;
    bool negative = value < 0;

    /* Build the digits backwards. Negating in unsigned space keeps
     * LLONG_MIN from overflowing. */
    unsigned long long magnitude = negative
        ? (unsigned long long)(-(value + 1)) + 1ULL
        : (unsigned long long)value;

    do {
        tmp[n++] = (char)('0' + (magnitude % 10ULL));
        magnitude /= 10ULL;
    } while (magnitude > 0ULL && n < sizeof(tmp));

    if (negative) {
        app_json_char(b, '-');
    }
    while (n > 0) {
        app_json_char(b, tmp[--n]);
    }
}

void app_json_fixed(app_json_buf_t *b, float value, int decimals)
{
    if (decimals < 0) {
        decimals = 0;
    }
    if (decimals > 6) {
        decimals = 6;
    }

    if (!isfinite(value)) {
        value = 0.0f;
    }

    long long scale = 1;
    for (int i = 0; i < decimals; i++) {
        scale *= 10;
    }

    /* Round half away from zero in double precision so the 4th decimal of a
     * 16-bit sensor reading is exact. */
    double scaled = (double)value * (double)scale;
    long long units = (long long)(scaled >= 0.0 ? scaled + 0.5 : scaled - 0.5);

    bool negative = units < 0;
    unsigned long long magnitude = negative
        ? (unsigned long long)(-(units + 1)) + 1ULL
        : (unsigned long long)units;

    unsigned long long whole = magnitude / (unsigned long long)scale;
    unsigned long long frac = magnitude % (unsigned long long)scale;

    if (negative && (whole != 0ULL || frac != 0ULL)) {
        app_json_char(b, '-');
    }
    app_json_int(b, (long long)whole);

    if (decimals > 0) {
        app_json_char(b, '.');
        /* Left-pad the fraction so 0.0500 does not become 0.5. */
        for (long long divisor = scale / 10; divisor > 0; divisor /= 10) {
            app_json_char(b, (char)('0' + (frac / (unsigned long long)divisor) % 10ULL));
        }
    }
}

void app_json_string(app_json_buf_t *b, const char *text)
{
    app_json_char(b, '"');
    for (const unsigned char *p = (const unsigned char *)text; *p != '\0'; p++) {
        switch (*p) {
        case '"':  app_json_raw(b, "\\\""); break;
        case '\\': app_json_raw(b, "\\\\"); break;
        case '\n': app_json_raw(b, "\\n");  break;
        case '\r': app_json_raw(b, "\\r");  break;
        case '\t': app_json_raw(b, "\\t");  break;
        default:
            if (*p < 0x20) {
                static const char hex[] = "0123456789abcdef";
                app_json_raw(b, "\\u00");
                app_json_char(b, hex[(*p >> 4) & 0x0F]);
                app_json_char(b, hex[*p & 0x0F]);
            } else {
                app_json_char(b, (char)*p);
            }
            break;
        }
    }
    app_json_char(b, '"');
}

bool app_json_ok(const app_json_buf_t *b)
{
    return !b->overflow;
}
