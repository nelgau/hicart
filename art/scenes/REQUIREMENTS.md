# Making a scene for an N64 title screen

This is what's expected of any scene you make for this title screen. A
separate brief says which scene to make. The requirements are few and
firm; past them, what things cost is here so you can spend as you choose.

## Where your scene goes

The title screen runs on a real Nintendo 64, from a cartridge. It draws a
small 3D room behind the title, FERKOVIAN BRAINWORMS, and the words PRESS
START, at 320×240,
with 16 bits of color a pixel, at 30 frames a second. The camera drifts
slowly, so the room is seen from slightly different places from moment to
moment. There are no mipmaps and no smoothed edges: each texel and each
triangle's edge lands on the screen as it is.

Everything is spelled the US way, the names in your file included
(`shade_color`, `fog_color`, `meters`): the converter stops on the British
spellings older scenes used (`shade_colour`), saying the new name.

You make the room as one `.glb` file. A converter turns it into the
cartridge's code exactly as it is: what's in the file is what the N64 draws.
The converter is `glb2scene.py`, and it shows you your scene as the cart will
draw it: `python3 glb2scene.py --preview scene.glb` (its first lines say more),
with the title over it as the cart draws it, and, dashed, the edge of what
a typical TV shows (it crops about 5% at each edge). Look often: what
reads in a renderer of your own may not, here.
Nothing is lit when it runs. All the light and shade you want must already
be in the file.

## Requirements

The converter or the cart needs these, so they're firm. Most are the
cart's own; some are choices of ours, made so a scene stays inside the
frame's time, or can be framed and moved later, and they're marked. If
one of those held your work back, say so (see "What to send back").

**The file.** glTF 2.0, binary (`.glb`), everything embedded in it.

**Units and axes.** Meters, +Y up.

**The camera.** One perspective camera, on a node named `camera`, with an
`aspectRatio` of 1.3333 (the screen is 320×240).

**Where the camera drifts round.** An empty node named `focus`, at the
heart of what the scene shows: the camera sways slowly round it, a few
degrees side to side and up and down, so the scene is never still.
Without one, it drifts round the world's origin.

**The title.** It sits centered at the top, on two lines, in the box from
(63, 27) to (261, 77) of the 320×240 screen; PRESS START is centered
below, rows 202 to 212. The preview draws both, as the cart does. What's
behind them stays calm enough that the words read; a subject reaching
up a little into the title is welcome (a slight overlap reads as
composed), but not lettering of the scene's own, which turns into one
cluster with the title's.

**Your camera, and our framing.** The camera in your file is yours. How
your scene sits under the title is ours: a `shot.json` beside your
`scene.glb` (if there is one) turns or pulls back the camera a little
(pan and tilt in screen pixels, dolly as a ratio: 1.1 is 10% further
away), and the preview applies it when it's there. Leave your camera
where it is; if you think it should move, say so, and we'll fold it into
the framing.

**The set reaches past the frame (ours).** Nowhere in the frame, at any
moment of the drift, does the background color show where the set has
run out: the preview marks any in magenta, and warns. And there's room
to reframe it: the set still fills the frame with the framing moved 24
screen pixels each way, and the camera 10% further back, so it can be
framed again later without being remade. The preview checks this too
("room to reframe"), and draws any move that runs out, the bare set in
magenta, beside its pictures (`NAME-room.png`). If the background color
is meant to show (a figure on plain black), say so: it goes in the
framing (`"backdrop": true`).

**What moves, or could (ours).** Anything that moves, or that could
(later, the controller's stick may push what swings, turn eyes or a
head), is its own node, named for what it is, with its origin where it
turns: an eye at its center, a head at its neck, a rocker on the floor
where it rocks. Built so it can turn a little (15 degrees or so) without
showing an edge: an eye a whole ball behind its lids, not a cap.

**Time.** The scene draws in 22 ms or less, as `glb2scene.py --preview`
estimates it, at the worst moment of the camera's drift: everything in
it. (Ours: a frame has 33 ms, and the
rest is for the title, a crossfade between scenes, and a margin. The
estimate comes from costs measured on the cart, and is good to about 8%.)

**Geometry.** Indexed `TRIANGLES`. No skins, morph targets or animation
(for what can move, see below).

**Shading.** All of it in vertex colors, as `COLOR_0` on every primitive,
baked. They are linear, as glTF says, so convert if you think in sRGB.

**Textures.** Optional, and multiplied by the vertex colors. Each fits
the N64's 4 KB of texture memory (the cart's limit): gray at 8 bits a texel (up to 64×64);
color at 16 bits a texel (up to 2,048 texels: 64×32, 32×64, 32×32); or
color from a palette, at 4 bits a texel for up to 16 colors (up to
64×64), or 8 bits for up to 256 (up to 2,048 texels). Sides are powers of
two, at most 64. 8-bit PNG, gray, RGB or with a palette, with alpha if you
like, not interlaced. Texels with alpha under a half are cut out: holes
you see through (a texture with holes is kept in color). At most 64
textures (ours: each costs a load every frame, which the time estimate
counts), and one per surface (the cart's: two at once would halve how fast
it fills pixels).

**Materials.** Only `baseColorFactor`, `baseColorTexture` and `TEXCOORD_0`
are used, and one extra (below). A `baseColorFactor` alpha under 1 makes
the material glass (see below).

**No surface passes through or lies on another.** The N64's depth buffer
can't reliably tell apart two surfaces a few millimeters apart, and with
the camera moving, they flicker. Surfaces meet along shared edges. A mark
on a surface (a seam, a strip of light, a piece of tape) is cut into that
surface's own mesh, not laid on top of it. A surface hidden under another
is left out.

**Where surfaces meet, they share their vertices.** No vertex partway
along another triangle's edge (a T-junction): pixels fall through the gap
as the camera moves. The converter warns of them.

## What the pipeline can do

- **Glass.** A material whose `baseColorFactor` alpha is under 1 is drawn
  last, blended with what's behind it, that alpha times each vertex's own
  (so it can be clearer in places), and times its texture's, if it has
  one. It writes no depth. Glass's texture keeps its alpha smooth: saved
  as gray with alpha, it goes onto the cart at 16 bits a texel (64×32 at
  most), or, bigger, at 8 (64×64, its alpha in 16 steps); in color with
  alpha, at 32 bits, 32×32 at most. A gray one, tinted by the vertex
  colors, paints where the glass shows (a reflection, a blush, a smudge)
  at the texture's detail, on a few triangles.
- **Things that move**, up to 8. A node that moves has a list of
  behaviors in its extras, `behaviors`, each a `kind` with its own
  numbers, innermost first: the first moves the node in its own frame,
  the next moves that, and so on. Everything under the node moves with
  it, and a thing that moves can sit inside another and move with it too
  (eyes in a head that turns). They move rigidly; only a wave bends. The
  kinds, with what each number is when left out (none: it must be given):

  | kind | numbers |
  |---|---|
  | `swing` | `degrees` each way about its own X axis; once in `seconds` (3); `phase` (0) |
  | `rock` | a swing that rolls along its Z as it turns, like a rocker on the floor: `degrees`, `seconds` (3), `phase` (0), and `radius`, its curve's, in meters |
  | `slide` | along its own X axis, `meters` in `seconds` (1), then starts over (steps, waves); `phase` (0) |
  | `spin` | once round its own Z axis in `seconds`, without stopping |
  | `wave` | a ripple through its cloth: `meters`, `seconds` (2), `length` (1), `shade` (0) |
  | `look` | looks around, as eyes do: somewhere new every `seconds` (1.7), up to `across` degrees each way about its Y and `up` about its X; gets two thirds of the way there in `ease` seconds (0.08), then holds. Looks with the same `seed` (1) look together: give a head a smaller look with its eyes' seed, and the eyes, inside it, add theirs |

  `phase` (0 to 1) starts a cycle that far through, so two alike can move
  out of step, or a row of them can make a wave travel along it. For
  example, a towel that waves and sways, and an umbrella:

  ```json
  "extras": {"behaviors": [
      {"kind": "wave", "meters": 0.13, "seconds": 1.25, "shade": 0.34},
      {"kind": "swing", "degrees": 6, "seconds": 2.3}]}
  "extras": {"behaviors": [{"kind": "spin", "seconds": 2}]}
  ```

  The converter refuses an unknown kind or number, a number missing, and
  a wave anywhere but first, saying why.
- **Cloth that waves.** A `wave` pushes each vertex under its node along
  the node's Z, by a ripple traveling along its X, `length` long, once
  every `seconds`. At the node's X axis, where the cloth hangs, it doesn't
  move; it grows to `meters` at the cloth's lowest point. `shade` (0 to 1;
  0.4 is a start) lights its folds: brighter on one side of each ripple,
  darker on the other. It bends only at vertices, so give the cloth
  several across each wavelength. It moves the cloth itself, not its
  node, so it comes first in the list; a swing after it sways the waving
  cloth. It can't be glass.
- **Two colors in a texture.** A textured material with `shade_color`
  (hex, sRGB) in its extras blends from that color where its texels are
  dark to the vertex colors where they're light, instead of from black.
  With a gray lightmap, the shade can be cool while the light is warm,
  across any surface, with no triangles cut along the light's edge. It
  costs nothing more than the plain multiply.
- **Background, drawn first without depth.** A node with `background:
  true` in its extras is background, with everything under it: drawn
  first, in the file's order, with no depth test and no depth written,
  which makes its rows and pixels far cheaper (a row 0.17 µs, a pixel 20
  ns). It must be behind everything else in the scene, from every moment
  of the drift: a room's walls, floor and ceiling seen from inside, a sky,
  far hills. Inside it, later covers earlier (a room's shell, seen from
  inside, never overlaps itself; outdoors, sky first). It can't move or
  be glass. The preview warns if any of it lands in front of what's drawn
  after it.
- **Lit, for the umbrella only (ours, for now).** Everything else keeps
  its light in its colors; only what we ask for is lit as it's drawn.
  A node with `lit: true` in its extras has its mesh lit by the scene's
  light, from the mesh's normals (which it must have), as it turns: its
  vertex colors times `ambient`, plus `light_color` as much as it faces
  `light_direction`. Vertex colors only: not textured, glass or
  background. The light is in the scene's extras: `light_direction`
  (three numbers, towards the light, in the world, +Y up), and
  `light_color` and `ambient` as hex.
- **Fog**, in the scene's extras: `fog_near` and `fog_far` in meters,
  `fog_color` as hex. Fog and glass can't share a scene.
- **A background color**, in the scene's extras: `background` as hex.

## What things cost

Measured on the cart, in the RDP's time (the part that draws). The preview
adds these up for your scene and says where its time goes.

- **Each row of pixels a triangle covers: 1.1 µs.** The most of any
  scene's time: a triangle costs most by its height on the screen. 520
  tall thin triangles took 15.5 ms; 520 flat ones, the same pixels, 2.7.
- **A triangle on the screen: 1.2 µs**, as much as one of its rows. Off
  the screen, nothing.
- **A pixel drawn: 51 ns**, so a full screen of them is 3.9 ms. One hidden
  behind what's already drawn, 19 ns.
- **Texturing and fog:** nothing more per pixel, whatever the format or
  filter.
- **Glass:** 55 ns a pixel, over what's behind it. With its alpha in a
  texture, nothing more.
- **A wave:** the CPU's time, not the RDP's, every frame: 0.75 µs a
  vertex, 2 µs with its folds lit. The CPU waits most of each frame, so a
  few thousand vertices are fine (a cloth of 1,040, lit, 2 ms). The RDP
  draws the cloth waving at about what it costs still. The preview says
  what a scene's waves cost the CPU, apart from its time above.
- **A texture load:** 42 µs, and 7.5 ns a byte (a full 4 KB, 73 µs), every
  frame, for each surface that has a texture.
- **Whole scenes, measured:** a character of 1,619 triangles, 20 ms, most
  of it the rows of its many small triangles; the fishing stage, 2,067
  triangles in the file and 930 on the screen, 16 ms; an escalator close
  up, glass over most of the screen and big triangles averaging 64 rows,
  41 ms, too much for 30 frames a second.

## Principles

What we've learned so far; ways of working, not rules.

- **True to the screen, not the photo.** Where something faithful to the
  reference reads as a glitch at 320 by 240 (a crinkled edge, a fine
  seam), the screen wins: it's an N64 game's version of the place, not a
  copy of the picture.
- **A triangle costs its height.** Its rows are its price: what's tall on
  the screen costs, what's wide doesn't. Long horizontal strips are cheap;
  tall slivers and many small triangles stacked up the screen are not.
- **Put vertices where the light changes.** Shading lives at the vertices
  and is blended across each triangle. Place vertices in corners, at the
  feet of walls, and along folds, and use few where the light is even.
- **A hard line needs an edge.** A crease or a sharp change of color reads
  only where triangle edges run along it, with its vertices split if the
  color jumps.
- **Nothing finer than a pixel or two on screen.** A thin line (a window's
  trim, a wire) needs to be two pixels or more, or it breaks up as the
  camera drifts. A pattern reads when its marks are a few pixels across;
  grooves a pixel apart turned to moire.
- **Soft light on a big surface can be a texture.** A grid of vertices for
  a soft shadow spends rows fast (one backdrop's took 966 triangles); a
  gray texture over a few big triangles costs one load, and texturing a
  pixel costs nothing more. A surface's pattern and
  its light then share its one texture.
- **Few colors, a palette.** A texture saved as a PNG with a palette goes
  onto the cart as one: up to 16 colors take a quarter of the memory of
  16-bit color, so 64×64 fits where color stops at 32×32, and up to 256
  take half. The palette's colors are kept as they are, at the same 16
  bits as color texels, so nothing is lost. Nothing is turned into a
  palette for you: a PNG saved as RGB stays 16-bit color.
- **Glass small and local.** One clear object is fine; glass across the
  screen costs too much.
- **Go easy on strong reds.** Saturated reds smear the most on a TV over
  composite. This hasn't been judged on one yet.

## What to send back

1. The `.glb`.
2. The script that wrote it, so the scene can be changed later.
3. The preview: what `glb2scene.py --preview` wrote (and its `-room.png`, if
   there's room short anywhere), and the film from `glb2scene.py --film` (one
   swing of the drift, with what moves moving, and its check for holes
   over every frame).
4. A short note: the triangle count, the textures and their sizes, how you
   baked the shading, and anything you decided that the brief didn't say.
   And if one limit held your work back more than any other, name it, say
   what you'd do with more of it, and what you'd give up elsewhere to pay
   for it.

Check the file by loading it back before sending it.
