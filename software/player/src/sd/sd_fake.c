// SD card backend for emulator builds (the ares ROMs): a behavioral
// simulation of the card. It reproduces the card's effects as the N64 sees
// them (what lands in the SD buffer, and when) without modeling the MCU
// mailbox or its protocol. All the rules (one read in flight, DMA only from
// the latest successful read, ranges, alignment) are checked above it, in
// src/sd/sd_card.c, by the same code the cart build runs. See sd_dev.h.
//
// The card's contents are a FAT image (cards/build/test.img) that the build appends
// to the ROM, 4 KiB aligned like the real SD buffer, so DMA out of the
// "buffer" is a real PI DMA.
//
// Timing. A read of n sectors is busy for 342 + 52.8 n us from its start, the
// fit measured on hardware (NOTES.md, 2026-10-14). DMA is real, from ROM,
// which ares times like a DMA from the SD buffer (same PI domain and
// settings), and runs in the background like the cart's. Init and status
// complete immediately (never measured). Like the real card, status reports
// ready only after init, and a read before init fails.

#include <stdio.h>
#include <libdragon.h>
#include "sd/sd_card.h"
#include "sd/sd_dev.h"

// libdragon's ROM table of contents. Private API (rompak_internal.h), but it
// is the only way to find a file n64tool appended with --align. DFS packs
// files at 2-byte alignment, so every 512-byte DMA would straddle two PI
// pages, unlike the page-aligned real buffer, and ares charges an extra page
// latency for that.
pi_addr_t rompak_search_ext(const char *ext, size_t *size);

#define SD_FAKE_IMAGE_EXT           ".img"

#define SD_FAKE_READ_FIXED_NS       342000
#define SD_FAKE_READ_SECTOR_NS      52800

static struct {
    pi_addr_t rom;          // the image in ROM (0 until first use)
    uint32_t sectors;       // sectors stored in the image
    bool ready;             // initialized

    uint64_t t_done;        // when the current read finishes (get_ticks)
    bool error;             // the last read failed
    uint32_t buf_sector;    // first sector of the last read; the buffer holds
                            // it from offset 0
    uint64_t dma_ticket;    // the DMA in progress, if any (libdragon's PI
                            // queue ticket; 0: none yet)
} card;

static struct {
    uint32_t reads, sectors;
    uint32_t reads_1, reads_full;       // 1 sector; SD_BUFFER_SECTORS sectors
    uint64_t read_ticks;                // simulated busy time
    uint32_t dmas, dmas_512;
    uint64_t dma_bytes;
    uint32_t trace;                     // FNV-1a over every request, in order
    uint32_t set;                       // sum of per-request hashes, any order
} stats = { .trace = 2166136261u };

// Fold one request into the fingerprints, which is how refactors prove they
// didn't change the I/O behavior:
//
//   trace  same requests in the same order. Audio and video both read the
//          card, and how their requests interleave depends on timing, so
//          this can change when only code layout did.
//   set    same requests, in any order. Interleaving doesn't affect it; a
//          request added, dropped or changed does.
static void trace_add(uint32_t tag, uint32_t a, uint32_t b) {
    uint32_t w[3] = { tag, a, b };
    const uint8_t *p = (const uint8_t *)w;
    uint32_t h = 2166136261u;
    for (int i = 0; i < (int)sizeof(w); i++) {
        stats.trace = (stats.trace ^ p[i]) * 16777619u;
        h = (h ^ p[i]) * 16777619u;
    }
    stats.set += h;
}

static void sd_fake_open(void) {
    if (card.rom) {
        return;
    }

    size_t size = 0;
    card.rom = rompak_search_ext(SD_FAKE_IMAGE_EXT, &size);
    assertf(card.rom, "fake SD: no *%s in the ROM (an emulator ROM appends it: Makefile.libdragon)",
        SD_FAKE_IMAGE_EXT);
    assertf(size > 0 && size % 512 == 0, "fake SD: bad image size %u", size);
    card.sectors = size / 512;

    debugf("fake SD: image at PI 0x%08lx, %lu sectors\n",
        (uint32_t)card.rom, card.sectors);
}

bool sd_dev_init(void) {
    sd_fake_open();
    card.ready = true;
    return false;
}

bool sd_dev_status(uint32_t *status) {
    if (status) {
        *status = SD_CARD_PRESENT | (card.ready ? SD_CARD_READY : 0);
    }
    return false;
}

void sd_dev_read_start(uint32_t sector, uint32_t count) {
    uint64_t now = get_ticks();
    card.t_done = now;
    card.error = !card.ready;
    if (card.error) {
        return;
    }

    // Not a protocol rule: the trimmed image just ends early.
    assertf(sector < card.sectors && count <= card.sectors - sector,
        "fake SD: read of sectors [%lu, %lu) past the end of the image (%lu sectors)",
        sector, sector + count, card.sectors);

    uint64_t busy = (SD_FAKE_READ_FIXED_NS + (uint64_t)SD_FAKE_READ_SECTOR_NS * count)
                    * TICKS_PER_SECOND / 1000000000;
    card.t_done = now + busy;
    card.buf_sector = sector;

    trace_add('R', sector, count);
    stats.reads++;
    stats.sectors += count;
    stats.reads_1 += count == 1;
    stats.reads_full += count == SD_BUFFER_SECTORS;
    stats.read_ticks += busy;
}

bool sd_dev_busy(void) {
    return get_ticks() < card.t_done;
}

bool sd_dev_read_error(void) {
    return card.error;
}

void sd_dev_dma_start(void *dram, uint32_t offset, uint32_t len) {
    pi_addr_t src = card.rom + card.buf_sector * 512 + offset;
    card.dma_ticket = dma_read_raw_async(dram, src, len);

    trace_add('D', offset, len);
    stats.dmas++;
    stats.dmas_512 += len == 512;
    stats.dma_bytes += len;
}

bool sd_dev_dma_busy(void) {
    return card.dma_ticket != 0 && !dma_finished(card.dma_ticket);
}

void sd_dev_report(void) {
    printf("fake SD: reads=%lu sectors=%lu (1:%lu %d:%lu) busy=%llu ms\n",
        stats.reads, stats.sectors, stats.reads_1, SD_BUFFER_SECTORS, stats.reads_full,
        TICKS_TO_MS(stats.read_ticks));
    printf("fake SD: dmas=%lu (512B:%lu) bytes=%llu\n",
        stats.dmas, stats.dmas_512, stats.dma_bytes);
    printf("fake SD: trace=%08lx set=%08lx\n", stats.trace, stats.set);
}
