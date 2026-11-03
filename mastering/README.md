# Mastering

Alex's Vines conformed to the cart's formats: for each clip, a master per
region (PAL 25 fps, NTSC 30), picture and sound, by the decisions in
`treatments.yaml`, here, and when each source's frames were captured,
`timing.yaml`, here too. The story, and the reasons, are in DESIGN.md,
"Mastering: the story".

    cd mastering
    uv run master build --card test          # the test card's clips
    uv run master build                      # Alex's, from media/full/vines
    uv run master timing                     # measure the sources' grids into timing.yaml
    uv run master cuts                       # find their cuts, into cuts.yaml
    uv run master review                     # the review page: open the address it prints in Safari
    uv run master review --lan               # ... and a second address, for the phone
                                             # (its modes: Cuts, Treatments, Ratings, Flip)
    uv run pytest                            # the schedule's arithmetic

Everything made goes in `build/` (never committed, safe to delete; NOTES,
"The restructure"): the masters in `build/masters/<card>/<region>/`, what's
only for reviewing them (review copies, schedules, comparison copies) in
`build/review/<card>/`, the networks' weights in `build/models/`. A master
is made again only when its fingerprint changes. RIFE's weights are
downloaded once.

The `ema-vfi-small` method (not in the comparison; set by hand, for a
clip where RIFE tears) needs EMA-VFI's small weights, `ours_small_t.pkl`.
They're fetched from EMA-VFI's Google Drive the first time a clip needs
them (gdown), into `build/models/ema-vfi/`, and their hash is checked. If
Google Drive refuses, get the file from the "model checkpoints" link in
github.com/MCG-NJU/EMA-VFI's README and put it there by hand.
