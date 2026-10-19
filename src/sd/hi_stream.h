#ifndef __HI_STREAM_H
#define __HI_STREAM_H

#include <stdbool.h>
#include <stdint.h>

// Streams: a file on the SD card seen through a small cache, and the loader
// that fills the caches (DESIGN.md, "Stream" and "Loader").
//
// A stream's cache is one run of 4 KB units of the file, going round it, from
// just behind where the reader is to as far ahead as the cache holds: a
// watermark. Transfers extend it forward; room is made by dropping units the
// reader has passed. The read position is where the last read began, so a
// reader may re-read some of what it just read (wav64's VADPCM does); a read
// anywhere else (a seek) starts the run over there, at that read (and a
// transfer under way for the old run is abandoned). Reads are at an offset:
//
//   hi_stream_try_read  copies what's cached from the offset on; 0 means
//                       "not yet". Never touches the card.
//   hi_stream_read      blocks: loads what's missing (at least a minimum),
//                       then copies.
//
// The loader is the only code that talks to the card. It brings units in by
// transfers, one at a time: a card read, then a copy into the stream. Each
// hi_loader_poll() moves the transfer under way along, or starts the next
// one, for the stream with the least runway (playback time cached ahead of
// its read position). A file is a circle: prefetching
// past its end continues from its start, so a decoder that loops finds the
// start already cached when it rewinds.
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

// Open a file on the SD card (a name on the sdhi:/ volume; a leading
// "sdhi:/" is accepted), cached in parms->slots. Asserts if it can't be
// opened, no stream is free, or the slots are missing or misaligned.
hi_stream_t *hi_stream_open(const char *name, const hi_stream_parms_t *parms);
void hi_stream_close(hi_stream_t *s);

uint32_t hi_stream_size(hi_stream_t *s);

// The file's name, without the "sdhi:/" prefix (for logs).
const char *hi_stream_name(hi_stream_t *s);

// How many bytes are cached from the read position on: what a reader there
// can read without waiting (going round the file, like prefetching does).
uint32_t hi_stream_cached_ahead(hi_stream_t *s);

// The read position: where the last read (or seek) began.
uint32_t hi_stream_read_position(hi_stream_t *s);

// Move the read position to offset without reading anything, as a read
// there would: if it's outside the run, the run starts over there (a
// transfer under way for the old run is abandoned), so what the loader
// brings next is the data from offset on. Never touches the card.
void hi_stream_seek(hi_stream_t *s, uint32_t offset);

// Copy up to len bytes at offset from the cache. Returns the number of bytes
// copied: everything cached contiguously from offset, 0 if the unit at
// offset isn't cached yet (or offset is at the end). Never blocks.
int hi_stream_try_read(hi_stream_t *s, uint32_t offset, void *dst, int len);

// Copy len bytes at offset (fewer at the end of the file), loading what's
// missing first. Returns the number of bytes copied.
int hi_stream_read(hi_stream_t *s, uint32_t offset, void *dst, int len);

// One step of the loader, never waiting: if a transfer is under way, move it
// along (once the card has read the data, start copying it into the stream;
// once that's done, the stream has it); otherwise start one, for the stream
// with the least runway. Returns true if it did either. Safe to call any
// number of times, anywhere: it's how the loader moves forward.
bool hi_loader_poll(void);

// Is a transfer under way?
bool hi_loader_busy(void);

// Wait for the transfer under way, if any, to finish (both parts). Blocking
// reads, opening a stream (FatFs reads the card) and closing its stream do
// this first.
void hi_loader_finish(void);

typedef struct {
    uint32_t transfers;         // SD reads
    uint32_t sectors;           // sectors read
    uint32_t blocking;          // transfers done for hi_stream_read misses
    uint32_t try_misses;        // hi_stream_try_read calls that returned 0
    uint32_t extents;           // contiguous runs of the file on the card
    uint32_t trace;             // FNV-1a over this stream's transfers, in order
} hi_stream_stats_t;

hi_stream_stats_t hi_stream_stats(hi_stream_t *s);

// The loader's own cost, split by outcome: polls that did something (started
// a transfer, or moved one along) and polls that found nothing to do
// (including waiting on the card). Transfers whose units were thrown away:
// dropped, they found no room when they arrived (the reader went back inside
// the run while they were under way); abandoned, their stream's run started
// over while they were under way (the reader seeked outside it).
typedef struct {
    uint32_t loaded, idle;              // polls
    uint64_t loaded_ticks, idle_ticks;  // time in them (TICKS_READ)
    uint32_t dropped;
    uint32_t abandoned;
} hi_loader_stats_t;

hi_loader_stats_t hi_loader_stats(void);

#endif
