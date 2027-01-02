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
6. **The picture and the sound, measured.** On the scope, not judged
   through the capture adapter (added 1-1).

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
- [x] An I2C EEPROM (24C02-class) and what's needed for the PMOD adapter
      (region switching, below): the adapter's boards and a 10 cm 12-pin
      IDC cable ordered 12-19; the EEPROMs (AT24C02D-STUM-T) ordered from
      Mouser 12-21; the rest found in the parts boxes (two right-angle 2x6
      headers, 10k and 100 nF in 0805)
- [x] A second US power supply for the PAL N64: the one bought with it
      was water-damaged inside (seen before it was ever plugged in, 12-21);
      another ordered 12-21. Until it comes, the second NTSC console's
      supply serves
- [x] A composite-to-USB capture adapter that takes PAL, to check the PAL
      N64 works (still boxed) while it can still go back: a second one,
      ordered 12-19 (the first stays in the test harness); arrived 12-20.
      The PAL N64 can be returned until 1-13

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
- [x] Lay out the gift board: move the FPGA and the SD socket, add the
      EEPROM, keep the DNP power pad and the Tag-Connect pads (12-14)
- [x] The fab outputs from one command (`make fab`; `make check`
      compares against the recorded files), so a reorder or a
      change gives the same files every time (12-16): `kicad-cli` for the
      gerbers, drill, BOM and placement (native on the Mac and in
      Claude's workspace, both KiCad 10); a small script for JLC's
      column names and a correction table of rotations and offsets,
      kept beside the board, not in the library; KiKit only to
      panelize. Why a script: the plot dialog's choices aren't kept
      unless the board is saved after plotting (rev A's silkscreen
      was plotted with "subtract mask", the board file still says no)
- [x] Panelized by us (KiKit, reproducible): a 5 mm frame, two tabs a
      side placed clear of the SD opening, the notch and the shield
      strips, mouse bites per JLC's guide, four fiducials (one offset),
      tooling holes. Copper kept 0.5 mm from the edge so bites can go
      anywhere (manufacturing/README.md) (12-16)
- [x] At JLC: "Confirm parts placement" and photo confirmation on,
      with a remark naming the parts that have no 3D model (Q1, L2);
      each correction in `manufacturing/jlc-corrections.csv`, checked
      on a fresh upload (manufacturing/jlc-order.md) (12-16)
- [x] Order the gift boards: five PCBs, two assembled
      (W2026121711535320; production files in `production/rev-a/`)
      (12-16)
- [x] The gift board's first power-up (12-30): out of the frame by flush
      cutters at each tab (not snapped: the BGA); 3V3 not shorted to
      ground; in the harness N64, top off, the second JTAG adapter
      (`FT2232HL`) found the LFE5U-25 (41111043) and the W25Q128
      (EF4018); the gateware for `gift_a` and the player flashed and
      verified; and on the first power cycle the configuration LED lit
      and it booted to the title, then the Vines. JLC built a board that
      works, the 25 MHz oscillator with it (NOTES, "the gift board boots")
- [x] Soak-test the gift boards, then one into a shell, and the region
      test on both consoles with it inside. Begun 12-30, night: in the
      second NTSC console it boots, then crashes, memory going bad all
      over (NOTES, "the gift board crashes in the second NTSC console");
      that comes first now. Was: next, probably first thing
      (12-30, Nelson: "I would love to just see it with my own eyes"). The fit, tried bare (12-30):
      perfect, the post landing in its keepout with room to spare (the
      keepout was very conservative, and could shrink next time)
      Done 1-1: the -09's crash was the boot (Nintendo's IPL3 now); the
      gift board soaked overnight in the -03 on the title, then booted in
      its shell in the PAL console. Left: the shelled cart in an NTSC
      console, a minute's check; and a longer soak before it ships
- [x] JLC's production files: compare them with what we sent (holes,
      outline, tabs, the offset fiducial, copper, mask), then confirm
      the parts placement, then the photo confirmation. Compared (12-19):
      all as sent, but for their usual changes and the mask at 1:1
      (NOTES, "JLC's production files, and the mask at 1:1"). Production
      files and parts placement confirmed, and the advanced options paid,
      12-19; the photo confirmation is still to come. Stuck at data
      preparation through the weekend, then in production 12-21 (the
      breakout nearly done the same day, the gift board on its inner
      layers): no need to ask support
- [ ] Two or three v1 dev boards, so the original can retire and a
      damaged dev board is a reorder
- [x] Counterfeits: this order trusts JLC's parts, the first time (the
      dev board's chips came from Mouser and DigiKey; an LCSC buck
      converter in 2018 was the one fake). The board is simple enough
      to find a bad part, and two assembled boards leave a spare to
      practice rework on. Every board is still soak-tested before it
      goes near a shell (12-17)
- [x] Swap the 12 MHz oscillator for one JLC stocks: a SiT8008, 25 MHz
      (12-14); the gift board's platform needs the 25 MHz clock
- [x] Build the BGA's solder mask opening into its footprint (0.05 mm,
      non-solder-mask-defined), not the board's global expansion. The
      opening is part of the BGA's design; a board with another global
      setting would quietly change it. In the library (c584042) and on
      U1; `make check` shows rev A unchanged (12-18). Undone (12-19):
      JLC's mask is laser-imaged now, and every opening is set 1:1 with
      their copper whatever we draw; the expansion is the fab's to set
      (NOTES, "JLC's production files, and the mask at 1:1")
- [x] Next revision: which way the board faces (decided 12-30). Rev A's
      parts face the back of the console, and that's right: the shell is
      built and opened from the back, so the parts you reach for (the SD
      card, the Tag-Connect) face whoever opens it, with the board still
      in the shell's front half (GIFT-BOARD.md, "Which way the board
      faces"). Nothing flips, and the edge fingers' footprint stays as it
      is; what was reversed was only the layer names
- [ ] Programming a board on the desk, not in a console: 3.3 V from a
      bench supply, current limited, never with the board in a console.
      Into J4 (GND and 3V3) it needs something in its bare holes: no
      soldering (Nelson), and 2-pin pogo clips are hard to find. Or
      through the Tag-Connect: it carries 3V3 on pin 1 and ground on 3,
      5, 7 and 9, and the adapter leaves pin 1 unconnected, so 3.3 V
      into pin 1 on the cable side (an inline 10-pin 1.27 mm breakout;
      the cable's current rating to check) would power and program it
      through one plug, the board still in the shell's front half.
      Mini-grabber leads to banana plugs ordered (12-30). In a console
      it's the harness, top off: the Tag-Connect can't be reached in an
      N64 with its top on

Small things from the order, any spare hour:

- [x] Delete the old branches `gift-rev-a-production` and
      `gift-panel-draft`, and the other merged ones (12-17)
- [x] `jlc-cpl.py`: its error messages give the wrong line numbers
      (they counted only the rows kept, not the file's lines; 12-18)
- [x] A script that compares a fab's production files with ours, layer
      by layer and hole by hole, and reports every change; run before
      every confirmation (the 12-19 comparison, made repeatable):
      `make check-production ZIP=...`, each change named by the rule of
      JLC's process that explains it, the rest flagged. Clean on Y37, and
      it catches a shrunk opening, a missing hole, a moved pad, a missing
      layer and an altered upload (12-19). Copper pours, tracks and
      silkscreen wait for a v2, by rendering
- [ ] A bare board from this order under the microscope: the BGA's mask
      openings against their pads, seen for ourselves

If there's a rev B (1-1: rev A works, and may well be the board that
ships; Nelson half wants to lay out another anyway):

- [ ] Next revision: single-sided or not. Rev A kept the dev board's
      layout (minus the parts not needed); a tighter, single-sided board
      is open, starting with where the FPGA's decoupling can go if it
      can't sit under the BGA
- [ ] Next revision: the board's global solder mask expansion at 0
      (rev A keeps 0.05, so its files stay the same bytes)
- [ ] Next revision: a smaller board, repacked, the FPGA's pins free to
      change for it (rev A kept every assignment but the EEPROM's, so
      the first JLC board would test only their assembly); and with it,
      the cart's interrupt to the console (edge pin 44) routed to an FPGA
      pin. The player polls by design and won't use it (GIFT-BOARD.md,
      "No cart IRQ"), but a board that's re-laid anyway should have it
      (12-29, Nelson: it would bug him to have had the chance and not)
- [ ] Next revision: a line on the silkscreen by the edge, saying which
      way the board goes in (its parts toward the shell's removable half)
- [ ] A `make drc`, and later a JLC rules file citing their capability
      table
- [ ] Someday: the board scripts (check-production.py, jlc-cpl.py,
      make-panel.py) into one shared tools repo, written generic, so the
      next board doesn't copy them

### 3. The hardware Claude, phase 1

Set aside (1-1): the second bench and the two of us at it covered most
of what it was for, and little hardware work is left. Had the JLC boards
come sooner, more would have been handed to it. The items stay, in case:
where it could still earn its keep is a pass at the player's
performance on the real console (Nelson, 1-1), which we haven't done.

A Claude Code agent on the Mac mini, under its own user, that runs the
bench and reports. Phase 1 runs only what's built from master: it doesn't
change the gateware.

Unblocked 12-30: it waited on the dev board being irreplaceable, and the
gift board booting from JLC's hands proved a damaged board is now a
reorder (Nelson: "the path is open"). Where it could help most: careful
measurement and debugging on the real console, beside the emulator.
Open: which computer it runs on, and how it reaches the bench's eyes, the
logic analyzer and the video capture, as well as its hands (make).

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

The cart now notices a refused region and corrects itself, proven on the
bench across a console power cycle (12-20). What's left is remembering
it across the cart's own power-off, and seeing it on Alex's kind of
console.

- [x] Research first: what a handshake failure looks like on the wire.
      The PIF stops the clock right after the CIC's hello (12-20)
- [x] Logic-analyzer traces of the CIC handshake, region right and region
      wrong (12-20, `gateware/tests/captures/`)
- [x] The CIC's region from a register the MCU sets, and a flag when the
      handshake fails: the CIC's own controls (run, region,
      region_failed), held while run is 0 or the console holds /RESET;
      the flag latched by a timer on the seed (12-20; NOTES, "the MCU in
      charge of the CIC", "detecting the wrong region")
- [x] The MCU: see the failure, flip the region (12-20), and keep it in
      the EEPROM's record (12-20; NOTES, "the region, remembered"); so
      far proven only without an EEPROM
- [x] The EEPROM, in three pieces: the register bank, the null backend,
      and the I2C controller, tested against a simulated chip (12-20;
      NOTES, "the EEPROM, in three pieces", "the I2C controller,
      designed"). Rev B's pins have the FPGA's weak pull-ups (12-20)
- [x] Wire the I2C controller to the boards that have an EEPROM (Rev B,
      the gift board), with an open-drain I/O wrapper in the platform and
      a `has_eeprom`, as with `has_log`; Rev A keeps the null backend
      (12-21)
- [x] The EEPROM path on the bench, once the breakout's parts arrive:
      a wrong start corrected, then remembered across `cold-boot`
      (12-28: the adapter's boards, the headers, the 10k and 100 nF are
      here; the EEPROMs came 12-29). The EEPROM holds only the region now.
      Done 12-29, watched on the analyzer (NOTES, "the EEPROM on the
      bench")
- [x] A seed for each power-on, from the MCU: a number kept in the
      EEPROM, which the MCU hands the console when asked and then adds
      one to, so every launch gets a new one (Nelson). For the Vines'
      lap (today seeded by when START is pressed, screens/vines.c), and
      for where the title starts round its scenes (today the order's
      start at every power-on: the mask). A command in the MCU's
      firmware, and the player asking for it at boot. Built 12-29
      (branch seed): the MCU's seed command (4), boot asking once
      (core/seed.h), the title starting at that index round its one
      order, the Vines' lap from it; without one, as before. The console
      counts only on it being different each launch, so the source can
      change. Merged 12-29. The same day the source changed: OSCG, the
      ECP5's own oscillator, drawn fresh each launch on every board, the
      EEPROM count gone (NOTES, "the seed from the ECP5's own
      oscillator"; branch trng). On the bench 12-29, the dev board with
      no EEPROM: three launches, three different seeds, three different
      starts (jacket, gallery, horse). Merged 12-29
- [x] A source of the seed that needs no EEPROM, so the dev board has one
      too (12-29): measured a ring oscillator, then OSCG, which needs no
      loop of ours (NOTES, "the seed from the ECP5's own oscillator")
- [ ] For fun, not a blocker (1-1: it works well as it is): whether the
      title's order of scenes should change each launch too, not only
      where it starts. Today it's one order, found with SCENE_ORDER_SEED,
      which the build checks works for the dissolves
      (scripts/title/scene_order.py)
- [x] Test the PAL console itself (it boots, its games play, through the
      capture adapter) before its return window closes (1-13): it works
      (12-21)
- [x] The whole loop on the PAL console, Alex's kind: a wrong start
      corrected, and remembered
      (1-1: seen many times, the dev board and the gift board moved
      between the consoles all day)
- [x] A way to choose the starting region from the bench, to start wrong
      on purpose (12-22): `make send REGION=ntsc` or `pal`. Only where
      it starts: a refusal still flips it and saves the flip. Without
      it, the saved region, as on the gift; `flash-gateware` refuses it
- [x] Rename the dev board's KiCad project, `cart-ecp5`, to `hicart-dev`
      (12-22; the netlist and BOM the same, every designator kept)
- [x] A small adapter on the dev board's PMOD: the EEPROM on two pins, the
      other six passed through to the logic analyzer (which can watch the
      EEPROM too); its pins decided by Rev B's platform
      (12-19, `platform/dev_b.py`): SCL on D6, SDA on D7, the PMOD's
      top two, with 10k pull-ups on the adapter. Its KiCad project:
      `hardware/breakouts/hicart-eeprom-pmod`: drawn, routed and ordered
      from JLC 12-19. It plugs into J6 through the IDC cable, so its J1 and
      J2 use J6's own footprint (a socket's, with a header soldered in): a
      header's footprint mirrored the ends, and 3V3 would have met D0.
      Before power: beep the cable end to end, pin 8 to pin 8 and not to 7.
      Built 12-29 and on the dev board for good: the bench's board is
      dev_b now (bench.env)
- [x] The platform as a shared base with a subclass per board (Rev A, the
      gift board). The base, Rev A and Rev B (Rev A with the EEPROM's
      adapter) done (12-19, `platform/base.py`, `dev_a.py`, `dev_b.py`);
      the gift board's done too (12-19, `gift_a.py`, checked against the
      board file). The top builds only what a board has (12-19: optional
      wrappers, has_log, DebugIO); the cart builds for all three, and
      make chooses the board (12-21: BOARD in bench.env, or on the
      command line, e.g. make run-player BOARD=dev_b). Each board has its own pin map and its own FPGA. Rev A
      is an LFE5U-12F; the gift board is an LFE5U-25F (JLC stocks the
      LFE5U-25F-7BG256I, not the 12F), so its bitstream is built for the
      25F. The gift board's EEPROM is on B1 (SCL) and B2 (SDA). If the
      boards need different behavior, not just different pins, the design
      gets the configuration too
- [x] Check whether anything in the ROM's header changes by region
      (12-22): nothing to change. Its country byte (0x3E) is a label the
      console never checks; our ROM leaves it 0, as libdragon does, and
      a ROM patched to say PAL booted on the NTSC console (NOTES, "the
      ROM's header and the region")
- [ ] Setting up the gift: before it ships, its last boot in the PAL
      console, so it has saved PAL and Alex's first power-on isn't the one
      that learns the region (the first boot after a change of region
      fails, by design) (1-1)
- [ ] Someday, for fun: tell the console's region before the CIC's hello,
      by measuring a clock at the cart slot that comes from the console's
      crystal, if one reaches the slot (PAL and NTSC consoles run from
      different crystals). Check the cart's pinout first (1-1)
- [x] Settle the EEPROM's part and pins before the gift board's layout is
      final: an AT24C02D-STUM, SCL on B1 and SDA on B2, 10k pull-ups (12-14)
- [ ] Only if we ever see a hang after the reset button: a timeout
      around the reset command, as SummerCart has. The button only pulses
      /NMI (measured 12-20), so a CIC stuck while the console stays on is
      freed only by power-off. Reset worked every time on 12-20

### 5. The title screen and the label

- [x] Talk the concept through: "Ferkovian Brainworms", the spinning
      rainbow umbrella, and other of Alex's images as very simple 3D
      (12-17 to 12-25: seven scenes made with other Claudes, the title's
      layout, Crown; art/scenes, and NOTES)
- [x] The title's own work, step by step: docs/TITLE.md's plan, steps 1
      to 6: the scenes as files, the cart's seven, the dissolve, into the
      player, and the title project dismantled (12-28: the player's
      title alone does its jobs; NOTES, 12-28)
- [x] Memory: the title and the Vines live together under 4 MB without
      fragmenting (12-28: the front door test, logo, title, Vines and
      back five times, the heap settled and everything given back; on
      the cart too, each screen with its own display, newlib's own
      memory in a pool of its own)
- [ ] The scenes' framing, a few small reframes: each its `shot.json`,
      ours to change (art/scenes/README.md, "The shot is ours")
- [ ] Measure where the card's and the PI's time goes before deciding on
      pipelining them (12-30, Nelson: "I don't really have a sense of where
      time goes"): a timestamp at each transfer's submit, admission, card
      read done and copy done, into a small ring, dumped through the log
      and drawn as a timeline, a lane each for the card and the PI, while
      Vines flip, in ares and on the cart. Pipelining can only win back the
      time the card sits idle during a copy; if that's much, the gateware
      lever from October (a buffer offset, two halves) is worth building.
      Nelson expects to go there anyway (12-30), a larger SD buffer with
      reads and copies pipelined, out of curiosity to see it work: the
      measurement shows what it buys, and through his two lenses (how fast
      a flip shows its first frame, again and again; whether a higher
      bitrate would play, more likely the decoder's limit). `io` stays one
      file meanwhile (NOTES, "three small, sure things")
- [ ] The chair's scene, more detail: break up the background, so a
      floor and a wall meet somewhere behind it (12-29, Nelson)
- [ ] One more scene: another of Alex's images, the tissue paper and the
      glasses, made by another model from a brief, as the seven were
- [ ] The title's lettering: the stand-in (Bungee, gold, Crown) is
      growing on Nelson, but other options are worth a look; likely
      decided together with the label, which shares it
- [ ] The music: a longer track for the title, perhaps (12-30). And
      libdragon's VADPCM encoder (upstream is n64brew/realitydevkit now):
      PR #14, "audioconv64: add VADPCM beam-search refinement", open since
      11-08, refines the encoding after the first pass (an option,
      `vadpcm,beam=true`); playback cost and memory the same, encoding
      much slower; its author aims at lower compression levels being
      usable, measured by ear and a local model. To try on our music and
      the Vines' audio before cherry-picking into our fork, and its
      license (MPL, to change, the thread says) to check first
- [ ] The blip and the chime are stand-ins: real sounds for the logo and
      START to find or make (12-30)
- [ ] One path for the media (12-29, Nelson: "I am the kind of person
      that wants to chase uniformity"): every file the player reads goes
      through one door, `rom:` or `card:`, with one queue behind it, the
      I/O layer's, so where a file lives is only its name. Not a fix: the
      fork's PI queue keeps DFS and our reads apart today (NOTES, "The
      PI, both sides"). But today there are three ways in: the Vines
      through `card_file` and the I/O layer; the scenes through
      `rom_file`, the card's shape with its own queue (TITLE.md, "Reading
      it: the player's door"; whether it joins `io`'s queue was left for
      later, 12-28); the sounds straight to libdragon (`wav64_load`). And
      a scene from the ROM is one read of the rest of the file, which the
      music's reads wait behind; one queue lets the music go first by its
      runway. In steps, each proven the same: `rom_file`'s reads into the
      I/O layer's queue, a second source; one door for both volumes;
      streams from either volume, the title's music one of them, the
      blip and chime read whole through the door. Then, last, where the
      files live: the scenes and the title's music on the card for the
      final build (in the ROM while we develop); the blip and the chime,
      the logo's and START's, stay in the ROM (Nelson: no reason not to).
      What the card buys is one place and a smaller program, not updates:
      the card is sealed in the cart. The card's already up before the
      title (boot mounts it and reads the feed). Step 1 done 12-29
      (branch one-path-1; NOTES, "one path for the media, step 1");
      step 2 done 12-30, the door, `io/file.h` (branches one-path-2 and
      one-path-3; NOTES, "one path, step 2's last piece"). Step 3, nothing
      blocking it (12-30): a scene's ROM read in pieces, so other reads go
      between (the piece's size a choice, the timeline to inform it); the
      title's music through a stream of `rom:/title-loop.wav64` and the
      reader the Vines' audio uses, instead of `wav64_load` streaming
      through DFS outside the line (the stream's circle makes the loop
      free; its slots need room in the title's memory); a stream test on
      a ROM file (the stream's last-piece arithmetic was readied for one
      12-30); the blip and chime read whole through the door
- [ ] The label: one concept with the title; its size from the shell's
      recess; how to print and cut it (templates for N64 labels and
      cut-to-shape print services exist: to look into together). With
      the cart seated, the front label's lower part sits below the
      console's top, out of sight (12-30, Nelson): measure how much hides,
      and keep what matters (the title, the art's subject) above that line
  - [x] Its shape (1-1): the gift shell's recess is about 56 x 64 mm at
        its widest and tallest, its top edge curved and its corners
        rounded (more than calipers can take). Stone Age Gamer's
        EverDrive64 template (a PNG with cut line and safe zone; 54.9 x
        62.0 mm, bottom corners 3.81 mm), printed at true size and cut out,
        fits it nearly perfectly: even margins, the corners close but not
        exact. Good enough to start from; a pencil rubbing of the recess
        would give its exact corners if ever needed
  - [ ] A plain mock-up label, printed somewhere real, in hand, applied
        to a shell: to know it can be done before designing the real
        one. A tight fit, so several spares (apply from the top: peel
        the top of the backing, set the top edge and corners, then the
        rest)
  - [ ] Then the real design, with the title

### 6. The picture and the sound, measured

On the scope and with scripts/composite.py, not through the capture
adapter, which adjusts its own levels (NOTES, "PAL's pale color is the
console and the adapter, not us", and "PAL's color, measured").

- [x] PAL's washed-out color (1-1): not ours. The PAL signal has more
      color than the standard, with the right hues; the paleness is the
      adapter. The color bars kept as their own ROM, software/bars
- [ ] The same captures terminated, as a TV loads the output: the 50-ohm
      feed-through on the scope's input (the ratios don't care whether
      it's 50 or 75), the BNC-to-RCA adapters arriving Sunday 1-3. To
      see whether the PAL console's differential gain and its small sync
      are real under load
- [ ] The Vines' color through the whole chain (Nelson, 1-1: black level
      and gamma, never checked): a test Vine of bars and a gray ramp,
      mastered and carded exactly as the Vines are, played by the player,
      its line captured and decoded. Black, white, the ramp's steps and
      the colors against what went in show whether mastering, the video
      decoder's conversion and the VI keep them. Two ways black goes
      wrong, to look for: setup (black 7.5 IRE above blanking in North
      American NTSC; the N64 measured none, as in Japan and PAL), and the
      digital range (video's Y from 16 to 235, not 0 to 255: taken for
      full range, it lifts black and washes the picture out)
- [ ] Audio against video: a "flash and beep" Vine (one frame white, a
      tone starting on the same frame), the gap between them measured at
      the connectors, on both standards
- [ ] Someday, if it matters: whether the adapter tags PAL and NTSC with
      different color spaces or ranges (a couple of seconds recorded from
      each, the files' tags read), and whether its webcam controls can
      turn its automatic levels off

### The gateware, tidied (any spare hour)

Much of it is from before the build process, for poking around. Each its
own small step, proven like any refactor.

- [x] Programming out of the platform: `toolchain_program` and the
      `ecpprog` requirement go (the top Makefile, reading `bench.env`, is
      what touches the cart), and with them the stand-in CLAUDE.md asks for
- [x] The debug designs in `design/` (`flash`, `uart`, `ila`, `remote`,
      `uart_write`), barely used: removed (12-19)
- [x] The HyperRAM controller (`controller/hyperram.py`, mostly from LUNA,
      never used) and its tests: out
- [x] `debug.pmod` to `debug.probes`, out through a board's `probes`
      pins; `hicart.debug` a module (12-19)
- [ ] The PI bridge's known bugs (Nelson, 1-1). Not found written
      down in NOTES, the code's comments or Claude's notes (searched 1-1);
      the nearest is a plan from 10-5, never built as far as we can tell:
      sticky error flags the MCU can read and clear, for an ACK that
      comes late and for a new cycle while the last is still open.
      Nelson (1-1): those are the two, conditions the bridge neither
      detects nor handles, which might leave it in an inconsistent state
      if they ever happened (say the console closing a cycle early);
      never seen, and at today's bus speed it works. The one component
      he's least happy with, written quickly. Undecided whether to touch
      something so fundamental this late: it has good tests (an
      integration test reads through it all the way to the flash), and a
      fix would need a long soak before it could be trusted. It would feel
      good to have it right
- [ ] The probe pins as plain outputs (`dir="o"`, no `oe`):
      changes the buffers, so checked on the bench
- [x] The CIC cleaned up (12-20): its processor named `cpu`, not `mcu`;
      the GPIO peripheral replaced by two plain registers (`pins`,
      `drive`); one synchronizer for the console's /RESET
- [x] The clock frequencies from one place (12-22): the domain
      generator sets them, the top hands each down. The PI bridge's
      delays and the CIC's timeout are times now; the FT245's timings
      are worked out from the FT2232H's datasheet, which turned up a
      data hold it broke on every write (fixed)
- [x] Synchronizers at the edge (12-22; NOTES, "the edge, PHYs and
      controllers"): the I/O components are PHYs, each in its
      controller's clock; the SD card's card-detect moved into its
      controller's clock (it ran in the other one); the FT245's
      synchronizers into its PHY; the cartridge edge as four resources
      and four PHYs, the CIC's synchronizers in its PHY; /RESET
      synchronized once by the top (/NMI has no listener yet). Each
      step proven and checked on the bench
- [x] The clock domains named for what they serve (12-22): `host` and
      `host_neg` (80 MHz), `sys` (40 MHz), and no default domain at the
      top, so nothing lands in a clock by accident. It turned up the SD
      buffer's ack, in the default domain rather than the host one it's
      given (right only by the old name). The same bitstream
- [ ] Only if it earns its keep: a formal equivalence check,
      `make gateware-equiv BASE=<ref>`, for refactors that move logic
      between modules. Prototyped (12-22, branch `gateware-equiv`): Yosys
      proves all but a few points, then stops at the vendor primitives
      (the PLL, the flash's clock gate and clock pin); next to try is
      cutting them out rather than modelling them
- [x] The older signatures (`PISignature`, `CICSignature`,
      `FlashSignature` and the rest) as `wiring.Signature` subclasses,
      proven by the same bytes (NOTES, "the EEPROM, in three pieces"):
      all seven (12-21), the same bitstream
