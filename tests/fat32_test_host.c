// The walker's host test (src/fat/fat32.c), on the images given
// (scripts/make-fat32-test-images.py). On each card image, FatFs, the
// oracle, lists every file and maps each the way the stream's open did (one
// f_lseek per cluster); the walker must agree on the size and on every
// extent.
// Paths that aren't files (missing, deleted, a folder, a file used as a
// folder) must be missing for both; the same paths in other cases, and with a leading
// slash, must find the same files. A file in more pieces than the walker
// takes must make it complain. The cards it must refuse (bad-*.img) must
// make it complain, saying why. A mount alone must mount what the first find
// mounts, and refuse what it refuses.
//
//   fat32-test-host IMAGE...
//
// Prints a line per image and FAT32 TEST PASSED or FAILED.

#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ff.h"
#include "diskio.h"
#include "fat/fat32.h"

static int failures;

static void fail(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    printf("  FAILED: ");
    vprintf(fmt, ap);
    printf("\n");
    va_end(ap);
    failures++;
}

// --------------------------------------------------------------------------
// The host's side of the walker and of FatFs: the image file, and asserts

// A walk expected to complain jumps back here, with what it said.
static jmp_buf assert_jump;
static bool expecting_assert;
static char complaint[256];

void host_assert_failed(const char *file, int line, const char *cond, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    if (expecting_assert) {
        expecting_assert = false;
        vsnprintf(complaint, sizeof(complaint), fmt, ap);
        va_end(ap);
        longjmp(assert_jump, 1);
    }
    printf("%s:%d: assert failed: %s: ", file, line, cond);
    vprintf(fmt, ap);
    printf("\nFAT32 TEST FAILED\n");
    va_end(ap);
    exit(1);
}

static FILE *image;
static long sector_reads;           // the walker's, for the line per image

static void read_sector(uint32_t sector, uint8_t *dst) {
    memset(dst, 0, FAT32_SECTOR_SIZE);
    if (fseek(image, (long)sector * FAT32_SECTOR_SIZE, SEEK_SET) == 0) {
        size_t n = fread(dst, 1, FAT32_SECTOR_SIZE, image);
        (void)n;                    // past the image's end: zeros
    }
}

DSTATUS disk_initialize(BYTE pdrv) { (void)pdrv; return 0; }
DSTATUS disk_status(BYTE pdrv) { (void)pdrv; return 0; }
DRESULT disk_read(BYTE pdrv, BYTE *buff, LBA_t sector, UINT count) {
    (void)pdrv;
    for (UINT i = 0; i < count; i++) {
        read_sector((uint32_t)sector + i, buff + i * FAT32_SECTOR_SIZE);
    }
    return RES_OK;
}
DRESULT disk_write(BYTE pdrv, const BYTE *buff, LBA_t sector, UINT count) {
    (void)pdrv; (void)buff; (void)sector; (void)count;
    return RES_WRPRT;
}
DRESULT disk_ioctl(BYTE pdrv, BYTE cmd, void *buff) {
    (void)pdrv; (void)buff;
    return cmd == CTRL_SYNC ? RES_OK : RES_PARERR;
}
DWORD get_fattime(void) { return 0; }

// --------------------------------------------------------------------------
// Both sides of a find

// The walker, driven against the image.
static fat32_status_t walk(fat32_volume_t *vol, const char *path, fat32_file_t *out) {
    static fat32_find_t f;
    uint8_t sector[FAT32_SECTOR_SIZE];
    fat32_status_t st = fat32_find_start(&f, vol, path);
    while (st == FAT32_WANTS_SECTOR) {
        read_sector(fat32_find_sector(&f), sector);
        sector_reads++;
        st = fat32_find_step(&f, sector);
    }
    if (st == FAT32_FOUND) {
        *out = *fat32_find_file(&f);
    }
    return st;
}

// The walker's mount alone, driven against the image.
static fat32_status_t mount_alone(fat32_volume_t *vol) {
    static fat32_find_t f;
    uint8_t sector[FAT32_SECTOR_SIZE];
    fat32_status_t st = fat32_mount_start(&f, vol);
    while (st == FAT32_WANTS_SECTOR) {
        read_sector(fat32_find_sector(&f), sector);
        sector_reads++;
        st = fat32_find_step(&f, sector);
    }
    return st;
}

// The walker, expected to complain: did it (complaint says what)?
static bool walk_complains(fat32_volume_t *vol, const char *path) {
    static fat32_file_t unused;
    complaint[0] = '\0';
    expecting_assert = true;
    if (setjmp(assert_jump) != 0) {
        return true;
    }
    walk(vol, path, &unused);
    expecting_assert = false;
    return false;
}

static bool mount_complains(fat32_volume_t *vol) {
    complaint[0] = '\0';
    expecting_assert = true;
    if (setjmp(assert_jump) != 0) {
        return true;
    }
    mount_alone(vol);
    expecting_assert = false;
    return false;
}

static bool same_volume(const fat32_volume_t *a, const fat32_volume_t *b) {
    return a->mounted == b->mounted && a->fat_sector == b->fat_sector &&
        a->data_sector == b->data_sector && a->sectors_per_cluster == b->sectors_per_cluster &&
        a->num_clusters == b->num_clusters && a->root_cluster == b->root_cluster;
}

// FatFs's answer, as the stream's open got it: seeking into each cluster
// makes FatFs follow the chain to it; contiguous clusters are one piece.
// Returns the file's pieces (out holds the first FAT32_MAX_EXTENTS of them as
// extents), or -1 when FatFs can't open it.
static int oracle(FATFS *fs, const char *path, fat32_file_t *out) {
    char full[600];
    snprintf(full, sizeof(full), "0:/%s", path);
    FIL fil;
    if (f_open(&fil, full, FA_READ) != FR_OK) {
        return -1;
    }
    *out = (fat32_file_t){ .size = f_size(&fil), .cluster_sectors = fs->csize };
    int pieces = 0;
    uint32_t piece_end = 0;             // the sector after the latest piece
    uint32_t cluster_bytes = fs->csize * FAT32_SECTOR_SIZE;
    for (uint32_t off = 0; off < out->size; off += cluster_bytes) {
        FRESULT res = f_lseek(&fil, off + 1);
        if (res != FR_OK) {
            printf("  FatFs: seek in %s failed (%d)\nFAT32 TEST FAILED\n", path, res);
            exit(1);
        }
        uint32_t sector = fs->database + (fil.clust - 2) * fs->csize;
        if (pieces == 0 || sector != piece_end) {
            if (pieces < FAT32_MAX_EXTENTS) {
                out->extent[out->num_extents++] = (fat32_extent_t){ off, sector, 0 };
            }
            pieces++;
        }
        if (pieces <= FAT32_MAX_EXTENTS) {
            out->extent[pieces - 1].count += fs->csize;
        }
        piece_end = sector + fs->csize;
    }
    f_close(&fil);
    return pieces;
}

// --------------------------------------------------------------------------
// The checks

// For the line per image, and for what all the images must cover.
static int files_checked, extents_checked, image_most_pieces, files_refused;
static int most_extents_found, too_many_refused;

static void check_file(fat32_volume_t *vol, FATFS *fs, const char *path) {
    fat32_file_t want, got;
    int pieces = oracle(fs, path, &want);
    if (pieces < 0) {
        fail("FatFs can't open %s, which it listed", path);
        return;
    }
    if (pieces > image_most_pieces) {
        image_most_pieces = pieces;
    }
    if (pieces > FAT32_MAX_EXTENTS) {
        if (!walk_complains(vol, path)) {
            fail("%s: in %d pieces, and the walker took it", path, pieces);
        } else if (!strstr(complaint, "pieces")) {
            fail("%s: in %d pieces, and the walker says \"%s\"", path, pieces, complaint);
        } else {
            files_refused++;
            too_many_refused++;
        }
        return;
    }
    if (walk(vol, path, &got) != FAT32_FOUND) {
        fail("%s: the walker didn't find it", path);
        return;
    }
    files_checked++;
    if (got.size != want.size || got.num_extents != want.num_extents ||
        got.cluster_sectors != want.cluster_sectors) {
        fail("%s: size %u in %d extents of %u-sector clusters, FatFs %u in %d of %u", path,
            got.size, got.num_extents, got.cluster_sectors, want.size, want.num_extents,
            want.cluster_sectors);
        return;
    }
    for (int i = 0; i < want.num_extents; i++) {
        fat32_extent_t g = got.extent[i], w = want.extent[i];
        if (g.offset != w.offset || g.sector != w.sector || g.count != w.count) {
            fail("%s: extent %d at %u: sector %u, %u sectors; FatFs at %u: %u, %u", path, i,
                g.offset, g.sector, g.count, w.offset, w.sector, w.count);
            return;
        }
        extents_checked++;
    }
    if (got.num_extents > most_extents_found) {
        most_extents_found = got.num_extents;
    }
}

// Every file under folder, recursively; the folders and files listed, for
// the checks after.
#define MAX_LISTED 256
typedef char path_t[300];

static void check_folder(fat32_volume_t *vol, FATFS *fs, const char *folder,
                         path_t *folders, int *num_folders, path_t *files, int *num_files) {
    DIR dir;
    FILINFO info;
    char full[600];
    snprintf(full, sizeof(full), "0:/%s", folder);
    if (f_opendir(&dir, full) != FR_OK) {
        fail("FatFs can't open the folder %s", folder);
        return;
    }
    for (;;) {
        FRESULT res = f_readdir(&dir, &info);
        if (res != FR_OK || info.fname[0] == '\0') {
            break;
        }
        path_t path;
        snprintf(path, sizeof(path), "%.140s%s%.150s", folder, folder[0] ? "/" : "", info.fname);
        if (info.fattrib & AM_DIR) {
            if (*num_folders < MAX_LISTED) {
                strcpy(folders[(*num_folders)++], path);
            }
            check_folder(vol, fs, path, folders, num_folders, files, num_files);
        } else {
            if (*num_files < MAX_LISTED) {
                strcpy(files[(*num_files)++], path);
            }
            check_file(vol, fs, path);
        }
    }
    f_closedir(&dir);
}

static void expect_missing(fat32_volume_t *vol, FATFS *fs, const char *path, const char *why) {
    fat32_file_t unused;
    if (oracle(fs, path, &unused) >= 0) {
        fail("%s (%s): FatFs opens it, so it isn't a test of missing", path, why);
        return;
    }
    if (walk(vol, path, &unused) != FAT32_NOT_FOUND) {
        fail("%s (%s): the walker found it", path, why);
    }
}

// Names that must be missing though something of them is on the card:
// deleted files, a long name orphaned by a rename that didn't know long
// names (its short entry renamed, so its checksum no longer matches), and a
// long name with a part from another (that part's checksum another's).
static const struct {
    const char *image, *path;
} gone[] = {
    { "c4k-fragmented.img", "a-rather-long-file-name-number-01.dat" },
    { "c512-fat-sectors.img", "small00" },
    { "c16k-names.img", "orphan-long-name.txt" },
    { "c16k-names.img", "abcdefghijklmnopqrstuvwxyz" },
};
#define NUM_GONE ((int)(sizeof(gone) / sizeof(gone[0])))

static void check_card(const char *name) {
    FATFS fs;
    if (f_mount(&fs, "0:", 1) != FR_OK) {
        fail("%s: FatFs can't mount it", name);
        return;
    }
    fat32_volume_t vol = {0};
    static path_t folders[MAX_LISTED], files[MAX_LISTED];
    int num_folders = 0, num_files = 0;
    files_checked = extents_checked = image_most_pieces = files_refused = 0;
    sector_reads = 0;
    check_folder(&vol, &fs, "", folders, &num_folders, files, &num_files);

    // Not files: missing, gone, a folder, a file used as a folder.
    expect_missing(&vol, &fs, "no-such-file", "missing");
    expect_missing(&vol, &fs, "no/such/folder/file", "missing folder");
    for (int i = 0; i < NUM_GONE; i++) {
        if (strcmp(gone[i].image, name) == 0) {
            expect_missing(&vol, &fs, gone[i].path, "gone");
        }
    }
    for (int i = 0; i < num_folders; i++) {
        expect_missing(&vol, &fs, folders[i], "a folder");
    }
    for (int i = 0; i < num_files && i < 8; i++) {
        char path[320];
        snprintf(path, sizeof(path), "%.299s/inside", files[i]);
        expect_missing(&vol, &fs, path, "a file used as a folder");
    }
    // The same files, in upper case, and in lower case with a leading slash.
    for (int i = 0; i < num_files; i++) {
        char upper[310], lower[310];
        snprintf(upper, sizeof(upper), "%.299s", files[i]);
        snprintf(lower, sizeof(lower), "/%.299s", files[i]);
        for (char *p = upper; *p; p++) {
            if (*p >= 'a' && *p <= 'z') *p -= 32;
        }
        for (char *p = lower; *p; p++) {
            if (*p >= 'A' && *p <= 'Z') *p += 32;
        }
        check_file(&vol, &fs, upper);
        check_file(&vol, &fs, lower);
    }

    // The mount alone: the same volume the first find mounted; and on a
    // mounted volume, done at once, asking for nothing.
    fat32_volume_t alone = {0};
    if (mount_alone(&alone) != FAT32_MOUNTED || !same_volume(&alone, &vol)) {
        fail("%s: the mount alone isn't the volume the first find mounted", name);
    }
    long reads_before = sector_reads;
    if (mount_alone(&vol) != FAT32_MOUNTED || sector_reads != reads_before) {
        fail("%s: a mount of a mounted volume asked for sectors", name);
    }

    printf("%s: %d files, %d folders; %d finds agree (%d extents); up to %d pieces a file",
        name, num_files, num_folders, files_checked, extents_checked, image_most_pieces);
    if (files_refused) {
        printf(", %d finds refused for too many", files_refused);
    }
    printf("; %ld sectors asked for\n", sector_reads);
    f_mount(NULL, "0:", 0);
}

// The cards the walker must refuse, and what it must say about each.
static struct {
    const char *image;
    const char *says;
    bool seen;
} refusals[] = {
    { .image = "bad-blank.img",       .says = "neither a boot sector nor an MBR" },
    { .image = "bad-exfat.img",       .says = "exFAT" },
    { .image = "bad-gpt.img",         .says = "GPT" },
    { .image = "bad-fat16.img",       .says = "FAT12 or FAT16" },
    { .image = "bad-mbr-fat16.img",   .says = "FAT12 or FAT16" },
    { .image = "bad-4k-sectors.img",  .says = "4096-byte sectors" },
};
#define NUM_REFUSALS ((int)(sizeof(refusals) / sizeof(refusals[0])))

static void check_refused(const char *name) {
    int i = 0;
    while (i < NUM_REFUSALS && strcmp(refusals[i].image, name) != 0) {
        i++;
    }
    if (i == NUM_REFUSALS) {
        fail("%s: the test doesn't know what the walker should say about it", name);
        return;
    }
    refusals[i].seen = true;
    fat32_volume_t vol = {0};
    if (!walk_complains(&vol, "anything")) {
        fail("%s: the walker took it", name);
    } else if (!strstr(complaint, refusals[i].says)) {
        fail("%s: the walker says \"%s\", not that it's %s", name, complaint, refusals[i].says);
    } else {
        printf("%s: refused: %s\n", name, complaint);
    }
    // The mount alone refuses it too, saying the same.
    fat32_volume_t alone = {0};
    if (!mount_complains(&alone)) {
        fail("%s: the mount alone took it", name);
    } else if (!strstr(complaint, refusals[i].says)) {
        fail("%s: the mount alone says \"%s\", not that it's %s", name, complaint, refusals[i].says);
    }
}

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("usage: fat32-test-host IMAGE...\n");
        return 2;
    }
    for (int i = 1; i < argc; i++) {
        image = fopen(argv[i], "rb");
        if (!image) {
            fail("can't open %s", argv[i]);
            continue;
        }
        const char *slash = strrchr(argv[i], '/');
        const char *name = slash ? slash + 1 : argv[i];
        if (strncmp(name, "bad-", 4) == 0) {
            check_refused(name);
        } else {
            check_card(name);
        }
        fclose(image);
    }

    // What the images must cover, so that a change to them can't quietly
    // stop the test testing it.
    if (most_extents_found < FAT32_MAX_EXTENTS) {
        fail("no image has a file in %d pieces (the most found: %d)", FAT32_MAX_EXTENTS, most_extents_found);
    }
    if (too_many_refused == 0) {
        fail("no image has a file in more than %d pieces", FAT32_MAX_EXTENTS);
    }
    for (int i = 0; i < NUM_REFUSALS; i++) {
        if (!refusals[i].seen) {
            fail("no %s among the images", refusals[i].image);
        }
    }
    printf(failures ? "FAT32 TEST FAILED (%d)\n" : "FAT32 TEST PASSED\n", failures);
    return failures ? 1 : 0;
}
