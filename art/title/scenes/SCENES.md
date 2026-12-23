# Making a scene for an N64 title screen

This is what's expected of any scene you make for this title screen. A
separate brief says which scene to make.

## Where your scene goes

The title screen runs on a real Nintendo 64, from a cartridge. It draws a
small 3D room behind the game's logo and the words PRESS START, at 320×240,
with 16 bits of colour a pixel. The camera drifts slowly, so the room is
seen from slightly different places from moment to moment.

You make the room as one `.glb` file. A converter turns it into the
cartridge's code exactly as it is: what's in the file is what the N64 draws.
Nothing is lit when it runs. All the light and shade you want must already
be in the file.

## Requirements

The converter needs these, so they're firm.

**The file.** glTF 2.0, binary (`.glb`), everything embedded in it.

**Units and axes.** Metres, +Y up. The floor is at y = 0.

**The camera.** One perspective camera, on a node named `camera`, with an
`aspectRatio` of 1.3333 (the screen is 320×240).

**The screen's bands.** The logo covers rows 16 to 60 of 240, and PRESS START
covers rows 210 to 224. Keep them calm, so the words read.

**Size.** No more than 1,000 triangles. This is a guess, not yet measured on
the N64.

**Geometry.** Indexed `TRIANGLES`. No skins, morph targets or animation.

**Shading.** All of it in vertex colours, as `COLOR_0` on every primitive,
baked. They are linear, as glTF says, so convert if you think in sRGB.

**Textures.** Optional, greyscale, and multiplied by the vertex colours: at
most 4, each at most 64×64, power-of-two sizes, embedded as 8-bit PNG. No
alpha.

**Materials.** Only `baseColorFactor`, `baseColorTexture` and `TEXCOORD_0`
are used.

**No surface passes through or lies on another.** The N64's depth buffer
can't reliably tell apart two surfaces a few millimetres apart, and with
the camera moving, they flicker. Surfaces meet along shared edges. A mark
on a surface (a seam, a strip of light, a piece of tape) is cut into that
surface's own mesh, not laid on top of it. A surface hidden under another
is left out.

## Principles

- **Put vertices where the light changes.** Shading lives at the vertices
  and is blended across each triangle. Place vertices in corners, at the
  feet of walls, and along folds, and use few where the light is even.
- **A hard line needs an edge.** A crease or a sharp change of colour reads
  only where triangle edges run along it, with its vertices split if the
  colour jumps.

## What to send back

1. The `.glb`.
2. The script that wrote it, so the scene can be changed later.
3. If you can make one, a 320×240 preview from the camera.
4. A short note: the triangle count, the textures and their sizes, how you
   baked the shading, and anything you decided that the brief didn't say.

Check the file by loading it back before sending it.
