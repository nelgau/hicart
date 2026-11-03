# The clips, from the picture's side

A study, not part of the build, and **a first pass: not the answer.** All
266 source Vines measured at 224x224, the size the cart shows them, with a
line on what's in each by eye and a first rule for how each might be made
25 fps for PAL. The measures and the rule are provisional; we're still
looking for the measures that should decide a clip's treatment, and some
of the rule's guesses are already known wrong (NOTES, 2026-10-24, "the
clips, from the picture's side", and its "Not the answer yet").

- `measure_video.py <sources> <tracks> <encodes> > clips-video.csv`: the
  numbers, one row per clip, and a per-frame track per clip.
- `clips-video.csv`: its output for the 266.
- `descriptions.csv`: a line per clip on what's in it, written by looking
  at six frames of each.
- `strips.py`, `mosaic.py`: six frames of every clip, and sheets of them to
  look at.
- `catalogue.py <clips-video.csv> <descriptions.csv> <strips> <tracks> <out.html>`:
  the catalogue page, every clip with its frames, description, numbers,
  flags and first guess. Not committed: it carries every clip's frames.
