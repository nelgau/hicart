// SD card backend for the cart: commands go through the MCU mailbox, data
// comes back through the SD buffer in PI space. See sd_dev.h.

#include <libdragon.h>
#include "cmd.h"
#include "regs.h"
#include "sd_dev.h"

bool sd_dev_init(void) {
    return cmd_send(CMD_SD_INIT, 0, 0, NULL);
}

bool sd_dev_status(uint32_t *status) {
    return cmd_send(CMD_SD_STATUS, 0, 0, status);
}

void sd_dev_read_start(uint32_t sector, uint32_t count) {
    // The MCU does CMD18 into the buffer from offset 0, then CMD12.
    cmd_start(CMD_SD_READ, sector, count);
}

bool sd_dev_busy(void) {
    return cmd_busy();
}

bool sd_dev_read_error(void) {
    return cmd_finish(NULL);
}

void sd_dev_dma(void *dram, uint32_t offset, uint32_t len) {
    data_cache_hit_writeback_invalidate(dram, len);
    dma_read_raw_async(dram, SD_BUFFER_BASE + offset, len);
    dma_wait();
}
