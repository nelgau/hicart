#ifndef __SD_FAKE_H
#define __SD_FAKE_H

// Behavioral simulation of the SD card for emulator builds; see src/sd/sd_fake.c.

// Print what the simulated card saw: reads, sectors, busy time, DMAs.
void sd_fake_report(void);

#endif
