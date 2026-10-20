#ifndef __CARD_DISK_H
#define __CARD_DISK_H

#include <stdbool.h>

// FatFs's disk: the SD card, read through the I/O layer (card_disk.c), and
// mounted as a volume under this prefix.
#define CARD_DISK_PREFIX "card:/"

// Mounts the card's volume (FatFs reads the card on first use). Returns
// false if it can't be mounted.
bool card_disk_mount(void);

// The FatFs volume number of card:/ (FatFs paths are "N:/name").
int card_disk_volume(void);

#endif
