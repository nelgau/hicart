#ifndef __STREAM_READER_H
#define __STREAM_READER_H

#include <video.h>
#include <wav64.h>

#include "sd/hi_stream.h"

// libdragon's reader interfaces over streams (hi_stream.h). A reader reads
// one open stream and keeps its own read position; when that moves (a
// rewind, a seek), the stream moves with it, so the loader starts bringing
// the bytes there at once. The stream belongs to whoever opened it, who
// closes it after the reader is done. The reader's close (called by
// video_close or wav64_close) prints the stream's stats.
//
// The bytes arrive as fast as the loader brings them (hi_loader_poll, called
// by the player), so:
//
// - video: try_read never waits; read (used only while opening, for the
//   header) waits for at most one unit per call, so how long an open blocks
//   is decided here, not in the decoder.
// - wav64: read waits for whatever is missing. Audio must never starve; if
//   the loader keeps up, it never has to wait.

video_reader_t hi_stream_video_reader(hi_stream_t *s);
wav64_reader_t hi_stream_wav64_reader(hi_stream_t *s);

#endif
