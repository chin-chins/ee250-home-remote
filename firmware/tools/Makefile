# Host-side check of the motion window serializer against the server's
# validator. Needs only cc and python3; no ESP-IDF toolchain.
CC      ?= cc
CFLAGS  ?= -std=c11 -Wall -Wextra -Werror -O2
INCLUDES = -I../components/app_json/include -I../remote-node/main
SOURCES  = test_window_json.c ../components/app_json/app_json.c ../remote-node/main/window_json.c

.PHONY: check clean

check: test_window_json
	./test_window_json | python3 check_window.py

test_window_json: $(SOURCES)
	$(CC) $(CFLAGS) $(INCLUDES) -o $@ $(SOURCES) -lm

clean:
	rm -f test_window_json
