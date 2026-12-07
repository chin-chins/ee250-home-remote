/*
 * Host test for the light command reader.
 *
 * The first case is the exact payload server.py published during a live
 * broker run, so the two halves are checked against each other rather than
 * against an assumption.
 *
 * AI-assisted implementation (see README).
 */
#include <stdio.h>
#include <string.h>

#include "light_cmd.h"

static int failures = 0;

static void accept(const char *json, bool on, int brightness, int64_t seq)
{
    light_cmd_t cmd = {.on = !on, .brightness = -999, .seq = -999};
    if (!light_cmd_parse(json, strlen(json), &cmd)) {
        printf("  FAIL (rejected, should accept): %s\n", json);
        failures++;
        return;
    }
    if (cmd.on != on || cmd.brightness != brightness || cmd.seq != seq) {
        printf("  FAIL (wrong values on=%d brightness=%d seq=%lld): %s\n",
               (int)cmd.on, cmd.brightness, (long long)cmd.seq, json);
        failures++;
        return;
    }
    printf("  ok accept: %s\n", json);
}

static void reject(const char *label, const char *json)
{
    light_cmd_t cmd = {0};
    if (light_cmd_parse(json, strlen(json), &cmd)) {
        printf("  FAIL (accepted, should reject) %s: %s\n", label, json);
        failures++;
        return;
    }
    printf("  ok reject %s\n", label);
}

int main(void)
{
    puts("accepts what the server actually sends");
    /* Captured verbatim from a live broker run of server.py. */
    accept("{\"schema_version\": 1, \"on\": true, \"brightness\": 50, \"seq\": 1}",
           true, 50, 1);
    accept("{\"schema_version\": 1, \"on\": false, \"brightness\": 0, \"seq\": 42}",
           false, 0, 42);
    accept("{\"schema_version\":1,\"on\":true,\"brightness\":100,\"seq\":2}",
           true, 100, 2);

    puts("tolerates harmless variation");
    accept("  {  \"on\" : true , \"brightness\" : 70 , \"schema_version\" : 1 }  ",
           true, 70, -1);
    accept("{\"schema_version\":1,\"on\":true,\"brightness\":70,\"note\":\"ignored\"}",
           true, 70, -1);
    accept("{\"schema_version\":1,\"on\":true,\"brightness\":70,\"extra\":{\"a\":[1,2,{\"b\":null}]}}",
           true, 70, -1);
    accept("{\"schema_version\":1,\"on\":true,\"brightness\":70.9,\"seq\":3}",
           true, 70, 3);

    puts("refuses anything it should not act on");
    reject("empty", "");
    reject("not an object", "[1,2,3]");
    reject("not json", "hello");
    reject("truncated", "{\"schema_version\":1,\"on\":true,");
    reject("unclosed string", "{\"schema_version\":1,\"on\":true,\"brightness\":5,\"x\":\"oops");
    reject("wrong schema version", "{\"schema_version\":2,\"on\":true,\"brightness\":50}");
    reject("missing schema version", "{\"on\":true,\"brightness\":50}");
    reject("missing on", "{\"schema_version\":1,\"brightness\":50}");
    reject("missing brightness", "{\"schema_version\":1,\"on\":true}");
    reject("on as a number", "{\"schema_version\":1,\"on\":1,\"brightness\":50}");
    reject("on as a string", "{\"schema_version\":1,\"on\":\"true\",\"brightness\":50}");
    reject("brightness as a string", "{\"schema_version\":1,\"on\":true,\"brightness\":\"50\"}");
    reject("trailing junk", "{\"schema_version\":1,\"on\":true,\"brightness\":50} garbage");
    reject("two objects", "{\"schema_version\":1,\"on\":true,\"brightness\":50}{}");
    reject("exponent brightness", "{\"schema_version\":1,\"on\":true,\"brightness\":5e2}");
    reject("deep nesting", "{\"schema_version\":1,\"on\":true,\"brightness\":5,"
                           "\"x\":[[[[[[[[[[1]]]]]]]]]]}");

    puts("a key name inside a string value is not mistaken for a key");
    accept("{\"schema_version\":1,\"on\":true,\"brightness\":30,\"label\":\"on\\\"brightness\"}",
           true, 30, -1);

    if (failures == 0) {
        puts("\nall light command cases passed");
        return 0;
    }
    printf("\n%d case(s) failed\n", failures);
    return 1;
}
