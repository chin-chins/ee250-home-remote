/*
 * light_cmd.h - strict reader for the server's light command.
 *
 * ESP-IDF 6.0 dropped the bundled cJSON component, and pulling it from the
 * component registry would make the build depend on a download. The command
 * is a fixed four-field object, so this reads exactly that and rejects
 * everything else, with no allocation.
 *
 * Kept free of ESP-IDF dependencies so it can be tested on a laptop. See
 * firmware/tools/test_light_cmd.c.
 *
 * AI-assisted implementation (see README).
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    bool    on;
    int     brightness;
    int64_t seq;        /* -1 when the command carried no seq */
} light_cmd_t;

/* Parses one light command. Returns false and leaves `out` untouched unless
 * the payload is a JSON object carrying schema_version 1, a boolean `on` and
 * a numeric `brightness`. `seq` is optional. */
bool light_cmd_parse(const char *data, size_t len, light_cmd_t *out);

#ifdef __cplusplus
}
#endif
