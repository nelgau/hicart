#ifndef __FAT32_H
#define __FAT32_H

#include <stdbool.h>
#include <stdint.h>

// The walker: FAT32, read-only. It finds a file on the card by its path and
// says where it is: its size, and its pieces as extents, runs of contiguous
// sectors (DESIGN.md, "The walker: the story"). Nothing else: no file
// data, no writing.
//
// It never reads; it asks. A find is a walk over sectors: started with a
// path, each step either asks for one sector (by number) or is done.
// Whoever drives it brings that sector and steps it again:
//
//   fat32_status_t st = fat32_find_start(&f, &vol, "dir/clip.m1v", &file);
//   while (st == FAT32_WANTS_SECTOR) {
//       read_sector(fat32_find_sector(&f), buf);   // 512 bytes
//       st = fat32_find_step(&f, buf);
//   }
//   // FAT32_FOUND: file says where it is
//
// So the same walk runs against an image file on the host, blocking on the
// console (a transfer and its wait per sector), and later with transfers
// that come back.
//
// FAT32 only, with 512-byte sectors (Nelson): anything else asserts, saying
// what it found. The volume starts at sector 0 (as our images are) or in
// the first partition of an MBR (as cards ship). Long names (VFAT), and
// short ones, matched without regard to case (ASCII); folders, separated by
// '/'.

#define FAT32_SECTOR_SIZE   512
#define FAT32_MAX_EXTENTS      32          // pieces a file may be in

// Where the volume's parts are. Mounting it reads its first sector, and its
// boot sector if that was an MBR: a mount alone does that (fat32_mount_start),
// or else the first find does it first. The finds after it use it.
typedef struct {
    bool mounted;
    uint32_t fat_sector;            // the first FAT's first sector
    uint32_t data_sector;           // cluster 2's first sector
    uint32_t sectors_per_cluster;
    uint32_t num_clusters;          // clusters 2 .. num_clusters + 1 exist
    uint32_t root_cluster;          // the root folder's first cluster
} fat32_volume_t;

// A piece of a file on the card: whole clusters, contiguous.
typedef struct {
    uint32_t offset;                // file offset of its first byte
    uint32_t sector;                // card sector holding that byte
    uint32_t count;                 // sectors in the extent
} fat32_extent_t;

// What a find found: the file's size, and its clusters as extents (only those
// its size needs; an empty file has none).
typedef struct {
    uint32_t size;
    uint32_t cluster_sectors;       // sectors per cluster: extents are whole clusters
    int num_extents;
    fat32_extent_t extent[FAT32_MAX_EXTENTS];
} fat32_file_t;

typedef enum {
    FAT32_WANTS_SECTOR,             // bring fat32_find_sector's sector to fat32_find_step
    FAT32_FOUND,                    // the file the find was given says where it is
    FAT32_NOT_FOUND,                // no such file, or a folder on the way isn't there
    FAT32_MOUNTED,                  // a mount alone is done: the volume is mounted
} fat32_status_t;

// One find, in its driver's memory. Use the functions, not the fields.
typedef struct {
    fat32_volume_t *vol;
    bool mount_only;                // a mount alone: done once the volume is mounted
    const char *name;               // the path's part being looked for, up to '/' or its end
    int name_len;
    bool name_is_last;              // the file itself, not a folder on the way
    enum {
        WALK_FIRST_SECTOR,          // sector 0: a boot sector, or an MBR
        WALK_BOOT_SECTOR,           // the first partition's boot sector
        WALK_FOLDER,                // a sector of the folder being looked in
        WALK_FOLDER_FAT,            // the FAT sector with the folder's next cluster
        WALK_FILE_FAT,              // the FAT sector with the file's next cluster
    } walk;
    uint32_t want;                  // the sector it asks for
    uint32_t cluster;               // the folder's, or the file's latest, cluster
    uint32_t sector_in_cluster;     // in the folder's cluster
    uint32_t clusters_left;         // the file's clusters still to map
    uint32_t folder_clusters;       // clusters of this folder walked (a loop asserts)

    // The long name the entries before a short one spell (VFAT): 13
    // characters per entry, the last part first.
    struct {
        bool valid;                 // complete so far, in order
        int next;                   // the sequence number expected next (1 = done)
        uint8_t checksum;           // of the short entry it belongs to
        int len;                    // characters
        uint16_t chars[260];
    } long_name;

    fat32_file_t *file;             // where the answer goes: its owner's
} fat32_find_t;

// Start finding path on vol; what's found goes into *file, which is its
// owner's, as path is (both are used until the find ends). Returns
// FAT32_WANTS_SECTOR: the walk has begun.
fat32_status_t fat32_find_start(fat32_find_t *f, fat32_volume_t *vol, const char *path,
                                fat32_file_t *file);

// Start mounting vol, alone, as a walk like a find's: it ends with
// FAT32_MOUNTED. Returns FAT32_WANTS_SECTOR, or FAT32_MOUNTED at once if vol
// is already mounted.
fat32_status_t fat32_mount_start(fat32_find_t *f, fat32_volume_t *vol);

// The sector the find asks for (while it returns FAT32_WANTS_SECTOR).
uint32_t fat32_find_sector(const fat32_find_t *f);

// Here's that sector (FAT32_SECTOR_SIZE bytes). Returns what the find wants
// next, or that it's done.
fat32_status_t fat32_find_step(fat32_find_t *f, const uint8_t *sector);

#endif
