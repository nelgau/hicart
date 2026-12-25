# Title layouts: four tried, one chosen

Each layout has a script, a sheet (the seven scenes at 0 ms, as the cart
draws them) and a check sheet (each scene at 0, 3500 and 10500 ms, safe area
outlined, magenta where the framing runs off the scene's set).

    python3 layout_flag.py OUT.png           # the sheet
    python3 layout_flag.py --check OUT.png   # the check sheet, and a line per scene
    python3 edges.py                         # how far each scene can move at all

The scripts sit beside compose.py and use only its functions; `edges.py`
is the one addition (below).

## What decided most of it: the sets are built to their cameras

compose.py's notes say each scene's framing can be its own. In practice
five of the seven can barely move: pan, tilt or dolly them and the cart
draws the scene's background colour where the set stops. `edges.py` finds
those pixels (it watches glb2c's depth buffers while compose.scene()
draws). How far each scene moves before an edge shows, in pixels, at the
worst of seven moments of the drift:

              left  right    up  down   dolly 1.1
    chair        4      4     6     8   2,276 undrawn (pink on pink, but the green ends in a straight line)
    gallery     12     12     8     8   fits
    horse        0      2     0    28   3,517 undrawn
    house       10     10     2     6   5,040 undrawn
    jacket     (backdrop only: moves freely)
    mask        28     28    20    20   fits
    type         0      2     2     4   2,146 undrawn

Moving the camera closer (dolly under 1) mostly fits, and buys a little
more pan and tilt (the gallery opens a small gap at 0.9). So the cameras,
as the files have them, already assume a layout: a logo across the top
(glb2c's LOGO_BOX, rows 16 to 60; by eye, five subjects top out a few rows
under it) and PRESS START at bottom centre. A layout
that keeps the title in the top band is free. One that needs subjects
moved up or sideways needs set built, scene by scene.

Two smaller things found on the way:

- PRESS START belongs at bottom centre in every layout. Its letters are
  white with a one-pixel shadow, and the scenes are darkest there: mean
  brightness under it (0 to 255) is at worst 172 (chair), then 118. At
  bottom left it's 215 (horse, sunlit floor) and 187 (gallery, sheets); at
  bottom right 212 and 190; tucked under a top-left title, 236 (gallery
  wall), where it can't be read.
- glb2c's own marks sit partly outside the title-safe area compose.py
  gives: LOGO_BOX starts at row 16 (safe starts at 24) and PRESS_START_Y
  is 210 to 224 (safe ends at 215). All lettering here is inside it.

## The layouts

### Crown: centred at the top, two lines (`layout_crown.py`)

Size 26, box (63,24) to (261,74); PRESS START centred at row 206.

Works: it is what the scenes were built for, so two need no reframing
and three only a nudge. The symmetrical subjects (umbrella on its plinth, the
hooded head, the mask) stack on one axis with the title above and PRESS
START below.

Struggles: it caps every subject. The overlap always lands in the middle
of BRAINWORMS, under its letters, not past them. On type the right half
of the title lies on the brass (gold on gold) with the sorts directly
beneath it. On house it sits over the roofline and leaves the left of the sky
empty. It's the most static of the four.

Sets: six fit. Type doesn't (see Flag).

### Flag: top-left, left-justified, two lines (`layout_flag.py`)

Size 24, left edge at 34, box (33,24) to (216,72); PRESS START centred at
row 206.

Works: the title keeps nearly its full size in the band every set leaves
quiet, but stops at x=216, so the top-right belongs to the scene. Each
subject is nudged right as far as its set allows, and its top reaches past
the end of the second line, not under the middle of it: the boot at the S,
the peak of the hood, the mask's brow. That reads as placed. It's the best
of the four on the two lopsided scenes: on house the title balances the
house, and on type it sits on dark wood with the brass left alone.

Struggles: chair, horse and house can move right only 4, 2 and 10 pixels,
so there the subject stays near centre and the reach is thinner (the
horse's mane meets the middle of BRAINWORMS). On gallery the title lies
over the patch of window light on the wall, its busiest ground of the
seven. PRESS START, centred, no longer shares an axis with the title.

Sets: six fit. Type needs dolly 1.1 and 16 pixels down to stand clear of
both the title and PRESS START: its sorts are about 118 rows tall and a
two-line title leaves about 133. That runs 1,813 pixels off the table, all
outside the safe area (slivers at the top, left and right edges). The
table needs to be about a tenth bigger, under this layout or the Crown.

### Marquee: one line across the top (`layout_marquee.py`)

Size 17, one line, box (40,25) to (281,43); PRESS START centred at row 206.

Works: the only layout where all seven scenes fit their sets as built.
The title takes 18 rows, not 50, so the cameras come closer: chair, horse,
house and mask are 11 to 14% bigger than their own cameras have them.
Type stands about 19 rows clear of the title with no reframing at all.

Struggles: capitals are 13 pixels tall, against 18 or 19 in the others,
and the line spans 241 of the safe area's 256 pixels, so it reads as a
caption on the scene more than a logo. Its extruded edge is 3 pixels;
over composite I'd expect that to smear, though I haven't seen it on a TV.
Subjects can touch it but not reach into it.

### Brackets: a word in each corner (`layout_brackets.py`)

Size 26. FERKOVIAN (33,24) to (203,49); BRAINWORMS (90,176) to (288,201);
PRESS START centred at row 206, under it.

Works: the most composed of the four where it works. The subject is held
between the two words, its top in one and its foot in the other: chair,
jacket and mask are the best frames in the whole set.

Struggles: BRAINWORMS lands on the floor of every scene, which is where
they're brightest and busiest (sheets, sunlit boards, grass and rock), and
it covers feet: the mask's chin, the rocker. Type sits on the same
diagonal as the two words, so the three read as one run of lettering even
drawn back to dolly 1.2. PRESS START sits under BRAINWORMS but off its
centre, because centre-screen is the only dark place for it.

Sets: only jacket and mask fit. Gallery 51 pixels and house 601 run off
(slivers), horse 2,532 and chair 4,587 (a strip along the bottom), all
outside the safe area; type 11,885, with 443 inside it.

Also tried and dropped: the title at lower left, on the ground. It needs
every subject moved up and right, and runs 11,000 to 24,000 pixels off the
set in six scenes.

## Which I'd choose

Flag. It's the only one that gives the title its size and the scene its
own corner at once, the overlap falls where it looks meant, and it asks
nothing of six sets and one small thing of the seventh. If type's table
can't grow, Marquee is the fallback: nothing to rebuild, at the price of a
smaller title. Brackets is the one to revisit if the floors are ever
extended for another reason, and only if type can be made to work in it.

## On the lettering

- PRESS START's shadow is one pixel, down and right. A full dark outline
  would let it sit on light ground, and then Flag could carry it directly
  under the title as one block, which I tried and liked in five scenes.
- To my eye the extruded edge's reds are close to the horse's wall and
  type's wood, so there the title reads flat: gold with a dark line. A darker far edge
  would hold the depth on those two.
