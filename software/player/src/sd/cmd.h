#ifndef __CMD_H
#define __CMD_H

#include <stdbool.h>
#include <stdint.h>

#define CMD_PING            (0x0)
#define CMD_SD_STATUS       (0x1)
#define CMD_SD_INIT         (0x2)
#define CMD_SD_READ         (0x3)
#define CMD_SEED            (0x4)   // the launch's number (core/seed.h)

// Mailbox to the cart's MCU. One command can be in flight at a time:
//
//   cmd_start(id, arg1, arg2);      // asserts that no command is in flight
//   while (cmd_busy()) { ... }      // do other work meanwhile
//   bool err = cmd_finish(&result);
//
// cmd_send() does all three and spins.

void cmd_start(uint32_t id, uint32_t arg1, uint32_t arg2);
bool cmd_busy(void);
bool cmd_finish(uint32_t *result);

bool cmd_send(uint32_t id, uint32_t arg1, uint32_t arg2, uint32_t *result);

#endif
