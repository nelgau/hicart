#include <stdbool.h>
#include <stdint.h>
#include "eeprom.h"
#include "regs.h"

// While it stores a byte (up to 5 ms), the chip answers nothing. A read it
// refuses ends after the address byte: 25 us at 400 kHz, the fastest the
// bus may run, so this many is at least 25 ms; with no EEPROM (the null
// backend), they're over at once.
#define WRITE_POLLS     1000

// Run one command; true if it was answered.
static bool eeprom_command(uint32_t command)
{
    reg_write(REG_EEPROM_COMMAND, EEPROM_COMMAND_START | command);

    uint32_t status;
    do {
        status = reg_read(REG_EEPROM_STATUS);
    } while (status & EEPROM_STATUS_BUSY);

    return !(status & EEPROM_STATUS_NACK);
}

bool eeprom_read(uint8_t address, uint8_t *data)
{
    reg_write(REG_EEPROM_ADDRESS, address);

    if (!eeprom_command(EEPROM_COMMAND_READ))
        return false;

    *data = reg_read(REG_EEPROM_R_DATA);
    return true;
}

bool eeprom_write(uint8_t address, uint8_t data)
{
    reg_write(REG_EEPROM_ADDRESS, address);
    reg_write(REG_EEPROM_W_DATA, data);

    if (!eeprom_command(EEPROM_COMMAND_WRITE))
        return false;

    // Wait until the chip has stored it, and answers again.
    for (int i = 0; i < WRITE_POLLS; i++) {
        if (eeprom_command(EEPROM_COMMAND_READ))
            return true;
    }

    return false;
}
