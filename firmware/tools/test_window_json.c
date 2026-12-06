/*
 * Host test for the motion window serializer.
 *
 * Builds the same window_json.c the firmware uses, emits a window on stdout,
 * and lets tools/check_window.py run it through the server's own
 * validate_window. This catches wire-format mistakes without flashing a board.
 *
 * Build and run: make -C firmware/tools check
 *
 * AI-assisted implementation (see README).
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "window_json.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define SAMPLES 100
#define AXES    6

int main(void)
{
    static float samples[SAMPLES][AXES];

    for (int i = 0; i < SAMPLES; i++) {
        double t = (double)i / 50.0;
        double wave = sin(2.0 * M_PI * t);
        samples[i][0] = (float)(2.0 * wave);
        samples[i][1] = 0.0f;
        samples[i][2] = 9.80665f;
        samples[i][3] = 0.0f;
        samples[i][4] = (float)(0.5 * wave);
        samples[i][5] = 0.0f;
    }

    /* Values that have historically broken hand-rolled formatters: a small
     * fraction that must keep its leading zeros, a negative that rounds to
     * zero, the full-scale extremes, and a non-finite reading. */
    samples[0][0] = 0.05f;
    samples[1][0] = -0.00001f;
    samples[2][0] = -78.4532f;
    samples[3][0] = 78.4532f;
    samples[4][0] = (float)NAN;
    samples[5][0] = (float)INFINITY;
    samples[6][0] = -0.5f;

    static char out[SAMPLES * AXES * 12 + 512];
    size_t len = window_json_serialize(out, sizeof(out),
                                       "remote-a1b2c3", "0f3c91aa7b2d4e60",
                                       7, 123456, 50,
                                       &samples[0][0], SAMPLES, AXES);
    if (len == 0) {
        fprintf(stderr, "serializer reported truncation\n");
        return 1;
    }
    if (len != strlen(out)) {
        fprintf(stderr, "length %zu disagrees with strlen %zu\n", len, strlen(out));
        return 1;
    }
    fwrite(out, 1, len, stdout);
    fputc('\n', stdout);
    return 0;
}
