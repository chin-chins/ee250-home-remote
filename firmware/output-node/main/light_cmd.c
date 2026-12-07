/* AI-assisted implementation (see README). */
#include "light_cmd.h"

#include <string.h>

/* A cursor over the payload. Every helper leaves it on the first character
 * it has not consumed, or sets `bad` and stops. */
typedef struct {
    const char *p;
    const char *end;
    bool        bad;
} scan_t;

static void skip_space(scan_t *s)
{
    while (s->p < s->end &&
           (*s->p == ' ' || *s->p == '\t' || *s->p == '\n' || *s->p == '\r')) {
        s->p++;
    }
}

static bool at(scan_t *s, char c)
{
    skip_space(s);
    return s->p < s->end && *s->p == c;
}

static bool take(scan_t *s, char c)
{
    if (!at(s, c)) {
        return false;
    }
    s->p++;
    return true;
}

/* Consumes a JSON string and reports where its contents start and end.
 * Escapes are stepped over rather than decoded, which is enough for keys. */
static bool take_string(scan_t *s, const char **start, size_t *len)
{
    if (!take(s, '"')) {
        s->bad = true;
        return false;
    }
    const char *from = s->p;
    while (s->p < s->end && *s->p != '"') {
        if (*s->p == '\\') {
            s->p++;
            if (s->p >= s->end) {
                break;
            }
        }
        s->p++;
    }
    if (s->p >= s->end) {
        s->bad = true;
        return false;
    }
    *start = from;
    *len = (size_t)(s->p - from);
    s->p++;   /* closing quote */
    return true;
}

/* Reads a JSON number into a whole number. Fractions parse but are
 * truncated, which suits brightness and a sequence counter. */
static bool take_number(scan_t *s, int64_t *out)
{
    skip_space(s);
    const char *from = s->p;
    bool negative = false;

    if (s->p < s->end && (*s->p == '-' || *s->p == '+')) {
        negative = (*s->p == '-');
        s->p++;
    }

    int64_t value = 0;
    int digits = 0;
    while (s->p < s->end && *s->p >= '0' && *s->p <= '9') {
        if (digits < 18) {
            value = value * 10 + (*s->p - '0');
        }
        digits++;
        s->p++;
    }
    if (digits == 0) {
        s->p = from;
        s->bad = true;
        return false;
    }

    /* Step over a fraction or exponent without using its value. */
    if (s->p < s->end && *s->p == '.') {
        s->p++;
        while (s->p < s->end && *s->p >= '0' && *s->p <= '9') {
            s->p++;
        }
    }
    if (s->p < s->end && (*s->p == 'e' || *s->p == 'E')) {
        s->p++;
        if (s->p < s->end && (*s->p == '-' || *s->p == '+')) {
            s->p++;
        }
        int exponent_digits = 0;
        while (s->p < s->end && *s->p >= '0' && *s->p <= '9') {
            s->p++;
            exponent_digits++;
        }
        if (exponent_digits == 0) {
            s->bad = true;
            return false;
        }
        /* An exponent could mean anything; refuse rather than guess. */
        s->bad = true;
        return false;
    }

    *out = negative ? -value : value;
    return true;
}

static bool take_literal(scan_t *s, const char *word)
{
    size_t n = strlen(word);
    skip_space(s);
    if ((size_t)(s->end - s->p) < n || memcmp(s->p, word, n) != 0) {
        return false;
    }
    s->p += n;
    return true;
}

/* Consumes any value, so unknown fields can be ignored safely. */
static void skip_value(scan_t *s, int depth)
{
    if (depth > 8) {
        s->bad = true;
        return;
    }
    skip_space(s);
    if (s->p >= s->end) {
        s->bad = true;
        return;
    }

    if (*s->p == '"') {
        const char *ignored_start;
        size_t ignored_len;
        take_string(s, &ignored_start, &ignored_len);
        return;
    }
    if (*s->p == '{' || *s->p == '[') {
        char close = (*s->p == '{') ? '}' : ']';
        s->p++;
        if (take(s, close)) {
            return;
        }
        while (!s->bad) {
            if (close == '}') {
                const char *ignored_start;
                size_t ignored_len;
                if (!take_string(s, &ignored_start, &ignored_len) || !take(s, ':')) {
                    s->bad = true;
                    return;
                }
            }
            skip_value(s, depth + 1);
            if (s->bad) {
                return;
            }
            if (take(s, ',')) {
                continue;
            }
            if (!take(s, close)) {
                s->bad = true;
            }
            return;
        }
        return;
    }
    if (take_literal(s, "true") || take_literal(s, "false") ||
        take_literal(s, "null")) {
        return;
    }
    int64_t ignored;
    take_number(s, &ignored);
}

static bool key_is(const char *start, size_t len, const char *name)
{
    return len == strlen(name) && memcmp(start, name, len) == 0;
}

bool light_cmd_parse(const char *data, size_t len, light_cmd_t *out)
{
    if (data == NULL || out == NULL || len == 0) {
        return false;
    }

    scan_t s = {.p = data, .end = data + len, .bad = false};

    bool have_version = false, have_on = false, have_brightness = false;
    int64_t version = 0, brightness = 0, seq = -1;
    bool on = false;

    if (!take(&s, '{')) {
        return false;
    }

    if (!take(&s, '}')) {
        while (true) {
            const char *key;
            size_t key_len;
            if (!take_string(&s, &key, &key_len) || !take(&s, ':')) {
                return false;
            }

            if (key_is(key, key_len, "schema_version")) {
                if (!take_number(&s, &version)) {
                    return false;
                }
                have_version = true;
            } else if (key_is(key, key_len, "on")) {
                if (take_literal(&s, "true")) {
                    on = true;
                } else if (take_literal(&s, "false")) {
                    on = false;
                } else {
                    /* A number or string here is a server bug, not an
                     * alternative spelling of a boolean. */
                    return false;
                }
                have_on = true;
            } else if (key_is(key, key_len, "brightness")) {
                if (!take_number(&s, &brightness)) {
                    return false;
                }
                have_brightness = true;
            } else if (key_is(key, key_len, "seq")) {
                if (!take_number(&s, &seq)) {
                    return false;
                }
            } else {
                skip_value(&s, 0);
            }

            if (s.bad) {
                return false;
            }
            if (take(&s, ',')) {
                continue;
            }
            if (!take(&s, '}')) {
                return false;
            }
            break;
        }
    }

    /* Nothing but whitespace may follow the object. */
    skip_space(&s);
    if (s.p != s.end) {
        return false;
    }

    if (!have_version || version != 1 || !have_on || !have_brightness) {
        return false;
    }
    if (brightness < -1000000 || brightness > 1000000) {
        return false;
    }

    out->on = on;
    out->brightness = (int)brightness;
    out->seq = seq;
    return true;
}
