// Just enough of libdragon for umbrella.c to build on the computer.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#define assertf(cond, ...) do { if (!(cond)) { fprintf(stderr, __VA_ARGS__); abort(); } } while (0)
