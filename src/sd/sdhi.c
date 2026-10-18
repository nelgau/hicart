#include <libdragon.h>
#include <fatfs/ff.h>
#include <fatfs/diskio.h>
#include "sd/sd_card.h"

static char *sdhi_prefix = "sdhi:/";
static int sdhi_vol_id = -1;

static int sdhi_disk_initialize(void)
{
    if (sd_init()) {
        return STA_NOINIT;
    }
    return 0;
}

static int sdhi_disk_status(void) {
    uint32_t status;
    if (sd_status(&status)) {
        return STA_NOINIT;
    }
    if (!(status & SD_CARD_PRESENT)) {
        return STA_NODISK | STA_NOINIT;
    }
    if (!(status & SD_CARD_READY)) {
        return STA_NOINIT;
    }
    return 0;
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

    int i;
    int n;

    while (count > 0) {
        n = count < SD_BUFFER_SECTORS ? count : SD_BUFFER_SECTORS;

        sd_read_t r;
        sd_read_start(&r, sector, n);
        if (sd_read_wait(&r)) {
            return RES_ERROR;
        }

        if ((uintptr_t)buff & 7) {
            for (i = 0; i < n; i++) {
                sd_read_dma(&r, sdhi_bounce, i, 1);
                memcpy(buff, sdhi_bounce, 512);
                buff += 512;
            }
        } else {
            sd_read_dma(&r, buff, 0, n);
            buff += 512 * n;
        }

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
