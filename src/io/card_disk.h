#ifndef __CARD_DISK_H
#define __CARD_DISK_H

#include <stdbool.h>
#include "fat/fat32.h"

// The SD card as a disk, read through the I/O layer (card_disk.c): FatFs's,
// mounted as a volume under this prefix, and the walker's (fat32.h).
#define CARD_DISK_PREFIX "card:/"

// Brings the card up, and mounts its volume: for the walker, now (a read or
// two), and for FatFs, which reads it on first use. Returns false if the
// card doesn't come up or FatFs can't mount it; a card that isn't FAT32
// asserts.
bool card_disk_mount(void);

// Finds the file at path (without the prefix) with the walker, waiting for
// each sector it asks for, as FatFs's reads do. Returns false if there's no
// such file.
bool card_disk_find(const char *path, fat32_file_t *file);

#endif
