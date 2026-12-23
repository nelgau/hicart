# Making a scene for the title screen

A scene is a room for the title screen, made as one `.glb` file. The build
turns it into C with `software/title/scripts/glb2c.py`. What holds for every
scene is below: first the hard requirements, which the converter and the N64
need, then the few principles learned so far. Keep this file short. Add only
what we've seen to be true.

`BRIEF.md` was the first brief (the gallery, December 2026). The look of
each scene belongs in its own brief, not here.

## Requirements

**The file.** glTF 2.0, binary (`.glb`), everything embedded in it.

**Units and axes.** Metres, +Y up. The floor is at y = 0.

**The camera.** One perspective camera, on a node named `camera`, with
`yfov` 0.8727 (50°) and `aspectRatio` 1.3333 (the screen is 320×240).

**The umbrella.** An empty node named `umbrella` where the umbrella's centre
goes. At scale 1 the umbrella is 1.0 m across and 0.12 m deep, faces along
the node's local +Z, and spins about it.

**The screen's bands.** The logo covers rows 16 to 60 of 240, and PRESS START
covers rows 210 to 224.

**Size.** No more than 1,000 triangles. This is a guess, not yet measured on
the N64.

**Geometry.** Indexed `TRIANGLES`. No skins, morph targets or animation.

**Shading.** All of it in vertex colours, as `COLOR_0` on every primitive,
baked. They are linear, as glTF says. Nothing is lit at run time.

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
