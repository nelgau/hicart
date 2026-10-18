#include <libdragon.h>
#include "sd/cmd.h"
#include "sd/regs.h"

#define HANDSHAKE_BUSY          0x1
#define HANDSHAKE_ERROR         0x2

void cmd_start(uint32_t id, uint32_t arg1, uint32_t arg2) {
    // Two mailbox behaviors make starting a command while one is in flight
    // a bug: the gateware silently drops a COMMAND write while busy, and it
    // latches ARG1/ARG2 only when the doorbell reaches the MCU clock domain,
    // a few cycles after the COMMAND write, so the args of the running
    // command must not be rewritten either.
    assertf(!cmd_busy(), "cmd_start(%lu) while a command is in flight", id);

    io_write(REG_ARG1, arg1);
    io_write(REG_ARG2, arg2);

    // Starts the operation
    io_write(REG_COMMAND, id);
}

bool cmd_busy(void) {
    return io_read(REG_HANDSHAKE) & HANDSHAKE_BUSY;
}

bool cmd_finish(uint32_t *result) {
    uint32_t handshake = io_read(REG_HANDSHAKE);
    assertf(!(handshake & HANDSHAKE_BUSY), "cmd_finish while a command is in flight");

    if (result) {
        *result = io_read(REG_RESULT);
    }

    return (handshake & HANDSHAKE_ERROR);
}

bool cmd_send(uint32_t id, uint32_t arg1, uint32_t arg2, uint32_t *result) {
    cmd_start(id, arg1, arg2);
    while (cmd_busy()) {}
    return cmd_finish(result);
}
