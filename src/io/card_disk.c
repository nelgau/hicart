// The card as FatFs's disk, read through the I/O layer, and the card's
// bring-up at boot. FatFs is synchronous, so each of its reads builds its own
// wait (io.h): it submits the sectors with key 0, the most urgent, and polls
// the I/O layer until they're in. So each of its reads goes next once the
// card is free. Between two of them, a read already waiting goes first: the
// io_poll that finishes FatFs's read admits it before FatFs submits its next.
// (The streams' files are card_file.c's: the player reads nothing through
// FatFs.)

#include <libdragon.h>
#include <fatfs/ff.h>
#include <fatfs/diskio.h>
#include "io/card_disk.h"
#include "io/card_file.h"
#include "io/io.h"
#include "sd/sd_card.h"

// The card comes up once, at boot (card_disk_mount).
static bool card_disk_up;

// FatFs asks before every file operation, and to initialize the disk when it
// mounts. Asking the card is a blocking command, and it can't run while a
// read is in flight, so the answer to both is what's known: ready, since
// boot. A card gone missing shows up as a failed read (it's sealed in the
// cart: Nelson, 2026-10-20).
static int card_disk_status(void) {
    return card_disk_up ? 0 : STA_NOINIT;
}

// One transfer, waited for: its callback sets the waiter's flag.
static void card_disk_transfer_done(void *ctx, io_transfer_t *t) {
    (void)t;
    *(bool *)ctx = true;
}

static void card_disk_read_sectors(void *dst, uint32_t sector, int count) {
    bool done = false;
    io_transfer_t t = {
        .first_sector = sector, .num_sectors = count, .dst = dst,
        .done = card_disk_transfer_done, .ctx = &done,
    };
    io_submit(&t, 0);
    while (!done) {
        io_poll();
    }
}

// A sector, for reads into memory a copy can't reach (below).
__attribute__((aligned(16))) static uint64_t card_disk_bounce[512 / 8];

static int card_disk_read(uint8_t* buff, int64_t sector, int count)
{
    _Static_assert(FF_MIN_SS == 512, "this function assumes sector size == 512");
    _Static_assert(FF_MAX_SS == 512, "this function assumes sector size == 512");
    assertf((uint32_t)sector == sector, "unsupported access to SD card > 2 TiB");

    if (PhysicalAddr(buff) >= 0x00800000) {
        return RES_PARERR;
    }

    // A copy needs 8-byte aligned memory. FatFs's window (one sector) never
    // is: it sits 84 bytes into the FATFS struct. So a sector at a time goes
    // through the bounce buffer, then is copied out. Several sectors into
    // unaligned memory go the same way, one card read each, more than the
    // one read a transfer would make; none of our programs does that
    // (2026-10-20).
    if ((uintptr_t)buff & 7) {
        for (int i = 0; i < count; i++) {
            card_disk_read_sectors(card_disk_bounce, sector + i, 1);
            memcpy(buff + 512 * i, card_disk_bounce, 512);
        }
        return RES_OK;
    }

    while (count > 0) {
        int n = count < SD_BUFFER_SECTORS ? count : SD_BUFFER_SECTORS;
        card_disk_read_sectors(buff, sector, n);
        buff += 512 * n;
        sector += n;
        count -= n;
    }
    return RES_OK;
}

static int card_disk_write(const uint8_t* buff, int64_t sector, int count)
{
    return RES_WRPRT;
}

static int card_disk_ioctl(uint8_t cmd, void* buff)
{
    switch (cmd)
    {
        case CTRL_SYNC: return RES_OK;
        default:        return RES_PARERR;
    }
}

static fat_disk_t card_disk_fatfs =
{
    .disk_initialize = card_disk_status,
    .disk_status = card_disk_status,
    .disk_read = card_disk_read,
    .disk_write = card_disk_write,
    .disk_ioctl = card_disk_ioctl,
};

bool card_disk_mount(void) {
    bool card_failed = sd_init();
    if (card_failed) {
        return false;
    }
    card_disk_up = true;
    // The volume for the streams' finds: one or two reads, before anything
    // plays (and a card that isn't FAT32 asserts here, saying what it is).
    card_file_mount();
    int volume = fat_mount(CARD_DISK_PREFIX, &card_disk_fatfs, FAT_MOUNT_DEFERRED);
    return volume >= 0;
}
