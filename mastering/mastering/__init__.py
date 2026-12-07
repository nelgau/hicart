"""Mastering: each of Alex's Vines conformed to the cart's formats, a master
per region, picture and sound, by the decisions in treatments.yaml (DESIGN,
"Mastering: the story").

    cli          the command: `master build`, `seed`, `timing`, `cuts`, `review`
    build        one clip, one region: the master, its review copy, its
                 schedule; the fingerprint that says when to make it again
    treatments   the treatment file, and a clip's rule as segments
    timing       timing.yaml: each source's grid, and its frames put in their slots
    cuts         cuts.yaml: where each source's shots change
    seed         first guesses for the treatment file
    source       a source's frames, their times, its colour
    schedule     which source frames make each frame of the master
    methods      the ways of choosing them: pass, nearest, blend, rife-4.25
    interpolate  frames made between two by a network
    rife_4_25    RIFE 4.25's network (MIT, from vs-rife)
    picture      the master's frames, rendered and encoded
    sound        the master's sound: the seam, the level, the fades
    review       the review copy: the master with labels under it
    serve        the review page's server: `master review`; page.html, the page
"""
