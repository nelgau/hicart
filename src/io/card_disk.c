// FatFs's disk: the card, read through the I/O layer. FatFs is synchronous,
// so each of its reads builds its own wait (io.h): it submits the sectors
// with key 0, the most urgent, and polls the I/O layer until they're in. So
// its reads go next once the card is free, and nothing gets between two of
// them: FatFs submits its next read before io_poll can admit anything else.

#include <libdragon.h>
#include <fatfs/ff.h>
#include <fatfs/diskio.h>
#include "io/io.h"
#include "sd/sd_card.h"

static char *sdhi_prefix = "sdhi:/";
static int sdhi_vol_id = -1;
static bool sdhi_initialized;

static int sdhi_disk_initialize(void)
{
    if (sd_init()) {
        return STA_NOINIT;
    }
    sdhi_initialized = true;
    return 0;
}

// FatFs asks before every file operation. Asking the card is a blocking
// command, and it can't run while a read is in flight, so the answer is
// what's known: ready, once initialized. A card gone missing shows up as a
// failed read (it's sealed in the cart: Nelson, 2026-10-20).
static int sdhi_disk_status(void) {
    return sdhi_initialized ? 0 : STA_NOINIT;
}

// One transfer, waited for: its callback sets the waiter's flag.
static void sdhi_transfer_done(void *ctx, io_transfer_t *t) {
    (void)t;
    *(bool *)ctx = true;
}

static void sdhi_read_sectors(void *dst, uint32_t sector, int count) {
    bool done = false;
    io_transfer_t t = {
        .first_sector = sector, .num_sectors = count, .dst = dst,
        .done = sdhi_transfer_done, .ctx = &done,
    };
    io_submit(&t, 0);
    while (!done) {
        io_poll();
    }
}

__attribute__((aligned(16))) static uint64_t sdhi_bounce[512 / 8];

static int sdhi_disk_read(uint8_t* buff, int64_t sector, int count)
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
            sdhi_read_sectors(sdhi_bounce, sector + i, 1);
            memcpy(buff + 512 * i, sdhi_bounce, 512);
        }
        return RES_OK;
    }

    while (count > 0) {
        int n = count < SD_BUFFER_SECTORS ? count : SD_BUFFER_SECTORS;
        sdhi_read_sectors(buff, sector, n);
        buff += 512 * n;
        sector += n;
        count -= n;
    }
    return RES_OK;
}

static int sdhi_disk_write(const uint8_t* buff, int64_t sector, int count)
{
    return RES_WRPRT;
}

static int sdhi_disk_ioctl(uint8_t cmd, void* buff)
{
    switch (cmd)
    {
        case CTRL_SYNC: return RES_OK;
        default:        return RES_PARERR;
    }
}

static fat_disk_t fat_disk_sdhi =
{
    .disk_initialize = sdhi_disk_initialize,
    .disk_status = sdhi_disk_status,
    .disk_read = sdhi_disk_read,
    .disk_write = sdhi_disk_write,
    .disk_ioctl = sdhi_disk_ioctl,
};

int sdhi_volume(void) {
    assertf(sdhi_vol_id >= 0, "sdhi: not mounted");
    return sdhi_vol_id;
}

bool sdhi_init(void) {
    sdhi_vol_id = fat_mount(sdhi_prefix, &fat_disk_sdhi, FAT_MOUNT_DEFERRED);
    if (sdhi_vol_id < 0) {
        return false;
    }
    return true;
}
