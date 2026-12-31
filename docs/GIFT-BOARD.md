# The gift board

The board Alex gets: v1 (`hicart/hardware/hicart-dev`) stripped to what plays
his Vines, re-laid out to fit the N64 shell Nelson bought. Planned in
Montreal (2026-11-06), to be drawn in SF. These notes live here until
hi-player joins hicart, then move with it.

## Done is the last feature

Nelson, 11-06: this was never going to become a flash cart he'd use, sell,
or expect anyone else to use. It was an adventure in laying out a board of
intermediate complexity, in digital design, in the N64, in bringing a board
up and solving its problems where they stood. "The final feature of this
project is that it is done." So the gift board copies what works and
changes only what the shell and the gift require; the design as it stands
(two clock domains, the soak-tested crossings) is the one Alex gets.

## What it is

- **Its own board, not a step toward a flash cart.** A real flash cart
  would branch into its own design anyway. v1 stays the development
  platform; the gift board is a copy of v1's schematic with parts removed
  and one added.
- **Pin-compatible with v1** for everything it keeps: the cartridge bus,
  the config flash, the SD card, the LED, the clock. Then it's one more
  board file in the gateware, a subset of v1's resources, and everything
  proven on v1 carries over.
- **Programmed over JTAG with console power:** write the config flash
  (bitstream and game), then power-cycle. The CIC disappears while the FPGA
  reconfigures, so the console will likely lock up and need a power cycle
  rather than a reset; the network relay does that.

## Keep

- The ECP5 (LFE5U-25F, BGA-256), its decoupling, its oscillator (SiT2001B)
- The W25Q128 config flash
- The microSD socket and its pull-ups, the card taped in (Kapton)
- The N64 edge connector and its 33 Ω series arrays
- The regulators: the TLV62568 bucks and the TLV73325 LDO, minus whatever
  only served the USB side
- JTAG: the Tag-Connect TC2050 (pads only, costs nothing)
- One LED, for bring-up

## Remove

- The whole USB sheet: FT2232HQ, its oscillator, its 93C46 EEPROM, the
  USBLC6, the USB-C connector, the ferrites
- The TPS2111A power mux (it only chose between USB and the console)
- The HyperRAM (S27KS0641)
- The ATtiny45 (a CIC from before the soft core took the job; never
  populated)
- Most of the nine LEDs

## Add

- **A small I²C EEPROM** for the last-known-good region (and maybe a boot
  counter). Its own chip, not a sector of the config flash: a bug writing
  the config flash could brick the gift, which Alex couldn't recover; a bug
  writing the EEPROM only loses the region, and the cart detects it again.
  Pick something JLC stocks as a basic part (a 24C02-class part).
- **No cart IRQ (decided 12-11).** The player polls by design, and an
  interrupt wouldn't make it faster. Edge pin 44 stays unconnected, as on v1.

## Debug access, without spending area

- The PMOD as a do-not-populate footprint if it fits, else a row of test
  pads for the logic analyzer
- A do-not-populate 2-pin power pad (like v1's J4), to power the board from
  a bench supply instead of the console

## Before any layout

- Calipers on the shell: the two posts that press near where the FPGA sits
  now, and their positions relative to the edge connector and the shell's
  other features
- Assembly at JLCPCB (they stock ECP5 parts); check every part against
  their library, and watch for counterfeits on the costly ones

## The shell, tried (2026-11-28)

Nelson put a bare v1 board in one of the shells, back in SF:

- **The outline is right.** The board drops into the shell's keyways (it
  goes in only one way) and sits inside the shell's metal shield, and the
  shell closes over it. The gift board keeps v1's outline.
- **The posts are the change.** The shell has a post in the middle on each
  half, there to hold the board still. The one he could see lands on the
  FPGA. So the gift board needs a keepout on both sides where the posts
  touch: no parts there, and the FPGA moves out of the way.
- **Measuring the posts:** a dab of marker on each post's tip, a spare bare
  board in the shell, close it, open it; the marks are where the posts
  touch, on both sides. Then calipers from the board's edges to the marks
  give the keepout's place for KiCad.
- **The posts, found (2026-12-11).** The two posts are coaxial: one
  mark, the same place on both sides, at **(144.31, 101.32)** in KiCad. The
  mark's center was measured from a photo, against the via inside it at
  (143.40, 100.60), with the scale taken from the edge fingers' 2.5 mm
  pitch; calipers from the board's edges agreed. The back post is 3.85 mm
  across, the front about 3.6 mm. In hicart-gift: the post drawn on
  User.Drawings (3.85 mm), and a rule area keeping footprints out (5 mm
  radius, about 3 mm clear of the post) on both copper layers, so DRC
  flags any part placed there. Tracks, vias and pours may cross it.
- **The SD card moves inward (2026-12-11).** The board fits the shield
  exactly, edge to edge, so v1's microSD socket, right at the board's
  edge, leaves no room for the card itself. The gift board's socket moves
  toward the middle, far enough that the whole inserted card lies on the
  board, inside the shield. Draw the inserted card's outline in KiCad
  (on a documentation layer) so the check is by eye.
- **The shield's gaps, for panel tabs (2026-12-15).** JLC assembles
  nothing under 70 mm a side, so the board goes to them in a frame, held
  by mouse-bite tabs, and whatever a tab leaves on the edge must land
  where the shell has room for it. Most of the edge has none: the board
  fills the shield exactly. Measured with the outline printed 1:1, rulers
  inside each edge, cut out and closed into the shell with the shield.
  All in mm, conservative (there is a little more room at each):
  - Sides, from the top edge, where the two shield halves stand a board's
    thickness apart (between their contact dimples): upper left 3 to
    16.5; upper right about 2.5 to 16; lower left 28 to 43; lower right
    about 29.5 to 43.
  - Top, from the left edge, the shield's two gaps: 11 to 21 and 79 to 89.
  - The lower side windows lie on the shield's ground strips: bare gold
    at 30 to 36 and 38 to 44 on both sides, the outer-layer ground from
    29.5 down, all to 0.2 mm of the edge. Nintendo's Mario 64 board has a
    tab right beside its lower shield pad, but its pads stop short of the
    edge, and ours don't.
  - The inner planes (In1 ground, In2 3.3 V) also run to 0.2 mm of the
    edge, all the way round.
  - Open: holes inside the outline (a clean edge, but small copper
    keepouts at each tab) or just outside it (no board change, a small
    stub left in each gap); and whether four tabs (the two top gaps and
    the two upper side windows) hold the board well enough, or it wants
    the lower windows too. KiKit's `millradius` rounds the board's own
    keyways: leave it off, and check JLC's router radius instead.

## Which way the board faces (decided 12-30)

The parts' side, F.Cu in KiCad, faces the back of the console when the
cart is in: the opposite of what "front" suggests, and it stays that way
on purpose. The shell is built, and opened, from the back. Its front half
holds its part of the shield for good (it comes out, but not pleasantly);
the back half and its part of the shield clip on and off. So the cart is
assembled with the front half face down on the table: the board laid in,
the removable shield over it, the back half swung on, two screws. The
board's side that faces up then is the side anyone opening the cart can
reach without lifting the board out: today the FPGA, the SD card and the
Tag-Connect are all there. Flipped, they would face the fixed half.

So nothing about rev A is reversed but its layer names, and words fix
that: the next board's silkscreen says which way it goes in. (The cost
was the bench: the harness console sits turned round, so the board's
parts face the room.) Found 12-30, the evening the first gift board
booted, and decided the same hour (NOTES, "the gift board boots").

## The clock domains stay as they are (decided 11-06)

`host` at 80 MHz (PI bridge, seq bus, flash controller) and `sys` at 40 MHz
(the soft cores, SD), with the mailbox and the sector buffer crossing
between them. The line falls where the timing changes: the fast side
touches the outside world on tight deadlines (the PI bus, the flash, and
HyperRAM if there ever were one); the slow side mostly polls. One domain is
out on the evidence: Mario 64 never booted with the flash at 60 MHz (the
libdragon test did), and Minerva's fmax is about 71 MHz, so not 80. The
crossings are proven: mailbox soaks of 10 to 12 hours with zero errors, a
3.5-day Vine loop, 30 of 30 seeds.

## Parked, not planned

Ideas from 11-06 kept so they needn't be carried in anyone's head. None of
them is for the gift:

- The prefetch FIFO as an asynchronous FIFO: the flash controller fills it
  in its own fast domain, the PI side drains it in a slower one, and the
  flash clock stops when it's full. Would let the cores and the PI bus
  share a domain.
- A smaller soft core than Minerva that closes timing at 80 MHz, for a
  single domain.
- SD NAND (solderable, no socket), if there were a way to fill it after
  assembly without the USB parts. The gift keeps microSD and tape.
