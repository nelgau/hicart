#ifndef __STREAM_READER_H
#define __STREAM_READER_H

#include <video.h>
#include <wav64.h>

#include "hi_stream.h"

// libdragon's reader interfaces over streams (hi_stream.h): each reader
// opens its own stream and keeps the read position; its close (called by
// video_close or wav64_close) closes the stream and prints its stats.
//
// Names are files on the SD card (a leading "sdhi:/" is accepted). The bytes
// arrive as fast as the loader brings them (hi_loader_poll, called by the
// player), so:
//
// - video: try_read never waits; read (used only while opening, for the
//   header) waits for at most one unit per call, so how long an open blocks
//   is decided here, not in the decoder.
// - wav64: read waits for whatever is missing. Audio must never starve; if
//   the loader keeps up, it never has to wait.

video_reader_t hi_stream_video_reader(const char *name, const hi_stream_parms_t *parms);
wav64_reader_t hi_stream_wav64_reader(const char *name, const hi_stream_parms_t *parms);

#endif
