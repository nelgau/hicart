# The region study: Vines at 25 fps for PAL

A study, not part of the build (NOTES, 2026-10-24, "The region study, a
first look"). Alex's console is PAL, at 50 Hz; most Vines were shot at 30
fps, many at uneven rates. These are the scripts behind the first look,
kept so it can be repeated or taken further. Run them in a work folder
of your own (they write `out/` and `look/` there), with `VINES` set to the
folder of the source .mp4s, and for `rife.sh`, `RIFE_DIR` set to an
unpacked `rife-ncnn-vulkan` release (20221029 here; on Linux without a GPU,
Mesa's software Vulkan driver, `mesa-vulkan-drivers`, runs it on the CPU).

- `measure.py out.csv`: every source clip's average frame rate, how
  unevenly its frames are spaced (`dur_jitter`: the spread of the gaps
  between frames over their mean; 0 is a constant rate), and how much its
  picture changes from frame to frame (`motion_*`, from a 96x96 grey copy).
  Its output for the 266 is `clips.csv`.
- `convert.sh <clip> <outdir>`: one clip four ways, each as a 50 fps video
  (a 25 fps frame shown twice, as a 50 Hz TV shows it), 360x360,
  labelled: `today` (the source as a 50 Hz TV shows it unconverted),
  `drop` (to 25 by the nearest frame), `blend` (ffmpeg's `framerate`),
  `motion` (ffmpeg's `minterpolate`, motion-compensated); and a 2x2 grid of
  the four with the clip's sound.
- `rife.sh <clip>`: the same clip to 25 with RIFE v4.6
  (`rife-ncnn-vulkan`, on the CPU through Mesa's software Vulkan driver,
  lavapipe), and ffmpeg's interpolation beside it. For constant-rate
  sources only: RIFE spaces its output evenly over the input's frames.
- `speed.py <clip>`: how evenly each version moves on a 50 Hz screen: for
  each new picture, the optical flow from the one before, over the
  vblanks between them. A crude measure, read with the videos.
