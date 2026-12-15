# The plan: what's left until the cart is done

Started 2026-12-10, with Nelson. No date: done is enough ("in April this
will have been seven years, on and off"). The top is meant to be read at a
glance; the detail below is only for when an item is being worked on. Tick
items off here as they're done; what's decided and learned goes in NOTES.
It's an outline, not a spec: items will change, split, appear and go away
as we learn, and the wording below is a description, not a commitment.

## At a glance

1. **Order what takes time to arrive.** Let it ship while everything else
   happens.
2. **Measure the shell, then lay out the gift board.** The calm work, and
   the first part of the cart that can be called finished.
3. **The hardware Claude, phase 1.** A Claude Code agent at the bench that
   checks the emulator's work on the real console.
4. **Region switching.** The last piece of RTL, so the cart plays on
   Alex's PAL console and on NTSC ones.
5. **The title screen and the label.** One concept, about Alex and his
   Vines. For days that want a change of pace.

Small things, any spare hour: the repeat's timing, the pre-roll delay,
the bit-rate headroom (SD, decode, drawing).

---

## The detail

### 1. Order what takes time to arrive

- [x] A PAL N64 (for Alex's region; the bench console stays as it is):
      bought 12-10 on eBay, by offer, with its Jumper Pak installed and a
      few PAL games to check it with; plus a tested US power supply (the
      European one stays unplugged)
- [ ] A multi-standard CRT monitor (the PAL cadence and the colors, seen
      over composite the way Alex will): a local pickup by preference;
      watching Craigslist (a PVM-14N5U in Berkeley, 12-10); the M or L
      series are the nicer ones
- [x] A Jumper Pak, so both whole consoles have one (12-10)
- [x] Region-free shells from the Etsy seller: five carts plus one to
      sacrifice in testing (12-10), and spare shielding for them
- [x] For the second NTSC console: a composite cable and a controller
      (12-10)
- [ ] An I2C EEPROM (24C02-class) and what's needed for the PMOD adapter
      (region switching, below)

### 2. Measure the shell, then lay out the gift board

GIFT-BOARD.md has the design; this is the order.

- [x] Find the posts: a dab of marker on each post's tip, a bare board in
      the shell, close it, open it; calipers from the board's edges to
      the marks (12-11)
- [x] The keepout in KiCad on both sides (12-11)
- [x] Print it at 1:1 and test-fit it in the shell: not needed, the
      outline is the dev board's, which fits; only the post was new,
      and it's marked and kept clear (12-15)
- [x] Run the BOM through JLC's own BOM tool: every part matched; the
      4k7 (R3, R26) pointed at an empty LCSC listing and moved to
      C105871, the same Yageo part (12-14, 12-15)
- [ ] Decide single-sided or not, with that answer in hand (JLC assembles
      both sides, so double-sided is now a cost, not an ordeal)
- [x] Lay out the gift board: move the FPGA and the SD socket, add the
      EEPROM, keep the DNP power pad and the Tag-Connect pads (12-14)
- [ ] The fab outputs from one command (`make`), so a reorder or a
      change gives the same files every time: `kicad-cli` for the
      gerbers, drill, BOM and placement (native on the Mac and in
      Claude's workspace, both KiCad 10); a small script for JLC's
      column names and a correction table of rotations and offsets,
      kept beside the board, not in the library; KiKit only to
      panelize. Why a script: the plot dialog's choices aren't kept
      unless the board is saved after plotting (rev A's silkscreen
      was plotted with "subtract mask", the board file still says no)
- [ ] Rails on the short sides only, with mouse bites placed by us:
      JLC's own rails go on the long sides, one of which is the edge
      connector. Keep tabs off the SD opening, the notch and the
      shield strips
- [ ] At JLC: "Confirm parts placement" and photo confirmation on,
      with a remark naming the parts that have no 3D model (Q1, L2);
      record each correction in the table so a reorder needs none
- [ ] Order: five gift boards, and two or three v1 dev boards with them,
      so the original can retire and a damaged dev board is a reorder
- [ ] Counterfeits: decide part by part from the BOM tool's answer; the
      risk is in the FPGA and the FT2232H. Every board is soak-tested
      before it goes near a shell
- [x] Swap the 12 MHz oscillator for one JLC stocks: a SiT8008, 25 MHz
      (12-14); the gift board's platform needs the 25 MHz clock
- [ ] Later, not for this order: build the BGA's solder mask opening
      into its footprint (0.05 mm, non-solder-mask-defined), not the
      board's global expansion. The opening is part of the BGA's design;
      a board with another global setting would quietly change it

### 3. The hardware Claude, phase 1

A Claude Code agent on the Mac mini, under its own user, that runs the
bench and reports. Phase 1 runs only what's built from master: it doesn't
change the gateware.

- [ ] Its user account, Claude Code under it, a clone of hicart (public,
      so no credentials)
- [ ] The mailbox: a plain folder (not git), numbered messages never
      edited or deleted (`0001-to-bench.md`, `0001-from-bench.md`),
      archived by renaming; connected to the main thread's chat
- [ ] Its section in CLAUDE.md: what's different on the bench, what it
      may do (anything in `make help`; `power-cycle` first, `cold-boot`
      only when JTAG can't reach the board), and why clarity matters here
- [ ] First job: validate something the emulator already passed, by its
      log (`make log`)
- [ ] Later, if needed: the capture device and the Saleae from its
      account (both untested)

Phase 2, once a spare dev board exists: it may change the gateware too;
changes to pins, directions and output enables (`io/`, `phy/`, the
platform) wait for Nelson first.

### 4. Region switching

- [ ] Logic-analyzer traces of the CIC handshake, region right and region
      wrong
- [ ] The CIC's region from a register the MCU sets, in place of the
      firmware's compile-time `GET_REGION()`; a flag when the handshake
      fails
- [ ] The MCU: see the failure, flip the region, write it to the EEPROM
- [ ] A way to choose the starting region from the bench, to start wrong
      on purpose
- [ ] A small adapter on the dev board's PMOD: the EEPROM on two pins, the
      other six passed through to the logic analyzer (which can watch the
      EEPROM too)
- [ ] The platform as a shared base with a subclass per board (Rev A, the
      gift board): each board has its own pin map and its own FPGA. Rev A
      is an LFE5U-12F; the gift board is an LFE5U-25F (JLC stocks the
      LFE5U-25F-7BG256I, not the 12F), so its bitstream is built for the
      25F. The gift board's EEPROM is on B1 (SCL) and B2 (SDA). If the
      boards need different behavior, not just different pins, the design
      gets the configuration too
- [ ] Simulate from the traces; then on the bench, watch a wrong start
      correct itself across a console power cycle (`power-cycle`), and
      the EEPROM path across `cold-boot`
- [ ] Check whether anything in the ROM's header changes by region
- [x] Settle the EEPROM's part and pins before the gift board's layout is
      final: an AT24C02D-STUM, SCL on B1 and SDA on B2, 10k pull-ups (12-14)

### 5. The title screen and the label

- [ ] Talk the concept through: "Ferkovian Brainworms", the spinning
      rainbow umbrella, and other of Alex's images as very simple 3D
- [ ] Memory: the title and the Vines have to live together under 4 MB
      without fragmenting; understand how each allocates, and check it on
      the cart with the heap lines
- [ ] The music
- [ ] The label: one concept with the title; its size from the shell's
      recess; how to print and cut it (templates for N64 labels and
      cut-to-shape print services exist: to look into together)
