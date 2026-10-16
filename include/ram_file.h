#ifndef __RAM_FILE_H
#define __RAM_FILE_H

#include <video.h>
#include <wav64.h>

// A whole file read into RAM, handed out through libdragon's reader
// interfaces. Step 2 of DESIGN.md: the simplest source that exercises the
// readers before any cache exists. Not a design assumption: clips must not be
// assumed to fit in RAM, and step 3 replaces this with streams.
//
// Each call reads the file (any filesystem prefix: rom:/, sdhi:/) and returns
// a reader that owns the copy; the reader's close (called by video_close or
// wav64_close) frees it. Asserts if the file doesn't fit.

video_reader_t hi_ram_file_video_reader(const char *fn);
wav64_reader_t hi_ram_file_wav64_reader(const char *fn);

#endif
