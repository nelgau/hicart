# The hobby horse, second pass: a note

The set now runs past the frame every way, and the scene costs less than before. The horse, the camera, the focus and the light are as they were: at your framing, the picture differs from the first version's by under 1 level in 255 on average.

**Time:** 16.9 ms by `--preview`, 17.0 ms at the worst of the film's 210 frames (it was 20.2).

**Room to reframe:** enough, every way; no magenta; no holes.

**Triangles:** 2,228 in the file, 1,192 on the screen with depth and 427 as background. Carpet 415, wall 251, board 14, clock 6, window 240, horse 1,272, garden 30.

## What changed

- **Where it was short.** Mostly in front of the horse, not above it: the picture moved *up* ran out of carpet. Above was fine at today's framing, but framing the horse lower would have used that up, so it's built that way too: the window to its full height, its head, and some wall over it.
- **Background:** carpet, wall, dark board and clock, under one node, `room`. All of it behind everything else at every framing I tried.
- **The window is not background.** The garden sways, so it has depth, and only something else with depth can hide it. The garden stops behind the window's rail; made any lower, it would draw over the wall.
- **The horse can be pushed 15 degrees either way.** Before, triangles hidden at 4 degrees were left out, so a harder push would have shown holes. It clears the carpet and wall the whole way. At 15 degrees the scene costs 17.3 ms.
- **The light** is still worked out in the first version's room, so building the set further doesn't brighten or dim it.

## A framing to try

`{"tilt": 8, "dolly": 1.2}`, drawn in `hobby-horse-framing-idea.png`. The horse is taller than the gap between the title and PRESS START, so tilting alone pushes its rockers into PRESS START. Pulled back 20%, it stays under the title through the whole drift, and its rockers reach the top of PRESS START by a pixel at most, at the lowest dip. It costs 15.8 ms.

I ran the converter's room check from nine framings: tilt from -4 to 24, pan 10 either way, and dolly up to 1.2 (not every mix of them). Each had enough room every way. The list is `FRAMINGS` in the script; add one and run it again if you go further.

## Textures

The same nine, 12 KB a frame over ten loads (the wood is on two nodes now). At 16 colours: seat 64x64, swags 16x16, eye 32x32, wood 64x32, garden 64x32. Clock 16x16, 4 colours. Grey: hide 32x32, mane 32x32, carpet 64x64.

## Shading

As before: ray-cast in the script into `COLOR_0`, from the sky through the window, the sun, and three bounces, with a soft fill from the camera's side. The sun's patches are cut into the carpet's mesh, and there are more of them now, from the window's new panes.

## Worth knowing

- The horse is one solid. Its head and eyes can't turn on their own: the eye is a painted dome, not a whole ball. If the stick should turn them, that's a change to the model, so tell me.
- The shadow on the carpet is baked. It stays still however hard the horse is pushed.

## The limit that held it back most

None this time. Rows are still the largest cost (8.5 ms of the 16.9). With the 5 ms now spare, I'd give the flowers rounder petals and the mane looser hair. I left the horse alone because you didn't ask for that.

## Making it again

`python3 hobby_horse.py hobby-horse.glb` writes the same file each time, in about 20 seconds. It needs `pip install numpy pillow shapely triangle manifold3d embreex`. `framing.json` is yours, unchanged.
