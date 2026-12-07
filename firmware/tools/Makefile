# Host-side checks that need only cc and python3, no ESP-IDF toolchain.
#   make check   runs both
CC      ?= cc
CFLAGS  ?= -std=c11 -Wall -Wextra -Werror -O2
WIN_INC  = -I../components/app_json/include -I../remote-node/main
WIN_SRC  = test_window_json.c ../components/app_json/app_json.c ../remote-node/main/window_json.c
CMD_INC  = -I../output-node/main
CMD_SRC  = test_light_cmd.c ../output-node/main/light_cmd.c

.PHONY: check clean

check: test_window_json test_light_cmd
	./test_window_json | python3 check_window.py
	./test_light_cmd

test_window_json: $(WIN_SRC)
	$(CC) $(CFLAGS) $(WIN_INC) -o $@ $(WIN_SRC) -lm

test_light_cmd: $(CMD_SRC)
	$(CC) $(CFLAGS) $(CMD_INC) -o $@ $(CMD_SRC)

clean:
	rm -f test_window_json test_light_cmd
