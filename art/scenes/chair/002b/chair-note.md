# The chair: a note, second version

The set now reaches past the frame. `glb2c.py` says "room to reframe: enough,
every way", with no magenta. The camera is exactly the first version's.

**Triangles.** 2,537 in the file, about 1,540 on the screen.

**Time.** 12.9 ms of the 22, at the worst of the film's 210 frames. The first
version comes to 15.5 on the same converter. It hasn't been on a cart.

**Textures.** 33 of the 64, 62 KB loaded a frame.

| What | Size | Kind |
|---|---|---|
| Backdrop, 22 tiles | 64×64 each | 16-colour palette |
| Lowered boot; raised boot | 64×64; 32×64 | 16-colour palette |
| Chair frame; seat | 64×64; 64×16 | 16-colour palette |
| Backrest (its light) | 64×32 | grey |
| Jeans; denim; jacket | 64×64; 64×64; 32×32 | grey |
| Face | 32×32 | 16-colour palette |
| Loose laces, two | 16×32; 16×16 | 16-colour palette, cut out |

**Shading.** As before: ray traced from a soft key light, a dim room and one
bounce, and stored at the vertices. The floor and the backrest keep their light in
their textures, because the shadows there have an edge.

## What changed

- **The set.** A ring of tiles all round the old backdrop, 72 pixels wide at the
  sides, 60 at the top and 84 at the bottom. The pink runs on to either side, as it
  does in the photo, with green above and below. Inside the frame the paint is the
  same as before.
- **The backdrop is `background: true`.** That's where the time went down, even
  with more set. It was never in front of anything in the checks below.
- **The boots can turn 15°, which they couldn't.** The raised boot's heel went into
  the chair's back at about 6° one way, and triangles hidden at the old swing were
  missing. I brought that boot and shin up to 3% nearer the camera, along its line
  of sight, so they look the same. The socks are a little slimmer.
- **How much of the picture changed.** At rest, 349 of 76,800 pixels, nearly all by
  one step of colour. The ones you could find are at the ankles.

## How it was checked

I drew 150 random moments of the drift. Most were reframed too: 24 pixels across
and 24 up or down together, with the camera 10% in or out. Half had the boots and
laces turned up to 15° each way. No bare set, nothing past the guard band, 14.1 ms
at worst, and four stray pixels in all 150. The film has no holes.

## For the stick

- **Nodes:** `near_boot_swing` (the lowered boot), `far_boot_swing` (the raised
  one, with its bow) and `near_laces_swing`. Each turns about its own X axis, at
  the ankle or the knot, and is clear of everything to 16° either way.
- **The loose laces don't follow the lowered boot,** since a moving node inside
  another isn't carried by it. At 15° the knot sits about 2 pixels off its place.
- **His head and eyes don't turn.** The head is joined to his neck and collar, and
  the eyes are painted on. If the stick should move them, ask me: it means
  remaking the head, and there's time for it.

## If you change it

`python3 chair_scene.py chair.glb` rebuilds the same file, in about 35 seconds. The
search for what's never seen allows for the drift, 16° of turn (`REACH`), and
reframing by 40 pixels and 12% (`REFRAME_PX`, `REFRAME_DOLLY`). Past those, raise
them and rebuild, or holes can show.

## The limit that held it back

Still the rows he gets: about 145 of 240, so his face is about 14 pixels wide.
That's now yours to change. `"dolly": 0.9` in `framing.json` makes him about a tenth
bigger, and it's covered by the checks above. I'd leave it, though, while the boot
just reaches the title.
