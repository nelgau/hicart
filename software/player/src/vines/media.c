#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libdragon.h>

#include "vines/media.h"
#include "vines/order.h"

// See media.h.

const char *const *hi_media_feed;
const uint8_t *hi_media_feed_ratings;
int hi_media_feed_count;
int hi_media_weights[ORDER_RATINGS];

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

// A whole number at *at, digits only (at most six), and *at past it; -1 if
// there's none.
static int digits(const char **at) {
    const char *p = *at;
    int n = 0;
    while (*p >= '0' && *p <= '9' && p - *at < 6) {
        n = n * 10 + (*p++ - '0');
    }
    if (p == *at || (*p >= '0' && *p <= '9')) {
        return -1;
    }
    *at = p;
    return n;
}

// The first line: "weights" and the five weights, each 1 or more, a space
// before each.
static void read_weights(const char *line) {
    const char *at = line;
    assertf(strncmp(at, "weights", 7) == 0, "the feed: its first line is the weights; got \"%.40s\"", line);
    at += 7;
    for (int r = 0; r < ORDER_RATINGS; r++) {
        int w = -1;
        if (*at == ' ') {
            at++;
            w = digits(&at);
        }
        assertf(w >= 1, "the feed: five weights, each 1 or more; got \"%.40s\"", line);
        hi_media_weights[r] = w;
    }
    assertf(*at == '\0', "the feed: five weights, each 1 or more; got \"%.40s\"", line);
}

// A Vine's line: its name (its files' name without the extension), a space,
// its rating, 1 to 5. The name's length, the rating in *rating.
static size_t read_vine(const char *line, int n, uint8_t *rating) {
    const char *space = strchr(line, ' ');
    assertf(space && space > line && space[1] >= '1' && space[1] <= '5' && space[2] == '\0',
        "the feed: line %d is a name and a rating, 1 to 5; got \"%.60s\"", n, line);
    *rating = space[1] - '0';
    return space - line;
}

// The list (cards/scripts/card-feed.py writes it; VINES, "Ratings, and the
// order"): the weights, then a Vine's name and rating a line, each line
// ending in '\n'. Strict, as card-feed.py is (Nelson, 11-03: one program
// writes it, one reads it; a list that's wrong is a bug, and says so): no
// blank line, no '\r', nothing but that. Each name becomes a path,
// card:/vines/<region>/<name>.m1v (media_region_dir), kept with the table of
// them and the ratings in one block of memory, for good. The lines are
// split first (each '\n' becomes a '\0'), then walked twice: counted and
// checked, to size the block, then written into it.
void media_feed_load(void) {
    long size;
    char *list = read_list(&size);
    assertf(size > 0 && list[size - 1] == '\n', "the feed: the list ends with a line's end");
    assertf(!strchr(list, '\r'), "the feed: a '\\r' in the list (its lines end with '\\n' alone)");
    for (long i = 0; i < size; i++) {
        if (list[i] == '\n') {
            list[i] = '\0';
        }
    }
    char *end = list + size;
    const char *dir = media_region_dir();

    read_weights(list);
    char *first = list + strlen(list) + 1;
    int count = 0;
    size_t bytes = 0;
    for (char *line = first; line < end; line += strlen(line) + 1) {
        uint8_t rating;
        bytes += strlen(dir) + read_vine(line, count + 2, &rating) + strlen(".m1v") + 1;
        count++;
    }
    assertf(count >= 3, "the feed: the list names %d Vines; it needs three or more", count);

    const char **paths = malloc(count * (sizeof(paths[0]) + 1) + bytes);
    assertf(paths, "the feed: no memory for %d paths", count);
    uint8_t *ratings = (uint8_t *)(paths + count);
    char *write = (char *)(ratings + count);
    int i = 0;
    for (char *line = first; line < end; line += strlen(line) + 1) {
        size_t name = read_vine(line, i + 2, &ratings[i]);
        paths[i] = write;
        write += sprintf(write, "%s%.*s.m1v", dir, (int)name, line) + 1;
        i++;
    }
    free(list);

    hi_media_feed = paths;
    hi_media_feed_ratings = ratings;
    hi_media_feed_count = count;
    int lap = order_lap(ratings, count, hi_media_weights);
    assertf((uint32_t)lap < ORDER_LIMIT / ORDER_U, "the feed: a lap of %d flips, too long for the order", lap);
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
