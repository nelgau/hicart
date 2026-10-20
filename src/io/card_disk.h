#ifndef __CARD_DISK_H
#define __CARD_DISK_H

#include <stdbool.h>

// The SD card as FatFs's disk, read through the I/O layer (card_disk.c),
// mounted as a volume under this prefix; and the card's bring-up at boot.
// (The streams' files are card_file.h's.)
#define CARD_DISK_PREFIX "card:/"

// Brings the card up, and mounts its volume: for the streams' finds, now (a
// read or two: card_file_mount), and for FatFs, which reads it on first use.
// Returns false if the card doesn't come up or FatFs can't mount it; a card
// that isn't FAT32 asserts.
bool card_disk_mount(void);

#endif
