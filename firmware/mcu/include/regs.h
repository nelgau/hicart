#ifndef __REGS_H
#define __REGS_H

#include <stdint.h>

#define REG_MAILBOX_BASE            0xC0000000
#define REG_MAILBOX_HANDSHAKE       (REG_MAILBOX_BASE + 0x00)
#define REG_MAILBOX_COMMAND         (REG_MAILBOX_BASE + 0x04)
#define REG_MAILBOX_ARG1            (REG_MAILBOX_BASE + 0x08)
#define REG_MAILBOX_ARG2            (REG_MAILBOX_BASE + 0x0C)
#define REG_MAILBOX_RESULT          (REG_MAILBOX_BASE + 0x10)

#define REG_SD_BASE                 0xC0000100
#define REG_SD_CONFIG               (REG_SD_BASE + 0x00)
#define REG_SD_CMD                  (REG_SD_BASE + 0x04)
#define REG_SD_ARG                  (REG_SD_BASE + 0x08)
#define REG_SD_DATA                 (REG_SD_BASE + 0x0C)
#define REG_SD_GO                   (REG_SD_BASE + 0x10)
#define REG_SD_STATUS               (REG_SD_BASE + 0x14)
#define REG_SD_RESP0                (REG_SD_BASE + 0x18)
#define REG_SD_RESP1                (REG_SD_BASE + 0x1C)
#define REG_SD_RESP2                (REG_SD_BASE + 0x20)
#define REG_SD_RESP3                (REG_SD_BASE + 0x24)

#define REG_SD_WRITER_BASE          0xC0000200
#define REG_SD_WRITER_ADDRESS       (REG_SD_WRITER_BASE + 0x00)

#define REG_CONSOLE_BASE            0xC0000300
#define REG_CONSOLE_STATUS          (REG_CONSOLE_BASE + 0x00)

#define CONSOLE_STATUS_RESET        (1 << 0)    // the console holds /RESET

#define REG_CIC_BASE                0xC0000400
#define REG_CIC_CONTROL             (REG_CIC_BASE + 0x00)

#define CIC_CONTROL_RUN             (1 << 0)    // the CIC may run, unless the console holds /RESET
#define CIC_CONTROL_REGION_PAL      (1 << 1)    // the CIC claims PAL; NTSC when clear
#define CIC_CONTROL_REGION_FAILED   (1 << 2)    // the console refused the region; write 1 to clear

#define REG_EEPROM_BASE             0xC0000500
#define REG_EEPROM_ADDRESS          (REG_EEPROM_BASE + 0x00)
#define REG_EEPROM_W_DATA           (REG_EEPROM_BASE + 0x04)
#define REG_EEPROM_R_DATA           (REG_EEPROM_BASE + 0x08)
#define REG_EEPROM_COMMAND          (REG_EEPROM_BASE + 0x0C)
#define REG_EEPROM_STATUS           (REG_EEPROM_BASE + 0x10)

#define EEPROM_COMMAND_START        (1 << 0)
#define EEPROM_COMMAND_READ         (0 << 1)
#define EEPROM_COMMAND_WRITE        (1 << 1)

#define EEPROM_STATUS_BUSY          (1 << 0)
#define EEPROM_STATUS_NACK          (1 << 1)    // nobody answered: no EEPROM

#define REG_ENTROPY_BASE            0xC0000600
#define REG_ENTROPY_CONTROL         (REG_ENTROPY_BASE + 0x00)
#define REG_ENTROPY_DATA            (REG_ENTROPY_BASE + 0x04)

#define ENTROPY_CONTROL_RUN         (1 << 0)    // count the oscillator's cycles, a window at a time
#define ENTROPY_DATA_NIBBLE         0x0F        // the last window's 4 bits
#define ENTROPY_DATA_FRESH          (1 << 7)    // a window brought them; reading takes them

static inline uint32_t reg_read(uint32_t address) {
    return *(volatile uint32_t *)address;
}

static inline void reg_write(uint32_t address, uint32_t data) {
    *((volatile uint32_t *)address) = data;
}

#endif
