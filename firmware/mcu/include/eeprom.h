#ifndef __EEPROM_H
#define __EEPROM_H

#include <stdbool.h>
#include <stdint.h>

// Each returns false if nobody answered: no EEPROM (NOTES, "the EEPROM,
// in three pieces"). Both block, for at most a few milliseconds.
bool eeprom_read(uint8_t address, uint8_t *data);
bool eeprom_write(uint8_t address, uint8_t data);

#endif
