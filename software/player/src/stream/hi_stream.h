#ifndef __HI_STREAM_H
#define __HI_STREAM_H

#include <stdbool.h>
#include <stdint.h>

// Streams: a file seen through a small cache, filled by the stream's read
// through the door to the files (io/file.h) and the I/O layer (VINES.md,
// "Stream", and "I/O: the story"). Today every stream's file is on the card.
//
// A stream's cache is one run of 4 KB units of the file, going round it, from
// just behind where the reader is to as far ahead as the cache holds: a
// watermark. Transfers extend it forward; room is made by dropping units the
// reader has passed. The read position is where the last read began, so a
// reader may re-read some of what it just read (wav64's VADPCM does); a read
// anywhere else (a seek) starts the run over there, at that read (and the
// stream's read for the old run is canceled). Reads are at an offset:
//
//   hi_stream_try_read  copies what's cached from the offset on; 0 means
//                       "not yet". Never touches the card.
//   hi_stream_read      blocks: loads what's missing (at least a minimum),
//                       then copies.
//
// Each stream has at most one read, which brings units to the end of its run
// through the I/O layer (src/io/io.h): one transfer at a time over all the
// streams, a card read, then a copy into the stream. The I/O layer serves the
// lowest key first, and a stream's key is when its reader runs out (now plus
// its runway: playback time cached ahead of its read position), so the
// stream that runs out first goes first; a blocking read's key is 0. io_poll() moves things along. A file is
// a circle: prefetching past its end continues from its start, so a decoder
// that loops finds the start already cached when it rewinds.
//
// Streams allocate nothing. A stream's cache memory (its slots) belongs to
// whoever opens it: the caller allocates it, keeps it while the stream is
// open, and may reuse it for the next stream it opens. That way memory
// follows its owner's lifetime (a Vine slot, the player screen), not the
// streams'.

#define HI_STREAM_UNIT          4096    // bytes per cache unit
#define HI_STREAM_MAX           6       // streams open at once (three Vines)

// Cache memory for n slots: HI_STREAM_SLOTS_SIZE(n) bytes, aligned to
// HI_STREAM_SLOTS_ALIGN, e.g. memalign(HI_STREAM_SLOTS_ALIGN,
// HI_STREAM_SLOTS_SIZE(n)). 16 is the data cache line: the copy into the
// slots is a DMA, and a line shared with other data could be written back
// over it (the DMA itself needs 8).
#define HI_STREAM_SLOTS_ALIGN   16
#define HI_STREAM_SLOTS_SIZE(n) ((n) * HI_STREAM_UNIT)

typedef struct hi_stream_s hi_stream_t;

typedef struct {
    uint8_t *slots;         // the cache memory (above); required
    int num_slots;          // how many slots it holds; required
    uint32_t byte_rate;     // playback rate in bytes/s, for runway (default 64 KB/s)
} hi_stream_parms_t;

// Open a file by its path, card:/… (io/file.h), cached in parms->slots.
// Returns at once: the stream is finding its file (hi_stream_found), then
// brings its start by itself. Asserts if no stream is free, the slots are
// missing or misaligned, the path is on no volume, or, once the find is
// done, the file isn't there.
//
// What only the find knows waits for it, the way a read waits for its
// bytes (counted in blocking): hi_stream_size, hi_stream_seek and
// hi_stream_read may wait. hi_stream_found, hi_stream_try_read,
// hi_stream_cached_ahead, hi_stream_name and hi_stream_stats never do.
hi_stream_t *hi_stream_open(const char *name, const hi_stream_parms_t *parms);
void hi_stream_close(hi_stream_t *s);

// Is it known where the file is (its size, its pieces)? Until
// then, nothing is cached.
bool hi_stream_found(hi_stream_t *s);

uint32_t hi_stream_size(hi_stream_t *s);

// The file's path, as it was opened (for logs).
const char *hi_stream_name(hi_stream_t *s);

// Whether the stream's Vine is the active one, the one wanted playing (it
// isn't, when the stream opens). An active stream's reads go first, the one
// that runs out first first, whether its Vine plays yet or is still getting
// ready; a stream whose Vine isn't active (a neighbor keeping its beginning
// ready) has its reads after every active stream's (VINES.md, "The crash
// cut"). Its waiting read's key follows at once.
void hi_stream_set_active(hi_stream_t *s, bool active);

// How many bytes are cached from the read position on: what a reader there
// can read without waiting (going round the file, like prefetching does).
uint32_t hi_stream_cached_ahead(hi_stream_t *s);

// Move the read position to offset without reading anything, as a read
// there would: if it's outside the run, the run starts over there (the
// stream's read for the old run is canceled), so what its next read brings
// is the data from offset on. Never touches the card.
void hi_stream_seek(hi_stream_t *s, uint32_t offset);

// Copy up to len bytes at offset from the cache. Returns the number of bytes
// copied: everything cached contiguously from offset, 0 if the unit at
// offset isn't cached yet, the file isn't found yet, or offset is at the
// end. Never blocks.
int hi_stream_try_read(hi_stream_t *s, uint32_t offset, void *dst, int len);

// Copy len bytes at offset (fewer at the end of the file), loading what's
// missing first: blocks, calling io_poll() until the bytes are in. Returns
// the number of bytes copied. Not from inside an I/O callback.
int hi_stream_read(hi_stream_t *s, uint32_t offset, void *dst, int len);

typedef struct {
    uint32_t transfers;         // SD reads
    uint32_t sectors;           // sectors read
    uint32_t blocking;          // waits: reads made urgent for hi_stream_read
                                // misses, and finds waited for
    uint32_t try_misses;        // hi_stream_try_read calls that returned 0
    uint32_t extents;           // the file's pieces (io/file.h): on the card,
                                // its contiguous runs of clusters
    uint32_t trace;             // FNV-1a over this stream's transfers, in order
} hi_stream_stats_t;

hi_stream_stats_t hi_stream_stats(hi_stream_t *s);

#endif
