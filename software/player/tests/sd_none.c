#include <libdragon.h>

#include "sd/sd_card.h"

// The title alone (tests/title_alone.c) has no card. Its scenes come from the
// ROM through the I/O layer (src/io/io.c), which can read the card too; these
// stand in for the card's reads it links against, and stop the program if
// anything ever asks the card for anything.

static void no_card(void)
{
    assertf(0, "the title alone has no card: only the ROM is read");
}

void sd_read_start(sd_read_t *r, uint32_t sector, uint32_t count)
{
    (void)r; (void)sector; (void)count;
    no_card();
}

bool sd_read_ready(sd_read_t *r)
{
    (void)r;
    no_card();
    return true;
}

void sd_read_dma_start(sd_read_t *r, void *dst, uint32_t first, uint32_t n)
{
    (void)r; (void)dst; (void)first; (void)n;
    no_card();
}

bool sd_read_dma_ready(sd_read_t *r)
{
    (void)r;
    no_card();
    return true;
}

void sd_read_dma_wait(sd_read_t *r)
{
    (void)r;
    no_card();
}
