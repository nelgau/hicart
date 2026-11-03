#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libdragon.h>

#include "core/media.h"

// See media.h.

const char *const *hi_media_feed;
int hi_media_feed_count;

const char *media_region_dir(void) {
    return get_tv_type() == TV_PAL ? HI_MEDIA_VINES "pal/" : HI_MEDIA_VINES "ntsc/";
}

// The list, read whole, with a '\0' after it. Its size in *size.
static char *read_list(long *size) {
    FILE *f = fopen(HI_MEDIA_FEED_LIST, "rb");
    assertf(f, "the feed: no list on the card (%s)", HI_MEDIA_FEED_LIST);
    fseek(f, 0, SEEK_END);
    *size = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *text = malloc(*size + 1);
    assertf(text, "the feed: no memory for the list (%ld bytes)", *size);
    size_t got = fread(text, 1, *size, f);
    assertf(got == (size_t)*size, "the feed: the list read short (%u of %ld bytes)", got, *size);
    fclose(f);
    text[*size] = '\0';
    return text;
}

// Every name in the list becomes a path, card:/vines/<region>/<name>.m1v
// (media_region_dir), kept in one
// block of memory with the table of them, for good. The list is split into
// its lines first: every line's end (its '\n', and a '\r' before it)
// becomes a '\0', so each line is a string of its own, and a blank line an
// empty one, skipped. Then the lines are walked twice: counted, to size
// the block, then written into it.
void media_feed_load(void) {
    long size;
    char *list = read_list(&size);
    for (long i = 0; i < size; i++) {
        if (list[i] == '\n' || list[i] == '\r') {
            list[i] = '\0';
        }
    }
    char *end = list + size;
    const char *dir = media_region_dir();

    int count = 0;
    size_t bytes = 0;
    for (char *line = list; line < end; line += strlen(line) + 1) {
        if (line[0] != '\0') {
            count++;
            bytes += strlen(dir) + strlen(line) + strlen(".m1v") + 1;
        }
    }
    assertf(count >= 3, "the feed: the list names %d Vines; it needs three or more", count);

    const char **paths = malloc(count * sizeof(paths[0]) + bytes);
    assertf(paths, "the feed: no memory for %d paths", count);
    char *write = (char *)(paths + count);
    int i = 0;
    for (char *line = list; line < end; line += strlen(line) + 1) {
        if (line[0] != '\0') {
            paths[i] = write;
            write += sprintf(write, "%s%s.m1v", dir, line) + 1;
            i++;
        }
    }
    free(list);

    hi_media_feed = paths;
    hi_media_feed_count = count;
}

int media_feed_find(const char *name) {
    char path[128];
    snprintf(path, sizeof(path), "%s%s.m1v", media_region_dir(), name);
    for (int i = 0; i < hi_media_feed_count; i++) {
        if (strcmp(hi_media_feed[i], path) == 0) {
            return i;
        }
    }
    return -1;
}
