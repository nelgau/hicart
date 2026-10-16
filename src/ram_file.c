#include <stdio.h>
#include <libdragon.h>

#include "ram_file.h"

typedef struct {
    uint8_t *data;
    uint32_t size;
    uint32_t pos;       // read position
} ram_file_t;

static ram_file_t *ram_file_load(const char *fn) {
    FILE *f = fopen(fn, "rb");
    assertf(f, "can't open %s", fn);
    // Unbuffered, so the one big fread reaches the filesystem as one request
    // (FatFs then reads whole runs of sectors) instead of 1 KB at a time.
    setvbuf(f, NULL, _IONBF, 0);
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    assertf(size > 0, "%s is empty", fn);

    ram_file_t *rf = malloc(sizeof(ram_file_t));
    assertf(rf, "out of memory");
    rf->data = malloc(size);
    assertf(rf->data, "%s (%ld KB) doesn't fit in RAM", fn, size / 1024);
    rf->size = size;
    rf->pos = 0;

    size_t n = fread(rf->data, 1, size, f);
    assertf(n == (size_t)size, "short read on %s (%u of %ld bytes)", fn, n, size);
    fclose(f);
    return rf;
}

// Copy up to len bytes from the read position. Returns the count (0 at the end).
static int ram_file_copy(ram_file_t *rf, void *dst, int len) {
    uint32_t n = rf->size - rf->pos;
    if (len >= 0 && n > (uint32_t)len) {
        n = len;
    }
    memcpy(dst, rf->data + rf->pos, n);
    rf->pos += n;
    return n;
}

static void ram_file_close(void *ctx) {
    ram_file_t *rf = ctx;
    free(rf->data);
    free(rf);
}

// ---------------------------------------------------------------------------
// video_reader_t. Everything is already here, so both reads behave the same
// and never report "not yet".

static int rf_video_read(void *ctx, void *dst, int len) {
    int n = ram_file_copy(ctx, dst, len);
    return n > 0 ? n : VIDEO_READ_END;
}

static int rf_video_rewind(void *ctx) {
    ram_file_t *rf = ctx;
    rf->pos = 0;
    return 0;
}

video_reader_t hi_ram_file_video_reader(const char *fn) {
    return (video_reader_t){
        .ctx = ram_file_load(fn),
        .read = rf_video_read,
        .try_read = rf_video_read,
        .rewind = rf_video_rewind,
        .close = ram_file_close,
    };
}

// ---------------------------------------------------------------------------
// wav64_reader_t: seek + read, synchronous (no dma_async).

static int rf_wav64_seek(void *ctx, uint32_t offset) {
    ram_file_t *rf = ctx;
    if (offset > rf->size) {
        return -1;
    }
    rf->pos = offset;
    return 0;
}

static int rf_wav64_read(void *ctx, void *dst, int len) {
    return ram_file_copy(ctx, dst, len);
}

wav64_reader_t hi_ram_file_wav64_reader(const char *fn) {
    return (wav64_reader_t){
        .ctx = ram_file_load(fn),
        .seek = rf_wav64_seek,
        .read = rf_wav64_read,
        .close = ram_file_close,
    };
}
