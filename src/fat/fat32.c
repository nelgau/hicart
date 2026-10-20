#include <libdragon.h>
#include <string.h>

#include "fat/fat32.h"

// See fat32.h. The walk, in the order it asks for sectors: the first sector
// (a boot sector, or an MBR and then its first partition's boot sector),
// once per volume; for each part of the path, its folder's sectors until the
// name turns up, following the folder's chain through the FAT; then, for the
// file, its chain, one FAT sector at a time (one FAT sector maps 128
// clusters: at 32 KB clusters, 4 MB of file).

#define FAT_ENTRIES_PER_SECTOR  (FAT32_SECTOR_SIZE / 4)
#define DIR_ENTRY_SIZE          32
#define FAT32_MIN_CLUSTERS      65525           // fewer, and it's FAT12 or FAT16
#define CLUSTER_MASK            0x0FFFFFFF      // a FAT32 entry's low 28 bits
#define END_OF_CHAIN            0x0FFFFFF8      // and up

#define ATTR_VOLUME_ID          0x08
#define ATTR_DIRECTORY          0x10
#define ATTR_LONG_NAME          0x0F

static uint16_t le16(const uint8_t *p) {
    return p[0] | (p[1] << 8);
}

static uint32_t le32(const uint8_t *p) {
    return p[0] | (p[1] << 8) | (p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int lower(int c) {
    return c >= 'A' && c <= 'Z' ? c - 'A' + 'a' : c;
}

// --------------------------------------------------------------------------
// The path

// Look for the path's next part, from p: f->name, up to the next '/' or the
// end. Slashes around it don't count ("/a//b/" is "a/b").
static void take_name(fat32_find_t *f, const char *p) {
    while (*p == '/') {
        p++;
    }
    int len = 0;
    while (p[len] != '\0' && p[len] != '/') {
        len++;
    }
    const char *rest = p + len;
    while (*rest == '/') {
        rest++;
    }
    f->name = p;
    f->name_len = len;
    f->name_is_last = *rest == '\0';
}

// --------------------------------------------------------------------------
// Mounting

// The sector a cluster's data starts at.
static uint32_t cluster_sector(const fat32_volume_t *vol, uint32_t cluster) {
    return vol->data_sector + (cluster - 2) * vol->sectors_per_cluster;
}

// The FAT sector holding cluster's entry.
static uint32_t fat_sector_of(const fat32_volume_t *vol, uint32_t cluster) {
    return vol->fat_sector + cluster / FAT_ENTRIES_PER_SECTOR;
}

// Does the sector start with a jump to boot code, as a volume's boot sector
// does (and an MBR doesn't)?
static bool jumps(const uint8_t *s) {
    return s[0] == 0xEB || s[0] == 0xE9 || s[0] == 0xE8;
}

// Is it a FAT32 boot sector? FatFs's test: the jump, then the BPB's type.
static bool is_fat32_boot_sector(const uint8_t *s) {
    return jumps(s) && memcmp(s + 82, "FAT32   ", 8) == 0;
}

// A FAT12 or FAT16 boot sector names its type at another place.
static bool is_fat16_boot_sector(const uint8_t *s) {
    return jumps(s) && memcmp(s + 54, "FAT", 3) == 0;
}

// The volume, from its boot sector, which is at sector first.
static void mount(fat32_volume_t *vol, const uint8_t *s, uint32_t first) {
    assertf(memcmp(s + 3, "EXFAT   ", 8) != 0, "fat32: the card is exFAT, not FAT32");
    assertf(le16(s + 510) == 0xAA55, "fat32: no boot sector signature at sector %lu", first);
    uint32_t bytes_per_sector = le16(s + 11);
    uint32_t per_cluster = s[13];
    uint32_t reserved = le16(s + 14);
    uint32_t num_fats = s[16];
    uint32_t root_entries = le16(s + 17);
    uint32_t total = le16(s + 19) ? le16(s + 19) : le32(s + 32);
    uint32_t fat_size16 = le16(s + 22);
    uint32_t fat_size = le32(s + 36);
    assertf(bytes_per_sector == FAT32_SECTOR_SIZE, "fat32: %lu-byte sectors", bytes_per_sector);
    assertf(per_cluster && (per_cluster & (per_cluster - 1)) == 0 && per_cluster <= 128,
        "fat32: %lu sectors per cluster", per_cluster);
    assertf(fat_size16 == 0 && root_entries == 0 && fat_size,
        "fat32: a FAT12 or FAT16 volume, not FAT32");
    assertf(num_fats >= 1 && reserved >= 1, "fat32: %lu FATs, %lu reserved sectors", num_fats, reserved);

    uint32_t data = reserved + num_fats * fat_size;
    assertf(total > data, "fat32: no room for data (%lu sectors, data from %lu)", total, data);
    uint32_t clusters = (total - data) / per_cluster;
    assertf(clusters >= FAT32_MIN_CLUSTERS, "fat32: %lu clusters: a FAT16 volume, not FAT32", clusters);
    assertf(fat_size * FAT_ENTRIES_PER_SECTOR >= clusters + 2,
        "fat32: the FAT (%lu sectors) can't hold %lu clusters", fat_size, clusters);

    *vol = (fat32_volume_t){
        .mounted = true,
        .fat_sector = first + reserved,
        .data_sector = first + data,
        .sectors_per_cluster = per_cluster,
        .num_clusters = clusters,
        .root_cluster = le32(s + 44),
    };
    assertf(vol->root_cluster >= 2 && vol->root_cluster <= clusters + 1,
        "fat32: the root folder at cluster %lu", vol->root_cluster);
}

// --------------------------------------------------------------------------
// Names

// The short name's checksum, which its long name's entries carry.
static uint8_t short_checksum(const uint8_t *e) {
    uint8_t sum = 0;
    for (int i = 0; i < 11; i++) {
        sum = ((sum & 1) << 7) + (sum >> 1) + e[i];
    }
    return sum;
}

// A long-name entry: 13 characters, at their place in the name. Entries
// come last part first, numbered down to 1; one out of order, or for
// another short entry, makes the name invalid.
static void add_long_entry(fat32_find_t *f, const uint8_t *e) {
    static const int places[13] = { 1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30 };
    int seq = e[0] & 0x1F;
    if (e[0] & 0x40) {
        f->long_name.valid = seq >= 1 && seq * 13 <= (int)(sizeof(f->long_name.chars) / 2);
        f->long_name.next = seq;
        f->long_name.checksum = e[13];
        f->long_name.len = seq * 13;
    } else if (seq != f->long_name.next - 1 || e[13] != f->long_name.checksum) {
        f->long_name.valid = false;
    } else {
        f->long_name.next = seq;
    }
    if (!f->long_name.valid) {
        return;
    }
    for (int i = 0; i < 13; i++) {
        uint16_t c = le16(e + places[i]);
        int at = (seq - 1) * 13 + i;
        f->long_name.chars[at] = c;
        if (c == 0x0000 && at < f->long_name.len) {
            f->long_name.len = at;      // the name ends here; 0xFFFF pads the rest
        }
    }
}

// Does the long name spelled before short entry e match f's name?
static bool long_name_matches(const fat32_find_t *f, const uint8_t *e) {
    if (!f->long_name.valid || f->long_name.next != 1 ||
        f->long_name.checksum != short_checksum(e) || f->long_name.len != f->name_len) {
        return false;
    }
    for (int i = 0; i < f->name_len; i++) {
        uint16_t c = f->long_name.chars[i];
        if (c > 0x7F || lower(c) != lower((uint8_t)f->name[i])) {
            return false;
        }
    }
    return true;
}

// Does short entry e's own name ("NAME    EXT" as "NAME.EXT") match?
static bool short_name_matches(const fat32_find_t *f, const uint8_t *e) {
    char name[13];
    int n = 0;
    for (int i = 0; i < 8 && e[i] != ' '; i++) {
        name[n++] = i == 0 && e[0] == 0x05 ? 0xE5 : e[i];    // 0x05 stands for a leading 0xE5
    }
    if (e[8] != ' ') {
        name[n++] = '.';
        for (int i = 8; i < 11 && e[i] != ' '; i++) {
            name[n++] = e[i];
        }
    }
    if (n != f->name_len) {
        return false;
    }
    for (int i = 0; i < n; i++) {
        if (lower((uint8_t)name[i]) != lower((uint8_t)f->name[i])) {
            return false;
        }
    }
    return true;
}

// --------------------------------------------------------------------------
// The file's extents

// The file's next cluster, at its place in the file, as an extent (or part
// of the extent before it, if it follows it on the card).
static void add_cluster(fat32_find_t *f, uint32_t cluster) {
    const fat32_volume_t *vol = f->vol;
    fat32_file_t *file = f->file;
    uint32_t sector = cluster_sector(vol, cluster);
    uint32_t cluster_bytes = vol->sectors_per_cluster * FAT32_SECTOR_SIZE;
    if (file->num_extents > 0) {
        fat32_extent_t *last = &file->extent[file->num_extents - 1];
        if (last->sector + last->count == sector) {
            last->count += vol->sectors_per_cluster;
            return;
        }
    }
    assertf(file->num_extents < FAT32_MAX_EXTENTS, "fat32: a file in more than %d pieces", FAT32_MAX_EXTENTS);
    uint32_t mapped = 0;
    for (int i = 0; i < file->num_extents; i++) {
        mapped += file->extent[i].count;
    }
    file->extent[file->num_extents++] = (fat32_extent_t){
        .offset = mapped / vol->sectors_per_cluster * cluster_bytes,
        .sector = sector,
        .count = vol->sectors_per_cluster,
    };
}

static void check_cluster(const fat32_volume_t *vol, uint32_t cluster, const char *what) {
    assertf(cluster >= 2 && cluster <= vol->num_clusters + 1,
        "fat32: %s goes to cluster %lu (the volume has 2 to %lu)", what, cluster, vol->num_clusters + 1);
}

// --------------------------------------------------------------------------
// The walk

// Look in the root folder for the path's first part.
static fat32_status_t start_at_root(fat32_find_t *f) {
    f->walk = WALK_FOLDER;
    f->cluster = f->vol->root_cluster;
    f->sector_in_cluster = 0;
    f->folder_clusters = 1;
    f->want = cluster_sector(f->vol, f->cluster);
    return FAT32_WANTS_SECTOR;
}

fat32_status_t fat32_find_start(fat32_find_t *f, fat32_volume_t *vol, const char *path,
                                fat32_file_t *file) {
    *f = (fat32_find_t){ .vol = vol, .file = file };
    *file = (fat32_file_t){0};
    take_name(f, path);
    if (vol->mounted) {
        return start_at_root(f);
    }
    f->walk = WALK_FIRST_SECTOR;
    f->want = 0;
    return FAT32_WANTS_SECTOR;
}

fat32_status_t fat32_mount_start(fat32_find_t *f, fat32_volume_t *vol) {
    *f = (fat32_find_t){ .vol = vol, .mount_only = true };
    if (vol->mounted) {
        return FAT32_MOUNTED;
    }
    f->walk = WALK_FIRST_SECTOR;
    f->want = 0;
    return FAT32_WANTS_SECTOR;
}

uint32_t fat32_find_sector(const fat32_find_t *f) {
    return f->want;
}

// The entry for the path's part being looked for, e: a folder on the way
// (look in it next), or the file (map it).
static fat32_status_t found_entry(fat32_find_t *f, const uint8_t *e) {
    bool is_folder = e[11] & ATTR_DIRECTORY;
    uint32_t first = ((uint32_t)le16(e + 20) << 16) | le16(e + 26);
    if (!f->name_is_last) {
        if (!is_folder) {
            return FAT32_NOT_FOUND;         // a file where a folder was asked for
        }
        check_cluster(f->vol, first, "a folder");
        take_name(f, f->name + f->name_len);
        f->long_name.valid = false;
        f->cluster = first;
        f->sector_in_cluster = 0;
        f->folder_clusters = 1;
        f->want = cluster_sector(f->vol, first);
        return FAT32_WANTS_SECTOR;
    }
    if (is_folder) {
        return FAT32_NOT_FOUND;             // a folder, not a file
    }
    f->file->size = le32(e + 28);
    f->file->cluster_sectors = f->vol->sectors_per_cluster;
    uint32_t cluster_bytes = f->vol->sectors_per_cluster * FAT32_SECTOR_SIZE;
    f->clusters_left = (f->file->size + cluster_bytes - 1) / cluster_bytes;
    if (f->clusters_left == 0) {
        return FAT32_FOUND;                 // empty: no clusters
    }
    check_cluster(f->vol, first, "a file");
    add_cluster(f, first);
    f->clusters_left--;
    f->cluster = first;
    if (f->clusters_left == 0) {
        return FAT32_FOUND;
    }
    f->walk = WALK_FILE_FAT;
    f->want = fat_sector_of(f->vol, first);
    return FAT32_WANTS_SECTOR;
}

// A sector of the folder being looked in: its entries, in order, until the
// name turns up or the folder ends.
static fat32_status_t look_in_folder(fat32_find_t *f, const uint8_t *s) {
    for (int at = 0; at < FAT32_SECTOR_SIZE; at += DIR_ENTRY_SIZE) {
        const uint8_t *e = s + at;
        uint8_t attr = e[11];
        if (e[0] == 0x00) {
            return FAT32_NOT_FOUND;         // the folder's end
        }
        if (e[0] == 0xE5) {
            f->long_name.valid = false;     // deleted
        } else if ((attr & 0x3F) == ATTR_LONG_NAME) {
            add_long_entry(f, e);
        } else if ((attr & ATTR_VOLUME_ID) || e[0] == '.') {
            f->long_name.valid = false;     // the volume's label, or "." and ".."
        } else if (long_name_matches(f, e) || short_name_matches(f, e)) {
            return found_entry(f, e);
        } else {
            f->long_name.valid = false;
        }
    }
    // Not in this sector: the folder's next one, or its next cluster.
    f->sector_in_cluster++;
    if (f->sector_in_cluster < f->vol->sectors_per_cluster) {
        f->want = cluster_sector(f->vol, f->cluster) + f->sector_in_cluster;
        return FAT32_WANTS_SECTOR;
    }
    f->walk = WALK_FOLDER_FAT;
    f->want = fat_sector_of(f->vol, f->cluster);
    return FAT32_WANTS_SECTOR;
}

// The FAT sector with the folder's next cluster: look on there, unless the
// folder ends.
static fat32_status_t next_folder_cluster(fat32_find_t *f, const uint8_t *s) {
    uint32_t next = le32(s + (f->cluster % FAT_ENTRIES_PER_SECTOR) * 4) & CLUSTER_MASK;
    if (next >= END_OF_CHAIN) {
        return FAT32_NOT_FOUND;
    }
    check_cluster(f->vol, next, "a folder's chain");
    f->folder_clusters++;
    assertf(f->folder_clusters <= f->vol->num_clusters, "fat32: a folder's chain loops");
    f->walk = WALK_FOLDER;
    f->cluster = next;
    f->sector_in_cluster = 0;
    f->want = cluster_sector(f->vol, next);
    return FAT32_WANTS_SECTOR;
}

// A FAT sector on the file's chain: map its clusters from here, for as long
// as the chain stays in this sector and the file needs them.
static fat32_status_t follow_file_chain(fat32_find_t *f, const uint8_t *s) {
    uint32_t sector = f->want;
    while (f->clusters_left > 0) {
        if (fat_sector_of(f->vol, f->cluster) != sector) {
            f->want = fat_sector_of(f->vol, f->cluster);
            return FAT32_WANTS_SECTOR;      // the chain goes on in another FAT sector
        }
        uint32_t next = le32(s + (f->cluster % FAT_ENTRIES_PER_SECTOR) * 4) & CLUSTER_MASK;
        assertf(next < END_OF_CHAIN, "fat32: a file's chain ends %lu clusters short of its size",
            f->clusters_left);
        check_cluster(f->vol, next, "a file's chain");
        add_cluster(f, next);
        f->clusters_left--;
        f->cluster = next;
    }
    return FAT32_FOUND;
}

// The volume is mounted: a mount alone is done; a find goes on to the root
// folder.
static fat32_status_t mounted(fat32_find_t *f) {
    return f->mount_only ? FAT32_MOUNTED : start_at_root(f);
}

fat32_status_t fat32_find_step(fat32_find_t *f, const uint8_t *s) {
    switch (f->walk) {
    case WALK_FIRST_SECTOR:
        assertf(le16(s + 510) == 0xAA55, "fat32: sector 0 is neither a boot sector nor an MBR");
        assertf(memcmp(s + 3, "EXFAT   ", 8) != 0, "fat32: the card is exFAT, not FAT32");
        assertf(!is_fat16_boot_sector(s), "fat32: the card is FAT12 or FAT16, not FAT32");
        if (is_fat32_boot_sector(s)) {
            mount(f->vol, s, 0);
            return mounted(f);
        }
        // An MBR: the volume is in its first partition.
        assertf(s[446 + 4] != 0xEE, "fat32: the card is partitioned GPT, not MBR");
        assertf(s[446 + 4] != 0, "fat32: an MBR with no first partition");
        f->walk = WALK_BOOT_SECTOR;
        f->want = le32(s + 446 + 8);
        return FAT32_WANTS_SECTOR;
    case WALK_BOOT_SECTOR:
        mount(f->vol, s, f->want);
        return mounted(f);
    case WALK_FOLDER:
        return look_in_folder(f, s);
    case WALK_FOLDER_FAT:
        return next_folder_cluster(f, s);
    case WALK_FILE_FAT:
        return follow_file_chain(f, s);
    }
    return FAT32_NOT_FOUND;
}
