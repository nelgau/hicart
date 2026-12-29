# The title: its scenes, and what draws them

The title screen's 3D: the scenes in `art/scenes/`, how they become what
the cart draws (`software/player/scripts/title/glb2scene.py`), and what
draws them (`software/player/src/title/`). The screen around it (the fades, START, the way into
the Vines) is the player's, in VINES.md ("The front door").

Begun 2026-12-25, as the scenes were finished and the work turned back to
code: making it one experience, clear enough to read, and ready to go into
the player.

## Rules the design must hold to

1. **No scene names in the code** (Nelson, 2026-12-25). Nothing in the
   converter or the renderer asks which scene it is. When a scene needs
   something special, it becomes a behavior (below): named, described
   here, asked for by the scene in its own data, and usable by any scene.
   We have only so much room for mess; a behavior gives each piece of it
   a name and a place, so it can be counted.
2. **A scene is complete in itself** (Nelson, 2026-12-25). Everything it
   draws is in its own `.glb`: no built-in objects, and no parts brought
   in from elsewhere when it's built. What a scene needs that it doesn't
   have, we ask its maker for.
3. **Each behavior stands alone.** Its own few numbers, and its own small
   piece of code; adding one doesn't change the others. (Today's mover is
   one struct with every motion's fields, most of them 0: "What's there
   today".)
4. **A scene frees everything it took** (VINES, rule 5). Opening a scene
   allocates; closing it gives all of it back, so the title can open and
   close scenes forever, and the player can have the memory after.
5. **Scenes are read the way the player reads** (Nelson, 2026-12-25). The
   loader takes the shape of the player's card reads (VINES, "Async
   opens"): a read of a file, at an offset, into memory, told once when
   it's done, cancellable. From ROM first; the SD card can take its place
   behind the same door, with nothing above it changing.
6. **Measuring stays outside drawing.** The cost experiments and their
   switches have their own program; what draws the title only draws it.
7. **Changes are proven** (CLAUDE.md): the same frames before and after,
   by the frame comparison (`FREEZE_MS`), unless the change is meant to
   be seen.

## The behaviors

The list of everything that moves, and so the measure of the mess (rule
1). A behavior is turned on node by node, by the node itself being marked
with it, in its own frame; never by which scene it's in (Nelson,
2026-12-25). A behavior made for one scene's need is still a behavior
any node could be marked with.

The pattern: a node names its behavior and gives its numbers, in its
data; the code keeps one table of behaviors, each a name, the numbers it
reads, and how it poses a node at a moment. Adding a behavior is adding
an entry; the renderer only asks each marked node for its pose.

| Behavior | What it does | Used by (2026-12-25) |
|---|---|---|
| rocks | turns back and forth about its X axis | jacket, mask, chair, horse, house, type |
| rolls | while rocking, rolls along its Z axis, as a curve on the floor | horse |
| slides | moves along its X axis and starts again (steps) | house |
| waves | a wave through its cloth, along X, growing downward | house |
| lit folds | the wave's folds catch the light | house |
| spins | turns round its Z axis, without stopping | gallery (its umbrella) |

Planned, not built: the stick's pull on things that hang (NOTES, "an
idea for later: the stick moves the scenes"), and movers carried by
movers, which it needs.

**Open: what the stick needs** (2026-12-25). Every behavior today is a
clock: its pose is worked out from the time alone, so it's exact, the
same every time, and `FREEZE_MS` can stop it for the frame comparison. A
behavior the stick pushes would be the first with a memory: a pendulum
pushed keeps swinging, its pose from its last pose and the push. That's
state kept from frame to frame, and tested by a recorded stick rather
than a time. Clocks and these side by side is the one decision waiting;
what swings, and how hard, is detail for then.

**Open: trying a behavior** (Nelson, 2026-12-25). How we try one on a
node before its maker has marked it is for the first time we want to.
What we keep, the scene's maker applies for good.

## The plan

In order. Each step is talked through here first, then built, proven, and
merged on Nelson's word.

1. **The umbrella becomes part of its scene** (below). Done 2026-12-25.
2. **A scene is a file** in the ROM's filesystem, loaded when it's shown
   and freed after: offsets in the file, made pointers once it's loaded
   (below). Done 2026-12-25.
   Proven by a scene loaded from its file drawing the same frame as the
   same scene compiled in. Measured 2026-12-25: the seven scenes are 40 to
   186 KB each, 830 KB together; loaded one at a time, the title holds at
   most one.
3. **Choosing which scenes a build carries:** one or two while working on
   something, so the cart flashes quickly (about 45 s a megabyte to
   write); all of them for Alex (below). Done 2026-12-25.
4. **The dissolve between scenes,** inside the title (below). Into and out of the
   Vines stays a fade through black (VINES, "Step 2: the fades"), so each
   side unloads before the other loads. One way, to try: the last frame
   of the old scene kept as a still, the new scene loaded while it shows,
   then the still blended away over the new one. One frame's memory
   (about 150 KB), not two scenes'. Done 2026-12-25, and seen on the cart;
   but the old scene freezes as it goes, so next is step 4b (below): the
   old scene stays live, the new one comes to life. Done 2026-12-26, and
   seen on the cart, the new scene easing into motion.
4c. **How each scene starts and ends** (below): marked per scene, and the
   order of scenes chosen so every change works. Built 2026-12-26, to see
   on the cart.
5. **Cleaning up,** step by step, each proven (below): the proof tool in
   the repo, measuring moved out (rule 6), the behaviors split apart
   (rule 3), and the smaller things.
6. **Into the player,** through a small door: open a scene, draw a frame,
   close it.

## Step 1: the umbrella (2026-12-25; built)

**Why.** It's the one thing the title draws that no scene contains. Its
shape is made in code (`umbrella.c`), the scene only marks where it goes
(a node named `umbrella`, or `no_umbrella` when there's none), and the
renderer has its own code for it. It's also the drift's center in the
gallery. After this step, nothing is built in (rule 2).

**What it has that a scene's objects don't:**

- *It's lit live.* The rest of a scene has its light baked into its
  colors. The umbrella carries normals, and the RSP lights it each frame
  from a light fixed in the world (above, in front, to the right), so as
  it spins each panel brightens towards the light and darkens away from
  it. Only the dark lines at its ribs are baked.
- *It spins,* once every 2 seconds, about its own axis.
- *The camera drifts round it,* in the gallery. Every other scene has a
  `focus` for that already.

**What changes.**

- *Lit meshes:* a mesh can carry normals and be lit by the scene's light.
  The light is the scene's (rule 2), not `render.h`'s. The code doesn't
  care which mesh it is (rule 1), but REQUIREMENTS.md offers it only for
  the umbrella, for now (Nelson, 2026-12-25): everything else keeps its
  light baked, so a maker reaches for it only when we ask. How a scene
  marks its lit mesh and says what its light is gets written there first.
- *Spins,* a behavior (above).
- *The drift's center* is the scene's `focus` (or the world's origin);
  the umbrella's node stops meaning anything.

**Proving it.** A test, not a scene: gallery 006b with today's umbrella
added to it as an ordinary object, lit and spinning, written out by us
from `umbrella.c`'s own shape, colors and normals. It must draw the same
frame as gallery 006b with the built-in umbrella (or differ only where we
can say why: the built-in one is in millimeters, scaled).

**Then the gallery's Claude.** A package: the umbrella as a `.glb`
(exactly the shape the cart draws), REQUIREMENTS' new lines (lit, spins,
the light), and the ask: put it at your umbrella's place, and add a
`focus` at its center. Its scene comes back as gallery 006c.

**Then deleting.** `umbrella.c`, `umbrella_t3d.c`, the scene's `umbrella`
and `no_umbrella`, the renderer's umbrella code, and the converter's copy
of the umbrella for its preview (the preview draws lit meshes instead).

**How it went.** Built in a day, each step its own commit, each proven:
the umbrella written out of `umbrella.c` (every vertex checked); the
converter and the renderer taught lit meshes, the scene's light and
spins (every scene converting to the same C, four drawing the same
pictures); the test, whose umbrella matched the built-in one but for
rounding at the ribs (the built-in packed its corners before its 1.1
scale, the object after), and the same light, to 0.06 of a level. The
gallery's Claude made it 006c's own, with the cool cloth Nelson chose;
its umbrella matched our test's pixel for pixel, and Nelson saw it right
on the cart. Then the built-in was deleted, the four scenes drawing the
same pictures before and after.

A node named `umbrella` is refused now, with a message saying why: the
older gallery attempts (001 to 006b) have one, and would otherwise draw
without their umbrella, silently. They're history, and stay as they
were. The title's default scene is gallery 006c. The cost bench, which
measures gallery 001 among its real scenes, renames that node to focus
when it copies the scene in, so it's measured without the umbrella.

## Step 2: a scene is a file (2026-12-25; built)

**Why.** A scene is C today, compiled in: one per build, and all of it in
RAM for as long as the program runs (libdragon loads the whole program).
Seven scenes compiled in would be 830 KB of RAM held forever, beside the
player's memory (VINES, "Memory budget"). As files, the title holds one at
a time (186 KB at most today), and gives it back when it's done (rule 4).

**The file.** `glb2scene.py` writes the scene as a file as well as C, from the
same reading of the `.glb`: a small header, then the scene's arrays
(positions, colors, indices, normals, texels, palettes), each aligned for
the RDP, in the cart's byte order. Where the C has pointers, the file has
offsets from its start. Loaded, the arrays are used where they lie: one
block of memory for the whole scene, nothing copied, and turning offsets
into pointers is one pass over the scene's few structs.

The header is read field by field, into the same `scene_t` the C fills,
not laid over it: the file doesn't depend on how the compiler lays out a
struct, so changing `scene.h` can't silently misread a file. The file
starts with a magic word and a version, checked on loading.

**Reading it: the player's door.** A read is the player's shape (rule 5;
VINES, "Async opens"): find a file by its name, then read part of it into
memory; each submitted with a key, cancellable, and told once, when it's
done, inside a poll. The title asks only through that door. Behind it,
first, the ROM: the filesystem gives a file's place (`dfs_rom_addr`), and
the PI copies it in the background (`dma_read_async`). Later, if a scene
moves to the card, the player's `card_file` stands behind the same door,
and nothing above it changes. The card's reads have rules the ROM's don't
(a sector's start, one piece of the file at a time), so the door's reads
follow the card's rules from the start, and the ROM just meets them.

**Open and close.** `scene_open(name)` finds and reads the file, makes its
offsets pointers, and hands back the `scene_t`; `scene_close` frees all of
it. The renderer's `render_open` and `render_close` stay as they are,
taking a `scene_t` wherever it came from. To begin with, the title waits
for the read (submits it, and polls until it's done): a scene loads while
nothing moves, before the first frame. Loading while the old scene still
shows is the dissolve's step (4).

**Proving it.** One scene, built both ways in one ROM, compiled in and from
its file:

- the two `scene_t`s are the same, field by field, and every array byte for
  byte (a test that compares them, on the console);
- the title draws the same frames from either, frozen, in ares;
- open, close and open again leave the heap as it was: the same free
  memory, and the same largest free block (VINES, rule 5's check).

**Decided** (Nelson, 2026-12-25, on reading it):

- *The door lives in `software/title` until the merge,* shaped like
  `card_file` (its operations, keys and states), backed by the ROM. At
  the merge, it and the player's I/O come together; that they can is why
  its shape matches now.
- *The title polls in its own loop,* for now: once a frame, its loop
  calls the door's poll, which moves reads along and tells whoever's
  waiting. At the merge, the loops stay apart, as the player's screens
  are (each its own loop, one at a time); what's shared is the I/O: the
  title's loop calls the same `io_poll()` the Vines' loop does. The rule,
  for any screen: whatever loop is running calls the poll each time
  round, so reads in flight keep moving.
- *Compiled-in scenes go,* once a scene from its file is proven the same:
  one way in, the way the cart will use. The cost bench moves its test
  scenes into the filesystem too.

**How it went.** Built the same day, in three commits, each proven:

1. `glb2scene.py` writes the file (HISC, version 1). A separate reader
   compared every field and array value of all 24 scenes' files against
   their C, and caught three bytes broken on purpose.
2. The door (`rom_file`), `scene_open` and `scene_close`, with a check
   built in: on the console, in ares for all seven scenes and on the cart
   (Nelson) for gallery 006c, the scene from its file was the same as the
   compiled-in one, field by field and byte by byte, and the heap the same
   after opening and closing it twice; frozen, each drew the same
   picture.
3. The compiled-in path removed: the C writer, its compile rules, the
   check. Every scene's file byte for byte as before; the same pictures.

Learned on the way: a change to `CFLAGS_EXTRA` alone doesn't make the
title build again; a proof built with flags is built from clean.

## Step 3: the scenes a build carries (2026-12-25; built)

**What.** `make title` carries Alex's seven (`SCENES=cart`, the default:
what's built is what ships, unless we say otherwise, Nelson); `SCENE=
house/003b` one, while working on it (the cost bench builds this way);
`SCENES="house/003b horse/002b"` a few, in their order. Each scene's file goes into the
ROM's filesystem, with `scenes.list`, their names in order, which the
title reads through the door. The ROM is named for what it carries:
`title-house-003b.z64`, `title-house-003b-and-more.z64`, `title-cart.z64`.
The title shows the first; C-right closes it all the way and opens the
next, so only one is in memory at a time (until the dissolve, which will
need the next loading while the last still shows). For an emulator,
`-DSCENE_STEP_MS=3000` steps on a clock, and after its second round closes
the title and opens it again.

**What stepping found** (Nelson saw the plan; these came up building it):

- *Closing mid-run crashed the RSP.* Nothing had closed a scene while the
  title ran: the RSP and RDP were still drawing the last frames from what
  was freed. `render_close` now waits for them first (`rspq_wait`).
- *Two lazy allocations, inside the title's memory* (VINES, rule 5): the
  depth buffer, made the first time it's asked for (the first frame), and
  newlib's buffers for printing a float, made the first time one's
  printed (the first frame-rate report), 200 bytes, kept for good. Left
  inside the title, the small block split the freed memory: closed, the
  title left 1.2 MB of the heap in pieces. Both are made at boot now, in
  `main.c`, beside the display.

**Proven**, in ares, all seven stepping on a clock: each round of the heap
the same as the round before (used, free, fragmented); closed, the heap
the same as before the title opened; reached by stepping, each scene
draws the same picture as alone, pixel for pixel (frozen, matched shot by
shot). The default build, a list, and the cost bench's build all build.

## Step 4: the dissolve between scenes (2026-12-25; built, seen on the cart)

**What.** Every so often the title changes scene, through a dissolve: the
old scene's last picture fades away over the next one, alive. Into and out
of the Vines stays a fade through black (VINES, "Step 2: the fades").

**The time constants,** to be tuned by watching on the bench (Nelson:
"I have to see it to get a sense of these"), each one number in `title.c`:

- *A scene stays 15 seconds* (Nelson: 15, "20 tops"): long enough for a
  scene to show its motion, short enough that Alex finds out they change.
  He'll likely find out first by booting it again and seeing another.
- *The dissolve takes 1.5 seconds:* slower than the title's 0.6 s fades
  (a whole world changing should feel gentle, not a cut), quick enough
  not to drag.
- *C-right* starts the dissolve too, so it can be seen without waiting.
- *The order* is the list's, for now; random comes with the seed
  ("Later").

**First, the renderer's two jobs, apart** (Nelson: it was confusing that
the renderer closes, and doesn't own the dissolve). Today `render_open` and
`render_close` do two things under one name: set up the renderer itself
(Tiny3D, the viewports, the matrices) and prepare one scene (its draw
lists). So stepping to the next scene shuts the whole renderer down and
starts it again, Tiny3D too, only to change what it draws. Split:

- `render_open` and `render_close`, once, for the title's whole life:
  Tiny3D, the viewports, the matrices, and the still (below). A renderer
  lives as long as the title; scenes come and go through it.
- `render_load(scene)` and `render_unload()`, for each scene: its draw
  lists, built and freed.
- The dissolve is drawing, so it's the renderer's: `render_still()` takes
  a still of the scene showing now, and drawing a frame takes how much of
  the still lies over the scene. The title decides only when (the timer,
  C-right) and which scene comes next.

A refactor first, proven unchanged before the dissolve is built on it: the
same pictures, and step 3's heap checks.

**Then the dissolve.** One scene in memory at a time stays true (step 3):
the old one is unloaded before the next loads, and the still carries the
picture across.

1. *The still.* At the change, the renderer draws the old scene's frame
   once more into its still, a surface the size of the screen (320 by
   240, 16 bits: 150 KB), made at `render_open` and freed at
   `render_close`, not at each dissolve. Without the lettering, which the
   title draws over everything.
2. *The old scene goes* (`render_unload`, `scene_close`), its memory all
   given back, while the screen shows the still with the lettering over
   it: a copy, almost free.
3. *The next scene arrives without waiting.* Its read goes to the door,
   and the title's loop calls the door's poll each frame while the still
   shows (the first real use of the door's background reads). Then
   `render_load` builds its draw lists, on the CPU, not in the background.
   How long that takes decides whether it ever needs to be: the log says,
   for each scene, how long reading and building take on the cart. If
   building takes longer than a frame, the still stays up a moment longer;
   it's a still, so nothing stutters. Building in the background is only
   for if the numbers ask for it.
4. *The blend.* The new scene draws live, the still blended over it, from
   covering it entirely to nothing, over the 1.5 seconds. On the cart,
   that blend cost 4.6 ms of the RDP's time a frame (4.1 to 4.8, over 33
   scenes: the cost bench's "both dissolving", 2026-12-24), inside the
   share of a frame set aside for it (a scene has 22 of the 33 ms).

**Proving it.** On the cart: 30 frames a second through a dissolve, the
heap each round the same as the last and, closed, as before opening
(step 3's checks, kept); in ares, a dissolve frozen at its middle, to see
it's a blend of the two.

**Built, 2026-12-25 evening** (while Nelson called his dad), in two
commits: the renderer's two jobs apart, proven unchanged (the same
pictures as before; step 3's heap checks); then the dissolve:
`scene_load_begin` and `scene_load_poll` (a load moved along by the
door's poll, a frame at a time), the renderer's still (`render_take_still`,
`render_still_only`, `render_still_over`), and the title's change of scene
in three phases: showing, loading behind the still, dissolving. In ares:
the heap the same round after round and, closed, as before opening (150
KB more while open: the still); a dissolve held halfway
(`-DDISSOLVE_HOLD=50`) within 2.5 levels of the two scenes' average
(median; 10 at worst: 16-bit color's rounding); the frames between
dissolves the same as before, pixel for pixel. On the cart: still to see.

**On the cart** (Nelson, 2026-12-25 night): it works, and ran a long
time. One thing jars: the old scene freezes the moment its still is
taken, and the gallery's umbrella stopping dead mid-spin, its colors
loud, is very visible. For the others it hardly matters (Nelson: the
jacket, the mask, the type, the chair, the horse could stop, slow, or
start late, and no one would know). Slowing the umbrella to a stop would
look wrong too (Nelson). So, next:

## Step 4b: the old scene stays live; the new one comes to life (built; to see on the cart)

**The idea** (Nelson's, 2026-12-25 night): the side of a dissolve that's
live never looks wrong; only the frozen side can. His first thought: mark
the gallery as never the still, so leaving it, it stays live and the next
scene arrives as a still. Building that, though, needs the next scene
built and drawn once while the gallery keeps spinning, and once that's
possible it costs nothing more to do it at every change. So: at every
change, the old scene stays live until it's gone, and the new one arrives
as a still and comes to life when the dissolve ends. Nothing ever
freezes, nothing needs marking, no special case. Every scene starts late,
which is fine for all of them (Nelson).

**A change of scene would be,** the old scene playing as ever throughout:

1. *The file read,* in the background (as now).
2. *The draw lists built a few meshes a frame,* so the live scene never
   stalls (building all at once is 35 to 180 ms on the cart: the umbrella
   would hitch).
3. *The new scene's first frame drawn into the still, a little a frame,*
   inside the frames' spare RDP time: a scene has 22 of the 33 ms; before
   the dissolve begins, the crossfade's 4.6 ms isn't being spent, so about
   10 ms a frame is free (about 20 leaving the gallery, at 13 ms). Two
   ways, to measure:
   - *A strip a frame:* the whole scene drawn each frame, but scissored to
     one band of the still. Each band's depth is whole within its frame,
     so the one depth buffer serves (the live scene clears and fills it
     every frame). The pixels' cost divides by the strips; the triangles'
     doesn't (they're set up again for each strip).
   - *A few meshes a frame:* the meshes' depth has to last from frame to
     frame, so the still needs its own depth buffer, 150 KB more.
4. *Then the dissolve, turned round:* the old scene drawn live, and the
   new scene's still blended in over it, from nothing to covering it all;
   then the old scene goes, and the new one starts moving from that very
   frame, so there's no jump.

Perhaps half a second of preparing that no one sees: the old scene goes
on. The cart's log (frames a second, RDP busy) says whether a frame was
missed.

**What it needs first:**

1. *The cost experiments' copies out of the renderer* (rule 6, the
   cleanup): it builds each scene five times (the room, and its copies
   with no textures, split triangles, textures reloaded, two colors),
   about half its memory and most of its building time. Two scenes in
   memory at once needs them gone; then measure the real peak.
2. *The renderer holding scenes by handle,* so two can be loaded at once
   for a moment.
3. *Building in slices,* then the still in slices, then the dissolve
   turned round.

**Part 1, surveyed** (2026-12-25 night; what's built and what reads it):

- The renderer builds each scene five times: the room, and four copies
  only the experiments draw. *No textures* (`room_plain`), *triangles
  split in four* (`room_split`) and *textures loaded for every batch*
  (`room_reload`) are drawn only by the bench on the cart (L), whose
  questions were answered days ago (the cost model, and NOTES). *Two
  colors* (`room_lerp`, built with `building_lerp`) is drawn only by the
  cost bench's "room in two colors", answered too: blending two colors
  costs nothing.
- The cost bench's model is fitted on "clear only", "room" and "both",
  which need no copy: the scene as it is, its parts switched off or on.
  "Room without depth" needs none either. "Both dissolving" draws a test
  picture of its own over the scene; the real still can stand in for it
  now. `cost/fit.py` reads a run's second-run lines only where they were
  measured, so a run without "room in two colors" still fits.
- So: the four copies go, with `split_meshes` and `building_lerp`; the
  bench's experiments that draw them go (its others stay, until the bench
  moves out of the title, a later part of the cleanup); "both dissolving"
  blends the real still. Proven by the same pictures and step 3's heap
  checks; and the cart's log will say how much smaller and quicker each
  scene's loading is.

**Part 1, built** (2026-12-25 night, before 10): the copies and the code
that built them are gone, 156 lines; the bench's experiments that drew
them too, and "room in two colors" from the cost bench. "Both
dissolving" blends the real still. In ares: the frames the same as
master's, pixel for pixel (gallery, house, horse, jacket, frozen); every
round's heap the same as the last, and closed, as before the title
opened. Building a scene's lists: 10 to 39 ms, from 35 to 190 (the cart
said 35 to 181 before; to see again). The heap with a scene up: the chair
1.3 MB, from 2.5; the house 1.44, from 1.86; the gallery 1.08, from 1.48;
and the freed memory hardly in pieces any more (fragmented 1 to 4 KB,
from 60 to 290). Two scenes at once now fits with room.

**Part 2, built** (2026-12-26 morning): the renderer holds scenes by
handle. Everything it kept for one scene in file-wide variables (the
scene, its units, its two viewports, its texture surfaces, its draw
lists, its movers' matrices and which set of them the next frame writes)
is in a `render_scene_t`, which `render_load` returns and
`render_frame`, `render_take_still` and `render_unload` take. Tiny3D,
the identity matrix and the still stay the renderer's, for the title's
life. The title still loads one scene at a time; nothing drawn changes.
In ares, a hash of the framebuffer itself (frame 120, the clock frozen):
the same as master's for all seven of the cart's scenes. (ares's
pictures of the same ROM vary from run to run by a few levels in about
1 pixel in 150, the "dither noise" of earlier checks: a picture can't
say *the same*, the framebuffer can.) Every round's heap the same as the
last, and closed, as before the title opened. A scene's heap is 2.5 KB
more (the gallery 1,085,808, from 1,083,232): the handle, mostly its 64
texture slots, which were the program's own memory before.

**Part 3, built** (2026-12-26 morning): building in pieces. A pass's draw
list is a list of blocks (pieces), run in order; a builder makes them,
one mesh a piece. Only a pass's first piece sets up what the pass needs
(the identity, the background's modes) and only its last puts it back;
each between starts where the one before left off (palettes on or off). Proven first built all at once: the framebuffer the
same as master's for all seven scenes, with one piece a pass and with
every mesh its own piece. Then the title: at a change, the old scene
goes on while the next is read, then built 8 ms of the CPU's time a
frame, after each frame is handed over (the CPU waits 28 ms or more of
every frame for the screen): pieces until the 8 ms is spent. Once built, the still of the old scene, and
the dissolve as before: the old scene freezes only through the dissolve
now, not while the next loads. The slowest single mesh, on the cart:
the horse's, 8.5 to 8.8 ms (ares said 6.4: its totals match the cart's,
its single meshes not quite); every other under 4.5. So whole meshes are
fine-grained enough, and no frame builds for much more than 17 ms. On
the cart, no frame missed, the RDP as busy as before. Most scenes are
built in 2 to 4 frames, the house in 7.

*Why one mesh a piece:* first built as many meshes a piece as fit in
the budget, a scene came in a few more or fewer pieces as its frames ran
faster or slower, and its memory with them: on the cart, round 2 used
2 KB less than round 1. A piece of one mesh, always, and the budget
deciding only how many are built in a frame, makes the same blocks in
the same order whatever the timing (Nelson: "we shouldn't build
different things because of timing"). The cost: a block run per mesh
when the scene is drawn, and about 11 KB more for the gallery (a block's
own overhead, per mesh). At first each piece set up and put back on its
own, so any could follow any other: the cart's RDP was up to 2 ms a frame
busier (the mask 68% to 74%, the type 52% to 59%), the identity pushed
for every mesh, palettes off and on again between them. With the setup
shared by a pass's pieces, one frame's RDP commands are master's, word
for word but for addresses (ares, the gallery and the type, as far as
the log reached: a whole frame's log is slower than rspq's watchdog
allows).

*The heap, with two scenes taking turns in it:* round after round it
holds the same, used and free, but where the gaps fall shifts (in ares,
fragmented 130 to 400 KB, wandering, not growing; free 2.69 MB, so the
largest stretch is over 2.2 MB, and a scene needs at most about 700 KB
of its own). The same seven scenes come round in the same order, so the
gaps are reused, not piling up (Nelson). The round check compares used
and free, and logs the fragmentation; closing still gives back
everything to the byte. If the gaps ever matter, each scene could have
its memory in one block of its own; not needed.

**Part 4, measured** (2026-12-26, late morning): two ways to draw the
next scene's first frame into the still a little each frame, tried on the
cart by an experiment ROM (since gone; in git, d9daafc and 83d80d9) that
drew a second copy of each scene into the still while it played, each
way at four sizes, and logged the RDP's time. What drawing the still added
to a frame, in ms, against the scene's own 16.5 to 22.5:

| | 2 a frame | 4 | 8 |
|---|---|---|---|
| *Strips* (all of the scene, cut to a band) | +8.3 to 12.1 | +7.6 to 8.7 | +5.4 to 7.1 |
| *A run of pieces a frame* (own depth buffer) | +8.3 to 10.2 | +4.3 to 5.7 | +2.2 to 2.8 |

A strip costs about 5 ms however thin: every strip sends and sets up the
whole scene's triangles again, and only its pixels are fewer. At 8 strips
the chair fell to 27 frames a second. A run of pieces draws each triangle
once, so the still costs what a frame does (about 20 ms), spread: over 8
frames under 3 ms a frame, every scene at 30 frames a second. So, pieces,
over 8 frames (Nelson), for a quarter of a second no one sees, and a
depth buffer for the still, 150 KB, for the title's life.

**Parts 4 and 5, built** (2026-12-26, midday). A change of scene now:

1. The old scene plays on throughout.
2. The next is read, then built 8 ms of the CPU a frame (part 3).
3. Its first frame is drawn into the still over 8 frames, a run of its
   pieces each (`render_still_part`). A run that starts or ends inside a
   pass sets up, or puts back, what the pass's first or last piece would
   (the identity, the background's modes, palettes as each piece found
   them, recorded per piece).
4. The still dissolves in over the old scene, 1.5 s.
5. The old scene goes, and the next comes to life from the very frame
   the still shows: each scene has its own clock (the title's, less an
   offset), so the next waits at its still's moment and goes on from
   there.

Proven in ares: the frozen title the same as master's, all seven scenes;
every scene's still, built over 8 frames while the one before it played
and held at the dissolve's end, the same as that scene drawn whole, to
the byte (every change in the cart's order); the heap holding as much
round after round, and closing as it opened. The same frames the old
scenes used to freeze on now keep moving: the umbrella turns through the
whole change.

*A bug the proof found:* a run of pieces holding only a mover's glass
pushed that mover's matrix before it had been worked out for the frame
(the loop over the movers skipped one with nothing in the run). In ares,
the mask's glass and back face were missing from its still. The
experiment hadn't shown it, since it drew the still over and over until
every matrix held the frozen one. Found by drawing the still's first few
parts over frames and the same pieces in one go: two parts agreed, the
third, only glass on a mover, added nothing over frames. Now every
mover's matrix is worked out on every draw.

## Step 4c: how each scene starts and ends (built; to see on the cart)

Seen on the cart after 4b (Nelson, 2026-12-26): it works, the umbrella
turning through the whole change and each new scene easing into motion;
but scenes differ in what they can bear. Some must be moving as they
dissolve in; some can wait as a still and then ease in, or start at once;
some must keep moving as they dissolve out (the gallery: its umbrella,
both ways); some can ease to a stop, or stop at once; and some, the chair
and the type, move so little that anything does.

At every change one side is the still: two scenes live at once would be
about 40 ms of the RDP's time for the busiest pair, in a 33 ms frame. 4b
made the old scene always the live one and the new one always the still;
4c lets either side be.

- **Two marks a scene,** each a question (Nelson, 2026-12-26; the marks
  say what a scene can bear, not what it does):
  - *start:* must it start live? If not, and it has to wait as a still,
    does it ease in or cut?
  - *end:* must it end live? If not, and it has to stop as a still, does
    it ease out or cut?

  So each is *live*, *ease* or *cut*. The gallery: start live, end live.
  The rest, for now: start ease (the horse perhaps live), end ease; the
  chair and the type move so little that cut would do too. To tune by
  eye over time (the jacket's eyes will move).
- **At each change, the best both allow:**
  1. the leaving scene must stay live: it does, and the entering one is
     the still, waking by its start mark;
  2. the entering scene must start live: it does, and the leaving one is
     the still, stopping by its end mark;
  3. neither must: the entering one is live (the effect Nelson liked,
     the new scene moving from its first frame), the leaving one stops
     by its end mark; never both still, no stillness that isn't needed;
  4. both must: never; the order never puts them together.

  So "ease" on the jacket's start means only that if it ever has to wait
  (after the gallery), it wakes gently; everywhere else it comes in live.
- **Only *live* constrains the order:** a scene that must end live can't
  be followed by one that must start live. With the gallery the only one
  that must end live, the scene after it is one that can wait.
- **The order, found, not hoped for:** the scenes shuffled from the seed,
  then the order built one scene at a time, trying them in the shuffled
  order and backing up from a dead end, so it always finishes and finds
  an order whenever one exists, the last scene's change back to the first
  included. The build checks one exists, and says why if not. Until the
  EEPROM seed, a fixed seed.
- **Where the marks live:** with our other choices about a scene, in the
  file beside its scene.glb that glb2scene already reads (today
  framing.json, holding its tilt), so the scene itself stays as its
  Claude made it. That file holds more than framing now, so it's renamed
  `shot.json` (Nelson): a scene's framing and how it cuts in and out are
  what you'd decide for a shot.
- **In three parts:** (1) the marks, in shot.json, read by glb2scene into
  each scene's file, and the build's check that an order exists; (2) the
  order, found at boot; (3) the change either way round: when the
  entering scene is live, the leaving one eases (or cuts) to a stop and
  its still is drawn while it holds, a run of pieces a frame, as the
  entering one's is now.

**Part 1, built** (2026-12-26, afternoon): framing.json is shot.json (the
same 24 scene files, byte for byte); shot.json can say `"start"` and
`"end"`, each `"live"`, `"ease"` or `"cut"`, missing meaning ease (at
first start live, until Nelson saw that only the gallery must be: a change
makes the entering scene live whenever it can anyway); glb2scene writes them into the two bytes of padding the scene's
record had (the file's version is 2) and says them in its summary; the
title reads them. The cart's marks: the gallery live both ends; the
jacket, the chair and the type easing both ends; the rest the default.
The build checks an order exists before the ROM (scripts/scene_order.py)
and prints it: with the fixed seed, mask, gallery, jacket, horse, chair,
type, house. Every seed from 1 to 2000 finds one (1310 different); two
galleries and the house stop the build, saying why. The title still shows
the scenes in the list's order until part 2.

**Part 2, built** (2026-12-26, afternoon): the order found at boot. The
title reads each scene's start and end alone, from its file's first
sector (a few ms for all seven, behind the logo to come), finds the order
with the build's search (scene_order.c: the same xorshift32 shuffle, the
same backing up; the same order as the Python for seeds 1 to 2000), seed
1, logs it and steps through it: mask, gallery, horse, jacket, chair,
type, house. In that order the round heap check wobbled by 16 to 24 bytes
(alignment slack, shifting with where each round's gaps fall, never
climbing), so a round now holds as much as the one before within 64 bytes
(Nelson); closing still gives back everything to the byte.

**Part 3, built** (2026-12-26, afternoon): a change runs either way round.
A scene's clock can now run, ease in, ease out (slowing evenly from the
title's speed to nothing over a second, the mirror of easing in) or be
held. When the old scene needn't end live (every one but the gallery):

1. the next is read and built while the old plays;
2. the old scene stops by its end mark: eases out, or is held at once;
3. its still is drawn over 8 frames while it holds (drawn live too, the
   same picture);
4. it goes, and the next comes in live under the still, its clock running
   from its first frame, as the still dissolves away.

When the old scene must end live (the gallery), as in 4b: the next's still
is drawn and dissolves in over the live gallery, and the next wakes by its
start mark (eases in, or cuts). Proven in ares, the clock frozen, a dissolve
held at all still: the still is the old scene drawn whole where the old
scene is the still (mask then house, horse then chair), and the next drawn
whole where the old stays live (the gallery then the jacket, the type, the
horse), to the byte; the frozen title the same as master's; the heap
holding as much round after round, and closing as it opened.

**The marks, rethought** (2026-12-26, late afternoon, after the cart):
the jacket, hardly moving, took the life from the moving scene before it,
which slowed to a stop for it. The marks had mixed two things, whether a
scene must be live and how it wakes; and cut had no use in several loops
(Nelson). Now each end of a scene says only whether it wants the life:
*live* (it must), *either* (no opinion, the default), *still* (it would
rather be the still). A change gives the life to the one that must have
it; else to one that doesn't mind over one that would rather not; else,
a tie, to the entering scene. The still always eases. Only *live*
constrains the order. The cart's: the gallery live at both ends; the
jacket, the type and the chair still at both ends; the rest either. (The
file's version is 3.) Proven with held stills for every branch: horse
then jacket, chair then type, mask then house, the gallery then the type.

## Step 5: cleaning up (talked through 2026-12-26; to build)

In this order, each proven unchanged (rule 7), each its own branch:

1. **The proof tool, in the repo.** All of 4b and 4c were proven by a
   hash of the framebuffer itself (ares's pictures vary a little from run
   to run), patched in for the run and taken out again, with scripts kept
   outside the repo. It becomes a build flag (the frame to hash) and a
   script: "the same frames as master?" in one command, for a scene, a
   list, a frozen picture or a held dissolve. First, so the rest is cheap
   to prove. *Built 2026-12-26:* `FRAME_HASH=N` (frame
   N's framebuffer hashed, FNV-1a, in the log) and `SHOW_STILL` (through a
   dissolve, the still alone, and the log naming which scene it is);
   `software/title/scripts/prove-frames.sh [--base REF] SCENE...` (each
   scene frozen, built from REF, master by default, and from this tree,
   in ares: the same or DIFFERENT, exit 1 if any differs) and `--still A
   B` (the held still against the scene it should be, drawn whole). Its
   hashes are the ones the temporary patch gave all day (gallery
   dcd6c3c3, horse 96e98508); it found mask then house's still the mask,
   gallery then jacket's the jacket, both exact; and a sway changed by a
   tenth of a degree, DIFFERENT. Master as the base works once this is
   merged (master before it has no FRAME_HASH).
   *Added 2026-12-27, for the behaviors split:* `--moving`. A frozen
   frame can't show that a swing's timing changed, so the clock can run
   from the frame count instead (`FRAME_CLOCK_MS`, 250 ms a frame: a frame
   is always the same moment) and several frames are hashed
   (`FRAME_HASH_COUNT`, `FRAME_HASH_EVERY`): with `--moving`, 8 frames 40
   apart, 70 seconds of each scene. Deterministic (the branch against
   itself: the same); a swing made 1% wider, DIFFERENT, though one of the
   eight moments was the same, the horse passing through the middle of its
   rock, where a wider swing changes nothing: one frozen frame could have
   landed there. About two minutes a scene, both builds.
2. **Measuring retired (rule 6; done, 2026-12-26).** Not moved out to a
   program of its own, as first planned: retired (Nelson's call). Its
   questions are answered, its numbers live on in glb2scene's `COST_NS`,
   and a program kept beside the title would have to follow every change
   to the renderer, for questions nobody is asking. Gone: the L-button
   bench (bench.c), the cost modes (`RENDER_DISSOLVE` and the other part
   flags, `title_test`'s parts and its finishing each frame), the test
   buttons (R, the tiny corner; Z, the frame cap: the cap is always on
   now), perf.c's bench timers and extra RDP counters, `cost/` (its test
   scenes, the fit and the 2026-12-24 runs) and scripts/cost-bench.sh.
   The five-second health line ("30 frames a second; RDP busy ...")
   stays. Proven: all seven scenes' frames master's, the held still
   exact, the heap holding round to round. **To bring it back:** it's all
   at master 591a85e, the commit before: `git show 591a85e:software/title/src/bench.c`,
   or `git checkout 591a85e -- software/title/cost scripts/cost-bench.sh
   software/title/src/bench.c software/title/src/bench.h`, and then
   `render_frame`'s parts and tiny arguments back, since the bench drew
   through them.
3. **The behaviors split apart (rule 3).** Today a mover is one struct
   with every motion's numbers, most of them 0. Instead (Nelson and
   Claude, 2026-12-26):
   - *A behavior is a kind and its own small record of numbers.* The
     file holds each as its kind, its size and its bytes, so behaviors
     can have as many numbers as they need, different for each.
   - *One function per behavior,* chosen by its kind: adding one is a
     record, a function and a case, touching nothing else. "The mess is
     contained in one function per behavior" (Nelson).
   - *An escape hatch, on purpose:* special cases, like Doom's linedef
     specials, each doing one specific thing. A special case can call the
     shared behaviors and layer its own on top (a swing that the stick
     leans, or pushes to one side; Nelson). Named by what it does, not by
     the scene it's for (rule 1), asked for in the scene's data, and
     counted in the behaviors table: the room for mess, named.
   - *The stick, later:* today every behavior is a pure function of the
     clock. One that answers the stick needs state of its own, updated
     each frame with the stick. The split leaves room for that (a
     behavior may keep state, and be handed the stick); what the state
     and the hand-off are, the first real one decides. The stick
     behaviors Nelson has in mind, to talk through first.
   - The file's version changes; proven by frames, frozen and at a few
     moments, so the motion is shown unchanged.
   - *The shape, decided* (Nelson, 2026-12-26 evening; his reasons:
     simplicity, and the scene file staying consistent with the glb):
     - The scene file looks like the glb. Each node keeps a list of what
       it does (the towel: wave, then swing; the horse: rock), and nodes
       sit inside the nodes they sit inside in the art (the eyes inside
       the head), so a mesh moves with everything above it.
     - For now the scenes keep their flat extras, and the converter reads
       them into lists. A `behaviors` list in a node's extras, each
       entry a kind and its own numbers, comes when the scenes are
       remade.
     - How it's laid out in bytes, the converter's code and the proofs
       are worked out when it's built, and shown to Nelson then. Names
       for behaviors and how special cases are written come later, with
       the eyes and the stick, by the same rule.
   - *Built in two parts* (2026-12-27). In the seven scenes, one mover sits
     inside another: the mask's gleam, inside the mask. Keeping the tree
     changes how it moves (today it ignores the mask's turn), so the lists
     come first, proven unchanged everywhere, and the tree second, with the
     gleam the one change, for Nelson's eyes.
   - *Part 2a, the lists: built.* Scene file version 4: a mover is its
     frame and up to four behaviors (`SCENE_MAX_BEHAVIORS`), each its
     kind, its numbers' size and its numbers (`scene_behavior_t`, scene.h;
     glb2scene's `BEHAVIORS` gives each kind's numbers and defaults). One
     case per kind in render.c's `behavior_move`, applied outermost first;
     a wave moves its cloth's vertices (`wave_move`), so it can only come
     first. The converter reads a node's `behaviors` list, or the flat
     keys the scenes use today into the same list, in the order the cart
     always applied them: wave, spin, swing or rock, slide. It refuses an
     unknown kind or number, a missing one, a wave not first, and both
     forms at once, each saying why. What the scenes use: the house's
     cloths wave then swing; the horse rocks; the sea slides; the umbrella
     spins; the rest swing. Proven: all seven scenes master's at all eight
     moments (`prove-frames.sh --moving`); the house, the horse and the
     gallery rewritten as lists give the same file, byte for byte, as flat;
     held stills exact (gallery then jacket, horse then chair); the heap
     holding round to round (+0).
   - *US spelling* (Nelson, 2026-12-27: US spelling everywhere, especially
     in code). The new list format was renamed before anything used it:
     the extras key is `behaviors`, a wave's and a slide's distance is
     `meters`, and the code says `scene_behavior_t` and `behavior_move`. A
     list written with `meters` is refused, naming the right word. The
     scenes' flat keys (`wave_meters` and so on) stay as they are in the
     glbs, read as before. The rest of the project's British spellings
     (color, meters, behavior in these notes) go in one rename pass
     later, proven by the same bytes; new work is in US spelling. Proven:
     the converter writes the same scene files (house, horse, gallery,
     mask), and all seven scenes draw master's frames.
   - *Part 2b, the tree: built.* Scene file version 5: a mover keeps the
     mover it sits inside in the glb (`parent`, earlier in the list) and its
     frame in that one's (`local`). Drawn, its matrix is its parent's as it
     is this frame, then its frame within it, then what it does; a mover
     with no moving parent takes exactly the old path (its world frame). The
     converter adds a mover's moving ancestors to the list before it. The
     preview composes the same way. Proven: six scenes master's at all eight
     moments; the mask, the one scene with a mover inside another (its gleam
     inside the mask), different at seven of the eight, the same at the one
     where the mask's own turn passes through zero, so the only change is
     the gleam taking the mask's turn, as its maker asked (mask/002b,
     MESSAGE.md). Side by side in the preview, then on the cart (Nelson,
     2026-12-27: "it works perfectly"). Next: the eyes.
   - *Documented for the scenes' makers* (2026-12-27): REQUIREMENTS.md
     describes motion as the `behaviors` list, a table of the kinds and
     their numbers, and an example; scenes made before then keep their flat
     keys, still read. *Converted the same day* (Nelson: not to leave
     things in a weird state): the seven scenes' scripts and glbs write
     `behaviors`. Five scripts (house, mask, chair, type, jacket)
     regenerate their glbs exactly, so they were rerun; the gallery's and
     the horse's bake differently from run to run, so their glbs' extras
     were rewritten directly, and their scripts checked to write the same.
     Proven: every glb's meshes and textures the same bytes, only the
     moving nodes' extras changed; every scene file the same, byte for
     byte. *Still to do:* the converter keeps reading flat keys, because
     the scenes not in the cart (the 001s, the 002as, the escalators, and
     so on) still use them; when those are cleared out of the repo
     (Nelson's cleanup, after step 6), the flat reading goes too.
   - *The eyes: a behavior, not a special case* (2026-12-27). Looking
     around is general (any scene with eyes, or a head), so it's a kind,
     `look`: from the clock alone, a place to look each slot of `seconds`,
     mixed from the slot and a `seed`, eased towards exponentially (the
     pure form of the first viewer's 35% of what's left each frame), so
     it's the same every run and proven like the others. The jacket's eyes
     look 11 degrees across and 9 up; his head, with the same seed, 4 and
     3, slower (`ease` 0.25): his head turns after his eyes, as in the
     viewer Nelson liked (jacket/002c, NOTE.md). Added in jacket.py, which
     regenerates the glb exactly apart from those extras. The stick comes
     later, as the special case: following it, then holding the look 3 s
     after it lets go. Proven: the six other scenes master's; in ares, the
     jacket frozen in four slots, his eyes in four places, together.

   **Then the eyes, before the player goes in** (Nelson, 2026-12-26): of
   the special cases, only one comes before step 6, the jacket's eyes,
   the first use of the escape hatch, built on the split. It needs one
   movement riding on another: the eyes sit under the `head` node, and
   today a mesh gets only its innermost mover, so they won't follow the
   head (NOTES, 2026-12-24 evening; the jacket's Claude flagged it too).
   The other special cases, and the stick's behaviors, come after the
   player is in. Easy to lose between the split and step 6, which is why
   it's written here.
4. **The smaller things:**
   - `render_t3d.c` becomes `render.c`: Tiny3D is the only renderer now
     (Nelson). *Done, 2026-12-26.* Not the same ROM bytes, since the asserts
     and the crash symbol table carry the file's name; built with the old
     name mapped in (`-fmacro-prefix-map=src/render.c=src/render_t3d.c`),
     the program's whole image is master's, byte for byte.
   - The button for the next scene: C-right today; A, perhaps (Nelson),
     decided with the player, so the two agree on what A means.
   - Towards step 6: the title's loop moves out of `main.c` into the
     title, shaped as the player runs it (`title_play`, with its own
     loop).
   - A walk through the title's code together, for anything else
     (Nelson).

## Step 6: into the player (talked through 2026-12-27; to build)

The player is a row of screens (`software/player`, `src/core/main.c`): the
logo once, then the title, and from it the Vines or the egg, and the
title again; each runs until it's done and returns, on black, and none
knows what came before or after it. Step 6 replaces the player's
`screens/title.c`, today the drawn Home Invaders picture, with this
title. The player's core doesn't change: `main.c` still calls
`title_play()` and gets back START or the egg.

Decided (Nelson, 2026-12-27):

- **Each screen owns its display.** Each opens the display it needs as it
  starts, on black, and closes it as it ends, after its fade: the title
  at 16 bits (what it's built and measured for; 32 would about double its
  drawing), the logo, the Vines and the egg at 32, as now. So no screen
  depends on another having put things back, and `boot_display` stops
  opening one for all of them. The framebuffers come and go with each
  screen, so the heap is proven to come back the same, round after round.
- **The title and the Vines meet through black,** a fade, never a
  dissolve; dissolves are only between scenes inside the title.
- **START alone starts,** as the title says (Nelson, 2026-12-28, after
  seeing it on the cart; A was going to do the same, but one button is
  the promise PRESS START makes). Skipping a scene (C-right) is for
  working on the title only.
- **One program ships: the player.** The title program stays as a tool
  while it's useful (the frame proofs run it in ares; a one-scene build
  flashes in seconds); once the player can do its jobs (a development
  build straight to the title, with chosen scenes), it can go.
- **Readable, as the player is** (Nelson: it took a long time to get the
  player's code that clear, and he wants to be able to read it): the new
  title screen reads like the player's other screens, the 3D behind a few
  calls named for what they do; each part a small change he can read.

In parts, each proven and merged on Nelson's word:

1. **The door.** `title_frame(screen)` draws into the framebuffer it's
   handed, instead of fetching one; `title_skip()` changes the scene now,
   so the title no longer reads the joypad (the title program calls it on
   C-right; the player never does). Proven: the same frames.
   *Built 2026-12-27:* the title program's `main.c` now fetches the
   framebuffer (waiting for it, in `perf`'s wait) and reads C-right.
   The cart's seven scenes made the same frames as master's, held still;
   the horse and the jacket the same at all eight moving moments.
2. **Each screen owns its display,** in the player, with the old title
   still in place, so one thing changes at a time. Proven: the same
   pictures, and the heap the same over rounds.
   *Built 2026-12-27:* first it ran the Vines out of memory, from blocks
   libdragon and newlib keep after first use; those are given back now,
   and the front door test checks that nothing a screen makes outlives
   it (NOTES, "What the screens left behind"). The heap is the same to
   the byte every time the title comes up; the Vines' frame hash the
   same. The cart's screens, by Nelson's eyes.
3. **The player builds the title in:** its sources, Tiny3D (started when
   the title opens, stopped when it closes, so it's never beside the video
   decoder), and the cart's scenes in its filesystem.
   *Built 2026-12-28:* the title's code compiles from `software/title/src/`
   in the player's build, with the player's flags plus C23 and Tiny3D's
   headers, which only its files get; Tiny3D is linked only into ROMs that
   show the title. The cart's scenes are one list both Makefiles read
   (`software/title/scenes.mk`), packed into a filesystem of the title's
   own (`build/title.dfs`, 862 KB for the seven). Only a new test ROM
   links it yet (`tests/title_in_player.c`, in the full checks): the title
   opened on its 16-bit display, run through two rounds of its scenes'
   changes, closed, giving back everything it made, Tiny3D's memory
   included; the heap the same before and after (771,144 bytes). Every
   other ROM, the cart's included, byte for byte as before.
4. **The new title screen:** 16 bits, fading in and out through black,
   START into the Vines, L and R to the egg, the music.
   *Built 2026-12-28.* Nelson left the factoring to Claude for now, to
   explore together once step 6 is done ("I'm not sure I fully understand
   the responsibilities of each part yet"). As built: the 3D title
   (`software/title/src/title.c`) draws the title, its scenes, changes,
   lettering and PRESS START's blink, and knows nothing of the player; the
   player's title screen (`screens/title.c`, the same shape as before)
   opens a display of its own (16 bits, three framebuffers, the 30 or 25
   limit, the depth buffer; the next screen's `display_init` lifts the
   limit), starts the music, reads the joypad and fades, asking the title
   for each frame: `title_frame(screen, alpha)`, the alpha the player's
   `fade_cover`, which the title program borrows. The title still shows
   each frame itself, since it goes on building the next scene while the
   RDP draws it. `title_press_start_steady()` keeps PRESS START lit once a
   choice is made. The refactor proven first: the title program's frames
   the same as master's, all seven scenes frozen, the horse and the jacket
   at eight moving moments. The cart's scenes are in every ROM's
   filesystem (`hicart.dfs`, 939 KB), and the Home Invaders sprites out
   (the drawing stays in `art/` for now). The front door test passes with
   it: five trips, the heap the same to the byte each time the title came
   up (186,480 bytes used, 78 KB less, without the old pictures), nothing
   left behind. The flip test's held bytes rose 96: libdragon's ROM
   filesystem keeps a lookup table from boot, 16 bytes a file, and there
   are six more. On the cart (Nelson, 2026-12-28): "everything appears to
   be working"; A taken out after.
5. **Memory, proven:** title, Vines, title, egg, many rounds, the heap
   holding (the player's own heap line, each time the title comes up).
6. **The title project, dismantled** (Nelson, 2026-12-28: "we're not
   done until we've dismantled the title project"). Until now the player
   builds the title's code from `software/title/`, where it is: where
   the files sit matters less than the build, and the Makefiles say
   that. Last, the code moves into the player's folder (where, decided
   with the rest of its organization, `core/` included), the player
   takes over the title program's two jobs (a development build straight
   to the title, with chosen scenes; the frame proofs, today
   `software/title/scripts/prove-frames.sh`, run on the title program in
   ares), and `software/title/` goes. Step 6 is done then.

   *Decided 2026-12-28,* talking through a map of the program's pieces
   with Nelson. The shape to aim for: the program-wide pieces in `core/`
   (boot, the newlib pool, the fade, main), the Vines' machinery in a
   folder of its own, the title's in `title/`, and `screens/` thin, each
   screen asking its world to do the work. The scenes stay in the ROM for
   now: on the card they'd keep the program smaller, but the card can't
   be changed without taking it out of the cart; that they could move by
   changing only the door is worth keeping. So `rom_file` stays, beside
   its twin in `io/` (whether it should go through `io`'s queue, as
   `card_file` does, is for later). The move first, nothing else changed;
   then one thing at a time, each proven the same: the names that clash
   or confuse (two `title.h`, `title_play` beside `title_open`, `render_*`
   beside `renderer_*`), the player's own names that don't begin with
   their file's (`hi_media_*` in `media.c`, the `hi_stream_*` readers in
   `readers.c`, `heap_asked`, `screens_init`), the title's British
   spellings (`color`, `gray`, `meters`, `center`; US everywhere, Nelson),
   and the two timers (`perf.c`, `logging/frame_budget.c`).

   *Moved 2026-12-28:* the code is in `software/player/src/title/`,
   `rom_file` in `src/io/`; includes name the folder (`"title/render.h"`),
   as the player's do. Only paths and includes changed: every player ROM's
   code and the title program's the same bytes as master's (`__FILE__` and
   `__LINE__` made neutral, as `verify.sh` does), and the seven scenes' frames
   the same (`prove-frames.sh`). The title program (its main, scripts,
   assets, `scenes.mk` and Makefile) stays in `software/title/` until the
   player takes over its jobs, building from the moved code meanwhile.

   *Done 2026-12-28,* the rest moved, so `software/title/` is gone. Its
   scripts are the player's `scripts/title/` (the converter, the
   lettering's, the order check, the RDP tool), the lettering's pictures
   `assets/title/`, the cart's scene list `scenes.mk`, and the player's
   Makefile makes the title's inputs. The title program is the player's
   title alone, `tests/title_alone.c` (Nelson kept it: the frame proofs
   need the title drawn at once, at full strength, with nothing before
   it, and it's how scenes go onto the cart quickly): `make title
   SCENE=house/003b` builds `hicart-title-alone-house-003b.z64`, each
   choice of scenes in its own folder with its own copy of the title's
   objects, so the debugging switches never reach the product's.
   `prove-frames.sh` is beside `verify.sh`, and builds a tree from before
   (the title program) or after (the title alone), so it compared them:
   the seven scenes frozen, horse and jacket at 8 moments, and a held
   dissolve's still, all the same as master's title program; the scenes'
   files and the lettering the same bytes; every player ROM the same
   (verify, which on the way was fixed to compare all of them: it had
   been comparing 3 of 14, and on the Mac none). Step 6 is done.

## What's there today (2026-12-25)

- `scene.h`: a scene is a file in the ROM's filesystem; a build carries
  the cart's seven by default, or what it names (`SCENE=`, `SCENES=`),
  listed in `scenes.list`. `scene_file.c` loads one through the door,
  `rom_file.c`, waiting (`scene_open`) or a frame at a time
  (`scene_load_begin`, `scene_load_poll`). Its movers are one struct,
  `scene_mover_t`: swing, roll, slide, wave and spin fields in each. Its
  focus is a point.
- `render.h`: the renderer opens once (`render_open`, `render_close`), and
  scenes load and unload through it (`render_load`, `render_unload`), each
  built once. `render_frame` takes the drift, and still the experiments'
  `tiny` and `parts`. The dissolve's still is the renderer's
  (`render_take_still`, `render_still_only`, `render_still_over`). Nothing
  is built in: meshes, movers, and a light if the scene has one.
- `title.c`: the overlay (the lettering, PRESS START), the clock, the
  change of scene (showing, loading behind the still, dissolving: 15 s a
  scene, 1.5 s a dissolve, `title_skip` for the next: the title program
  calls it on C-right, since step 6's door), the heap checks, and
  the crack hunt and the RDP log, for debugging.
- `main.c`: what's made at boot so it isn't made inside the title: the
  depth buffer, and newlib's float-printing buffers.
- `perf.c`: the five-second health line (frames a second, the RDP's
  busy share, the CPU's time and its wait). The bench is retired (step
  5, item 2).

## Later

- **Where each animation starts** (Nelson, 2026-12-26): tuning the phase
  each motion starts at (the swing's, say), as the scenes come in and out
  of their stills. *Done 2026-12-28, for every swing and rock at once:*
  each starts at the widest of its arc, still, as a pendulum let go from
  the side (`cos`, not `sin`, in render.c's behavior_move and the
  preview); from the middle, at its fastest, easing in from still felt
  wrong (Nelson). A scene's own phases still offset its movers from each
  other (the house's towels).

- **A seed for the title** (Nelson, 2026-12-25): which scene comes first
  can't wait for START, the Vines' entropy. The EEPROM, read and
  incremented once at power-on: one MCU command doing both, so nothing
  can come between them.
- **A tissue-paper scene** (Nelson, 2026-12-25): Alex's figure of
  crumpled tissue with glasses, lit from the side. Its glow is the glass
  alpha's. A package when he wants it, beside the code.
- **Ordering the scenes by their ends** (Nelson, 2026-12-26): every
  dissolve shows one side as a still, so at every change one of the two
  scenes has to bear standing still. Mark each scene by whether it can
  be still at its start and at its end (the gallery, its umbrella
  stopping, can't be still at its end), and let the seed choose only
  orders in which every change pairs ends that work. Two scenes like the
  gallery could never come back to back. Step 4b puts the still at every
  scene's start; if a scene turns out not to bear that, or 4b's cost
  leaves some change with the old side still, this is the way out.
  Another (Nelson's too): a scene that can't stop dead can be eased to a
  stop, its clock slowing over a second or so before the still is
  taken, and a scene arriving as a still can ease its clock up from
  nothing. It costs only the time the scene is given, so it may be the
  cheapest fix of all; the mark would say which scenes need it. Not for
  the gallery: its umbrella turns visibly through both dissolves, and
  stopping it, slowly or suddenly, ruins the effect (Nelson). The
  gallery needs 4b.
- **Skipping textures that are off screen** (house 003b's Claude): about
  0.7 ms.
- **Clearing out the scenes we don't use** (Nelson, 2026-12-25): once the
  set is settled, every attempt in `art/scenes` not on the cart's list
  and not kept on purpose leaves the tree (git keeps it, with its ABOUT
  and MESSAGE). Together, at a natural time: things building up in the
  repository wear on Nelson, and knowing there's a time to clear them
  helps.
