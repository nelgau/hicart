// SD card backend for the cart: commands go through the MCU mailbox, data
// comes back through the SD buffer in PI space. See sd_dev.h.

#include <libdragon.h>
#include "sd/cmd.h"
#include "sd/regs.h"
#include "sd/sd_dev.h"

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

// The DMA in progress, if any (libdragon's PI queue ticket; 0: none yet).
static uint64_t dma_ticket;

void sd_dev_dma_start(void *dram, uint32_t offset, uint32_t len) {
    dma_ticket = dma_read_raw_async(dram, SD_BUFFER_BASE + offset, len);
}

bool sd_dev_dma_busy(void) {
    return dma_ticket != 0 && !dma_finished(dma_ticket);
}

void sd_dev_report(void) {
    // Nothing counted on the cart yet.
}
