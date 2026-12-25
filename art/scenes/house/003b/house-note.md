# The house: note, second pass

**Rebuild:** `python3 house.py vine-2015-06-06-eMDXFIFjgHx-at-3.0s.png house.glb`
(needs numpy, scipy and Pillow, and the summer still: some textures are painted from it).

## What's new

- **The set reaches past the frame.** "Room to reframe: enough, every way." I also tested all four diagonals
  (24 pixels both ways and 10% further back at once) over the whole drift: nothing bare there either.
- **The washing waves,** and each piece is now its own node (below).
- **Nothing passes the guard band.** All 10 triangles were the sea's. It's now cut into cells that narrow
  towards the camera, so none reaches far off the screen.
- **The sky and far shore are `background`.** That saves 1.6 ms, more than half of what the bigger set and the
  finer washing would have added. It also ended the one place where two surfaces touched, at the foot of the
  far shore.
- **The camera is the same,** to the last digit, and there's no `framing.json`. In the frame, the still parts
  look as they did, except at the far right: a little less cloud, and fewer stones on the shore.

## Counts

- **Time:** 16.4 ms in the preview, 16.6 ms at worst in the film. The worst framing I tried came to 17.8 ms.
- **Waves:** about 0.9 ms of the CPU's time, for 449 vertices.
- **Triangles:** 1,317, of which about 870 are on the screen.
- **Textures:** 47, 112 KB loaded a frame.

| Texture | Tiles | Format |
|---|---|---|
| Meadow | 21 of 64×64 | 16-colour palette |
| Sky | 12 of 64×32 | 16-bit colour |
| House walls | 3 of 64×64, 1 of 64×32 | 16-colour palette |
| Roof | 2 of 64×32 | 16-colour palette |
| Shed; far shore; grass (cut out) | 64×64 each | 16-colour palette |
| Towels (cut out); sea; flat rock | 64×32 each | 16-colour palette |
| Sheet; boulder | 32×32 each | palette, 8 and 16 colours |

## What moves: 7 of the 8

| Node | Moves |
|---|---|
| `towel_left`, `towel_right`, `cloth_yellow`, `cloth_dark`, `sheet` | swing and wave, each at its own pace |
| `towel_far` | the same; it hangs past the frame on the left, for when it's reframed |
| `sea` | slides by one repeat of its texture |

- **The names changed.** `towels` and `small_wash` are gone, split into the pieces above. Change anything that
  looks them up by name.
- **`pulley`** is its own node too, with its origin on its axle. It doesn't move yet.
- **How the waves show.** A wave pushes cloth along its node's Z. Straight at the camera, that hardly shows.
  So each washing node leans back 52 degrees about the line (`WAVE_LEAN`), and the ripple lifts the cloth as it
  comes: the hems run up and down on the screen. The swing is about the same axis, so it isn't affected.
- **To calm or liven them:** the numbers are in `build_washing`, one `(metres, seconds, length, shade)` for
  each piece.

## How it was made

- **The house's shape is measured.** Its proportions, and where the camera stood, are fitted to corners read
  off all three stills: 5.7 by 4.2 m, 3.1 m to the eaves, 4.6 m to the ridge, if the doors are 2 m tall.
- **Some textures come from his frame:** the meadow, the far shore, the flat rock and the high cloud. The
  house, shed, washing, sea and boulder are painted by the script.
- **Shading.** One high sun over his left shoulder, plus sky light. The washing and the boulder are lit at each
  vertex. The house has one light per wall in its vertex colours, with the eaves' and boards' shadows in its
  textures. The shadows on the grass are in the meadow's texture.

## What I decided

- **Past the still's edges is made up.** The meadow there is patched from open parts of his. The far shore
  carries on, and the high cloud on the right is painted.
- **From the first pass, unchanged:** the washing is moved left, off the roof; the pole is shorter than his;
  the boulder is a little lower, so the doors show; the stovepipe is from the 2017 still, and may not have been
  there in 2015.

## Checked

- The file loads back, converts, and passes Khronos's glTF validator with no errors.
- No T-junctions.
- No holes, no bare set and no background in front, in ten framings, each over the whole drift (126 s, until
  it repeats).
- No moving thing cuts through another, or through the scene, at any of 231 moments of swing and wave.

## The limit that held it back most

**None did, this time.** Last time it was the washing moving like boards, and the waves fixed that.

One saving to consider: a texture is loaded even when everything wearing it is off the screen. A set that
reaches past the frame always has some of those: here 12 of the 49 loads, about 0.7 ms a frame. If the runtime
skipped them, every scene's extra room would be nearly free.
