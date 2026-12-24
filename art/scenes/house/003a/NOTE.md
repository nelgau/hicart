# The house: note

**Rebuild:** `python3 house.py vine-2015-06-06-eMDXFIFjgHx-at-3.0s.png house.glb`
(needs numpy, scipy and Pillow, and the summer still: some textures are painted from it).

## Counts

- **Time:** 15.5 ms in the preview. Over 200 moments of the whole drift, the worst was 15.6 ms.
- **Triangles:** 893, of which about 790 are on the screen.
- **Textures:** 30, 64 KB in all.

| Texture | Tiles | Format |
|---|---|---|
| Meadow | 10 of 64×64 | 16-colour palette |
| House walls | 3 of 64×64, 1 of 64×32 | 16-colour palette |
| Roof | 2 of 64×32 | 16-colour palette |
| Sky | 6 of 64×32 | 16-bit colour |
| Shed; far shore; grass (cut out) | 64×64 each | 16-colour palette |
| Towels (cut out); sea; flat rock | 64×32 each | 16-colour palette |
| Sheet; boulder | 32×32 each | palette, 8 and 16 colours |

## How it was made

- **The house's shape is measured.** I fitted its proportions, and where the camera stood, to corners read
  off all three stills: 5.7 by 4.2 m, 3.1 m to the eaves, 4.6 m to the ridge. The fit is good to a few pixels.
  The absolute size assumes the doors are 2 m tall.
- **The view is the still's.** The camera stands where Alex stood, and the frame is a 4:3 crop of his.
- **Some textures come from his frame.** The meadow, the far shore, the flat rock and the high cloud are
  painted from the 2015-06-06 still, with what stood in front removed, then brightened. The house, shed,
  washing, sea and boulder are painted by the script.
- **Shading.** One high sun over his left shoulder, plus sky light. The washing and the boulder are lit at
  each vertex. The house has one light per wall in its vertex colours, with the eaves' and boards' shadows
  in its textures. The shadows on the grass are in the meadow's texture.
- **What moves (all 4):** the towels, the two small cloths and the big sheet swing on the line, each at its
  own pace; the sea slides by exactly one repeat of its texture, so it doesn't jump.

## What I decided

- **The washing is moved left, off the roof.** In the still, the big sheet hides the ridge. I took the
  house's shape to matter more. The small white piece right of the pole is left out, for the same reason.
- **The pole is shorter.** In the still its top would stand behind the logo.
- **The boulder is a little lower,** so more of the double doors shows.
- **The stovepipe is from the 2017 still.** In the summer frame the sheet covers where it would be, so it
  may not have been there yet. To take it out: the "stovepipe" part of `build_house`, its hole in the
  roof (`ring`), and its shadow in `shingles`.
- **From the 2015-11-25 still:** the white sill, and the dark gap under the gable.
- **The colours are lighter than the still's.** The walls there are nearly black. I kept the red dark and
  brownish, for composite.
- **Depth is squeezed.** The pole is really much nearer the camera. At its true distance the drift would
  swing it across the whole gable.
- **Made up:** what's right of the still's edge (about the last 15 columns).

## Checked

- The file loads back, converts, and passes Khronos's glTF validator with no errors.
- No T-junctions, and no surface passes through another, with the washing at rest or at the ends of its swing.
- No holes: with the background set to magenta, none showed over the whole drift.
- Nothing but sky is ever inside the logo's box.

**Worth a look on the cart:** the scene reaches 110 m from its origin, for the far shore. If the runtime
turns metres into 16-bit positions at a fixed scale, check that it fits.

## The limit that held it back most

**Things that move: 4, and each moves rigidly.** The washing is what makes this his Vine, and here each
cloth swings like a board on a hinge. With more, I'd have a ripple run through the cloth: a wave along the
line that moves its vertices, or two or three poses to blend between. To pay for it, I'd give up the sea's
slide and the two small cloths' own swing, and use some of the 6 ms this scene leaves.
