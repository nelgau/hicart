# Lab notebook

Running notes: what we tried, what we measured, what we decided.
Newest entries at the top.

## 2027-01-01, evening: PAL's color, measured

The afternoon's conclusion rested on an adapter that adjusts its own
levels. So: the color bars (software/bars) on the scope, one whole line
captured as data (the SDS1104X-E saves CSV: 70,000 samples at 1 ns), and
scripts/composite.py decoding it, the way the standards define the
signal: brightness against the sync's depth, color against the burst's
amplitude, hue against the burst's phase. No TV, no adapter. The
captures are in ~/Claude/hicart-crash/waveform/ (CB-NTSC, CB-PAL,
CB-PAL-2), unterminated.

- NTSC (the -03): textbook. Color 0.94 to 1.03 of the standard on every
  bar, flat; hue within 7 degrees (most within 2); brightness 0.92 of the
  standard, the same on every bar; black on the blanking level (no setup).
- PAL (the (P)-01): hue within 6 degrees on both captures (they caught
  the two phases of PAL's switching line, and both decode). White right
  on (0.99, 1.02). But color above the standard, and growing with the
  bar's brightness: 1.08 on blue up to 1.78 on yellow; the burst 1.35
  times the sync's depth (the standard: equal); the colored bars a little
  dark (0.78 to 0.94). Color that grows with brightness is differential
  gain: the console's video chip, not anything the software sets (Mario
  goes through the same chip, and its sync and burst measured the same
  heights as ours).

So the PAL signal isn't short of color anywhere: it has more than the
standard, with the right hues. The paleness through the adapter is the
adapter. Still to do: the same captures terminated in 75 ohms, as a TV
loads the output (the PAL console's sync, 340 mV unterminated against
the NTSC console's 640, makes us want to see it loaded); the parts are
here.

Two things on the way. Averaging on the scope cancels the color (the
subcarrier isn't locked to the lines): captures are single, in normal
acquisition. And the PAL bench's 1 MHz noise on the video came in over
the dev board's USB and JTAG cables: with both unplugged, a clean signal
(CB-PAL-2). A ground loop through the bench; the gift board has neither
cable.

## 2027-01-01, afternoon: PAL's pale color is the console and the adapter, not us

On the PAL console our picture looked washed out through the capture
adapter (the cheap composite one, a MacroSilicon chip that presents
itself as a webcam), where Mario's didn't. Measured, matched captures of
the same title scene: PAL about 63% of NTSC's saturation (four scenes);
the Vines about 69%. Mario's title screen loses about 21% through the
same adapter. The captures and the measurements are in
~/Claude/hicart-crash/video/. The experiments below (HI_PAL_AREA,
HI_VI_DUMP, HI_GAMMA, bars drawn over the title) were switches on a
branch, `pal-area`, never merged, and retired the same day: each found
its place or its answer. The bars became their own ROM (software/bars),
with the register dump built in; the picture's area and gamma were ruled
out; the results are here.

What we ruled out, in order:

- The burst. A first lead, from Perfect Dark's decompiled libultra
  (BURST(58, 30, 4, 69)), was wrong for Mario: Super Mario 64's own (the
  sm64 decompilation, EU build) is libdragon's. On the scope (10x probe
  on the RCA plug, unterminated, the scope's PAL video trigger, burst
  measured on its band at half height with persistence on): ours, sync
  4.68 us, sync to burst 5.19 us, burst 2.81 us (13 cycles, the
  subcarrier about 4.46 MHz to cursor precision, so PAL's 4.43); Mario's
  4.68, 5.20, 2.82. The same.
- The VI's timing. Every timing register libdragon sets for PAL equals
  SM64's osViModePalLan1: burst 0404233a, vSync 271, hSync 00150c69,
  leap 0c6f0c6e, hStart 00800300, vBurst 0009026b. HI_VI_DUMP read
  them back from the hardware: the same. (I first read the line length
  as different; it isn't, libdragon's encoding has a -1.) Two things
  differ: the picture's area and VI_CTRL.
- The picture's area: Nintendo's runs from half-line 95 to 569,
  libdragon's from 45 to 621 (why the adapter captured Mario's frame
  shorter). HI_PAL_AREA letterboxed ours into it: saturation unchanged
  (0.360 against 0.364).
- Gamma: SM64's VI_CTRL (0x311e) has gamma and gamma dither on, ours off.
  HI_GAMMA turned them on: paler on both consoles, and PAL still 62% of
  NTSC (Nelson's point: the ratio is what counts). Ours off is right.
- The title's drawing: the Vines (32 bits, no dither) are pale too.

What the signal shows:

- Full-strength color bars (HI_BARS=1, 75%, full height, so any line
  will do) through the same adapter: NTSC and PAL within 1-2% on every
  bar. On the scope, PAL: burst 468 mV, yellow 1.22 V, red 1.18 V, cyan
  1.5 V (red and cyan should match; unterminated, a photo's reading,
  left for now).
- At the same scale (500 mV a division), the PAL console's sync and
  white are about half as tall as the NTSC console's, the burst and the
  color about the same. Mario's sync and burst on the PAL console are
  the heights ours are: it's the console. (A ripple on the early PAL
  traces was the probe's cable picking up something; moved, gone.)
- Pastel bars (HI_BARS=2: each bar's brightness, a quarter of its
  color): on PAL the captured pastels are 0.23-0.28 of the full bars, a
  quarter, so weak color isn't trimmed (no coring). What's different on
  PAL is brightness: at the same color, brighter, blacks lifted (white
  197 against 174, black 22 against 11). Brighter with the same color
  reads as paler.
- The adapter adjusts its levels to what's on the screen: the same
  black, (0, 0, 0), captures at 0 under the full bars and 11 under the
  pastels on NTSC, 10 and 22 on PAL. So its absolute levels mean little;
  only the same screen on both consoles compares fairly.

So, as far as we can measure, our PAL signal is Mario's, and the
paleness is this console's levels (a small sync, so a decoder turns the
brightness up and not the color) and this adapter's processing. Not a
bug of ours. The final word is a display we trust, Mario and ours one
after the other on it (calibration doesn't matter for that). Left open:
whether the adapter tags PAL and NTSC with different color spaces or
ranges (a couple of seconds recorded from each, the files' tags read);
whether its webcam controls can turn its automatic levels off; red
against cyan on the scope.

On the way: after `make flash-player` the FPGA isn't configured again
until something does it; on the dev board, powered over USB, a console
power cycle doesn't, so it's `make run-player` (flash, send,
power-cycle). And the first boot after a change of region fails by
design (that's how the cart learns it): the gift board's last boot
before it ships goes in the PAL console (PLAN, "Region switching").

## 2027-01-01, late morning: both soaks held overnight, and PAL boots

The -09, the dev board on the Vines with Nintendo's boot: up from 4:30
pm on the 31st to about 10:50 am, no fault in the log
(player-09-nintendo-boot-3.log). Leaving the Vines for the title, the
player printed "rdp: 1948619 frames lent, 1948619 released": every
frame given back, about 18 hours at 30 a second. The -03, the gift board
from flash, on the title from about 7 pm: still running and answering
in the morning.

The PAL console is an NUS-CPU(P)-01 (two RAM chips, like the -03). The
gift board, in its shell, from its own flash, booted in it (its first
boot failed, as it does after a change of region; the second booted),
and so did the dev board: "TV: PAL, 49.920 Hz". The region switching
works. What was left was the color (the entry above).

## 2026-12-31, evening: the player holds in the -09 with Nintendo's IPL3

The cart's ROM booting with Nintendo's IPL3 (`make run-player
IPL3=nintendo`; the build said "Nintendo's 6102/7101 IPL3 in, checksum
85fdb852 885acc34"; nothing in the player touching the RI), on the dev
board in the -09, from 4:30 pm: the title for 16 minutes, then the
Vines, still playing and paging at 6:55 pm, no fault
(~/Claude/hicart-crash/logs/player-09-nintendo-boot-2.log; the player
only logs when a Vine opens, so the log goes quiet while one plays on).
Left running overnight.

A first try at it didn't count (player-09-nintendo-boot.log): an
assertion, "no ROM" for horse-002b.scene, the seventh time it loaded,
just as Nelson brushed the short ribbon cable from the dev board to its
EEPROM breakout, which can move the board in the slot. Unlike every
crash before it, a clean, checked failure of a ROM read; a dev bench's
hazard (the gift board has no cable, and sits in its shell).

So the fix is the boot: the cart's ROM boots the way the commercial
games do, and the build makes that the default (IPL3=libdragon only by
name). The RAM test stays (software/ramtest), and so does HI_RI_AUTO, an
experiment, for now.

## 2026-12-31, ~3:45 pm: the RAM test boots through Nintendo's IPL3

`make ramtest IPL3=nintendo` and run-testrom, on the dev board in the
-09: it booted first try, through Nintendo's IPL3, our stage 1 and
libdragon's stages 2 and 3, and ran (325 passes, no errors, when first
read). What Nintendo's IPL3 left, as the test reads it: RI config 0x40
(no help from the test; "as the boot code left it"), RI mode 0e, select
14, refresh 001e3634, latency 0f, both chips (NEC) at current 23.
libdragon's left 0x20, refresh 001f3634, and current 24: the RI's mode
is the difference that matters; the chips' current is one step apart;
the refresh word's one differing bit may be the bank being refreshed at
that moment (to look up).

The player next: `make run-player IPL3=nintendo` builds the cart's ROM
the same way (only that ROM; the tests keep libdragon's boot).

## 2026-12-31, late afternoon: the stage after Nintendo's IPL3, drafted

In the libdragon fork (branch nintendo-boot): boot/ipl3_nintendo.c and
its linker script, `make NINTENDO=1` in boot/, giving
bin/ipl3_nintendo.z64 (7120 bytes; built output, not in git, as the
fork's .gitignore has it): a header with boot address 0x80000400,
0x40-0x1000 empty for Nintendo's IPL3, our stage 1 at 0x1000 (448 bytes,
run from RDRAM at 0x80000400), then libdragon's stages 2 and 3 with
their sources unchanged. One thing found on the way: libdragon's stage
2 calls three of stage 1's functions far, at their DMEM addresses
(entropy_add, entropy_get, rsp_bzero_async); after Nintendo's IPL3,
DMEM holds none of them, so here they sit in ROM beside stage 3, called
far just the same. Nintendo's IPL3 leaves DMEM and IMEM cleared and its
flags at 0x80000300 (osTvType), 304 (osRomType), 30C (osResetType), 318
(osMemSize), which stage 1 turns into libdragon's boot flags in DMEM.

Built, not run. Still to do: the ROM's assembly (n64tool's --header
with this file, then Nintendo's IPL3 into 0x40-0x1000 and the header's
checksum over 1 MiB from 0x1000, by software/ipl3/ipl3.py), a first run
in ares, then the cart.

## 2026-12-31, late afternoon: 0x40 clean in the -03 too; the IPL3's tool

The RAM test with RI_CONFIG=0x40, on the gift board in the -03 (watched
on the screen; no log there): 1650 passes from 3:00 pm, about 20
minutes, no errors. So the automatic mode is clean on both consoles we
have; the burst corruption libdragon's comment warns of didn't show.

software/ipl3/ipl3.py, path A's first piece: `check ROM` names a ROM's
IPL3 (the 6102/7101 one is known by the CRC32 of its bytes, 90bb6cb5,
as the ROM tools of the time knew it, and now by a SHA-256 too) and
recomputes the header checksum that IPL3 checks (1 MiB from 0x1000, the
6102/7101 seed f8ca4ddc); `extract ROM OUT` writes the IPL3 out, only if
it's the known one. Its self-check, on Nelson's sm64.z64 (run on the
Mac, read-only; only hashes came back): the 6102/7101 IPL3, sha256
61e88238...c46e, and the computed checksum 635a2bff 8b022326, the same
as the ROM's header. Our player and the old hicart-loop ROM carry
libdragon's IPL3 (other CRC32s) and a header checksum of zero, as
libdragon's boot doesn't check one.

## 2026-12-31, afternoon: the boot with Nintendo's IPL3, mapped (a plan, not built)

What libdragon's IPL3 is (software/libdragon/boot/, its README and the
comments in ipl3.c and loader.c), and how Nintendo's would slot in.

libdragon's boot is three stages. Stage 1 (ipl3.c, in the 4 KiB at
0x40 the PIF copies to DMEM) sets the RDRAM up (rdram.c), clears it with
the RSP, copies stage 2 from ROM to the top of RDRAM and jumps there.
Stage 2 (loader.c) scans the ROM from 0x10001000, in 256-byte steps, for
the ELF's magic, loads its PT_LOAD segments (decompressing), and writes
the boot flags at the start of DMEM: memory size, 32 bits of entropy,
ROM type, TV type, reset type, console type, the ELF's offset. Stage 3
(cleanup.c) runs from ROM: tells the PIF the boot is done (Nintendo's
IPL3 leaves that to the game, libdragon's runtime to its IPL3) and jumps
to the ELF's entry. Stage 1 already has a path for RDRAM that someone
else set up (RI_SELECT not 0, as after a warm boot): it skips
rdram_init, sizes the RAM by probing each 2 MiB, clears it and goes on.

Nintendo's IPL3 (6102/7101, one for both regions) sets the RDRAM up,
copies 1 MiB from ROM 0x1000 to the header's entry point, checks it
against the header's checksum (a known algorithm, the 6102 seed), leaves
its boot flags in low RDRAM (0x80000300 TV type, 0x80000304 ROM type,
0x8000030C reset type, 0x80000318 memory size) and jumps.

So, path A, the decided one: ROM 0x40 holds Nintendo's IPL3, from a ROM
of Nelson's in roms/ (its hash checked, never in git). At 0x1000, a
small stage of ours, built for the header's entry point: it reads
Nintendo's flags from low RDRAM, clears RAM as libdragon's stage 1 does,
copies libdragon's stage 2 (unchanged) to the top of RDRAM, fills
DMEM's boot flags as stage 1 would (entropy from the CPU's counter), and
jumps to it; stage 2 finds our ELF after it, and stage 3, linked to
where it sits in our ROM, ends the boot. The build computes the header's
checksum over that 1 MiB. Nintendo's code does the one thing we can't
test, the RAM's setup; everything after it is libdragon's, as now.

Path B, smaller, for the record: libdragon's development layout puts a
signed trampoline at 0x40 that loads an unsigned IPL3 from 0x1040, so
libdragon's own IPL3, rebuilt with RI_CONFIG at 0x40, would boot with
no signing. One value changed, but the rest of the RAM's setup stays
libdragon's (its own calibration of the chips), which is what Nelson
doesn't want to trust untested.

## 2026-12-31, afternoon: the player holds in the -09, with the RI automatic

The player built with HI_RI_AUTO=1 (the RI's current set to automatic
first thing at boot; its log's first line, "RI_CONFIG reads 00000040",
says the switch is in) ran in the -09 from 1:08 pm: the title for about
17 minutes, then the Vines, playing on, past 2:50 pm. Over an hour and
40 minutes, no fault (~/Claude/hicart-crash/logs/player-09-ri-auto-2.log).
At libdragon's setting the same player never lasted more than a few
minutes there, usually one or two. So the RI's current is the player's
crash too, not only the RAM test's.

A first try at this run didn't count: on the Mac the player builds in
the libdragon CLI's container, which didn't see HI_RI_AUTO, so the old
player ran and crashed at once (player-09-ri-auto.log; no string of the
switch in its ELF, an empty stamp). The player's Makefile now hands the
switch down by name.

HI_RI_AUTO stays an experiment. The fix decided on (Nelson): boot the
way the commercial games do, with Nintendo's IPL3, the one setup tested
on every console, rather than any value we choose and can test on only
our own consoles. Nintendo's IPL3 sets up the RAM, loads the ROM's first
MiB to the header's entry point, checks it against the header's
checksum and jumps; so a small loader goes there, which loads our ELF as
libdragon's IPL3 does now (its loader is in C, in libdragon's boot/).
The IPL3 comes from a ROM of Nelson's own in roms/, never from git,
checked against a known hash. One serves both regions: the CIC 6102
(NTSC) and 7101 (PAL) share an IPL3 (decompals/N64-IPL builds
`ipl3.6102_7101`), so Mario's covers Alex's console too. Still to do before trusting it: the RAM test at
0x40 in the -03 as well (libdragon's comment warns of burst corruption
in the automatic mode), and the PAL console.

## 2026-12-31, early afternoon: the RI's current is the difference

Two runs of the RAM test in the -09, the same ROM but for RI_CONFIG
(logs in ~/Claude/hicart-crash/logs/):
- As libdragon's IPL3 leaves it, RI_CONFIG 0x20 (read back so), manual:
  15 errors in 1697 passes (about 21 minutes). Every one an `rdp copy`;
  all 17 flipped bits at byte 10 of a 16-byte block, all 0 to 1, every
  bit from 8 to 15 seen; 8 errors on the first die, 7 on the second. Both
  dies' chips (NEC, manufacturer 5) read back current 24.
- With RI_CONFIG 0x40 set at the test's start, Nintendo's automatic
  mode (read back 0x40): 0 errors in 1748 passes (about 22 minutes).
At the first run's rate the second would have expected about 15; none in
it is very unlikely by chance (e^-15). Both dies failing alike pointed at
what they share, the channel and the RI, and the RI's current is the one
setting where Mario's boot and ours differ. On this console, Nintendo's
setting holds and libdragon's doesn't.

Still to know: whether the player stops crashing in the -09 with the RI
set to 0x40 (the real question); whether 0x40 is as clean in the -03,
and doesn't bring the burst corruption libdragon's comment warns of
(Nintendo shipped it in every game, but that comment came from
somewhere); and where the fix should live (at our program's start, or
in the IPL3, whose checksum the CIC holds it to).

## 2026-12-31, noon: bit flips under the RDP, always in one place

The RAM test with the RCP working ran in the -09 for about half an hour
(1383 passes): ten errors, every one an `rdp copy`, and none in the
CPU's part or in a source the RDP read. All ten share a pattern:
- the word is at offset 8 of its 16-byte block, and every flipped bit is
  in bits 8-15: byte 10 of the block, every time;
- every flipped bit was a 0 read back as a 1 (bits 8 to 14 seen so far);
- one, two or three bits at once, in that byte.
The RDRAM moves a byte at a time over its narrow bus, so byte 10 is one
moment of a transfer: several data lines failing at the same moment,
one way only, is a margin at that moment, not a bad line or noise.
About one error every three minutes here.

libdragon's IPL3 (software/libdragon/boot/rdram.c) sets the RI's own
drive current by hand, RI_CONFIG = 0x20, "the middle of the range", on
every console: its comment says the automatic calibration "has a
hardware bug (it might cause corruptions in burst data transfers when
many 1s have previously been on the bus)". The define
RI_CONFIG_AUTO_CALIBRATION 0x40 matches Nintendo's IPL3, which does use
the automatic mode (decompals/N64-IPL, src/ipl3.s: `ori t1, zero,
RI_CONFIG_CC_AUTO` into RI_CONFIG, "set current control to automatic",
then a wait of 8000 loops, 8800 in the x103/x106 variants, then
RI_CURRENT_LOAD). So on this one setting, Mario's boot and ours differ. Each RDRAM
chip's own current it calibrates with its own search (all-ones written,
set bits read back per current level, a weighted sum times 2.2, then
mapped into the chip's automatic mode). The -09's one package holds two
2 MiB dies, which it sees as two chips.

So the test now shows what the boot code left (RI_CONFIG and the RI's
other registers read back, each chip's current and manufacturer from its
registers), puts the RCP's images at each end of RAM in turn (one die,
then the other), counts the flipped bits by their byte in a 16-byte
block, by bit, by direction and by die, and takes RI_CONFIG=0x.. at
build time to set the RI's current before anything else
(`make ramtest RI_CONFIG=0x40`). ares fakes the chips' registers, so
what they hold is only worth reading on the console.

## 2026-12-31, late morning: what ran in the -09, and what didn't

Three runs on the dev board in the -09, after the crash below:
- Mario 64, from our cart (`make run-testrom REGION=ntsc`): five minutes
  and more of play, into the first level, the PI light busier than at
  our title. No fault. Our cart bus, the PI bridge, the slot and the
  -09's power look innocent.
- The RAM test: past 105 passes, no errors. The -09's one RDRAM chip,
  as libdragon's IPL3 sets it up, holds what the CPU writes, uncached
  and through the cache.
- The title alone (`make title`, the cart's seven scenes, no audio, no
  SD): round 5 of the scenes, about nine minutes, then a crash (kept in
  ~/Claude/hicart-crash/logs/title-alone-09-1.log). display_get, waiting
  for a framebuffer, gave up and called libdragon's RSP crash report,
  and the report itself faulted: strlen on 0x778 in its snprintf
  (rsp.c:300), a name it read from the RSP's state being garbage. So the
  RSP or the RDP stopped, and what the RSP held was wrong. Like last
  night's RSP crash in the mpeg1 ucode, and the brick-pattern freeze.

So audio isn't needed for it: it took the title alone nine minutes
where the player takes one or two. What passed used the RAM from the
CPU alone (the RAM test), or booted with Nintendo's IPL3 and ran
libultra (Mario). What fails boots with libdragon's IPL3 and has the RSP
and RDP moving data in RDRAM. Next: the RAM test with the RCP working
too (RSP DMAs and RDP fills, checked), still on libdragon's IPL3.

The RAM test now has the RCP working too: the first 1.1 MB of its block
is the RCP's (three 320x256 RGBA16 sources, their destinations, and one
to fill), touched by the CPU only uncached. Each pass the CPU writes
random sources, the RDP copies each into its destination eight times
(rdpq_tex_blit in copy mode: RDRAM through TMEM and back) and fills the
last with a flat color, all queued through the RSP, while the CPU tests
the rest of the block; then the copies, the sources and the fill are
checked (rdp copy, rdp src, rdp fill). In ares: no errors, a pass in
about 0.8 s; with one image's copy left out on purpose, its errors show,
so the check sees what the RDP did.

## 2026-12-31, morning: the crash in the log, and a RAM test

With the -09's bench complete (Auto Login set on its iBoot: URL
commands without credentials need it, and a reset clears it), `make log`
caught the crash whole (kept outside the repo, in Nelson's
~/Claude/hicart-crash/logs/crash-09-1.log). The same crash as the night
before: the FPU's invalid operation on the multiply in speaker_play
(speaker.c:37, `mul.d $f0,$f0,$f20`), in the title, loading its fourth
scene. What the build (2eade5f's hicart.elf) says about it:
- speaker_play copies its `wait` argument from a1 into $f20 on entry
  (`dmtc1 a1,$f20`, o64 passing the double in a GPR). $f20 held
  ffffffff80021ec0: the address of start_on_this_sample, sign-extended,
  where a double should be.
- speaker_play has one caller, in player.c, but the title never reaches
  it. Its saved return address is speaker_mix+0x10, just after
  `jal audio_get_queued_buffers`: a call meant for that function
  arrived in speaker_play, with a stale a1. The ELF's speaker_mix is
  right, so either the instruction or the stack's return address came
  back wrong from memory. The program as written can't do this.
- s4 = fefefefe isn't a clue: title_play writes that into a local of its
  own. s3 = 80083840 is a pointer into a constant table (`blanks`).

So the corruption is below our code: the RAM, the path to it, or how it
was set up, more than the cart bus (a lean, not a finding). Two tests to
split it: Mario on the dev board in the -09 (Nintendo's boot code, our
cart bus), and the RAM test, software/ramtest: the player's libdragon
and boot code, nothing on the cart after boot. It takes the largest
block the heap gives (0x0c0640-0x3e0640 in ares: all but the program,
the screen and the stack), and loops: each word its own address and
then its complement, uncached (two addresses sharing cells show up as
the other's address); random words through the cache, written back and
read uncached; random words written uncached and read through the cache
(line fills, as code fetches and stack reads are). The pass count,
errors, the bits that flipped and the first twelve errors go to the
screen and the log. In ares: no errors, a pass in about 1.1 s.
`make ramtest`, then `make run-testrom TESTROM=software/ramtest/ramtest.z64`.

## 2026-12-31, morning: two benches

To chase the crash below, the dev board went where the bug is: into the
-09 console (NUS-CPU-09) on the bench, with its JTAG adapter (FT5YLSVU),
its USB (the log) and the YKUSH. The harness console, the -03 with
iboot-g2-a1c0, keeps the gift board, flashed through the Tag-Connect by
the second adapter (FT2232HL). Two capture adapters on the Mac at once
don't get along (to look into); one at a time for now.

So there are two benches, a file each, named for their consoles' boards
so it's clear which is which, and the Makefile reads one: `bench-09.env`
(the dev board's, the default; it was `bench.env`) or `bench-03.env`
(the gift board's), chosen on the command line: `make power-cycle
BENCH=bench-03.env`. The environment can't choose, as within the files.
A bench says what it lacks: a target that needs something the bench
doesn't have stops and names it (`$(call needs,...)` in the Makefile).
The -03 bench has no YKUSH and no log port, and its cold-boot is the
console off and on, the FPGA loading the flash. The -09 got the
second iBoot, iboot-g2-0000 (it reports a MAC ending in zeros, not
its sticker's, and its per-unit default password, admin plus the MAC's
last six digits, came from those zeros: admin000000); until it had one,
the -09's IBOOT_HOST was empty, and power-on, power-cycle and
cold-boot stopped there instead of switching the other console. Proved: on the default bench, `make -n` gives the same commands
for every target that touches the hardware, with only the new checks
added (which pass).

In the -09, the dev board first came up as PAL: its EEPROM breakout
came along, with a PAL region saved in it. To keep in mind for every
test there (REGION=ntsc on send, or the EEPROM's record).

## 2026-12-30, late night: what the crash isn't, and the two consoles

After the entry below, the same night:
- The dev board, flashed at 2eade5f (what Nelson's Mac had checked out),
  crashes in the second NTSC console as the gift board does: "the exact
  same crash" (Nelson), the one in speaker_play's `mul.d`. So it isn't
  the gift board.
- A Mario 64 cartridge runs fine in that console.
- The header's first word, the cart bus timing: Mario's is 80371240,
  and so is ours. (Whether anything changes the timing after boot, not
  yet checked.)
- The gift board, back in the harness console, ran overnight, about ten
  hours, flipping between the title and the Vines without a fault.
- The consoles' boards (Nelson, photos): the harness console is an
  NUS-CPU-03, one of the earliest; the one that crashes is an
  NUS-CPU-09, one of the last. The early boards have two 18 Mbit RDRAM
  chips, the late ones a single 36 Mbit chip and a combined audio/video
  encoder. A forum guide relays marshallh (the 64drive's maker) saying
  stability drops from about revision 7. European consoles are almost
  all NUS-CPU(P)-01 (two chips); the (P)-02 has one. Alex's is unknown.
  The -09's cart slot is tarnished and grimy.

Suspects, none favored: the single RDRAM chip and its setup (libdragon's
own IPL3 initializes RDRAM; Mario boots through Nintendo's), the cart
bus's edges at PI speed (a happy CIC, on the same pins and resistors,
shows levels and drive are fine, but its line is slow), our PI bridge's
timing (its inputs pass two-flop synchronizers), the -09's power, its
contacts. Repeatable crashes argue against noise, but not against an
electrical fault that depends on the data's pattern.

First tests, each showing its result on the screen, no harness needed:
Mario on our board in the -09; a ROM that checksums its own code in
memory against the build; a ROM that reads the cart over and over,
counting mismatches; a RAM test with no cart traffic; the PI timing
registers printed in both consoles.

## 2026-12-30, night: the gift board crashes in the second NTSC console

The region test started early (Nelson, ~19:55): both consoles on a shelf,
the gift board in its shell (it closes beautifully). In the second NTSC
console it boots to the title, then fails, within seconds or after a few
minutes, and every time differently. Not yet tried in the PAL console.
Notes from photos of the screen and the inspector, transcribed here.

*What it does:*
- Once, the title froze with a regular pattern of short horizontal dashes
  over the whole picture, like bricks; reset did nothing (hung). Other
  times a black screen and frozen, or the inspector. Some runs went a
  dissolve or two, into the Vines, two loops of one, or about twenty
  Vines flipped through quickly, before failing; heavy flipping didn't
  make it fail sooner.
- The inspector's crashes (the build: whatever Nelson's Mac had checked
  out when he flashed it at ~17:30, likely 804fe50; to confirm):
  1. PC 00000000, "invalid program counter address"; backtrace empty
     (NULL, then 0xfffffff8). ra 0, sp 803ffec0 (sane, near the top of
     4 MB), s4 fefefefe, s1 80083840, gp 800b4800, s8 803ff7a8.
  2. "Program counter in invalid 64-bit address": exception address
     803FFF20_80083830, ra's high half 803fff20 (a stack address) and its
     low half 80083830 (no symbol: ??? in the backtrace), sp 803ffef8,
     s3 80083840, s4 fefefefe. Twice, the same values. A 64-bit return
     address made of two 32-bit pointers side by side, as if the slot
     where ra was saved held two words written separately (a stack
     address, and something 0x10 below what s1 and s3 held).
  3. FPU invalid operation at 80021fe0, `mul.d $f0, $f0, $f20`, in
     speaker_play (src/vines/speaker.c:37) < speaker_mix (:15) <
     screen_framebuffer (screens/screen.c:22) < title_play (title.c:55)
     < main (core/main.c:41). $f20 is callee-saved, restored from the
     stack: likely a stomped save again. Twice.
  4. NULL read at 800227c0, `lw v0, 0(a0)` with a0 = 0x10, in vine_work
     (src/vines/vine.c:246) < spare_time (player.c:158) < player_play
     (player.c:272) < vines_play (screens/vines.c:178) < main (:44).
  5. "Out of memory", `surfaces[i].buffer`, in display_init < console_init
     < __rsp_crash < rspq_next_buffer < rsp_mpeg1_block_predict <
     plm_video_* < mpeg1_poll < vine_work (vine.c:266): the RSP crashed
     mid-decode, and libdragon's crash screen had no memory to draw in.
- The common thread: values in memory going bad (saved registers on the
  stack, a pointer, the RSP's work), all over the program. Not one bug in
  one place.

*What was split:*
- Not the shell: bare in the same console, it fails the same way.
- Probably not the jumper pak (new with this console): the PAL console's,
  swapped in, and it still fails.
- The console runs a game: NHL Breakaway '98, title and demo for minutes,
  fine. Weak evidence: a '98 game pushes memory and the cart bus far
  less than the player.
- The same board ran the title and Vines in the harness console an hour
  before (not long; never soak-tested). The harness console, the dev
  board and the second NTSC console all have jumper paks: 4 MB.
- No controller at first; it failed with one plugged in too.

*Suspects:* this console (its memory, or its 3.3 V, which is all the gift
board gets: it has no USB power); or the gift board in this console (the
cart bus's timing or loading here, the gift board's 25 MHz clock and its
gateware's margins). The exact same bad values twice suggests something
writing real data to the wrong place more than noise.

*Next, in order:*
1. The gift board back in the harness console, run long: does it ever
   fail there?
2. The dev board in this console: if it fails too, it's the console.
3. The 3.3 V at J4 with the board running, in each console.
4. Which build is flashed: rebuild 804fe50 and `make flash-player`
   (it says if the flash already holds it), or read the flash back.
   Then look up 80083830, 80083840 and 803fff20 in that build's ELF.
5. The PAL console, once the NTSC one is understood.

## 2026-12-30, evening: the gift board boots

The boards from JLC arrived in the afternoon (DHL's hold was nothing),
and the first one came up on its first power cycle, the whole way: the
configuration LED, the title, START, the Vines. The question the order
was meant to answer, whether JLC can build a working cart from our files
alone (could it replace the dev board if it had to?), is answered yes.

- *Out of the frame:* flush cutters at each mouse bite, close to the
  board, so the frame takes the stress and the board doesn't flex (a
  BGA's joints crack under flex); the nubs filed flat.
- *Before power:* the Tag-Connect cable beeped end to end, IDC pin n to
  pogo pin n, neighbors silent; and 3V3 not shorted to ground, at J4.
- *In the harness N64, top off* (the Tag-Connect can't be reached in a
  console with its top on), with the second JTAG adapter, whose serial is
  its chip's name, `FT2232HL` (`FT5YLSVU` is the harness's, `FT5RTNBA`
  the dev board's own FT2232H). bench.env is left alone; the command
  line overrides it:

      make power-on
      ecpprog -d s:0x0403:0x6010:FT2232HL -I B -t     # IDs: 41111043 (LFE5U-25), EF4018 (W25Q128)
      make flash-gateware BOARD=gift_a JTAG_DEVICE=s:0x0403:0x6010:FT2232HL
      make flash-player JTAG_DEVICE=s:0x0403:0x6010:FT2232HL
      make power-cycle

  The LED stayed dark after the flash (the FPGA isn't reloaded by it),
  and lit at the power cycle: loading from flash at power-on is the
  path Alex's cart takes, so that's the one tested.
- *In the shell* (tried bare, the same evening): it fits perfectly, and
  the post lands in its keepout with nothing in the way. The keepout was
  very conservative (5 mm around a 3.85 mm post); the next board can
  shrink it.
- *Next for it:* the soak test, and the region test on both consoles
  inside the shell. On the desk, J4 and a bench supply can
  power it for programming instead of a console (PLAN).
- *Which way it faces, decided:* rev A's F.Cu faces the back of the
  console, and at first that looked like a mistake to fix in the next
  board, by mirroring the shell's frame (the outline, the fingers, the
  post, the screw holes) while the parts stayed put. Then Nelson, putting
  it in a shell, saw it's the right way: the shell is built and opened
  from the back, its front half holding its part of the shield for good,
  so the side facing up as the cart goes together, the parts' side, is
  the one anyone opening it can reach (the SD card, the Tag-Connect)
  without lifting the board out. Nothing flips; the next board's
  silkscreen says which way it goes in (GIFT-BOARD.md, "Which way the
  board faces").

## 2026-12-30, evening: three small, sure things (branch `small-sure-things`)

- *`make verify BASE=<ref> ASSERTS=out`:* both sides built with the
  asserts compiled out, for a rename inside an assert's condition (which
  an assert carries as text). The diff is the other half of that proof.
- *`hi_stream` is `stream`:* files, types, functions, constants and
  includes. The Makefile names `stream.c` and `readers.c` in the order
  they linked as `hi_stream.c` and `readers.c`, so nothing moved. Proven
  with the above, every ROM the same bytes, and every changed line only
  the rename (178).
- *Every callback object first, `ctx` last:* `io`'s done and run, the
  volumes' find and read done, and every callback answering them, so a
  callback reads the same at every height; said once, in `io.h`.
  libdragon's reader interfaces keep theirs. Proven by behavior: the host
  tests, the title's frames, and `player-verify-full`, passing with two
  runs LAYOUT (one frame shown late, `2:1` against `2:0`, in the 2013 PAL
  playback and the frame hash; each passed at both other layouts).
- *What `io` becomes waits for the timeline measurement* (Nelson, agreed:
  it may become two stations, the card and the PI, and the shape for
  that isn't known). Kept in mind until then: one file, arranged by kind
  if anything (splitting the kinds into files would scatter the deciding
  of who gets which station); an op may come to need stations in order
  rather than have a kind (a card read: the card, then the PI; a ROM copy
  or the find's job: the PI); and the steps shouldn't assume they run in
  the main loop, so an interrupt could someday move things along, the
  callbacks still always in `io_poll`. The measurement looks through
  Nelson's two lenses: how fast a flip shows its first frame, again and
  again (where the card could be the bottleneck), and whether a higher
  bitrate would play (more likely the decoder's limit than the card's).

## 2026-12-30, evening: the pass on io, its names (branch `io-names`)

The pass planned in "one path, step 2's design", begun with what Nelson
found reading `io.h` and `io.c`: names that didn't say what they were.

- *`io_op_t`* (was `io_transfer_t`; Nelson chose it over `io_work_t`):
  an operation, the door's and the volumes' word too, so it's one word at
  every height. *`io_kind_t`*, `IO_CARD`, `IO_ROM`, `IO_JOB`, in the field
  `kind` (was `io_source_t`, "from"): with jobs in the line, where an op's
  sectors come from was the wrong question. A ROM read's `transfer` and a
  find's `job` keep their names: a transfer and a job are ops of those
  kinds. In `io.c` the op is `op`, not `t`.
- *One state type,* `io_state_t`, in `io.h`: new, waiting, active, done,
  canceled, at every layer. The ROM's, the card's and the door's enums
  went, with the asserts that they lined up and the switches between
  them. *Active* (Nelson's pick over "running", a job's word) is the op
  in the slot: it was "admitted" in `io` and "under way" above.
- *The slot's stages by kind:* `SLOT_CARD_READING`, `SLOT_CARD_COPYING`,
  `SLOT_ROM_COPYING`, `SLOT_JOB_RUNNING`, `SLOT_JOB_FINISHED` (Nelson: not
  "ran"). One "copying" stood for two copies, so the slot kept the op's
  kind to ask which; now the stage alone says what the slot is doing, and
  `slot.kind` and `copy_ready` are gone. In `io.c` the op in the slot is
  the active one (`finish_active`, `move_active`); `admit` stays, the
  line letting an op into the slot.
- *Proving a rename inside an assert:* an assert carries its condition as
  text (`#expr`), so a name in one changes the bytes. The renames were
  proven in two halves: every ROM the same bytes as master with the
  asserts compiled out (`-DNDEBUG` on both sides), and every changed line
  of code the same once the names were mapped back (139). Worth teaching
  `verify.sh` this, so it isn't done by hand. The state type and the
  stages changed code (57 bytes a ROM, the identity switches), so they're
  proven by behavior: the host tests, `player-verify-full`, and all
  seven scenes' frames the same as master.
- *Still to talk through* (Nelson wants to): what `io` becomes. What's
  left of its ifs on kind is in `io_submit`'s checks and `admit`'s start,
  and `move_active` is a switch whose every case is one kind's stage: the
  door's question again, switches side by side or a file per kind. Then
  the volumes' callbacks object first, and `hi_stream` to `stream`.

## 2026-12-30, evening: one path, step 2's last piece (branch `one-path-3`)

Nothing above the door names a volume now: the title's scenes and the
Vines' streams both open and read through `io/file.h`.

- *The door learns to wait:* `file_open_wait` (whether the file was
  found) and `file_read_wait`, each polling `io_poll` until the
  operation has ended, and `done` may be left out by an owner that only
  waits (Nelson's "block until" wish, from the morning). So the waits
  have one home; the later pass on `io` may still want one beneath them.
- *The scenes:* `scene_file` opens `rom:/…` through the door, its four
  loops around `io_poll` two small helpers, a submit and a wait. The
  scenes live beside their list: `rom:/scenes.list`, and each scene the
  list's folder, its name and `.scene`, so moving them all to the card
  (step 4) is moving the list. A read ends at its piece's end or the
  file's, whichever comes first (the card's last piece ends past the
  file). The title's log lines now name scenes with their volume ("the
  still: rom:/gallery-006c.scene"); the still proof reads either form.
- *The streams:* `hi_stream` keeps its file's whole path (`card:/…`, in
  the logs too) and asks the door where its pieces end. The two things
  it read off the card's own file are asked the door's way: at the open
  it walks the pieces once, checking each but the last ends on a unit
  (it checked that clusters were whole units) and counting them (the
  stats' `extents`, in the stream test's baseline). The last piece's
  units are the rest of the file's, so a file whose end isn't on a unit,
  as a ROM file's mostly isn't, reads to its end (step 3); on the card
  it comes to the same, `choose_read` stopping at the file's end anyway.
- *`rom_file.c` is built with the rest of the I/O layer,* for every ROM:
  it was a part of the title, but now any ROM with a stream carries the
  door, and the door both volumes. The title alone links the card's side
  too, with the stand-ins underneath that stop it if ever asked.
- *The door caught one:* the stream test opened its files by bare names,
  which the stream used to take with or without `card:/`. The door wants
  the volume, and said so; the test opens by whole path now.
- *Proven:* the host tests (the door's runs with the others in verify
  now); all seven scenes' frames the same as master (frozen, the seven
  dissolve stills, moving at eight points); `player-verify-full`, every
  run passing. Not yet on the cart.
- VINES.md and TITLE.md tell of `card_file` and `rom_file` as they were
  built, dated; this entry is where the door takes over.

## 2026-12-30, afternoon: one path, step 2's first three pieces (branch `one-path-2`)

- *1, `io` learns jobs* (a013de5): a third kind of item in the line,
  run holding the slot when it's the lowest key, then done in the poll.
- *2, the ROM's finds are jobs* (4e4545c): `dfs_open` and the table it
  reads go in the one line; `rom_file_poll` is gone, the title calls
  `io_poll` alone.
- *3, the door* (`io/file.h`, `file.c`): as the design has it, plus
  what the stream needs that the design left out: `file_open_set_key`
  (the stream re-keys its open), and `file_*_state` and
  `file_read_key` (it asks where a read is, and whether it's the
  blocking one). Every door function is one switch on the volume, every
  volume named and no default, so the compiler finds the one a new
  volume would miss: ten switches, each a call per volume, and four
  trampolines (each volume's open and read done, turned into the door's:
  object first, `ctx` last). Nelson worried a tag and a union would make
  "a spaghetti of ifs"; the rule that keeps it from it: nothing outside
  `file.c` looks at the volume.
  - The volumes' lives are the door's: static asserts that `ROM_*`,
    `CARD_*` and `FILE_*` are the same values, so a state passes through.
  - The door's rules are the strictest volume's, so the owner needn't
    know which: scratch always lent (the ROM ignores it), memory to 16
    bytes (the card needs 8).
  - `FILE_NOWHERE` is zero: an operation filled in and not submitted,
    whose state is new and whose cancel and set key do nothing, as the
    volumes' are (the stream asks about a read it hasn't made yet).
  - The ROM's keys were `uint32_t`; a stream's use the top of 64 bits
    and would have been cut off once a stream read a ROM file. Now
    `io_key_t`, and `rom_read_key` beside `card_read_key`.
  - `make file-test-host`: the door in front of stand-in volumes; every
    call into a volume, taken away in turn, fails it.
- *Proven, 1 to 3:* the I/O, card and door host tests; the smoke checks;
  all seven scenes' frames the same as before (frozen, and moving at
  eight points); for 1 and 2 also the dissolve's stills and
  `player-verify-full`. Nothing uses the door yet: piece 4 moves
  `scene_file` and `hi_stream` onto it, proven by the frames,
  `player-verify-full` and the cart.
- For the later pass on `io`: the backends' callbacks object first like
  the door's (the trampolines get simpler, though each volume keeping its
  own types keeps them); one shared state enum, instead of three asserted
  equal; a volume's "find" and the door's "open", one word.

## 2026-12-30: one path, step 2's design (to read before any code)

Talked through with Nelson in the morning, reading `hi_stream.h` together.
What troubled him the night before: the stream holds the card's types by
name (`card_file_t`, `card_find_t`, `card_read_t`), and the ROM has the
same three again in `rom_file`: two ways to find and two ways to read. Step
2 is one layer of indirection over both, keeping the shape we have, not a
new API (Nelson: "just put a layer of indirection into the system so you
can add a different type of volume"). The shape is a normal one: `open`
and `pread`, made so they never block.

*The door*, `io/file.h`, every file by path, `rom:/…` or `card:/…`:

```c
typedef struct file_s      file_t;        // an open file
typedef struct file_open_s file_open_t;   // an open under way
typedef struct file_read_s file_read_t;   // a read under way

struct file_s {                           // valid once its open is done
    file_volume_t volume;                 // FILE_ROM or FILE_CARD, from the path
    uint32_t size;
    union { rom_file_t rom; card_file_t card; } where;   // the door's business
};

struct file_open_s {                      // a path in, a file filled in
    const char *path;
    file_t *file;
    void *scratch;                        // 512 bytes it may use (the card's walk)
    void (*done)(file_open_t *o, bool found, void *ctx);
    void *ctx;
    /* the door's own state */
};
void file_open_submit(file_open_t *o, io_key_t key);
void file_open_cancel(file_open_t *o);

struct file_read_s {                      // part of an open file, into memory
    file_t *file;
    uint32_t offset;                      // at a sector's start
    uint32_t len;                         // within one piece
    void *dst;
    void (*done)(file_read_t *r, void *ctx);
    void *ctx;
    /* the door's own state */
};
void file_read_submit(file_read_t *r, io_key_t key);
void file_read_set_key(file_read_t *r, io_key_t key);
void file_read_cancel(file_read_t *r);

// Where the piece holding offset ends: a read can't cross it (on the card,
// a run of clusters; in the ROM, the whole file is one piece).
uint32_t file_piece_end(const file_t *f, uint32_t offset);
```

- *A tag and a union*, not a table of function pointers: only two
  volumes, ever; the switch lives in the door's file alone, one per
  operation, so it doesn't spread (Nelson leaned this way: "initially").
- *Reads keep handles of their own*, so more than one could be in flight;
  nothing needs that today (a stream has one read, a scene one), and the
  one-read version (the read inside the file) stays the alternative.
- *`scratch`*: the card's open walks folders and the FAT a sector at a
  time and allocates nothing, so its owner lends 512 bytes (the stream
  lends its first slot, empty until the file is found); the ROM's ignores
  it. Nelson liked the name.
- *Callbacks object first, `ctx` last*, Nelson's style: the door is new,
  so it starts that way; `io` and the backends keep `ctx` first until a
  cleanup pass changes them all at once, byte for byte.
- *No poll of the door's own* (Nelson: "the scheduler drives the file
  system to completion"): `io_poll` is the scheduler, for anything that
  competes for the PI. The ROM's open, `dfs_open` reading the ROM's
  table, is PI traffic too, so `io` learns a third kind of item beside
  the card's and the ROM's transfers: a job, run when it's the lowest key
  and the slot is free, then done like a transfer. `rom_file_poll` goes.
- The ownership stays as it is: the owner embeds the file, its open and
  its read; nothing allocates. A file's name keeps its volume (`card:/`
  today is stripped).

*In steps, each proven before the next:*
1. `io` learns jobs; host tests (order by key with transfers, cancel,
   a job's done inside the poll).
2. The ROM's opens become jobs; `rom_file_poll` goes, the title calls
   `io_poll`. Proven: the frames, the dissolve's still, the checks.
3. The door, `io/file.h`, with `card_file` and `rom_file` behind it.
4. `scene_file` and `hi_stream` move onto the door. Proven: the frames,
   `player-verify-full`, and the cart.
Then step 3 of PLAN's item (the ROM's reads in pieces, the music as a
stream) and step 4 (where the files live).

*Later, after this refactor, its own pass* (Nelson: so `io` "doesn't
shock me when I see it a few months from now", and has "a shape I
recognize because it's a recognizable shape"):
- Once there's a job in the line, an `io_transfer_t` isn't a transfer:
  it's a claim on the station, scheduled. The name follows: `io_op_t` or
  `io_work_t` (his "work units" from October), to choose then.
- A hard look at `io`, what it is and might become: the scheduler alone
  (the line, the keys, the slot, the callbacks), each kind of work
  bringing its own start, done and wait (the card's transfer with the
  card, the ROM's with the ROM, a job the simplest), so its ifs go; and
  whether the card and the PI become two stations (see PLAN, the timeline
  measurement).
- `hi_stream` renamed `stream`, byte for byte, on its own.
- A way to wait for one thing to be done (Nelson, 12-30, reading
  `scene_file`: "I wish we had something that was just like block until"):
  today each blocking read builds its own loop, submit at key 0, then
  `io_poll` until a flag its callback sets; `scene_file` has four. One
  helper, the I/O layer's, would say it once.

## 2026-12-29, night: one path for the media, step 1 (branch `one-path-1`)

PLAN, "One path for the media": every file the player reads through one
door and one queue. Decided with Nelson before starting: the steps (1,
the ROM's reads into the I/O layer's queue; 2, one door for both
volumes; 3a, the ROM's reads in pieces, before 3b, the music as a
stream; 4, where the files live), and for step 1, three choices: finds
stay in `rom_file` for now; a scene still comes in one read of the rest
of its file (splitting it changes timing, so it's 3a, measured); keys
stay as they are (the scenes read at key 0; what a key means across
scenes and streams is for step 3, when the music joins). Done while
Nelson watched Matt's show:
- *1a, the I/O layer reads the ROM too.* A transfer says where from
  (`from`, the card by default, so every existing transfer is
  unchanged): from the ROM, admitted means straight to the copy, one PI
  DMA of whole sectors, with the cache over the memory written back and
  invalidated first, as `rom_file` did. Both kinds share the one slot
  and the one line. A ROM transfer isn't held to the SD buffer's 64
  sectors (a scene is one read until 3a). Host tests: a ROM transfer's
  life, the two kinds in one line by key, cancel waiting for a ROM copy,
  the asserts; two mutations (the copy always done, the cache not
  invalidated) fail them.
- *1b, the door's reads are those transfers.* `rom_read_submit` makes
  an I/O transfer from the ROM and its callback tells the read's owner;
  the door's own read queue goes. Finds keep a short line, run in
  `rom_file_poll` after `io_poll` and only when nothing is under way,
  so a scene's load takes the same polls as before. The title-alone ROM
  now links the I/O layer, with stand-ins for the card's reads that stop
  it if anything asks (tests/sd_none.c): it has no card.
- *Proven:* all seven scenes' frames the same as master (prove-frames:
  frozen, and moving at eight points each), the dissolve's still the
  same for each of the seven pairs in the order, and `player-verify-full`
  (19 runs, the front door test and the title inside the player among
  them) passing. Not the same bytes as master: the I/O layer's code
  changed, so the proof is by what it does.
- Next, step 2: one door, `rom:` and `card:` by name, `rom_file` and
  `card_file` behind it, and the finds into the one line too.

## 2026-12-29, evening: the EEPROM on the bench

Nelson built the breakout (the AT24C02D, its two 10k pull-ups, the
100 nF, the headers squared with an IDC cable as a jig), beeped the
cable end to end and power to ground, saw SCL reach the EEPROM's pin 1
from D6 and SDA its pin 3 from D7, and 3.27 V across the 100 nF. It
stays on the dev board, so bench.env's board is dev_b now. Then the
three steps, watched with Logic 2's I2C decoder on D6 and D7, on the
NTSC console:
1. *A blank chip:* `make run-player`. At the start the MCU reads
   addresses 0 to 3 from the chip at 0x50, one byte each (the address
   written, then a byte read): FF, FF, FF, FF. Nothing saved, so NTSC,
   and the player booted.
2. *A wrong start:* `make send REGION=pal`, `make power-cycle`. The
   console refused it, and the MCU wrote the record, 64 01 00 9A at
   addresses 0 to 3 (magic, version, NTSC, check). The console stays
   locked out after a refusal, as decided; the new region is for the
   next power-on. Some bytes in the middle of that capture, read out by
   voice, weren't placed (the chip busy while storing, most likely):
   worth a look in the capture itself sometime.
3. *Remembered:* `make cold-boot` (everything off, then the build's own
   bitstream, nothing forced). The read came back 64, 01, 00, 9A, and
   the player booted first time.

Saved and default are both NTSC on this console, so the analyzer is what
shows the save and the read-back; the loop on the PAL console, Alex's
kind, is PLAN's next item for the region. Two slips on the way, both the
bench's: the console's own power switch left off (nothing booted, no
log), and `REGION=PAL` in capitals, which make refuses.

## 2026-12-29: the seed from the ECP5's own oscillator

The same afternoon, the seed's source changed: not a count in the EEPROM,
but randomness drawn fresh each launch, on every board (Nelson, after the
"million writes": "can we build a hardware random number generator inside
the FPGA?"). Measured first, on the bench, with a probe of its own
(below), then built:
- *A ring oscillator* of hand-instanced LUT4 inverters works: the low bits
  of its cycles counted over windows as short as 0.34 ms are fair coins.
  But nextpnr won't time a loop: it needs `--ignore-loops`, a check off for
  the whole design (Nelson: "I'm worried about ignore loops"), and Trellis
  has no latch mode to break the loop the way neoTRNG does. On the way:
  how to pin cells by hand (`BEL`), and that the ring's speed was its
  placement's (218-243 MHz unpinned, within 0.03 MHz pinned).
- *OSCG*, the ECP5's free-running oscillator, wanders more than the ring,
  fast part included, and gives fair bits over 1.4 ms windows, with no
  loop of ours, nothing pinned and every check left on. So it's the source.
- *Where it lives:* the domain generator makes it a clock domain, `osc`
  (Nelson: where the design's clocks are made, in case it's used for
  something else), with a nominal OSC_FREQ, for timing analysis only. The
  sys subsystem's renamer only renames `sync`, so `osc` passes through.
- *The entropy peripheral* (sys/entropy.py) counts osc in 8 bits while the
  MCU sets run, and hands it each window's low 4 bits, fresh until read;
  the first window after run is thrown away. The MCU takes eight (about
  15 ms) for the seed command's answer. The EEPROM keeps only the region.
- yosys reports 15 loops in the cart's design, 14 on master: they run
  through flops (abc9's view, with flops as boxes), which nextpnr times as
  storage; the one more is the new block's own registers.

*The probe*, `gateware/experiments/trng/`, built a bitstream of its own for
the dev board: a counter clocked by a ring of inverters, one hand-instanced
LUT4 each (or by OSCG, with `--oscg DIV`), showing on the probe pins how
many cycles each window of the crystal saw; the low bits of that count
that change at random are the entropy. `analyze_capture.py` and
`analyze_wander.py` read Logic 2's captures; `pin_try.py` tried
placements. Taken out once the seed was built: nothing in the cart uses
it, and it would have had to keep up with the platform. It's all at
9ced107 if it's ever wanted again (pinning cells, for a TDC, say):
`git checkout 9ced107 -- gateware/experiments/trng` brings it back, README
and all. On the bench: console off, `make send-file FILE=` its bitstream,
and `make send` afterwards to put the cart's back.

*What the tools did with a ring:*
- yosys kept the loop: the LUT4s are instanced, and kept. Its own loop
  check names it: `Found an SCC: ring.inv6 ... ring.inv0`.
- nextpnr places and routes it, but stops at timing analysis by default
  ("Timing analysis failed due to combinational loops"); with
  `--ignore-loops` it builds, and still times everything else.
- No latch to break the loop. neoTRNG puts a latch in each stage, which
  also stops the ring when it's not wanted; yosys maps a latch on the ECP5
  to a LUT feeding itself (`lattice/latches_map.v`), another loop, and
  Project Trellis's database has no latch mode for a slice's flops, so
  nextpnr can't make one. A ring in the cart would have meant
  `--ignore-loops`, and our own check of yosys's loops in its place.
- nextpnr put the ring's output on a global clock net, since it clocks
  the counter.

*What we measured*, on the dev board at room temperature: Logic 2 captures
of the probe pins at 250 MS/s, in Nelson's `~/Claude/trng/` (not in git;
ring7-1's alone is 50 MB).
- *ring7-1:* seven stages, windows of 2^22 ticks (0.35 s), 242 s. The ring
  ran at 229.3 MHz, past the 208 MHz nextpnr promised the counter (its
  worst case: slow silicon, hot, low voltage), with no sign of lost counts.
  The low four bits were as good as fair coins over 693 windows: each bit
  0 or 1 about half the time, the 16 values even (chi-square 8.3, where 25
  would be suspicious), no correlation from one window to the next
  (-0.019). Most of the wander is slow: over 65,536 cycles (286 us) the
  period varies by 41 ns, but neighboring periods move together
  (correlation 0.69 at the next, 0.41 a hundred later), and the wander of
  a run grows almost in proportion to its length, not its square root:
  drift and flicker noise, mostly. No tones: no lines from USB or a
  regulator. The fast, independent part, which is what a short collection
  at boot counts on: roughly 23 ns per 65,536 cycles.
- *Shorter windows,* 60 s each. The low four bits stay fair even in a
  third of a millisecond:

  | window  | ring      | windows | each bit 1 | what one window tells of the next |
  |---------|-----------|---------|------------|-----------------------------------|
  | 0.35 s  | 229.3 MHz | 693     | 0.49-0.51  | nothing measurable                |
  | 1.4 ms  | 217.9 MHz | 45,469  | 0.50-0.51  | 0.003 bits (chance: 0.004)        |
  | 0.34 ms | 243.1 MHz | 180,900 | 0.50       | 0.0009 bits (chance: 0.0009)      |

  In 0.34 ms the ring makes about 82,950 cycles; without noise the count
  would only ever be one of two neighbors, not all sixteen low values
  evenly. The same design ran at 218, 229 and 243 MHz, placed three ways
  by nextpnr: a ring's speed is its placement's, not its design's.
- *Placing the cells by hand.* nextpnr takes a `BEL` attribute on a cell
  (in Amaranth, `a_BEL=` on the `Instance`), in the form it reports
  placements in: `X20/Y20/SLICEA.K0` for a LUT (column, row, slice A-D,
  LUT 0 or 1), `.FF0`/`.FF1` for a flop. Any inverter pins anywhere except
  the last: its output feeds the sampling flop, and nextpnr's packer welds
  a LUT to the flop it feeds, into one slice, before placing. Pinning the
  LUT alone crashes it (yowasp's WebAssembly nextpnr loses the message:
  just "thrown Wasm exception"); pin both, in the same slice's matching
  halves (K0 with FF0, K1 with FF1), and it places. The yowasp tools only
  see the folder they run in, so run them from the build's.
- *Pinned,* the ring in tile X20/Y20, nextpnr seeds 1, 2 and 3: the
  inverters land where pinned in all three, while what nextpnr places
  itself moves far (the counter near columns 38, 60 and 25). The ring ran
  at 247.451, 247.449 and 247.479 MHz (within a capture, std 0.04 MHz):
  unpinned, three builds spread over 25 MHz; pinned, 0.03 MHz. The low
  bits stayed fair.
- *OSCG, oscg2-w14:* DIV 2, windows of 1.4 ms, 124 s. Its build keeps
  every check (yosys: 0 loops; nextpnr times the counter against OSCG's
  155 MHz, and it makes 224). It ran at 155.51 MHz, 310/2 as the datasheet
  says, and wanders more than the ring: 186 ns over 65,536 cycles (the
  pinned ring: 41-49 ns), mostly slow (correlation 0.86 with the next
  period), but the fast part is about 70 ns, three times the ring's 23. The
  low four bits are fair over 90,743 windows: each bit 1 between 0.499 and
  0.502, chi-square 11.4, nothing carried from one window to the next
  (+0.001). There's only one OSCG on the chip, so no XOR of independent
  oscillators; for a seed that need only differ each launch, it isn't
  needed. Not a cryptographic generator, and not claimed to be.

## 2026-12-29: the launch's seed

The title and the Vines wanted a different start every launch, before
anyone presses a button (PLAN, "A seed for each power-on"). Decided with
Nelson, then built on the branch `seed`, while the EEPROMs were on their
way:
- *Every ask, at boot.* The MCU's seed command (4) answers the count it
  keeps in the EEPROM and keeps one more, each time it's asked; boot asks
  once (`core/seed.h`), so a reset is a new launch too (Nelson: "it has
  to be every ask").
- *Random, not round.* The title starts at the seed's index round its
  one order; it doesn't step through the scenes from launch to launch
  (Nelson: a completely different start each launch is fine; going on
  round is only for coming back within a power-on, as it already does).
  The order stays the one SCENE_ORDER_SEED finds, which the build checks
  works for the dissolves; whether it should change each launch too is
  for later (PLAN).
- *Only "different" is promised.* The console scrambles the number
  (lowbias32) and counts on nothing more, so where the MCU gets it can
  change: a TRNG in the FPGA, say, which Nelson wants to explore, as
  much to learn the hardware and the toolchain (PLAN).
- *The count in the EEPROM* has its own 8-byte page at 0x08, away from
  the region's record, and no magic or check: any four bytes are a good
  seed (a blank chip reads FFFFFFFF). Only the bytes that change are
  written, least significant first: about one write a launch, of the
  million the chip is rated for (Nelson: "a million writes, that's
  scary"), and a write cut short drops the count back by 256 at most.
- *Without one*, the screens do as before: the title from the order's
  start, the lap from the moment START was pressed. That's the dev board
  until it has an EEPROM, and ares, whose stand-in gives none, so the
  emulator's runs are unchanged.
- *An unknown command is an error* on the MCU now; it answered 0, which
  a newer console would have taken as the seed, every launch.
- The lists that pick the cart or ares at link time are `CART_PARTS`
  and `FAKE_PARTS` now, not `..._CARD`: they hold the seed too.

## 2026-12-28: the program's shape, and one display each

A day of cleanup, after the title came into the player (TITLE.md, step 6,
part 6, which has the title's side). Talked through first from a map of
the program's pieces (who calls whom), then one thing at a time, each
proven the same before it merged:
- *Folders by what they're for.* `src/core/` is what the whole program
  shares (boot, newlib's pool, the fade, main); `src/vines/` what plays
  the Vines (moved out of core, where they were when the player was only
  a player); `src/title/` the 3D title; `src/screens/` thin, each screen
  only what the program decides (the music, START, what comes next), the
  logo and the egg whole small screens of their own. Nelson asked whether
  the screens should fold into their worlds; not now: the worlds are used
  without them (the title alone, the tests), and they're the program's
  flow, read in main. core/ and vines/ are still linked in their files'
  names' order, so the move changed no ROM.
- *Names.* A file's exported names begin with its file's name; inside a
  folder the file's name can be short, the folder says whose it is (so
  `title/render.c` exports `title_render_*`, beside the Vines'
  `renderer_*`). Where the folder's prefix would only be repeated (the
  title's `title_open`), it isn't added again.
- *Each display beside what draws on it.* The title's settings were
  written out three times, the Vines' twice, and had to agree with the
  code drawing on them (Nelson: "these things are coupled anyways"):
  `title_open`/`title_close` open and close the title's, `renderer_open`/
  `renderer_close` the Vines', the logo and the egg each their own;
  `screen_open`, `screen_close` and `boot_display` went.
- *The title goes on round its scenes* from one visit to the next
  (`position` kept; Nelson, on the bench: back from the Vines it was the
  mask every time).
- *The checks.* `verify BASE=` had been comparing 3 of 14 ROMs, and none
  on the Mac; it compares all of them now, and neutralizes file names,
  lines and function names, so moves and renames compare the same.
- *US spelling everywhere* (Nelson): the code, the notes, and the scenes'
  files, whose keys were renamed in place (`shade_colour` is
  `shade_color`), every scene converting to the same bytes as before; the
  converter stops on an old key. Only the makers' own words stay theirs.
- *The art, only what goes forward* (Nelson): the cart's seven scenes,
  each with its brief, references and what its maker made; the earlier
  attempts, the escalator, the stage and the ideas are in git's history
  (3f3a217 the last to have them). The first title, Home Invaders, made
  in Montreal and shown until the 3D title, is retired: `make art` no
  longer draws it for every build, and its picture is a keepsake
  (`docs/keepsakes/`).

## 2026-12-27, night: newlib's own memory

What newlib allocates for itself now comes from a pool of its own, and
never touches the heap (`src/core/newlib_pool.c`, which says it all at
its top). Nelson's idea, after the boot-time warm-up for float printing
(through newlib's private `_Balloc`, and only for the floats we thought
to try): "if we could allocate a pool of memory that would satisfy
everything newlib needs, once at boot, we're free to use newlib as we
have", rather than our own float printing, which someone would forget.

Talked through slowly before building, since it reaches under code that
isn't ours:
- *Two roads to one door.* Our code and libdragon call `malloc` (and
  `calloc`, `realloc`, `memalign`), a one-line wrapper around newlib's
  `_malloc_r`; newlib's own code calls `_malloc_r` directly. By the time
  a request reaches `_malloc_r`, nothing says which road it came on.
- *The linker's `--wrap`* puts a function of ours in front of any call
  that crosses from one object file to another. In newlib every one of
  these lives in a file of its own (checked with `nm`), so every call is
  caught, the ones newlib's allocator makes to itself included.
- *The rule.* Allocating goes by the road: through a front door (a flag
  raised on the way down) gets the heap; underneath with the flag down is
  newlib's own, and gets the pool. Freeing goes by the address. newlib's
  `setvbuf` allocates through `malloc` and frees underneath, its `tzset`
  the other way round: by address, both land right. A call underneath
  while newlib's allocator is already working is its own business, and
  goes straight through.
- *One thing at a time.* The player runs no threads; an allocation inside
  an interrupt would read the flag as the interrupted code left it, so it
  asserts (`exception_is_running`, true only in an interrupt handler).
- *Bounded.* Everything newlib keeps is a cache or a table that grows to
  the most it has needed at once (the biggest float, the most files open)
  and stops; functions that allocate for their caller (`strdup`,
  `asprintf`) would be front doors, but none is linked (libdragon's
  `__strdup` is its own, through `malloc`).

Measured in ares: 1,488 bytes after boot, 2,624 after 20,000 random
floats and the largest and smallest doubles, still 2,624 after the front
door test's logo and five trips. The pool is 8 KB; full, it asserts and
says to make it bigger. The heap is the same to the byte every time the
title comes up (used 264,928, 4 KB less than with newlib in it), and
the full checks pass. The tests that watch the heap (the flip test, the
front door's leftovers, the padded builds' trace) hear the pool file's
`heap_asked` and `heap_given_back` instead of wrapping the allocator
themselves, since a function can be wrapped only once.

## 2026-12-27, evening: What the screens left behind

Step 6's part 2 (TITLE.md): each screen opens its own display and closes
it. Built as planned, the Vines ran out of memory on their second trip.
The heap at every open and close, and then a trace of every block a
screen still held when it closed, showed why: libdragon and newlib keep
some blocks for good, made the first time something is used, and with
the framebuffers coming and going, those landed in the middle of the
stretch the Vines need whole (about 2.7 MB of a 4 MB console). The
memory wasn't used up; it was cut in the wrong place. With the display
open from boot, at the bottom of the heap, they had landed above it.

What was kept, and what gives it back now:

- *The YUV blitter's buffer*, 25 KB, made on the Vines' first frame and
  freed only by `yuv_close`. `boot()` called `yuv_init` (from the video
  example the player started from), so libdragon's count never came back
  to zero. The renderer opens and closes YUV itself; boot no longer does.
  This was the "first Vines leave 25 KB behind" of 2026-12-09.
- *The mixer's decoder state for sounds held whole* (the blip, the
  chime): 48 bytes, made the first time a channel plays one, kept while
  it plays the same one. The fork reserves it now
  (`mixer_ch_reserve_vadpcm_resident`, libdragon's
  `mixer-reserve-resident` branch), in `sound_init`.
- *newlib's float printing*: Bigints on a free list, one list per size,
  and a chain of powers of five, kept for good. The Vines' logs print
  floats of every size, and a run's timings decided which line first
  needed more, so the heap settled on some runs and not others. First
  made at boot through newlib's private `_Balloc` and `_Bfree`; Nelson
  found that hacky, and newlib now has memory of its own instead (below,
  "newlib's own memory"). The title program met the same thing at step
  3, with one float.

The front door test now checks the rule directly (VINES, rule 5;
`tests/leftovers.h`): whatever a screen asked of the heap and still holds
when it returns is printed with who asked for it, and any of it fails the
test. It wraps newlib's own `_malloc_r` and the rest, not `malloc`, so it
sees newlib's blocks too: the float printing's were invisible to it at
first.

With all of it, the heap is the same, to the byte, every time the title
comes up, from the first (used 268,936, fragmented 336): before, it took
two trips to settle and never came back to where it started. Nelson, on
what this says about libdragon: the grown-up version would have every
allocation come from arenas, freed in the order they're made, and
running one out a panic. With the forks folded into this repo in the
end, memory is where almost anything goes, so long as we still
understand why it works.

## 2026-12-26, evening: the bench, retired

Step 5's second item (TITLE.md, "Step 5"). The plan was to move the cost
bench out into a program of its own; Nelson chose to retire it instead.
Its questions were answered on 2026-12-24, its fit lives on as
glb2scene's `COST_NS`, and a separate program would have had to keep up
with every change to the renderer. Gone: bench.c, the part flags and the
tiny corner in the renderer, `title_test`, the L, R and Z buttons (the
frame cap is always on), perf.c's bench timers, `cost/` and
scripts/cost-bench.sh. The health line stays. Proven with prove-frames.sh:
all seven scenes the same as master, the held still exact; the heap
holds round to round. It's all at 591a85e if it's ever wanted again
(TITLE.md says how).

## 2026-12-25, night: the experiments' copies of each scene, gone

Step 4b's first part (TITLE.md, "Step 4b", part 1): the renderer built
every scene five times, four only for experiments whose questions were
answered; now once. Building a scene: 10 to 39 ms, from 35 to 190 (in
ares). The chair's heap 1.3 MB, from 2.5. The frames the same as
before; the heap checks pass.

## 2026-12-25, night: the dissolve, and what's next for it

Step 4 built while Nelson called his dad (TITLE.md, "Step 4"): the
renderer opens once and scenes load and unload through it; scenes change
every 15 seconds, or at C-right, through a 1.5-second dissolve from a
still of the old scene over the new one, live. On the cart (Nelson): it
works, and ran a long time. But the old scene freezes when its still is
taken, and the gallery's umbrella stopping dead is jarring.

Decided (Nelson, then together): the old scene stays live, and the new
one arrives as a still and comes to life (TITLE.md, "Step 4b"). It needs
the experiment copies out of the renderer first, scenes held by handle,
and building and the still's drawing done a little a frame. For
tomorrow.

## 2026-12-25, evening: a build carries a list of scenes

Step 3 of TITLE.md's plan (TITLE.md, "Step 3"): `SCENES=cart` carries
Alex's seven, `SCENES="a b"` any list, `SCENE=a` one as before; the title
reads `scenes.list` through the door, shows the first, and C-right steps
on, closing one scene all the way before opening the next.

Stepping found two things, both fixed and proven in ares:

- The RSP crashed: render_close freed what the last frames in flight were
  still drawing. It waits for the RSP and RDP first now.
- The title didn't give back everything: libdragon's depth buffer (made
  on first use) and newlib's float-printing buffers (made the first time
  one's printed, 200 bytes) were made inside its memory, and the small one
  left 1.2 MB of the freed heap in pieces. Both made at boot now.

Then: every round the heap the same as the last; closed, the same as
before it opened; each scene, stepped to, the same picture as alone.

## 2026-12-25, evening: glb2c.py is now glb2scene.py

It no longer writes C (below): it writes the `.scene` file the title loads,
and draws the previews and films. Renamed while it's cheap (Nelson: a
project grows strange names otherwise), in its own commit, every scene's
file proven the same bytes. What's current says glb2scene: the Makefiles,
the cost bench, png2c, compose.py, REQUIREMENTS, the scenes' README,
TITLE.md. What's history keeps glb2c: these notes before today's, and
what the scenes' and compositions' Claudes wrote, which says what they
used.

## 2026-12-25, evening: a scene is a file

Step 2 of TITLE.md's plan, done: the title loads its scene from a file in
the ROM's filesystem, while it runs, instead of having it compiled in, so
it can hold one scene at a time and give it back (TITLE.md, "Step 2: a
scene is a file", how it went).

- The file: `glb2c.py SCENE.glb OUT.scene` (HISC, version 1), its numbers
  the six digits the C had, so each file is the one proven the same.
- The door, `software/title/src/rom_file.c`, the shape of the player's
  card_file, the ROM behind it; reads keep the card's rules. Its poll is
  called by whatever loop is running (Nelson: each loop calls the poll).
- On the cart (Nelson), gallery 006c from its file: the same as compiled
  in, byte by byte, the heap the same after open and close twice, 30
  frames a second, RDP busy 51%, as before. The log through the cart's
  own gateware made the check possible on the console itself (Nelson:
  "so amazing").
- Gone: the scene as C (the converter's C writer, its compile rules),
  and the check, which had nothing left to compare. The cost bench builds
  through `make title`, so its scenes are files too.
- A trap: a change to `CFLAGS_EXTRA` alone doesn't rebuild the title.

## 2026-12-25, afternoon: the umbrella is the gallery's own

The first step of TITLE.md's plan, done: nothing the title draws is built
in any more. The umbrella was made in code (`umbrella.c`) and drawn by the
renderer wherever a scene put a node named `umbrella`; now it's an object
in gallery 006c, lit by the scene's light and spinning, like anything a
scene contains (TITLE.md, "Step 1: the umbrella", how it went).

- New, for any scene: lit meshes (offered in REQUIREMENTS for the
  umbrella only, for now: Nelson), the scene's light, and the spins
  behavior. `focus` is now the drift's center in every scene; six had
  one already.
- Gallery 006c (the chat "gallery 006-A", its third pass) also took the
  cool cloth Nelson chose: cool in the shade, warm in the sun, "the way
  sunlight and skylight look together".
- Checked on the cart by Nelson: 006b on the new renderer (30 frames a
  second, RDP busy unchanged), then 006c.
- Deleted: `umbrella.c`, `umbrella.h`, `umbrella_t3d.c`, the scene's
  `umbrella` and `no_umbrella`, the bench's umbrella experiments, the
  converter's copy of the umbrella. The test that proved it went with
  them (`software/title/tests/umbrella`, in the history).
- A node named `umbrella` is refused now, so the older gallery attempts
  don't build: history, kept as they were. The default scene is 006c.

## 2026-12-25: DESIGN.md is now VINES.md

It was named for the whole design, but it holds the Vines' path only:
mastering, the cards, the player. The title's scenes get their own,
TITLE.md, so the names say what each is for (Nelson: the name was the
problem, not the splitting). Every citation now says VINES; the entries
below, written before, still say DESIGN, and mean this file. Mastering
may get its own document later (VINES, "Parked ideas").

## 2026-12-24, night: the round under Crown, and three fixes on the cart

All seven scenes went round once under Crown, each to the Claude that
made it, with a package: the new glb2c (the title drawn, the TV's crop
dashed), REQUIREMENTS for the round, our framing.json, and pictures of
where its set fell short. All came back passing every check, and all
cheaper (most drew their walls and floors as background): jacket 002c
13.3 ms, mask 002b 15.1, chair 002b 12.9, gallery 006b 12.8, horse 002b
15.8, house 003b 16.4, type 002b 11.6. The jacket's maker, which had made
it with no requirements, was onboarded with a map of its nodes
(jacket/002/nodes.png) and rewrote it as its own script; it gave him a
wall. The mask painted its rouge and reflections in glass with its
texture's alpha. The house's washing waves. The type got dark table
behind the title and a leaning F (Nelson: "the type looks so good now").
The horse took its own Claude's framing (8 down, 20% further back).

Three things found on the cart (ares, and Nelson's cart):

- **Triangles past the guard band slide.** Tiny3D clips triangles where
  they reach a screen's width past the edge, and a clipped triangle's
  texture and shading slide: jacket 002b's big wall showed a flat stretch
  and a seam. The preview draws them true, so now it warns. Not every one
  shows (a busy texture hides it); a big smooth gradient does.
- **Each mover's vertex buffer was sized for the whole scene**, and each
  wave keeps three: house 003b, with six waves, ran the cart out of
  memory at start. Now sized for the mover's own meshes, with an assert.
- **Depth past 32767 units overflows.** Tiny3D keeps depth in front of
  the camera in fixed point in our units; the house's sky, 131 m out, was
  about 38,000 deep at 291 units a meter, and flickered away triangle by
  triangle on the cart (Nelson's capture), more or less as the near plane
  moved. The units now hold the far plane too; scenes past it (the houses,
  the new jackets, the stage, the type scenes) draw at a little coarser
  units, and as their previews show; the rest are unchanged. Seen right on
  Nelson's cart.

Open, for later:
- Nelson's choices: the gallery's cooler two-color cloth (in its zip,
  gallery-5.zip, on his Mac); the jacket's shadow (maybe a touch
  cartoony: to judge on the cart beside the others).
- One movement can't ride on another (a node gets only its innermost
  mover): the jacket's eyes don't follow his head, the mask's gleam its
  turn, the chair's laces its boot. Four Claudes named it their limit.
  Wanted before the stick.
- The house's Claude: 12 of its 49 texture loads a frame are for things
  off the screen (0.7 ms); skipping those would make the room to reframe
  almost free.
- The horse's Claude offers rounder petals and a looser mane (5 ms
  spare).

## 2026-12-24, evening: an idea for later: the stick moves the scenes

Nelson's: the controller's stick could influence what already moves in
the scenes, so the title screen answers whoever holds it. Each swinging
thing treated as a pendulum with its own rhythm (it has one: its swing
and period): left alone it sways as now; the stick pushes it, so pushing
in time with its swing makes it swing higher, and letting go, it settles
back. Nothing snaps, since it's always the same pendulum, pushed.

- the horse's rocking, the chair's feet, the laundry's swing across the
  line (and maybe along it, a second axis);
- the jacket's eyes, a pendulum both ways, pulled toward where the stick
  points; they need eyeballs that can turn first (now shallow caps, their
  nodes at the scene's origin);
- the mask turning a little, as if looking round (its own node, its pivot
  behind the face);
- the umbrella's spin: faster one way, slower the other, easing back to
  its own speed (the cart's own code, nothing from a scene);
- the type has nothing to move, and may stay the one still scene: that's
  fine. A small thing that rocks (a sort on its edge), if its Claude
  wants one; or the stick nudging the camera's drift, which every scene
  has.

To prepare, in the next round: anything that could move is its own node,
named for what it is, its origin where it turns. Built after the layout
tools and the round of scene fixes: a mover gets one more setting, how
strongly the stick pushes it, ours to set, like a scene's framing.

## 2026-12-24, evening: the title's layout: Crown

How the title sits over the scenes, asked of two Claudes with the same
package (art/composition: compose.py draws the scenes as the cart does,
and the title in fixed lettering, so every mockup differs only in where
things are; our own mockups left out). Opus 5.6 (001a) picked a low-left
block, Fable (001b) top-left on two lines; both also drew centered at the
top. Nelson chose that one, Fable's Crown: the title centered, two lines,
size 26, PRESS START centered below.

Why: it fits the scenes as built. Both Claudes found, separately, that
the sets end just past what each camera sees: a pan or a pull-back of
more than a few pixels shows the scene's bare edge, so a layout can't
count on moving the subject out of its way. Crown is what the scenes were
framed for, it holds on all seven, and its overlap comes naturally (the
hood, the mask's brow, the umbrella's rim reaching up into BRAINWORMS:
Nelson, "a slight overlap... makes it look intentional, very composed").

The numbers: the title's box (63, 27) to (261, 77); PRESS START at row
203. Fable had them at 24 and 206, flush with the title-safe area, (32,
24) to (287, 215); each moved 3 pixels in, for a TV that crops more than
most. Drawn cropped as a TV would crop, 5% at each edge (typical) and 8%,
the title stays clear. (The cart's PRESS START, at row 216, was below the
safe area.)

Learned, for what comes next:
- Build the set past the frame, so a scene can be reframed: the sets end
  at the cameras' edges now. Fable's edges.py finds where.
- PRESS START needs a dark outline: on the pale floors (horse, gallery)
  its white letters vanish. Bottom center is the darkest place in most
  scenes.
- The type scene is weakest under Crown: the title's gold lies on its
  brass, over the sorts, one cluster of lettering. It needs something
  dark under the title and a table that runs further.
- The jacket and the horse are near the 22 ms (21.8, 21.7 estimated):
  they can't come closer.
- Nelson's notes on framing so far: less of the jacket's forehead; the
  mask a little higher; the horse's windows just cross the top at a 5%
  crop.

## 2026-12-24, afternoon: the latch-up, again

Starting the glass runs, the cart didn't come back from a power-up:
glass_1's log was empty (a test that ran fine that morning, no new code
in its path). A cold boot (console and board both off) brought it back,
and the same runs then went through. Nelson: the second time in about
three months; it has always come after reprogramming the flash often.
The board stays powered over USB, through the power mux, while the
console is off, so whatever state it's in survives the console's power
cycle. The cause isn't known. One guess (Claude's, untested): with the
board on and the console off, the FPGA's pins back-power the console
through its chips' protection diodes, so it never quite turns off; the
console's 3.3 V rail, measured while it's off, would say.

## 2026-12-24, afternoon: glass with its alpha in its texture

Mask 002-A's Claude named it the limit that held it back most: its
glass took its alpha only from its vertices, so every soft edge on the
plastic cost triangles (6.3 ms of them). The cart's glass already
multiplied the texture's alpha by the vertices' (TEX0 x SHADE, for
alpha as for color); missing was a texture keeping smooth alpha. A
texture glass uses, with any alpha under 255, is kept that way: gray in
IA16 (8 bits of brightness, 8 of alpha; 64x32 at most), or IA8 (4 and 4)
if too big for that; in color, RGBA32, 32x32 at most. Gray suits glass
tinted by its vertex colors, the texture painting where it shows. Only
glass's: a cut-out's soft antialiased edges stay a cut-out, and a
texture can't be both. The preview multiplies glass's alpha by the
texel's, as the cart does; a panel in each format draws in ares as the
preview shows it.

Measured on the cart (cost/runs/2026-12-24-e), a full screen of glass:
9.24 ms of the RDP's pipe plain, 9.26 in IA16, 9.29 in IA8 and RGBA32:
the bigger texture's load, nothing a pixel. Scenes without it convert to
the same C, and mask 002a (textured glass, opaque texels) draws the same.

## 2026-12-24, afternoon: waves through cloth

Nelson wanted cloth that ripples. A mover can carry a wave (wave_meters,
wave_seconds, wave_length in its node's extras): each vertex of its cloth
is pushed along the node's Z by a sine traveling along its X, growing
from nothing at the line it hangs from (its X axis) to all of it at its
lowest point. The CPU moves the vertices each frame into one of three
copies of its draw list, so the RSP only reads a copy written a few
frames before. sin(kx - phase) is sin(kx) cos(phase) - cos(kx) sin(phase),
so each vertex keeps its two, worked out once: a frame costs two sines in
all (a sine a vertex was 5.5 us a vertex, in ares).

With the light baked, a waving cloth read as a moving pattern, not cloth.
wave_shade lights its folds: each vertex's color times 1 + wave_shade x
how far it hangs x the wave's slope, from the cosine it already keeps.

Measured on the cart (cost/runs/2026-12-24-d), a cloth of 1,040 vertices:
plain, 0.75 us a vertex (0.77 ms a frame); lit, 1.97 us (2.05 ms); the
RDP's pipe 0.4 to 0.5 ms more than the cloth still, for its moving shape.
ares said 1 and 2.02 us: its CPU timing is good for this. The CPU's time,
not the 22 ms: the CPU waits about 31 ms of every frame. Writing the
vertices through the cache was slower in ares, and left out.

The preview draws the same wave and folds, and ares matches it, on a
test sheet and on house 003a with its towels, small wash and sheet
waving (not committed; Nelson: "it adds a lot of life to the scene").
Scenes without waves convert to the same C.

## 2026-12-24, afternoon: two colors in a texture

Gallery 006's idea, measured as free: a textured material with
shade_color in its extras is drawn with the combiner (SHADE - ENV) x TEX0
+ ENV, the shade color in ENV (set for each mesh), so a gray lightmap
blends from the shade color to the vertex colors, not from black: warm
light, cool shade, across folds, without cutting triangles along the
light's edge. The preview blends the same way; a test of a plain and a
two-color panel draws in ares as in the preview. Scenes without it
convert and draw the same.

## 2026-12-24, afternoon: background, drawn first without depth

The depth buffer is most of a scene's time (below), and a scene's
background needs none of it. A node with background in its extras is now
background, with everything under it: render_t3d.c draws it first, in its
own block, depth off (mode push and pop), then the rest with depth as
before. It can't move or be glass. The preview draws it the same way,
prices it at the costs measured without depth, and warns where any of it
lands in front of what's drawn after it: in gallery 001, tagging the walls
made it warn at the strip of light seen through the corner's slit, which
shares a mesh with the plinth, and ares showed that very place drawn
wrong. With only the floor tagged, ares draws it the same as untagged.
Scenes without background convert to the same C and draw the same.

On the cart (cost/runs/2026-12-24-c): gallery 001, room and umbrella,
20.5 ms as it was, 12.8 with its floor and walls as background, 37% less
from one tag on two nodes. The preview had said 11.6: its costs without
depth (fitted on test scenes drawn wholly without it) are now scaled by
1.27 to this measurement, so the estimate errs safe until more scenes
use background and can be fitted.

## 2026-12-24, afternoon: the depth buffer is most of a scene's time

The cost bench's second run (cost/runs/2026-12-24-b): every scene measured
again, now also without the depth buffer, with its textures blending two
colors, and with a crossfade's snapshot over it.

- Without depth, a triangle's row costs 0.17 µs, not 1.09, and a pixel
  drawn 20 ns, not 51. The rows that are most of every scene's time are
  the depth buffer's: the gallery's room goes from 18.2 ms to 7.9 without
  it, the stage's from 16.5 to 9.5. (Things overlap wrongly without it,
  so the room can't simply go without: but a scene's background, behind
  everything else, needs no depth test, and nothing in front needs its
  depth. Drawing it first, without depth, is the next thing to build.)
- Two-color lightmaps (a texture blending shade to light, the combiner
  (SHADE - ENV) x TEX0 + ENV): the same time as multiplying, to the
  hundredth of a millisecond, in every scene. Free.
- A crossfade's snapshot, 320 by 240, blended half over the frame: 4.6 ms
  more (4.2 to 4.9 over 33 scenes). With the clear's 1 ms, a scene's 22 ms
  leaves room for it and a logo.

## 2026-12-24, afternoon: phases, 8 movers, 64 textures

From the first round's notes: the chair's three swinging pieces were out
of step only because their periods differed, and the house used all four
movers and wished for more. A mover's swing_phase and slide_phase (0 to 1)
now start its cycle that far through, in whole milliseconds as before, so
two alike can be out of step and a row of them can make a wave travel (the
house's washing, stepped by a third: ares and the preview agree). Up to 8
movers, and 64 textures: time is the real limit, and the estimate counts
every load. The converter writes the same C for every scene without
phases, and three mover scenes draw the same before and after.

## 2026-12-24, afternoon: a small scene's units, held to what the projection takes

mask/002 (a mask close up, under a meter across) crashed the title in
t3d_viewport_attach: a float to fixed-point overflow. A scene smaller than
a meter gets finer units than millimeters (REACH / reach: 47,059 a meter
here), and the projection's depth term, 2 far near / (far - near), went
over what 16.16 fixed point holds (49,061 units). render_t3d.c now holds
the units down to keep that term within REACH. No other scene came near
(the closest, jacket/002, at 22,558), so for them nothing changes: three
scenes' frames before and after match, within the dither.

## 2026-12-24, late morning: what the RDP spends, measured

Five measured scenes didn't fit a simple model (the jacket drew fewer
pixels than the stage and cost more), so the cost bench measured one
thing at a time: 27 test scenes and the six real ones, each flashed, run
and logged by scripts/cost-bench.sh, twice over, the rounds within a few
hundredths of a millisecond. cost/fit.py fits a cost to each thing on the
tests alone; it predicts the real scenes within 8%
(software/title/cost/runs/2026-12-24/, the logs and the fit).

- Each row of pixels a triangle covers: 1.1 µs, most of every scene's
  time (the jacket's 16.5 of 21.6 ms). A triangle costs by its height:
  520 tall slivers took 15.5 ms, 520 flat ones with the same pixels 2.7.
- A triangle on the screen: 1.2 µs; off it, nothing to the RDP.
- A pixel drawn: 51 ns (a full screen, 3.9 ms); hidden behind what's
  drawn, 19 ns. Texturing (every format, either filter) and fog: nothing
  more. Glass: 55 ns a pixel.
- A texture load: 42 µs, and 7.5 ns a byte.

So time is the measure, not triangles: the scene requirements now give
a scene 22 ms, the umbrella included where there is one, as glb2c.py
--preview estimates it (with where the time goes), in place of 2,000
triangles. The preview draws the umbrella as umbrella.c builds it and
the title lights it, and the short bench times the room with it ("both"). Worth trying: drawing near surfaces
first, so more pixels are hidden (19 ns, not 51).

## 2026-12-24, morning: every scene's ROM named after it

gallery/001 built as title.z64, a leftover from when it was the only
scene; now it's title-gallery-001.z64, like every other
(title-<subject>-<number>.z64). The build folders lose their t3d (from
when GL had folders beside them): build/stage-001, build/gallery-001.
gallery/001 is still the scene `make title` builds when none is named.
Proven with `make -n`: the same commands, with only the names changed.
`make clean` now removes all of build/ (the converted scenes and the
shots too; they're made again as needed).

## 2026-12-24, morning: GL removed

The title drew with libdragon's GL and with Tiny3D side by side, to compare
them on the cart. Tiny3D won (the firefly fix and fog are Tiny3D's, and
it's faster), so GL is gone: render_gl.c, scene_gl.c and .h, umbrella_gl.c,
and the RENDERER switch. A scene's ROM is now title.z64 (gallery/001) or
title-<subject>-<number>.z64 (`make title SCENE=stage/001`, then
`make run-testrom TESTROM=software/title/title-stage-001.z64`).

Proven unchanged: six scenes (gallery 001, stage 001, mask 001, jacket 002,
escalator 002, horse 001), built before and after with the clock frozen,
draw the same frames, and their ROMs differ only in the table of contents
that names the ELF inside (title-t3d-…elf became title-…elf) and its
checksum: the program's bytes are the same.

## 2026-12-23, night: one try at each scene, and what each found

Before the scenes' requirements are written, each candidate was tried
once, to find what blocks, not to finish it (Nelson: "the point is not to
do this efficiently, it's to do it well"; "we're not trying to tweak
things right now"). Measured by Nelson on the cart, through the capture
adapter; RDP busy is at 30 frames a second unless it says otherwise.

- **type 001** (two pieces of type on a desk): 41%.
- **mask 001** (a clear plastic mask, swinging): 77%. Its glass is one
  object, but every glass pixel is blended with what's behind it.
- **house 002** (the house in winter fog): fog works, still one cycle a
  pixel.
- **jacket 001** (a fine print, diamonds of 8 texels, about 8 pixels): no
  shimmer.
- **chair 001**: 1,374 triangles, 966 of them the backdrop's soft shadow,
  in a grid of vertices.
- **stage 001** (the fishing stage): water that moves (a slide mover, one
  texture repeat and start over) is seamless and looks right; land meets
  water steeply, so the depth buffer holds the line. 2,067 triangles.
- **escalator 002** (close up: glass over most of the screen, fine
  grooves): 100%, 23.3 frames a second, and the grooves alias. Not a scene
  to choose. It found the glass-order bug (the entry below).
- **jacket 002** (Opus 5.6's character, made with no requirements; a bust
  on black): 1,619 triangles, 64%, no shimmer. Its checks are a few pixels
  each.

What it suggests, for the requirements (to decide with Nelson):

- **Glass small and local**, never a layer across the screen.
- **No detail finer than a pixel or two.** Grooves two texels apart beat
  into moire at 240 lines; checks a few pixels across held. Mipmaps and
  edge antialiasing would help, and cost RDP time.
- **A character of about 1,600 triangles fits**, with room.
- **Color textures at most 4 KB** (32 by 64, or 64 by 32): Opus 5.6's
  skin was 64 by 64 in color, and had to become gray.
- Not decided: whether soft light on big surfaces goes in textures rather
  than vertex grids (the mask's wall, 1,072 triangles; the chair's sweep,
  966). Not decided either: how saturated colors may be, until a
  composite TV can judge the reds.

## 2026-12-23, evening: glass in front of what moves

Found by the close-up escalator (escalator 002), whose steps move behind
the near glass: **the steps were drawn over the glass.** Each renderer
drew the room (its glass last, blended, writing no depth), then each
mover; a mover behind the room's glass passed the depth test against
what's behind the glass and was drawn over it. The side-view escalator
(001) had it too, unnoticed: its steps' edges, behind the near glass,
were drawn untinted.

- **The fix, in both renderers:** the glass is drawn after everything
  else, the movers too. Tiny3D: each room (and each mover) has its glass
  in a block of its own, run after the movers' blocks. GL: each has two
  display lists, the glass and the rest, called in two passes.
- **Checked** with the clock frozen (FREEZE_MS=1000), before and after:
  gallery 001, mask 001 (glass on a mover) and horse 001 in both
  renderers, and stage 001 in Tiny3D (its fog is Tiny3D's only),
  unchanged within dither noise; the two escalators changed only where
  their glass is in front of their steps.

## 2026-12-23, afternoon: the fireflies (cracks between triangles)

Nelson saw them on the cart in the type scene: a bright pixel, now and
then, on the desk and on the type's shaded side, gone a moment later.
**The background, showing through a crack one pixel wide.** Not the
model (no T-junctions there; the triangles share the edge exactly), and
not Tiny3D alone: libdragon's triangle setup, which Tiny3D's is
written from, does the same.

- **Why.** Without antialiasing, the RDP draws a pixel only if one
  sample is covered: the pixel's top-left corner, on its first quarter
  scanline. It walks each edge's X down a quarter scanline at a time
  (each step DxDy/4, rounded down to even), keeping X to 1/8 pixel plus
  a sticky bit for anything finer. XH and XM start at the scanline above
  the top vertex; XL starts at YM, and the setup sent it as X2. So an
  edge that's XH in one triangle and XL in the next is walked from two
  places, and can come out 4/65536 of a pixel apart: in the frame we
  caught, 117.000000 in one, 117.000061 in the other. Where the edge
  crosses a pixel's corner, that puts the sample outside both.
- **How we found it.** `-DBACKGROUND_MAGENTA -DCRACK_HUNT` paints the
  background magenta and searches every frame for it, with time stepped
  33 ms a frame, so a crack's time brings it back with `FREEZE_MS`. ares
  shows them as the cart does (its RDP is paraLLEl-RDP). Then the one
  mesh's triangles logged (`RDP_LOG_MESH`), and the RDP's rules applied
  to them (`software/title/scripts/rdp_coverage.py`, from
  angrylion-rdp-plus).
- **The fix, in Tiny3D's triangle setup** (`rspq_triangle.rspl`): XL is
  made as the RDP would have reached YM walking the edge from its top
  vertex, X2 at the scanline above (as XH and XM are from X1), stepped
  down to YM. A shared edge then comes out the same, bit for bit.
  Checked: the type, which cracked in 4% of frames, had none in 300;
  five scenes' frozen frames are unchanged except the closed cracks
  (within dither noise, which differs run to run); the unchanged source
  through today's RSPL gives the same frames as the committed ucode.
  **Cost:** about 0.5 µs of RSP per triangle (gallery 001: 5.1 to 5.5
  ms; its quarters, 2,800 triangles, 14.2 to 15.7), in ares, whose RSP
  timing matches the cart's. The ucode fits with 16 bytes to spare.
- **Where it lives:** Nelson's fork of Tiny3D, nelgau/tiny3d, on its
  `hicart` branch (upstream's `main` and this one commit, 3d63901); the
  submodule follows it. Worth offering upstream, and to libdragon
  (`rsp_rdpq_tri.inc` sends XL the same way).
- **What's left is modeling:** gaps that stay put, frame to frame
  (gallery 004's right wall base; the escalator's truss foot, and its
  T-junctions). glb2c warns of T-junctions; a gap it can't see, the
  magenta hunt does.

## 2026-12-22, afternoon: the ROM's header and the region

Nelson's worry: that the console might want three things to agree, its
own region, the CIC's region nibble, and the country byte in the ROM's
header. It doesn't:

- **The region check is the PIF and the CIC only.** The PIF's ROM holds
  the console's region, and the CIC's hello says the cart's (0x1 NTSC,
  0x5 PAL): that comparison is the lockout, and it's what our CIC
  switches.
- **The header's country byte (0x3E) is a label.** Nothing in the
  console compares it, and the IPL3's check code covers the ROM from
  0x1000 on, not the header. A game's own code could read it (for a
  language, say); the player doesn't, it asks the console
  (`get_tv_type()`), and ares takes its region from `ARES_REGION`.
- **Ours is 0,** neither 'E' nor 'P': libdragon's default, so that
  flashcarts which set the TV standard from it leave the console's
  alone.
- **Tested:** the player's ROM with 0x3E patched to 'P' (outside the
  check code, so a one-byte `dd`) booted and played on the NTSC
  console. So it stays 0. (`N64_ROM_REGION` doesn't reach the libdragon
  container from the outer make; no need to make it.)

Still open, and planned: the real PAL console, with our CIC answering as
a PAL chip and libdragon's IPL3 booting under it.

## 2026-12-22, afternoon: how the tests are written

Nelson's, and the reason behind the rest: **trusting the hardware
comes from trusting the tests, and trusting a test comes from being
able to follow it line by line.** Clarity first, over brevity or
cleverness. Two of ours failed that (the FT2232H's model and the
EEPROM's), and were rewritten:

- **A model reads like its datasheet's timing diagram:** one short
  process per conversation, top to bottom, waiting on the edges the
  diagram shows (`await ctx.negedge(chip.rd)`), with each check on the
  line where it happens and named by the datasheet's own numbers. A
  rule that holds at any moment gets its own small watcher.
- **A controller is tested behind a stand-in for its PHY**, with the
  same synchronizers and the chip's side as plain signals
  (`SimFT245PHY`, like `SimFlashPHY`), connected with `wiring.connect`
  as in the top.
- **A model is as true to the chip as the test needs:** the EEPROM's
  stores at the STOP, as the chip does, and its looser first version
  let a missing STOP through.
- **A test isn't trusted until it's failed:** each was run against a
  controller broken on purpose in each way it guards against, with
  Python's bytecode cache off, as a stale one once hid a change.

## 2026-12-22, afternoon: a PHY's delay, where it lives (open)

The FT245's controller is the first that needs its PHY's delay: its
timings add the two synchronizer stages to the datasheet's times. For
now it's a constant in the controller, `SYNC_STAGES`, pointing at
FT245PHY. Where it ought to live is left open, with both sides:

- **On the bus,** as a parameter of its signature (like a width; tried:
  `wiring.connect` only looks at members, so it still connects). The
  controller is built from the bus's description, not the PHY. For:
  a PHY with several buses (LiteX's, with a TX and an RX stream) has a
  delay per bus, not one for the PHY.
- **On the PHY, handed down whole** into the subsystems and the
  controllers' constructors. For: the controller is built from the
  thing it talks to; the connections leave the top for where the
  controllers are, and the top gets much shorter. A bigger change,
  and the one Nelson leans to.

## 2026-12-22: the edge, PHYs and controllers

Decided with Nelson, after two evenings on where synchronizers belong.
The reason, besides tidiness: hicart is to be the pattern for later
projects, with a place for everything.

- **A PHY owns a device's pins:** the I/O primitives, I/O registers,
  DDR, the synchronizers. Nothing else touches pins. The word is the
  memory-controller world's: a PHY at the edge, a controller inside,
  speaking through a bus.
- **A PHY runs in its controller's clock.** The top puts it there with
  `DomainRenamer`, as it already does for the EEPROM's. A PHY and its
  controller share one clock; any crossing is inside the PHY or between
  the controller and the core, never between the two.
- **A controller is built from the bus it's handed,** never from the
  PHY itself.
- **Latency, later.** A PHY delays what passes through it (its
  registers, and outside it the device and the traces), and a
  controller could be built to make up for that, with the number
  carried by the bus's signature. Not now: it goes in the first time a
  controller reads it, and which delays it counts is decided then,
  with that controller in hand.
- **Lines that several parts listen to** (/RESET, /NMI) leave their PHY
  raw; the top synchronizes them once for each clock that uses them.
- **The cart's one resource splits in four,** `cart_pi`, `cart_cic`,
  `cart_si` and `cart_ctl`, the same pins, so each bus has its own PHY
  in its own controller's clock. Each PHY asks for the resource that
  matches its name: `CartPIPHY` for `cart_pi`.
- **Considered, not now: the PHY owning its clock.** LiteX's PHYs do
  (their HyperRAM PHY has its own clock generator), and speak streams
  to their controllers, with the clocking and the backpressure inside
  the PHY. Close to ours; worth trying on a later project.

**The names.** Every class name keeps at least one lowercase letter,
so it never reads as a constant; where one wouldn't, a word goes in
front, as "Cart" does. The word EEPROM is written `Eeprom` in class
names (C constants stay `EEPROM_…`). So:

- `N64CartIO` becomes four: `CartPIPHY`, `CartCICPHY`, `CartSIPHY`,
  `CartCtlPHY`.
- `EEPROMIO` → `EepromPHY`, `SDCardIO` → `SDCardPHY`, `FT245IO` →
  `FT245PHY` (a part number, like the CIC), `FlashIO` → `FlashPHY`,
  `SimFlashIO` → `SimFlashPHY`.
- `EEPROMPeripheral` → `EepromPeripheral`, `NullEEPROM` →
  `NullEeprom`, `I2CEEPROM` → `I2CEeprom`, and the tests'
  `EEPROMModel` → `EepromModel`.
- Nothing else changes. `DebugIO` stays: the probe pins aren't a
  device.

**The steps,** each its own commit, proven, and checked on the bench
before the next:

1. The renames, alone. Proof: the same bitstream bytes.
2. The SD card's PHY into the `cic` clock. Its card-detect synchronizer
   runs in `sync` today while its controller runs in `cic`: a real
   crossing bug, harmless in practice. Bench: playback from the card.
3. The FT245's three synchronizers, from its controller into its PHY.
   Bench: the log.
4. The cart's resource split in four. Proof: the same pin constraints
   for all three boards. Bench: a boot.
5. The cart's four PHYs, with the CIC's synchronizers out of
   `n64/cic.py` and /RESET's out of `sys/subsystem.py`, into the top.
   Proof: the long CIC tests. Bench: a boot, the reset button, the
   PAL self-correction.

## 2026-12-20, night: the I2C controller, designed

Talked through with Nelson; to be built when the breakout's parts are
near:

- **What it says on the wire:** only two conversations. A read: START,
  chip 0x50 writing, ack, the address, ack, repeated START, chip 0x50
  reading, ack, the byte, our NACK ("that's all"), STOP. A write:
  START, chip 0x50 writing, ack, the address, ack, the byte, ack, STOP.
  A missing ack anywhere: STOP, then `done` with `nack`. That one rule
  covers no chip, a chip busy storing, and anything else.
- **100 kHz**, the slowest standard speed: four bytes at boot take
  about 2 ms (against 300 ms before /RESET rises), and rev B's ribbon
  cable and breakout leave its rising edges room. The controller takes
  `clk_freq` and `bus_freq` in its constructor and works out its
  divider, like the SD controller.
- **Two layers.** An engine that knows only START, STOP, write a byte
  (and hear its ack) and read a byte (and answer it), each bit in four
  quarter-steps (SDA set while SCL is low, SCL up, sample, SCL down);
  the pins open-drain, pulled low or let go. And a sequencer above it
  that walks the conversation. The sequencer never thinks about timing;
  the engine never thinks about EEPROMs. (Talked through with the
  engine's steps as single bits; built with whole bytes, since a byte
  and its ack belong together, and the sequencer then reads as the
  conversation itself.)
- **No clock stretching:** the AT24C02 never holds SCL low, so the
  engine never waits on it.
- **Tested against a simulated EEPROM** in the testbench: it decodes
  START and STOP, answers to 0x50, keeps 256 bytes, and can play absent
  (never acks) or busy (nacks its address, as while storing). Write and
  read back; read from an absent chip; read from a busy one; with the
  command interface's contract checked as for the null backend.

## 2026-12-20, night: the region, remembered

Decided with Nelson:

- **One record, four bytes at address 0:** a magic byte (0x64), a
  version (1), the region (0 NTSC, 1 PAL), and a check byte (the
  complement of the other three's sum). Anything that doesn't match,
  or a nack, is "nothing saved": NTSC. A blank chip reads 0xFF, so it
  needs no setting up.
- **Read once, at the MCU's start,** before it sets run: it must be
  done before the console lets go of /RESET (about 300 ms after
  power-on), or the CIC starts late and misses the hello. Four bytes
  take a few milliseconds; keep this path small.
- **Written only after a refusal,** with the flipped region. Blocking
  is the simplest thing that works there: the console is locked out
  and nothing else needs the MCU. Each byte's write is waited out by
  polling until the chip answers again (it nacks while storing), with a
  cap, since the null backend nacks forever. A write cut by the power
  switch leaves a record the check byte rejects: NTSC, then the next
  refusal writes it again.
- **The gift is set up on the bench with Alex's kind of console:** its
  first power-on there is refused and saves PAL, so his first boot just
  works. The self-correction stays, should it meet an NTSC console.
- Two functions, `eeprom_read` and `eeprom_write`, and nothing more
  until something else needs saving (it would get the next four bytes).

## 2026-12-20, night: the EEPROM, in three pieces

Decided with Nelson, for remembering the region across the cart's own
power-off:

- **The MCU never waits on the EEPROM.** A window on the bus that ran
  an I2C transfer per access would stall the CPU (about 100 us a byte,
  5 ms after a write). Instead the MCU starts a command and polls.
- **Three pieces, each tested alone, none needing a CPU:** a register
  bank (the CSR peripheral the MCU sees), and two backends that speak
  one command interface: the real I2C controller, and a null one.
  The bank takes its backend in its constructor, since a bank without
  one isn't a thing; the subsystem chooses which, from the board.
  Bit-banging I2C from the firmware was simpler hardware, but its tests
  would need the soft core running; this way they take seconds.
- **The null backend answers at once, with nack:** the honest answer,
  "nobody here", and the same one as a board whose chip is missing. It
  never pretends a write was kept. Boards known to have no EEPROM get
  it, rather than depending on how floating pins read.
- **Rev B's EEPROM pins get the FPGA's weak pull-ups** as a backstop:
  with the breakout unplugged, the real controller then hears a nack,
  not noise. With it plugged in, its 10k dominate.
- **The command interface's contract** (bank to backend):
  1. `start` is a one-cycle pulse from the bank; `write`, `address`
     and `w_data` are valid in that cycle, and the backend keeps its
     own copy.
  2. The bank never pulses `start` again until `done`.
  3. `done` is a one-cycle pulse from the backend, exactly once per
     `start`.
  4. `r_data` and `nack` are valid in the `done` cycle; the bank
     keeps its own copy.
  The bank turns the pulses into the levels the MCU reads: `busy` from
  `start` to `done`, and `r_data` and `nack` held until the next
  command. `done`, not `ack`: I2C has its own ACK on the wire.
- **Signatures are written as subclasses** of `wiring.Signature` from
  now on (they can take parameters and carry methods, and amaranth-soc
  writes its own that way); the older constants are to be converted,
  as a refactor proven by the same bytes.
- The real controller's clock divider is the fourth place assuming the
  cic domain's 40 MHz ("detecting the wrong region").

## 2026-12-20, evening: detecting the wrong region

Decided with Nelson, after the controls were proven on the bench:

- **Only a stall while the CIC writes the seed means the wrong region.**
  The PAL-on-NTSC capture shows the PIF stopping the clock right after
  the hello, at the start of `WriteSeed`; SummerCart treats the whole
  seed as the window, and so do we. A stall anywhere else is some other
  failure and never flips the region.
- **The firmware names the phase; the gateware keeps the time.** The
  CIC's firmware sets `phase.seed` before `WriteSeed` and clears it
  after; nothing else in the firmware changes. While `phase.seed` is
  set, the gateware counts down 5 ms (the whole seed takes about
  1.5 ms: the 0.5 ms gap, then 24 bits); if it runs out, it latches
  `control.region_failed`. The CIC stays in its wait until the console
  powers off: nothing unwinds, since the hold restarts it from the top.
- **`phase` is under the hold, `region_failed` isn't.** Every restart
  clears the phase; only the MCU clears the flag, by writing a 1 to it
  (not on reading it, which a second read or a debugger would lose).
- **The MCU's answer:** on `region_failed`, flip the region and clear
  the flag, in one write. It doesn't touch `run`: the CIC reads the
  region only at startup, and the next startup follows the console's
  power cycle. The EEPROM, when it comes, keeps the flip across the
  cart's own power-off.
- The 5 ms is counted in cycles at 40 MHz: the third place assuming the
  `cic` domain's frequency, with the SD controller's `clk_freq` and the
  PI bridge's cycle counts (at 80 MHz). To be brought together, from
  the top, where DomainRenamer already says which domain runs where.
- The reset button only pulses /NMI (about 2 us); /RESET never moves
  (measured on the bench). So a CIC stuck while the console stays on is
  freed only by power-off: SummerCart's timeout around the reset
  command covers that. Not needed for the gift so far.

## 2026-12-20, afternoon: the MCU in charge of the CIC

Decided with Nelson, before any detection or EEPROM work: **the MCU has
full control over the CIC.**

- **The MCU is its own component** (`sys/mcu.py`) and owns the address
  map: peripherals are handed in by name, the MCU says where they sit.
  Done first, as a pure move (same bitstream).
- **The console's /RESET is an input the MCU reads**, a register, not a
  reset of the MCU.
- **The CIC gets two controls from the MCU: run and region.** They're
  a register of the CIC's own, on a CSR bus the MCU reaches, so the
  subsystem only connects wires. The region reaches the CIC's firmware
  as an input (a third GPIO pin), replacing the fixed `GET_REGION()`.
- **Revised the same afternoon: the CIC is held while run is 0, or while
  the console holds /RESET.** Two switches in a row; the CIC runs only
  when both are closed. Held means its processor is in reset, so it
  starts from the first instruction every time it's let go: nothing has
  to ask it to stop or wait for it to notice. Only the processor:
  the controls aren't reset by the hold, or holding it would clear run
  and it could never start again. Two facts made the
  console's switch stay in hardware:
  - With the console off, every line is low (the captures). A running
    CIC would take the low clock for the PIF's and fall out of step
    before the console was even on.
  - The PIF clocks the CIC 67 us after /RESET rises. The MCU's loop
    could be busy (an SD transfer) and miss that; a wire can't.
  The MCU still decides: nothing starts the CIC without its run. At
  startup it sets the region, then run = 1, and leaves it; it opens its
  switch only to change something, like the region after a failure.
- **A failure flag latches outside the CIC**, in the controls the MCU
  reads, cleared only by the MCU: resetting the CIC, or the console
  powering off, can't erase the news. During the region lockout /RESET
  stays high (the PAL-on-NTSC capture), so the CIC keeps running and
  whatever notices the failure has the whole lockout to raise the flag.
- **Only a failure at the region nibble means the wrong region.** A
  timeout later in the handshake is some other failure and must not flip
  the region (SummerCart only acts on a timeout in the seed, which
  follows the hello). A stuck CIC needs no timeout to get free, since
  the console powering off resets it; the timeout is for knowing.
- **On the bench** (the dev board stays powered while the console
  cycles), the console's switch does what it does on the cart: no
  firmware needed.

Detection itself (SummerCart's way, a timeout inside the CIC, or /NMI
watched from outside) is still open; SummerCart's design is studied,
not copied (it's GPL; ours began from the MIT-licensed UltraCIC).

## 2026-12-20: the CIC tests at 40 MHz, and why they needed 100

The puzzle Nelson never solved: the CIC runs at 40 MHz on the cart, but
its tests only passed at 100. Two separate causes, found with the boot
captures:

- **The test's console was impatient.** `CICDriver` played a PIF about
  three times faster than the real one: 5 us of clock-low per bit where
  the PIF holds 16.4, and, the one that mattered, 35 us after the
  checksum for the firmware to fill its RAM (`InitRam`) before the
  initial values, where the PIF gives 540. At 40 MHz the CIC missed the
  first bits and fell out of step. Measured from the capture, the PIF's
  timeline: hello; 0.5 ms; the seed; 184 ms; one ignored bit; 0.61 ms;
  the checksum; 0.54 ms; the initial values; 91 ms; a command; 6.2 ms;
  the compare exchange. The driver now uses these; the long waits are
  shortened to 0.6 ms (never shorter than the PIF's longest short pause,
  so the driver is never stricter than the console), each with its real
  value beside it. The tests pass at 40 MHz, about 5 minutes each (2.5
  at 100: truthful is slower).
- **A latent startup bug.** `crt0.S` set the stack pointer before `gp`,
  and only `gp`'s `la` was under `norelax`. The workspace's linker
  relaxed `la sp` into a `gp`-relative add one instruction before `gp`
  was set, so its builds never ran at all (the hello read 0xF), even at
  100 MHz. Nelson's toolchain doesn't relax it, so the cart was fine, by
  luck: a toolchain update could have broken it. Both are now under
  `norelax`; on his Mac `cic.bin` and `mcu.bin` are unchanged, byte for
  byte.

That one image passed and the other failed is itself what gave the
driver away: with real margins, a compiler's small differences don't
decide anything. Both images now pass both tests.

## 2026-12-20: the region's two boots, captured

`gateware/tests/captures/`: the cart's boot with an NTSC CIC and with a
PAL one, both on the NTSC console (README there). From power off, /NMI
rises first (the console powering on; T0), /RESET rises at about 303 ms
in both, and then the PIF clocks the CIC's first nibble:

    NTSC:  0 0 0 1   (0x1)
    PAL:   0 1 0 1   (0x5)

Bit 2 is the region, the only difference. With NTSC the boot goes on:
the CIC keeps talking for the whole 10 s, and /READ starts about 9 ms
after /RESET. With PAL, about 30 us after the fourth bit the PIF stops
the clock and /NMI starts oscillating, a square wave near 160 kHz, until
the power goes; the CPU never reads the cart.

What it suggests (not decided): the failure is visible from outside the
CIC, on a line the FPGA already has, within half a millisecond of
/RESET: /NMI toggling while /RESET is high. Detecting it may not need the
CIC's timing changed at all. And since the lockout lasts until power-off,
the recovery is the EEPROM's: store the other region, boot again.

The same lockout, /NMI toggling, comes when there's no CIC at all (the
FPGA unconfigured while `make run-player` checks the flash, with the
console on).

## 2026-12-19, evening: the top builds what the board has

The cart now builds for all three boards. Nelson's line: **the top knows
IO wrappers, the platforms know resources.** Three steps, each proven:

- **Optional wrappers are `None` in the base.** `ft245_io = None`; the dev
  boards bind `FT245IO`. (The base binding it for every board made
  `hasattr` always true, the gift board included.)
- **`has_log`, worked out once:** `has_log = platform.ft245_io is not
  None`. The host subsystem takes it and builds its signature in
  `__init__`, adding `ft245` only with a log, and building ISViewer and the
  FT245 controller only then. A test builds it both ways.
- **`DebugIO`**, bound in the base, drives `debug.probes` onto the board's
  probe pins (sliced to however many) and `debug.leds` onto its LEDs, if
  any. The top just adds it; code anywhere assigns to `debug.probes`.

Built: the gift board with no ISViewer, FT245, FIFO or LED pins and the
probes on 8 (sync 110.9 MHz for 80, cic 79.6 for 40); Rev B with the
probes on 6.

*DebugIO changed Rev A's bytes:* the debug pins are now requested inside
it, later, which reorders the ports, and abc9's mapping follows the
order (56 fewer cells). Before synthesis the design is the same: all
20,201 RTLIL statements identical apart from which of two names the
debug wires carry and the pin buffers' generated port numbers. Timing
passes (93.2 and 75.4 MHz). Nelson's bench check is the last word.

Left: choosing the board from make (`main_runner` builds Rev A).

## 2026-12-19, evening: the gift board's platform

`platform/gift_a.py`, `GiftRevAPlatform`, written from the board file at
JLC (`hicart-gift.kicad_pcb`), with Rev B (`dev_b.py`, the dev board with
the EEPROM's adapter) merged just before. Each revision stands on its
own, derived from the base with its full pin list, not from another
revision (Nelson: a revision built as "Rev A minus a resource" hides the
board and changes when Rev A does).

- **The gift board keeps the dev board's balls** for everything they
  share: the N64 bus, the SD card, the config flash, the PMOD's eight,
  the clock on J16. It drops the LEDs, the HyperRAM and the FT2232H, and
  puts the EEPROM on B1 and B2 (the HyperRAM's on the dev board). Every
  bank is at 3.3 V on the gift board (the dev board's B1 and B2 were in
  the HyperRAM's 1.8 V bank).
- **Speed grade 7**, not 6: JLC's part is the LFE5U-25F-7BG256I.
- **The SiT8008's 25 MHz**: the shared PLL makes 80.00 and 40 from it (the
  dev board's 12 MHz gives 80.01).

Checked: each of the platform's 49 balls against its net in the board
file, by script; the signal balls left over are only the dedicated
config pins (JTAG, CDONE, reset, the flash clock through USRMCLK). A
throwaway design using the PLL and every resource places and routes on
the 25F at speed 7.

The cart doesn't build for it yet: the top asks for the LEDs and the
FT245 unconditionally. Next: the top decides from what the board has
(the Dec 18 decisions: no way out for the log, no ISViewer), and make
chooses the board.

## 2026-12-19, afternoon: debug.probes, and a board's probe pins

The last knot before the other platforms (Nelson, after the tidy). The
global that goes to the logic analyzer was `debug.pmod`, named after one
board's connector; it's now **`debug.probes`**, named for what it's for,
and a board's pins for it are the resource **`probes`** (the dev board's
PMOD pins, unchanged): one word for one thing. `hicart.debug` is a plain
module now, not a package holding only its `__init__`.

The top connects `debug.probes[:len(probes.d.o)]`: on a board with fewer
pins (6 on the dev board with the EEPROM's breakout) the top bits are
dropped where it's written, not by Amaranth's silent truncation.

The pins stay `dir="io"` with `oe` high, as before; plain outputs change
the I/O buffers, so that's its own step, on the bench.

*Names move placement.* The first try called the resource `debug`, and
the bitstream changed: nextpnr places from the names, in their order.
Below the bytes it was the same (with names mapped, the RTLIL and LPF
identical, and the synthesized netlist's 14,691 cells the same in type,
parameters and connections, compared by wire name), and Nelson ran it
on the bench. Then the resource became `probes`, which sorts where
`pmod` did, and the bytes came back: the same bitstream as before
(sha256 `30ee8a90…ac63`). A rename can cost the byte proof; the netlist
comparison is the fallback, and the bench the last word.

## 2026-12-19, afternoon: the gateware, tidied

The platform split (`platform/base.py`, `platform/dev_a.py`) merged after
Nelson ran the cart on it, on the bench. Then, his call: stop holding on
to what we don't use.

- **The debug designs are gone** (`design/flash`, `uart`, `uart_write`,
  `remote`, `ila`), with what only they reached: `debug/ila` (LUNA's ILA),
  `debug/serial`, `debug/wishbone` (the Wishbone commander for the HyperRAM
  work), `soc/stream`, and the HyperRAM controller (mostly LUNA's, never
  used), with their tests. They were for poking around before the cart
  worked; now there's the log through ISViewer, the logic analyzer on the
  PMOD, and someone to think it through with. Git keeps them.
- **Programming is out of the platform.** A platform says what a board
  has; getting a bitstream onto it is the bench's, done by the top
  Makefile with the adapter in `bench.env`. The gift board will have its
  own adapter (Nelson's current one stays in the test harness): a second
  adapter is lines in `bench.env`, nothing in the gateware. A build no
  longer needs `ecpprog` on the PATH.
- The dev board's platform keeps its `ram` pins: the HyperRAM chip is on
  the board, and unrequested pins don't touch the bitstream.

If a debug design is ever wanted again: one entry point with the design
as a parameter (`make gateware DESIGN=…`, the cart the default), sent by
the Makefile like the cart's bitstream; no main guard per design.

Proof: the same bitstream (sha256 `30ee8a90…ac63`); 58 tests pass (the
earlier 62 less the 4 removed with their code).

## 2026-12-19: JLC's production files, and the mask at 1:1

JLC's production files for the bare boards (Y37) came back for
confirmation, and we compared them with what we sent, layer by layer and
hole by hole (gerbv renders aligned on the outline, and the apertures and
drill hits read straight from the files):

- *Our upload is inside, byte for byte* (all 13 files).
- *Outline, outer copper:* the same. Copper grown about 0.025 mm on their
  films (0.350 → 0.378 at the BGA): etch compensation, back to our size
  once etched.
- *Inner layers:* 102 (GND) and 132 (PWR) pads with nothing connected
  removed, non-functional pad removal; no plane trimmed.
- *Drills:* all 231 of ours, in place, with plating allowance (1.0 →
  1.15, 2.5 → 2.65, NPTH +0.05, vias as drawn). Plus 23 holes of 0.65 mm
  on the routed outline at inside corners: reliefs for the router, the
  nearest copper 0.48 mm away.
- *Silkscreen:* trimmed only where it lay on pads. Their QR marking is on
  the frame's top rail. Their "sk" layer marks our 156 vias for plugging.
- *Solder mask: every plated pad's opening snapped to 1:1 with their
  compensated copper.* U1's 256 openings went from our 0.450 mm to 0.375
  mm (their copper 0.378), and every other round pad the same way (0.887
  → 0.812, 1.1 → 1.025, 1.8 → 1.725, 4.1 → 4.025). Openings drawn much
  larger on purpose (2.0 on 1.0 pads) were left alone. Reliefs were added
  along the routed edges and around non-plated holes.

*Why:* JLC upgraded its mask imaging to LDI (laser direct imaging) in June
2025, and its capabilities page now gives soldermask expansion as 1:1,
with reorders following the previous production file. With the mask laid
by laser, aligned to the board, the misregistration that clearance used to
cover (plain on the older dev board under the microscope) mostly goes
away, so they no longer leave room for it. It's a rule, applied the same to
every pad, not an engineer's choice. We broke no rule of theirs: the
closest BGA opening to a via pad was 0.10 mm, against their 0.09 mm.
Outside JLC: KiCad's plot dialog warns when the global mask margin isn't 0,
since most fabs expect 0 and apply their own; an EEVblog thread ("JLCPCB
alters soldermask without any notice") ends in the same advice we
followed: confirm the production file, and compare it with yours.

*So the mask expansion is the fab's process parameter, not our design
intent.* Our intent is the copper; the fab makes the mask fit its
equipment. Yesterday's 0.05 mm built into the BGA footprint (PLAN, the
BGA's mask opening) answered a 2020 process, and comes out: out of the
library footprint, and U1 updated from it. Rev A's files stay the same
bytes (`make check`), since the board's global margin is still 0.05.

*Not believed until seen:* a bare board from this order under the
microscope (Nelson), the BGA openings against their pads.

For the next revision and order: the board's global mask expansion at 0,
and the production-file comparison as a script, run before every
confirmation (PLAN).

## 2026-12-18, evening: two days at JLC for two parts with no 3D model

The gift boards' order (W2026121711535320) sat in Data Preparation from
Wednesday evening to Friday evening, the PCBA also in "Advanced option
review", with no email. Nelson asked support (PCBA, by chat; open
Saturdays 9 am to 6 pm China time, so from 5 pm Friday here). It was
waiting on the remark that named Q1 and L2 as having no 3D model (PLAN,
the order). Their answer: they'd make the placement preview (DFM) from
the BOM, the CPL and the silkscreen for us to check, Q1's pin 1 following
the silkscreen mark; was that okay? Nelson said yes. Both are safe that
way: Q1 (DMG1012UW, SOT-323) fits its pads only one way, and its pin-1
mark is at pad 1; L2 (2.2 µH, 0805) has no polarity.

For the next order:

- *A part with no 3D model in JLC's system puts a person in the loop,*
  and that took about two days here. Prefer parts whose LCSC page shows a
  3D model; where one has none, plan for the wait.
- *Ask support on day one,* not day two: the review was waiting on an
  answer, and no email said so. Asking was what moved it.

## 2026-12-18: the platforms, per board, and what a board can lack

The gift board lacks things the dev board has (the FT2232H, the
HyperRAM), and the dev board will soon carry the serial EEPROM's breakout
on its PMOD, leaving fewer pins there for debugging. Decided (Nelson),
before any code:

- *Debug stays one global, 8 bits* (`hicart.debug`): reachable from
  anywhere, for probing only, and nothing real depends on it. It beat
  plumbing debug signals up through the hierarchy, which was laborious.
- *A board has a debug connector, not a PMOD,* with as many pins as that
  revision has (8 on the dev board as it is, 6 with the EEPROM's breakout
  plugged in). The global is connected to it as it is; on fewer pins, the
  top bits just aren't seen.
- *A base platform class, and a subclass per board revision,* each with
  its own pin map, since pins can change completely between revisions.
  The dev board with the breakout counts as a revision of its own, as a
  board with the EEPROM on it would.
- *The platform says what the board has; the top decides what to build.*
  Where a part is absent, what uses it isn't built.
- *No way out for the log means no ISViewer on the bus.* libdragon probes
  for it by its magic number, finds nothing, and doesn't log. The gift
  board goes without: what might need debugging there (region switching,
  a deeper bring-up failure) doesn't need the log, and if it ever did, it
  could be bodged out on a debug pin for a while.

- *A subsystem's signature says what it talks to* (Nelson, later the
  same afternoon). The host subsystem is told by an argument whether
  there's a way out for the log, and builds its signature from it: the
  `ft245` member exists only when there is. Without it, the top builds no
  FT245 IO and has nothing to connect, and the subsystem builds no
  ISViewer or FT245 controller inside. Nothing dangles, and a test can
  see the member is missing.
- *The platform's IO stays in the top,* not pushed down into the
  subsystems: they keep only ports, so their tests need no platform, and
  the top's connections stay the one page that shows how the cart is
  wired. Pushing platform things down has always been regretted.

Whatever the code's shape, rev A's bitstream comes out the same bytes
before anything else changes.

## 2026-12-18: nine days on the cart, unplanned

The cart has been running since the evening of 2026-12-09, when the last
player change went on (a044bec, flipping with the stick and C) and the
console was restarted: the player and the gateware together, left on, the
first long run of the two since the move into hicart. The gateware had
run long before (all through Montreal); the new player on it had not.

On 2026-12-18, about nine days in, Nelson found it still playing, not
stuck on a frame, and flipping still worked. Nothing was logged or
counted: a soak by accident, not a measured one. It says the SD
controller, the video and the player hold up for days; a planned soak,
with the log kept, can come before the gift.

## 2026-12-09, evening: flipping with the stick, C, and a gentle repeat

How Alex flips, widened (DESIGN, "Input and the feed", which had the
stick and a capped repeat as "later"):

- *The stick, and C-up and C-down,* flip like the d-pad, "so it doesn't
  matter which button he reaches for first" (Nelson). The stick counts
  past half its range (libdragon's axis, 45 of 90).
- *Held, it repeats:* the first flip at the push, one more after 700 ms
  held, then one a second while still held. Slower than pre-roll on the
  cart (100-480 ms), so each Vine is seen going by; hammering can't hurt
  the player (DESIGN, "Hammering stops being a special case"), so the
  numbers are only about feel. A let go or a change of way starts the wait
  over; a repeat is timed from when it flips, so a gap between askings
  never makes a burst.

*Where it lives:* the Vines screen, the director, which DESIGN gives the
feel (held buttons, rate limits): `way_held` and `flip_asked` in
`screens/vines.c`, the two waits beside the fades at its top. The input
layer gained one fact and no policy, `input_stick_y` (the stick held up,
down or neither); the front door script never pushes it. A first version
put all of it in `input.c`, folding the stick and C into the d-pad's
presses; Nelson found it messy, and it was policy in the wrong layer
(branch `player-stick`, superseded).

*On the bench (Nelson, the first version, same behavior):* the stick "I
like this a lot. Feels good"; the repeat "works great", 700 ms for now,
maybe a touch slower once he's lived with it. A dead zone (flip past 45,
re-arm below about 20) waits, in case a loose stick ever flips twice.

## 2026-12-09, evening: the heap across the egg, on a true 4 MB console

The fix from "the heap across the egg" (the explicit reservation,
`mixer_ch_reserve_vadpcm`), on the cart with the Jumper Pak in: a console
with exactly 4 MB, nothing beyond it to hide a heap that grows. Nelson
took the path that used to fail: the title, the Vines, the title, the
Vines, the title, the egg, the title, the Vines, the title. `make log`,
the heap lines:

| The title, from | Used | Fragmented | Top |
|---|---|---|---|
| the logo | 871 KB | 0 KB | 1,652 KB |
| the Vines | 896 KB | 2,012 KB | 3,736 KB |
| the Vines | 896 KB | 2,012 KB | 3,736 KB |
| the egg | 896 KB | 2,012 KB | 3,736 KB |
| the Vines | 896 KB | 2,012 KB | 3,736 KB |

No warning; the top never moves after the first Vines, egg or not, and
stays 296 KB under the line (4,032 KB). The same figures as the template
version's run, to the KB: the two reserve the same. The first Vines'
25 KB left behind, and the Vines' peak, are as before (both for later).

Also in the log, three entries into the Vines:
- `TV: NTSC, 59.826 Hz`, as before.
- Every stream `blocking=0`; `try_misses` 0 or 1.
- Pre-roll (open to ready, then frame 0 drawn): 100 ms and 157; 407 and
  477; 312 and 377. The first entry's first Vine came up fastest of any
  measured so far; the spread is still 100-480 ms.
- The RDP: 7.9-8.3 ms a draw on average, 18.0 at the most.

## 2026-12-09: the board's power, through the YKUSH

`make cold-boot` (the name from "the top level's names, decided"), with
`board-power-on` and `board-power-off` beneath it, for a hardware Claude
to have the whole bench: most trouble needs only `power-cycle`, but the
board has latched up once or twice, and JTAG can't reach it then.

*Why the order matters:* the dev board's 3.3 V comes through a TPS2111A
power mux (`hardware/cart-ecp5/Power.kicad_sch`), from the console or
from USB, the console first. So cutting USB while the console is on does
nothing, and the board is off only with both off. USB is there so the
FPGA can be programmed with the console off; the gift board has neither.

*The sequence:* console off, board off, 2 s, board on, wait for the
board's FT2232H to show up again (`scripts/wait_for_usb.sh`, through
`system_profiler SPUSBHostDataType`: on Nelson's Mac the older
`SPUSBDataType` lists nothing, which the first run found), the bitstream
sent, console on. Coming back on, the
FPGA loads whatever the flash holds; that's stateful (it may be an old
bitstream, or another design's), so cold-boot always sends the build's,
as `run-*` do (Nelson's).

*Checked by hand (Nelson, at the bench):* the YKUSH XS is `YKD9180`
(now in bench.env). `ykushcmd` only finds an XS when told the board's
kind first: `ykushcmd ykushxs -l`, then `-d`, `-u`, `-g`, with no port
number (one port). With the console off, `-d` turned off the YKUSH's
LED and the board's config-good LED; `-u` brought both back, the FPGA
loading from flash by itself.

*Installing ykushcmd:* from Yepkit's repo, branch `development` (where
macOS support is). Its `install-macos.sh` puts hidapi's dylib beside the
binary in `/usr/local/bin`; instead, hidapi linked in statically, one
binary and nothing beside it: `cmake -S . -B build-static
-DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF`, build, check
`otool -L` shows no libhidapi, `sudo install -m 755
build-static/src/ykushcmd /usr/local/bin/`. In `/usr/local/bin` so every
user's PATH has it, the hardware Claude's account included.

*On the bench (Nelson, 16:59):* `make board-power-off`, then
`board-power-on`, which returned once the board's FTDI was back; then
`make cold-boot`, the whole sequence: it works. Every target that was
there prints the same commands as before (`make -n`).

## 2026-12-08, evening: the heap across the egg

The 4 MB warning's path (Nelson's: the player, the egg, the player
again), read in the code. No test ever reached the egg: it lives only on
the dev and full cards, and the tests run on the test card
(`egg_here()` is false there), so the front-door test's rule-5 check
(DESIGN, rule 5: a screen frees everything it allocated) only ever went
title, Vines, title.

The suspect: the egg's song is 32 kHz *stereo* VADPCM; the title's music
is 32 kHz *mono*; both play on `SOUND_MUSIC_CH`. In libdragon's mixer
(`src/audio/mixer.c`, around lines 1040-1100), a channel's sample
buffers are made lazily when it plays: going to stereo VADPCM, it closes
the mono buffer and allocates a stereo pair, during the egg, wherever the
heap has room then; leaving stereo (the title's mono music again), it
frees the pair's second half but keeps the primary buffer, which is big
enough. So a block made during the egg outlives it, in the middle of the
heap: the lazy, first-use allocation rule 5 warns about, and enough to
leave the Vines' big blocks no longer fitting where they were. Read in
the code; not yet measured.

To measure it: the cart's `main.c` (only the product's: the test ROMs have
mains of their own, so no test or baseline moves) prints a line each time
the title comes up, saying from which screen: used, fragmented (free but
stranded between blocks), and the heap's top (how far it reaches into
RAM: past 4 MB less the stack is what the warning reports).

*Measured on the cart (Nelson, the same evening):* the title from the
logo, used 855 KB, fragmented 0, top 1,644 KB; from the Vines, used
888 KB, **fragmented 2,009 KB**, top 3,716 KB; from the Vines again, the
same, top 3,752; from the egg, **used 892 KB**, fragmented 2,005; then
the Vines: the warning. The line it watches is 4,032 KB (4 MB less
libdragon's 64 KB stack). So:
- The first Vines leave 33 KB behind, high in the heap (most likely the
  mixer's buffers for their sound, made the first time it played), and
  the 2 MB freed below can't go back to the top: stranded.
- The Vines' peak is 3,716-3,752 KB of 4,032: about 300 KB of room, egg
  or not. Its own question, for later.
- The egg leaves 4 KB more, in the holes the Vines' blocks used: on the
  next entry they don't fit, and the heap grows past the line.

*The fix (Nelson chose it):* the mixer's buffers made once, at boot, and
kept: rule 5's forever memory. In the fork (branch `mixer-reserve`),
`mixer_ch_reserve_vadpcm(ch, channels)`: the buffers `mixer_ch_play` would
make for VADPCM (as audioconv64 makes it, 9-byte frames, with wav64's
VADPCM state) with 1 or 2 channels, at up to the channel's frequency limit,
made now (stereo: `ch` and `ch+1`), never freed or remade until
`mixer_close`; a waveform that doesn't fit stops with an assertion naming
the channel. One copy of the sizing: it works from a waveform's shape,
which `mixer_ch_play` takes from the waveform and the reservation states.
The reservation sits beside the channel's limits, not in its flags (the
RSP ucode reads those). Chosen over making lazy allocation go away for
every user (the fork is the project's own, Nelson: do what's best for it)
and over playing a silent sound at boot (it would depend on the mixer
happening to keep buffers, the behavior that surprised us).

A first version took a waveform as a template (`mixer_ch_reserve(ch,
like)`): the chime for the Vines' channel, the title's music, and a made-up
stereo file for the egg. Nelson asked why not say what we want; every
sound being VADPCM, the explicit form is clearer, needs no made-up file,
and opens no ROM file at boot (which, it turned out, grew something by 16
bytes, once: the flip test's baseline would have moved).

Every sound is VADPCM, 16-bit; they differ in rate and mono or stereo:
the Vines, channel 0, mono 32 kHz (`cards/scripts/vine-sound.py`: every
Vine "32 kHz mono, VADPCM"); the effects, channel 1, mono 16 kHz, whole
in memory (they play without sample buffers: nothing to reserve); the
title's music, channel 2, mono 32 kHz; the egg's song, stereo 32 kHz,
which played on channel 2 too, so the channel changed format every time:
now on a pair of its own, 4 and 5. The player reserves 0 (in `boot()`),
2 and 4-5 (in `sound_init`). Measured: channel 0's reservation is 4,032
bytes and 48 of state, exactly what each Vine needs.

Checked in Claude's workspace (libdragon built from the branch): `make
player-verify-full` PASS (1 layout: the padded-heap probe of
playback-hard-pal showed one frame late; DESIGN, "A failure that moves
with layout"), no baseline changed; the front-door test passes (the
title's music on its reserved channel); the flip test's heap the same as
its baseline.

*On the cart (Nelson, 17:39, the template version; the explicit one
reserves the same sizes):* the same path, logo, Vines, Vines, egg, Vines:
no warning. Used 871 KB from the logo, then 896 KB, fragmented 2,012 KB,
top 3,736 KB every time the title came up, after the Vines and after the
egg alike: the egg leaves nothing behind and nothing grows. The egg's
song sounds right on its new channels. Not as predicted: fragmentation
didn't drop. The first Vines still leave 25 KB behind, high in the heap,
made on first use and kept (not the lap or the order lists: freed); the
2 MB below it is the Vines' own space, refilled on each entry, so the top
holds. A known leftover, found when there's a reason to; the Vines' peak
(about 300 KB under the line) is the real limit.

## 2026-12-08, afternoon: the player on the real cart

MILESTONE: the player runs on the real console. The full card copied to
the SD card (`cp -R cards/build/full/. /Volumes/<card>/`: Nelson's `cp`
is GNU's, which ignores a trailing `/` on the source, so `/.` for the
contents; the bring-up's `.m1v` stays beside it), `make flash-gateware`
(the flash still held step zero's bitstream, without ISViewer: a cold
boot would have lost the log), then `make run-player`. The title screen
on the Cam Link, then Alex's Vines off the SD card, flipped with the
d-pad, every flip logged on the Mac through ISViewer. Nelson: "It feels
really good to flip through them. There's a small but not so significant
delay. The video looks good."

From the log (a full one, from boot, kept by Nelson as `player-run-1.log`):
- `TV: NTSC, 59.826 Hz`: the real console's field rate, measured.
- Every stream `blocking=0`: playback never waited on the SD card, on
  real hardware (the async reads from Montreal, proven). `try_misses`
  in the thousands on the video streams, as the polling expects.
- Pre-roll (a Vine's open to ready): 587 ms on the first run; 292 and
  352 ms on the next (frame 0 drawn 50-60 ms after ready). The delay
  Nelson feels, with numbers; it varies.
- The RDP: 6.9-7.1 ms a draw on average, 17.3-17.6 at the most.

Found:
- *"WARNING: Allocations beyond 4 MiB: this ROM requires the expansion
  pak"* (libdragon, `system.c`: printed once, when the heap's end first
  crosses 4 MiB less the stack). Nelson found the trigger: enter the
  player, leave, start the egg, leave, enter the player again. So memory
  isn't coming back, or what's left is too fragmented for the player's
  big blocks the second time. On Nelson's console (an Expansion Pak in)
  the heap just grows; without one, that second entry could fail. The
  ares tests at 4 MB never take that path, and DESIGN's budget was
  measured on the test card (the full card's 758 Vines never ran at
  4 MB). Next: a heap line (used, free, largest block) at each screen's
  entry and exit; the same path in ares at 4 MB; then on the cart, with
  the Jumper Pak Nelson has found.
- *One null byte at the start of a log:* one per `make send` (Nelson
  confirmed). While the FPGA is wiped or reconfigured its pins aren't
  driven, WR dips, and the FT2232H takes a byte (0x00) from the idle
  data lines. Harmless; the reader drops nulls. The gift board has no
  FTDI.
- *Audio:* the egg's music heard briefly through the Cam Link and
  QuickTime, very quiet, under a lot of static; the Vines' audio not
  heard at all. Their `.wav64` streams are read in full (`blocking=0`),
  so the data arrives: the cause is more likely the mixer's levels or
  the capture chain (the HDMI converter, the Cam Link) than the card.
  Later the same afternoon, listening longer (Nelson): the static starts
  as the cart boots, already at the title screen; a tone that starts
  high, sweeps down, breaks up, goes quiet, comes back like popcorn,
  grows to a roar, fades, and starts again, over minutes. That's how a
  beat sounds: two clocks at nearly the same frequency, drifting against
  each other. And the board's cart audio pins, pads 24 and 49 (AUDIO_L,
  AUDIO_R, into the console's audio mix), are connected to nothing
  (KiCad: `unconnected-(J3-AUDIO_L-Pad24)`, `-Pad49`): floating beside
  80 MHz clocks, they could be the antennas. A hypothesis. To tell the
  suspects apart: Mario 64 on the cart (the same static means not the
  player's code); a retail cartridge through the same console, converter
  and Cam Link (clean means the board, static means the capture chain).
  If it's the board, the gift board ties them to something quiet, after
  checking what a retail cart does with pads 24 and 49.
  *Settled the same afternoon: it's the capture chain, not the cart.*
  SummerCart64 leaves the same two pads unconnected
  (`unconnected-(J_N1-AUDIO_L-Pad24)`, `-Pad49`, in its `hw/pcb`), and
  Mario 64 on Nelson's cart had the same static over its music. Then a
  retail Mario board in the same console, through the same converter and
  Cam Link: the same hiss and popcorn, the music heard only faintly, and
  only while the static is there (as with the Vines: the sound and the
  static come and go together, as a path losing and finding the signal
  would). So the HDMI converter, the Cam Link, or how QuickTime takes
  the audio. To hear the cart: the A/V cable's red and white, through an
  RCA-to-3.5 mm adapter, into headphones or an audio input on the Mac.
  (Learned on the way: a retail board without its shell can be pushed in
  too far, and then shows nothing.)
  *And heard, the same afternoon:* through a cheap composite-to-USB
  capture adapter (the N64's ordinary A/V cable, in place of the HDMI
  converter: the console has one A/V port), the cart's audio is clean:
  the Vines' sound "perfect" (Nelson), the title screen's and the egg's
  too. The picture is better than through the converter, and it keeps
  capturing through a power cycle. It works only in some of the Mac's USB
  ports (a USB 2.0 device, 500 mA: likely the fixed bus slice its video
  stream reserves, which some hubs and docks can't give, not power). This
  is the capture path from now on, and the more predictable one for
  checking held frames.
- *Only the d-pad flips;* the analog stick could too.
- *The log reader one-liner held its output in a pipe* (my `write() or
  flush()` never flushed: `write` returns 1); `python -u` fixed it. Now a
  proper reader in the repo: `make log` (`scripts/log.py`; the board's
  serial from `bench.env`), printing as it arrives, nulls dropped;
  `--save FILE`; for experiments, `--until TEXT` (stop at the end of the
  first line holding it, exit 0) and `--seconds N` (exit 1 if the text
  never came). Tested against a stand-in that plays back a scripted log.

## 2026-12-08: ISViewer, the console's log out over the FT245

The first piece of the hardware loop (a Claude reading the real console's
logs as it read ares's): libdragon's ISViewer, as emulators implement it,
in the gateware, its bytes out through the FT2232H's FIFO channel.
`gateware/src/hicart/host/isviewer.py`; its docstring has the register map.

The protocol (libdragon `src/debug.c`, `isviewer_init`, `isviewer_write`):
the console detects it by writing a value at `0x13FF0000` and reading it
back (`~0x12345678`, then `0x12345678`); for each message, up to 512 bytes
as 32-bit big-endian words from `0x13FF0020`, then the length to
`0x13FF0014`, which sends it. A real ISViewer is a 64 KB ring with read
and write pointers; libdragon starts every message at 0, so its "write
pointer" is a length, which is all emulators read. The player and the
bring-up already call `debug_init_emulog()`: no software change needed.
(Before this, the probe got 0 back from the decoder's `err`, and libdragon
concluded there was no ISViewer.)

Decided with Nelson:
- *No back pressure on the console's side* (the PI bus has none: its
  timing is fixed, the cart can't make it wait). Two banks of 512 bytes:
  the console fills one while the other drains to the stream; a message
  committed while the other is still draining is dropped and counted
  (DROPPED, at `0x004`, readable by the console). The FT245 drains faster
  than the console can fill a bank (a 512-byte message is ~128 PI writes,
  ~20,000 cycles at 80 MHz; draining it ~10,000), so a drop means nothing
  is reading on the Mac. The sizing argument is a test
  (`test_flat_out`), not a spreadsheet.
- *A plain byte stream out*: framing, if the link ever carries more than
  the log, goes between ISViewer and the FT245, not in it.
- *The FT245 stays in asynchronous mode*: tested, fast enough, no clock
  crossing (it runs in `host`, at 80 MHz, the clock its cycle timings were
  tuned at). Its timings as nanoseconds from the datasheet: a cleanup for
  later. Synchronous mode (the EEPROM, the host software, a crossing, and
  channel B) only if the bandwidth is ever needed.
- *Where it sits*: a Wishbone peripheral in `host/`, behind its own
  `WishboneBridge` on the seq decoder at `0x13FF0000` (a 1 KB window,
  clear of the ROM at `0x10000000`-`0x107FFFFF` and the registers from
  `0x1FF00000`); `cart.Top` owns the FT245 pins (`platform.ft245_io()`) and
  hands them to the host subsystem, like the other IO components.
- The console's 16 bits arrive as they are (the PI bridge passes `AD`
  through, both lanes on), so the buffer keeps them as written and the
  drain sends bits 15-8 first. No lanes to swap, unlike the SD buffer.

Checked in Claude's workspace: the tests (detection; messages of every
length mod 4, padding never sent, 512 bytes; a drop when nothing reads,
the waiting message intact after; the flat-out sizing) and the whole
suite pass; the bitstream builds and meets timing (97.8 MHz against 80;
37% of the logic, 44% of the block RAM). The bring-up prints a first line
at boot ("bring-up: hello from the cart").

*On the bench, 12-08, 12:53:* it worked. With a reader on the Mac
(pyftdi, `ftdi://ftdi:2232h:FT5RTNBA/1`, as the debug designs read it)
and `make run-bringup`, "bring-up: hello from the cart" arrived as the
console booted, and again on a second run: the first line ever out of
the real N64 through the cart. Nelson: "Wow. It worked." Not yet: the
player on the cart.

Next (Nelson's question): list the registers in ISViewer's memory map.
The way: the register side as amaranth-soc CSRs (MAGIC, DROPPED, LENGTH)
behind `csr_ext.WishboneCSRBridge(byteorder="big")`, as the mailbox does,
joined to the buffer by a small Wishbone decoder inside; the CSRs commit a
32-bit register when its last byte is written, so LENGTH's "the low half
sends" stops being hand-written. Proven by the same tests, and the same
hello on the bench.

*Done, the same day:* the map now names them (magic `0x00`-`0x03`,
dropped `0x04`-`0x07`, length `0x14`-`0x17`, buffer `0x20`-`0x21F`). The
buffer and the registers are split by hand, one comparison at `0x20`: the
buffer's window doesn't start at a multiple of its size, so it can't be a
window on amaranth-soc's decoder, which matches each by one address
pattern (it accepted one, but it couldn't route it right). The four tests
pass unchanged; the bitstream meets timing (92.4 MHz against 80).

## 2026-12-07, evening: the gateware from pdm to uv

The gateware's Python environment is uv's now, like mastering's and the
art's: `gateware/pyproject.toml` and `uv.lock`; `pdm.lock` is gone.
Exactly the same packages: the Amaranth family from git at the same
revisions (`[tool.uv.sources]`), every other package pinned to the
version pdm had locked (`constraint-dependencies`), so the toolchain
(yowasp's yosys and nextpnr, which decide the bitstream) moves only on
purpose. Compared lock to lock: 28 packages, every version and revision
the same.

What pdm did beyond installing, carried over:
- *The override:* `amaranth-stdio` at its revision asks for amaranth
  < 0.5; the design needs 0.5.10, so it's overridden
  (`override-dependencies`, as pdm's `resolution.overrides`), with the
  `builtin-yosys` extra (without it `amaranth-yosys` dropped out).
- *The toolchain's variables* (`YOSYS`, `NEXTPNR_ECP5`, `ECPPACK`,
  pointing Amaranth at yowasp's tools): pdm set them for `pdm run` only;
  now `platform/rev_a.py` sets them (if not set already), so they hold
  however the design runs, the debug designs by hand included
  (`uv run python -m hicart.design.ila`).
- The package builds with hatchling now, not pdm-backend.

Proof, in Claude's workspace (which can build the gateware now): the
bitstream built with pdm from `pdm.lock`, then with uv from a fresh
environment: the same bytes. The tests: 58 passed, 2 skipped (the CIC
tests), and one failed only because `tests/integration/test_read.py`
reads `roms/sm64.z64`, which isn't in the workspace: the gateware's tests
need Mario too (not in the inventory). Then on Nelson's Mac: the same
bytes as his pdm-built bitstream, and the tests.

Learned in passing: building the design requires `ecpprog` on the PATH
(`rev_a.py` lists it among the required tools), though only the debug
designs run it. In the workspace a stand-in does.

## 2026-12-07, evening: skipping a flash (step 4), and the firmware's sources (step 3)

*Step 3:* the bitstream is rebuilt when the firmware's sources change.
The gateware's rules made each `.bin` only when it was missing, so a
firmware edit went to the cart as the old firmware. Now the firmware's
own Makefiles are always asked (FORCE), and the bitstream is rebuilt only
if a `.bin` changed. On Nelson's Mac: `make gateware` with nothing
changed didn't rebuild; after `touch firmware/mcu/src/main.c` the
firmware and the bitstream did, and the bitstream came out the same
bytes (so the build is deterministic too).

*Step 4:* a flash is written only if the flash doesn't already hold those
bytes. `scripts/flash-if-changed.sh` checks first (`ecpprog -c`: reads,
writes nothing), and writes only if they differ. First drafted as a
record of what was last written (a fingerprint in `build/bench/`, branch
`flash-records`, never merged); Nelson asked to measure reading the flash
first, since if it's quick, better not to keep derived state elsewhere.
Measured on the bench: the bring-up's 384 KB checked in 0.6 s, start-up
included (so about 10 s for a full 8 MB ROM, against 6 minutes to write
it); a difference found in 0.05 s (it stops at the first block that
differs). So the flash itself is compared, and nothing is remembered that
could go stale. `ecpprog -c` exits 0 on a match and 3 on a difference;
anything else is a failure to check, shown as it is. A check wipes the
FPGA's running design, as a write does (DONE in the status register went
from 1 to 0): after any `flash-*` the FPGA is blank, written or not, and
`run-*` sends after. Tested with a stand-in ecpprog: an empty flash, the
same file again, another file, a failed write (make fails), the next
after it, and no ecpprog at all.

## 2026-12-07, evening: the new names, and the old ones retired (step 2)

The top Makefile has the names decided earlier (`make help` lists them),
run on the bench by Nelson beside the old ones first: `make help`,
`run-bringup` (flashed, sent, cycled: the loop plays), `power-off`,
`gateware-test` and `gateware-test-full` (the CIC tests ran, not
skipped). Then the old ones went:

- *At the top:* `send-gateware`, `program-gateware`, `program-software`,
  `program-testrom`, `n64-up`, `n64-down`, and the catch-all that sent
  every other name to the player. A bare `make` prints the help; a typo,
  or an old name, stops with "no rule"; a missing test ROM stops with
  "no rule to make target 'roms/sm64.z64'".
- *In the projects:* the gateware's `send`, `program` and `run`, the
  bring-up's `program` and `run`, the player's `program`. Only the top
  touches the cart now, and only it reads `bench.env`.
- *The power script's `--silent`:* gone; a missing iBoot host is an
  error.
- *The instructions typed at the top* say the new names: CLAUDE.md (and
  a line there on the front door), DESIGN's tiers and card table, the
  cards' table: `make player-verify`, `make player-emulate-full`, ...
  The player's own files keep its own names (`make verify` inside
  `software/player/` still works); older NOTES entries keep the names of
  their day.

Proof: the new cart targets run the same ecpprog commands as the old
ones did (`make -n`); the player's ROMs the same bytes
(`make player-verify BASE=master`).

## 2026-12-07, evening: bench.env (the build's step 1)

`bench.env` at the top holds the bench's hardware: the JTAG adapter
(`JTAG_DEVICE`, `JTAG_INTERFACE`), the board's FT2232H (`BOARD_SERIAL`,
`BOARD_BAUD`), the ROM's offset in flash (`ROM_OFFSET`) and the iBoot
(`IBOOT_HOST`), each with a note on how to find it again. The four
Makefiles with bench targets include it; `scripts/set_power_state.sh`
takes `--host`, or else reads `bench.env` from the repo's top (found from
its own place, so it runs from anywhere). Left as they were, as decided:
`rev_a.py` and the debug designs, which have the serials written in.

*Changed from the afternoon's plan:* the environment doesn't override
`bench.env`; only a make argument does (`make n64-up IBOOT_HOST=…`), or
`--host` for the script. `IBOOT_N64` lived in Nelson's `~/.zshenv`, and
an environment that wins would let a stale line there quietly beat the
file. The script no longer reads `IBOOT_N64`, so the `~/.zshenv` line can
go.

Proof: `make -n` of every bench target (`program-testrom`, `n64-up`,
`n64-down`, `send-gateware`, `program-gateware`, `program-software`, the
player's `program`, the gateware's `run`) prints the same ecpprog
commands as before; the power script's lines gain `--host
iboot-g2-a1c0`, and with `curl` stubbed it calls the same URL. The
player's ROMs the same bytes (`make verify BASE=master`). Then on the
bench, by Nelson: `make n64-up`.

## 2026-12-07, evening: the top level's names, decided

The names for the new top Makefile, agreed with Nelson (the design, not
built yet). One rule for all of them:

- *What's done to the cart is a verb, at the top:* `send`,
  `flash-player`, `flash-bringup`, `flash-testrom` (`TESTROM`, Mario 64 by
  default), `flash-gateware`, `power-on`, `power-off`, `power-cycle`,
  `run-player`, `run-bringup`, `run-testrom`; later `cold-boot` (the
  YKUSH) and `gift` (bitstream and ROM in one image).
- *What happens inside a project is prefixed by its name:* `player`,
  `bringup`, `firmware`, `gateware` build each; `gateware-test`,
  `gateware-test-full` (with the CIC test: 3 s vs. 2½ min);
  `player-<anything>` passes `<anything>` to the player's Makefile
  (`player-verify`, `player-emulate-full`, `player-ares-test-flip`), so
  its targets never have to be listed at the top, and a name without a
  prefix that isn't one of these fails with "no rule". `masters`,
  `card-*` and `art` stay as they are.
- A bare `make` prints the help (`make help`), and builds nothing.

Why: *flash*, not *program*: it says where it goes, now that sending and
flashing are different things. *Separate targets*, not `ROM=`: easier to
remember and listed by `make help`; underneath they share one rule.
*`full`*, not *`long`*: long is the reason it isn't run every time, not
what it is (and the player says `verify-full`). *`player`*, not
*`build`*: names say what they make (and the bring-up may become a soak
test). If the cart's verbs and the projects' names ever need telling
apart more plainly, a prefix on the verbs; not for now.

How Make makes `run-player` the "do everything" target: it depends on
`flash-player` and `send`, `send` on the bitstream, the bitstream on the
firmware's sources; so it rebuilds only what changed, skips a flash
whose bytes the flash already holds (six minutes saved for a full ROM),
sends, and power-cycles.

The cost: `make verify` becomes `make player-verify`; CLAUDE.md, NOTES'
newer instructions and the player's comments change with it.

## 2026-12-07, evening: step zero, the bench's commands as they are

Before any of the bench changes, every command that works today, run by
Nelson on the Mac at the bench, from master c270044, and confirmed. The
new targets will wrap these same commands; this is what they must still
do. All from the top of the repo.

*The Mac:* Apple Silicon; ecpprog, pdm, the RISC-V gcc (16.1.0) and npx
from Homebrew (`/opt/homebrew/bin`), Docker Desktop. `IBOOT_N64` is set
in `~/.zshenv` (`iboot-g2-a1c0`): the one file every zsh reads, scripts
and Make's shells included, so it reaches them.

| Command | What it did | Time |
|---|---|---|
| `make -C firmware/cic`, `make -C firmware/mcu` (after a `clean`) | both built | seconds |
| `make -C gateware build` | the bitstream, with the new firmware | 48 s |
| `make program-testrom` | Mario 64 to flash at 8M | 6 min |
| `make n64-up` | the bitstream sent, the console cycled: Mario boots | |
| `make program-software` | the bring-up built (in the container) and flashed at 8M | 21 s |
| `make n64-up` | the bring-up's video loop plays | |
| `make program-gateware` | the bitstream to flash at 0 | 13 s |
| USB unplugged and back, then `scripts/set_power_state.sh --state 1` | the cart starts from its own flash, no computer: the loop plays | |
| `make -C gateware test` | all pass | 3 s |
| `HICART_TEST_CIC=1 make -C gateware test` | all pass | 2 min 36 s |

**Learned:**

- *After the flash is written, the FPGA is blank until it reloads.*
  Writing flash over JTAG wipes the running design; cycling the console
  doesn't reload it, since USB keeps the FPGA powered. After
  `program-gateware`, a bare power-on showed nothing (the config LED
  dark); unplugging the cart's USB and plugging it back made the FPGA
  load from flash, and the cart came up alone, as Alex's will. (The
  same thing was behind yesterday's bench lesson.) To make it a command:
  the YKUSH Nelson has (switchable USB power, `ykushcmd`), or a JTAG
  reload if ecpprog has one (to check).
- *`make -C firmware/cic clean all` does nothing:* Make reads `build/*.d`
  before `clean` runs, still believes `build/cic.bin` is there, and
  builds nothing. Clean and build in separate runs.
- *The linker warns on every firmware build:* `orphan section
  '.rela.init' ... placed in section '.rela.dyn'` (cic and mcu both;
  maybe new with GCC 16). Very likely harmless (a fully linked bare-metal
  program has no relocations left); `riscv64-unknown-elf-objdump -h
  firmware/cic/build/cic.elf` showing no `.rela.dyn`, or size 0, would
  say so, and one line in `link.ld` would quiet it.
- *Flashing time goes with the ROM's size:* 6 minutes for Mario's 8 MB,
  seconds for the bring-up. Why "flash only if the bytes changed" matters.

**For the design:** `set_power_state.sh --silent` exits quietly when
`IBOOT_N64` isn't set, as if it had worked: a missing iBoot host should
stop with an error. The CIC test gets its own target (seconds vs.
minutes). A command to cold-boot the cart (YKUSH). Not covered here: the
player on the cart (it needs its SD card first) and `make emulate`.

## 2026-12-07, afternoon: the inventory's questions, answered

Nelson's answers to the questions at the end of
`docs/build-inventory-2026-12-07.md`, and what they decide.

- *Two FTDI chips, two serials.* `FT5YLSVU` is the little JTAG adapter
  on the bench, for programming only: it belongs to the bench, not the
  board. `FT5RTNBA` is the board's own FT2232H (its second channel was
  once meant for JTAG; never done): the dev board's serial port, where
  the logging will come out. The gift board has no FTDI (no HyperRAM, no
  power mux either).
- *The bench's settings go in one committed file,* `bench.env` at the
  top: the two serials, the baud rate, the flash offsets, the iBoot host
  (`iboot-g2-a1c0`; nothing to hide). Committed, not ignored: the project
  will be archived one day and should mostly just work, and none of it is
  secret. Plain `KEY=value` lines, so Make, the shell scripts and the
  Python all read the same file; each value with a note on how to find it
  again (pyftdi's `ftdi_urls.py` lists FTDI serials). Any value can be
  overridden for one run, by the environment or a make argument. Tools
  find the file from the repo's root, not the folder they're run in.
- *The debug designs* (`flash`, `ila`, `remote`, `uart`, `uart_write`):
  kept, run by hand, no targets. Used for debugging once; maybe again.
- *HyperRAM:* kept (from Luna, lightly changed, its test restyled;
  never used on hardware). Later, `gateware/README.md` (empty now) says
  what `cart` is and that these are kept, not supported.
- *The player's `program`:* stays for now. The player hasn't been on the
  cart yet; it goes to flash at 8M, which `program` does.
- *Removed (the first cleanup, its own branch):* the player's `run` and
  `software/player/fpga/top.bit` (an October bitstream `make run` at the
  top would send: a footgun); `firmware/TOOLCHAIN.md` (GCC 11.1.0; the
  Mac's is 16.1.0 now); `media/Makefile` (mp4 → MPEG-1 by ffmpeg, from
  before mastering and the cards, which make the `.m1v`s now; git keeps
  its recipe).
- *Kept as history:* `media/vines/fetch.sh` and `protocol.md` (the
  archive they fetched from is gone). And the bring-up's mp4: the video
  loop plays that Vine from the SD card.
- *Not a constraint:* `setuptools>=67.0` in the gateware's dependencies
  (no one remembers why).

Open, not urgent: how the log reader starts (a program printing to
stdout that a Claude can run on its own, or a `make log` that calls it;
decided when the logging is built); whether the debug designs read the
serials from `bench.env` (decided when it's made); the bring-up becoming
a soak test or a suite of tests.

*The direction for the bench (Nelson likes it; the names and details
wait for the design):* the subprojects make files, and only the top
level touches hardware. `gateware/` makes the bitstream,
`software/player/` and `software/bringup/` their ROMs; none of them knows
a serial, an offset or the iBoot. The top Makefile alone puts things on
the cart: it knows the bench (`bench.env`) and the order (flash a ROM,
which drops the FPGA's config; send the bitstream again; power-cycle).
Calls only go down: the top calls into a subproject to build, never the
other way (today the bring-up's `run` calls back up to the top's
`n64-up`, the knot that copied the ecpprog string around). At the top,
in the end: flash a ROM (the player, the bring-up, or a test ROM like
Mario 64), built if needed and skipped if the flash already has those
bytes; send the bitstream, built if needed, firmware included; run, the
whole sequence, for any ROM; later, the gift image (bitstream and ROM,
written once). Then the subprojects' `program`, `send` and `run` go,
and each keeps only build and test.

Next: step zero, the commands that work today, written down and
confirmed, before any of the bench changes.

## 2026-12-07: the build, an inventory

The next step after the move: a less insane build, for the whole cart
(the gateware, the firmware, the bring-up, the player, the bench), with
one front door. Before designing anything, an inventory of the build as
it is, at 1d00bca: every Makefile, script, environment variable, magic
constant and pdm setting, each marked used, cruft? or ask.
It's `docs/build-inventory-2026-12-07.md`: a snapshot, not the design.
Nothing in it is decided.

What it found, briefly: the firmware isn't rebuilt when its sources
change (the gateware's rules make the `.bin`s only when they're missing);
`make run` at the top falls through to the player's `run`, which sends
the bitstream committed in hi-player's first commit (2026-10-14), not
the gateware's; the ecpprog device string has seven copies in five files;
the design reads the firmware by a path relative to `gateware/`; pdm's
version pins and yowasp tool variables live in pdm-only tables.

Next: Nelson answers the inventory's questions, then the cleanup is
planned. The design starts with step zero: write down the commands that
work today and confirm them, so the new targets wrap the same commands
and the old way stays until the new one is proven on the bench.

## 2026-12-06, evening: the move into hicart, done

hi-player is in hicart, with its whole history: master ac8174f, the merge
of hicart's line (from 2020-05-14) and hi-player's (from 2026-10-14),
1019 commits, every one Nelson's, Claude's credited by the trailer. The
plan's steps 1 to 5 below, each proven before the next; the old hi-player
repo is untouched on GitHub.

- *The rewrite (step 4):* 437 commits in and out, every author and commit
  date the same, the last tree the same, 422 trailers (the one missing, on
  a `Revert`, added). The 155 hashes NOTES and DESIGN cite, fixed with
  filter-repo's map; filter-repo also fixes hashes inside commit messages
  by itself. Rehearsed on copies first; the real run gave the same hashes
  (the rewrite is deterministic).
- *The merge (step 5):* `--allow-unrelated-histories` (it only lifts git's
  refusal to join two histories with no common commit). 279 files came in
  clean; the four top-level files joined by hand, as planned: the Makefile
  (the bench's targets beside the Vines' steps; anything else goes to the
  player), CLAUDE.md (the cart's, with the player's workspace and checks),
  .gitignore (hi-player's) and .gitmodules (hicart's, both submodules).
- *Checked here:* the player's files the same as hi-player's, hicart's the
  same as master's; `make verify BASE=` the same bytes; verify-smoke PASS;
  the bring-up's ROM the same, byte for byte; `media/full/` still ignored.
- *Checked by Nelson, on the Mac, from a fresh clone:* the graph (two
  lines joining, two roots), his name on all 1019, a hash from NOTES
  (b88bcad) showing its commit; the files against the original hi-player
  from GitHub (the same, the notes but for their hashes); `make emulate`
  (the player plays); the bring-up on the cart.

**Learned on the bench:** the cart's config flash doesn't hold the
current bitstream. `make run` / `n64-up` *sends* it to the FPGA (which
stays powered over USB while the console power-cycles); only
`program-gateware` writes it to flash. So a bare power cycle after
flashing a ROM from a fresh clone didn't come up; `make n64-up` from the
checkout with the built gateware did. The gift cart must boot alone: its
bitstream goes to flash (GIFT-BOARD).

**Next: a build for the whole cart (Nelson, 12-06):** "a less insane
build", the basic moves of developing it, each one command: build
everything, send or flash the gateware, flash a ROM, power-cycle, emulate,
verify. Today's moves assume things done elsewhere (a bitstream built in
another checkout; the flash's contents). Also: the top-level README is
still hicart's from before (brew taps); the workspace setup is the N64
side only.

**Still open from the plan:** step 6's other half, the player on the real
cart (a milestone of its own, not part of the move); step 7's last bits,
hi-player's README pointing here and the repo archived (a button in its
GitHub settings, Nelson's).

## 2026-12-06: the move into hicart, planned

Planned with Nelson, 12-06, so the steps are written down before any of
them is taken. Each step is a stopping point: nothing is left half-done
between steps.

**Backups first (done, 12-06):** `git clone --mirror` of hi-player, hicart
and the libdragon fork, on Nelson's living-room computer. To add:
`nelgau-kicad-lib` (hicart's other submodule).

**The two repos, looked at (12-06).** hicart: 576 commits, May 2020 to
today. hi-player: 433 commits from 10-14, 418 of them Claude's, all but one
with the Co-Authored-By trailer. They meet in only a few places:
- `software/`: both have one. hicart's is the old program (the mailbox
  soak, the SD commands, the video loop that has run on the cart since
  10-14). It isn't thrown away: it becomes the bring-up program.
- `software/libdragon`: both point at the fork. hicart's pin is the
  `hicart` branch (c6d815e); `hi-player` (b0c5fee) is that branch plus 37
  commits, nothing diverged. The merged repo uses `hi-player`'s.
- `media/`: no file in both. hicart's `media/vines/` (Nelson's 2022 fetch
  script and its protocol notes, kept for history) sits beside
  `media/test/` and `media/full/`.
- The top-level Makefile, .gitignore, .gitmodules, README: merged by hand.

**The shape (Nelson, 12-06):** `software/` is the code that runs on the
N64, as `firmware/` is the code for the soft cores, so it holds two
projects side by side:

    software/
      .libdragon/   one CLI config: the container mounts software/
      libdragon/    the fork, installed once into the toolchain
      bringup/      exercises the cart from the N64
      player/       what Alex gets

No symlinks: a project builds against libdragon installed in the
toolchain (`$(N64_INST)/include/n64.mk`), not the folder beside it. The
libdragon CLI (12.2.1, read in its source) walks up from where it's run to
find `.libdragon/`, then runs the command in the same subfolder inside the
container, so `make` in `software/player/` works. If it didn't, `make -C
player` from `software/` would.

**How they join: one merge, both histories kept (Nelson, 12-06).** The
alternatives were weighed: replaying hi-player's commits on top of hicart
(one straight line, but each old commit becomes a hybrid and the dates read
out of order), a subtree (puts everything under one folder, which isn't the
shape), copying the files in as one commit and archiving hi-player
(simplest, but the history splits in two), or a submodule (not really
joined). Nelson: preserve the history. So: `git merge
--allow-unrelated-histories`. The flag only lifts git's refusal to merge
two histories with no common commit (a guard against pulling the wrong
repo by mistake); the result is a merge commit with two parents, hicart's
last commit and hi-player's, and nothing deleted or rewritten.

**The steps, in order:**

1. **In hi-player: the player moves down a level.** `software/` becomes
   `software/player/`; `libdragon/` and `.libdragon/` stay at `software/`.
   Moves and path fixes only (the Makefiles, the container mount, the
   scripts, verify, CLAUDE.md). *Check:* `make verify BASE=<ref>`, same
   bytes and frame hash; `make emulate` on the Mac (the CLI from a
   subfolder). *Done, 12-06 (b88bcad, main):* same bytes as main (the 5
   ROMs verify compares), verify-smoke PASS against the baselines, and
   `make emulate` on the Mac played: the container builds from
   `software/player/`.
2. **In hicart: the old program moves to `software/bringup/`.** The
   submodule stays at `software/libdragon`; then its pin moves from
   `hicart` to `hi-player`. *Check:* bring-up builds on the Mac, before and
   after the pin. (On the cart, the soak: optional.)
   *Done, 12-06 (hicart master e8729b0), three commits:* the move (built
   against the hicart branch's libdragon before and after, in a second
   toolchain here: the ROM the same, byte for byte); the pin to
   `hi-player` with the video loop ported, since the fork's 37 commits
   reshaped the video API (`video_take_frame` and frame references in
   place of `video_next_frame`/`video_get_frame`: two call sites); and the
   stock image, the same `.libdragon` config as hi-player's, with the
   build making the empty `filesystem/` itself so a fresh clone builds.
   On the cart (Nelson, 12-06): the ported loop plays from the card.
3. **hicart's CLAUDE.md:** hi-player's, widened to the whole cart (what
   hardware/, gateware/, firmware/, software/ are), Nelson's standing
   rules, and the authorship rule: commits are authored and committed by
   Nelson; Claude's carry the `Co-Authored-By: Claude` trailer. *Check:*
   Nelson reads it. *Done, 12-06 (hicart master bb03794):* written fresh
   for hicart rather than copied: what the cart is, a map one level deep
   on purpose (Nelson: a deep map stops things moving; each folder's
   README has the detail, and moving a top-level folder changes the list
   in the same commit), where the thinking is kept, the authorship rule
   with the two `git config` lines, and the standing rules. hi-player's
   "Your workspace" section folds into it at the merge, with the setup
   script it names. Every new hicart commit since 12-06 is Nelson's, with
   the trailer (GitHub: "nelgau and claude committed").
4. **hi-player's history rewritten, on a throwaway copy.** `git
   filter-repo`: Nelson as author and committer, the dates kept, the
   trailer added where it's missing. Then the hashes NOTES names, fixed
   with filter-repo's map of old to new. *Check:* the last tree the same
   byte for byte but for those hashes; 433 commits in, 433 out.
5. **The merge, on a branch of hicart.** *Check:* the player's files the
   same as hi-player's; `make verify`, `make emulate`; bring-up builds;
   `git log --graph` looked at together, the two lines joining.
6. **On the real cart:** flash it, the Vines play, the soak runs.
7. **Done:** the branch pushed, merged on Nelson's word; hi-player
   archived, its README pointing at hicart.

Steps 4 and 5 are rehearsed once, start to finish, on throwaway copies,
then done for real.

**Decided with Nelson, 12-06, for steps 2 and 5:**
- *The notes live in `docs/`* (NOTES.md, DESIGN.md, GIFT-BOARD.md, and
  docs/README.md as the map), beside hicart's images/ and n64/, so the
  top level stays the code. Names unchanged: comments cite "DESIGN.md,
  '...'" by name. CLAUDE.md stays at the top (where a session reads it
  first) and says where they are. Moved in hi-player before the merge.
- *`.gitmodules` says https* (anyone can clone it); a machine that pushes
  over SSH says so in its own git config (Nelson's has
  `url."git@github.com:nelgau/".insteadOf https://github.com/nelgau/`).
- *No ffmpeg container for the bring-up.* (Decided as "encode the test
  clip once and commit it"; then found it needs neither: the line that
  packed the clip into the ROM was long off, `DFS_FILES` empty, and the
  loop plays the `.m1v` from the card. So `Dockerfile.ffmpeg` went, and
  `software/.libdragon` names the stock image only.)
- *The old program's paths* (`make -C ..`, `../scripts/`) become `../..`.
  hicart's scripts/ (the iBoot power cycle, run_in_ares) stay as they are
  for now: the build and its automation are looked at after the merge.
- hicart's old branches are left alone.
- *Later, with the build:* the workspace setup does the N64 side only;
  the gateware and firmware toolchains (Yosys, nextpnr, PDM, RISC-V GCC)
  run on Nelson's Mac.
- *For the merge (step 5):* the top-level CLAUDE.md, Makefile, .gitignore
  and .gitmodules are merged by hand; `software/.libdragon/config.json` is
  already the same on both sides, and so is the libdragon pin.

**Open, not for now:** the fork as a separate repo or a subtree (the
integration works with it as it is); what bring-up should keep (it should
be the least that exercises the cart: the mailbox soak, SD reads checked
against known data, PI reads and writes; the video loop maybe a mode, maybe
gone), decided once the gift board is near. It moves over unchanged.

## 2026-11-06: the gift board, planned

Planned with Nelson in Montreal, to draw in SF: the board Alex gets is v1
stripped to what plays his Vines (no USB, no HyperRAM, no power mux), pin-
compatible with v1, plus a small EEPROM for the region. The plan, the keep
and remove lists, and the clock-domain question are in GIFT-BOARD.md; they
move to hicart with hi-player.

## Where we are (2026-10-24, afternoon): read this first

Written so we can stop for a while and pick up exactly here. (The last
version was 10-21's; the 10-23 and 10-24 entries below have the detail.)

**What works** (main 9aff1f5, and branch `emulate-full` on it; the fork's
`hi-player` b0c5fee), in ares on the simulated card:
- *The front door* (DESIGN, "The front door"): a logo (100 ms of black,
  then the blip), the title with its music looping, START and the chime,
  the feed; B back to the title. Each screen returns on black. The title's
  art and concept are placeholders.
- *The feed,* read at boot from `card:/feed.txt` (a name per line; three or
  more). The d-pad flips, one press one flip: 65 to 72 ms from the press to
  the next Vine's first frame, its sound with it (the audio queue is 80 ms,
  half what it was). Three decks as a conveyor ("The crash cut"); 2,852 KB
  used at the peak.
- *The sound of the Vines* (DESIGN, "What we do to Alex's Vines"): our own
  step, with 5 ms fades where a clip loops, and every clip brought toward
  -21 LUFS (at most +12 dB, true peak at most -1 dBFS). All 266 went
  through the pipeline: 255 encode; 11 with low frame rates don't, left for
  the region step.
- *Three cards, each by name* ("The feed: a list on the card"): `test` (in
  git; `make emulate` and the checks), `dev` (the test Vines and the egg;
  `make emulate-dev`), `full` (Alex's 266 and the egg; `make
  emulate-full`, on the branch). A card is made by `make card-<name>`. The
  dev and full cards are never in git: the egg's song.
- *The easter egg* ("The easter egg"): hold L+R on the title. Nelson's 2018
  404 page for Alex's site, with his changes of 10-24: a wide oval read as
  a ring with depth, the middle copy bumping on the song's beat.
- *The PI:* nothing contends with it, on either side (DESIGN's constraints,
  10-24).

**The checks:** `make verify` (seconds), `make verify-smoke` (about a
minute), `make verify-full` (about 8 minutes: the host tests, then 13 runs
in ares, two at a time: two decoders, playback in both regions, rewind,
stream, reopen, flip, the front door, sync). One known LAYOUT result
(playback-2014-ntsc, a picture 2 vblanks late, passing in both padded
builds) isn't counted. In this workspace: `N64_INST=/opt/libdragon`,
`ARES=$HOME/ares148/build/ares`, both put back by
`software/scripts/workspace-setup.sh` when the workspace is replaced (11-02;
CLAUDE.md says so at the start of every session); never two verify
runs at once; kill a stray Xvfb by its PID, never `pkill -f`. The ares here
draws nothing: anything that draws is checked by Nelson's eyes (the egg's
copy mode crash, 10-24). Baselines in `tests/baselines/`, changed only with
Nelson's OK.

**How we work** (Nelson's, standing): the story in DESIGN first, talked
through; refactors proven unchanged (the frame hash, BASE bytes); new
baselines only with his OK; merge only on his word, fast-forward, the fork
first; commit messages say why; simple and clear over clever, names that
say what happens. (Corrected 10-24: an earlier version of this line added
"no side effects in conditions, no clever loop conditions" as his. He
never said it; I did. His words, 10-23: "Sometimes that's okay." A call in
a condition is judged by how it reads, like anything else.) He likes to
watch the work on his laptop; long checks he can't see wear on him, so say
what's running and roughly how long.

**Where we're headed,** roughly in order:

1. *Two regions.* Alex's console is PAL: 25 fps encodes for it, 30 for
   NTSC. A study first (Nelson: "We have to study the problem and find the
   best solution. I'm not opposed to using the best tool for the job, even
   if it costs money"): dropped frames, blending, motion interpolation,
   side by side on one clip, watched. Then a folder per region on each
   card (`ntsc/`, `pal/`), and the 11 low-frame-rate clips. On the cart:
   region switching isn't in the gateware yet (Nelson, 10-24: if the CIC
   fails, it keeps failing, even across a reset).
2. *Alex's card* (step 4): the 266 into `media/full/vines/` on Nelson's
   Mac, then `make card-full`, which today stops at the first clip that
   won't encode. Then `make emulate-full`.
3. *The title:* its concept and art, and the cart's label.
4. *Back in SF, after Nov 18:* the real cart (the parked list below); a
   long soak test on it, to see whether anything ever crashes (the SD
   controller has run for days and looks solid, Nelson says); and the
   gateware, module by module, together (Nelson: the PI-to-internal-bus
   bridge is "not my best work"; the mailbox's clock-domain crossing).
5. *Smaller:* the stick too; a held button repeating at a capped rate; the
   mixer's channel buffer made up front (the one 36 KB hole: the reopen
   test); the decks taking the small allocations and the bitstream buffer;
   what `vine_open`'s 0.39 ms and the first frame take's 2.25 ms are; a
   second find re-reading the folder; a printf from the player's close that
   never reached the log (debugf did); make waiting for ares on the Mac
   (`open -W` can't with ares: a wait for its process instead).
   Layout-dependent stalls are parked until the real console (ares's cache
   model is approximate; every frame is on time).

**Next, when we start again:** whichever pulls. The region study needs no
code to begin; Alex's card needs only the Vines copied over and a decision
about the 11.

## The title screen: Home Invaders (11-03, evening; branch title-screen)

The concept, found with Nelson on a design canvas, board by board: the
name is the YouTube channel's, **Home Invaders** (the plural: many of them,
and the Space Invaders echo is the joke); the joke is the contrast, the
arcade invades the home. Little pixel creatures of our own (11x8, three
eyes, an antenna, four feet: not the crab) in a warm living room at night:
one in at the window, one on the sofa with the controller, one peeking over
the TV, one by the plant it knocked over, one framed on the wall; the logo
over it, PRESS START on the rug. The label: the same joke from outside, the
house at night with one in the window (Nelson laughed at once). Board 8,
drawn as pixel art at 320x240, is the one: "it doesn't feel like it's trying
too hard, and it makes me feel good." And it misdirects: Alex will think
he's been given a game.

Explored and kept for reference (`art/title/rendered/`): the room built in
Blender as a scene graph and rendered like a 1998 workstation (Cycles with
no bounce light, hard shadows, glossy plastic), from the front, from the
floor in a corner, and down the room with the TV pouring them out. Lively,
but the logo competes; a still is read, and (8) reads at once. If motion is
ever wanted before the title settles, the room is built.

`art/` is its own folder (Nelson): `title/title.py` draws the screen
(`make art`, or `cd art && uv run title/title.py`), Pillow its one
dependency; Blender is an optional group for the renders. The font is
Bungee, SIL OFL, with its licence. Variations of (8) go on branches, each a
change to `title.py`. Next: the overscan.

## A trim per clip, where one needs it (11-03, 2 p.m.; branch trim)

Nelson: a few Vines are better with a frame or two off an end, like the
elevator loop whose last frame shows the floor going by. `trim:` in a
clip's entry, source frame numbers (DESIGN, "The treatment file").
Proven: without a trim, the same bytes as before (2014-05-11, NTSC
`pass` and PAL `nearest` with its comparison copy's RIFE tiles;
2015-11-09 NTSC); with `trim: 3-168`, 166 frames at 30 (5.533 s, the
sound the same length), 138 at 25, the schedule's rows numbered as the
source's (3 to 168). A trimmed clip's masters are made again (its
fingerprint has the trim); no other clip's change.

## The ratings on the card, and the order on the cart (11-03, 1 p.m.; branch ratings-on-card)

The order (DESIGN, "Ratings, and the order") now runs on the cart: a new
lap at every Start, from the card's ratings and weights, seeded from the
moment, starting on a 5.

- *The path, a file at each step* (Nelson: "I know what the external
  interface is for each build step"): `ratings.yaml` (mastering's
  decision) → `master build` writes the card's
  `mastering/build/masters/<card>/ratings.txt` → the cards step writes
  `card:/vines/feed.txt`, the weights and each clip's name and rating →
  the cart reads it at boot. The cards step reads only mastering's
  build/, the repo's rule, and needs no YAML.
- *Strict at both ends* (Nelson: "simplicity wins ... error loudly if the
  format is wrong"): one program writes the feed and one reads it, so no
  defaults, no recovering: `card-feed.py` refuses a card with a clip not
  rated (before encoding, too: `encode-media.sh` asks first, so it's not
  an hour lost), and the cart asserts on any line that isn't one. The
  first run proved it: a ROM with a stale card stopped at boot, "the
  feed: its first line is the weights".
- *The feed is its own step* (`cards/scripts/card-feed.py`; `make
  card-<card>-feed`: the feed, then the images): a change to a rating
  makes the feed and images again, not 266 encodes. Its hash is its own
  section of the manifest.
- *The order in C* (`software/src/core/order.c`), the spec's steps in its
  order; the same as Python's on 308 cases (`mastering/tests/
  test_order.py`, beside the JavaScript's: the 266-clip cases, three-clip
  feeds, 300 random ones with odd weights and seeds). `vines_play` makes
  the lap and gives it to the player as its feed (it wraps, as the lap
  does).
- *The test card* is Alex's 11, already rated (nine 5s, two 3s): a lap of
  51. Small enough that a clip can come up twice in a row (the closest,
  500 seeds); on the full card the closest a clip comes round again is
  63 flips (200 seeds). A clip in two decks at once is what the
  two-decoders check already plays (the hard clip with itself): it
  passes.
- *The checks* (verify-full, here): 12 of 13 the same as their
  baselines. The front door's five trips made five laps of 51, five
  seeds, each from a 5, and the heap settled as before. The stream
  check's trace is unchanged: the longer feed moved nothing on the card.
  The one difference, flip: the heap asked for at each press is 11 bytes
  more (2,920,122 to 2,920,133), the feed's block holding a rating a
  clip, 11 clips; still the same at every press from the same Vine.
  And the smoke tier's `playback-hard-2x-pal` differs on main already:
  its baseline wasn't recorded again with the others on 11-03 (the
  masters' PAL cadence: one-vblank holds 62 to 0, 156 frames all held
  two, as `playback-hard-pal`'s 315 to 2). Both for Nelson to look at.

## The full card in ares: one image a region (11-03, 1:45 a.m.; branch full-by-region)

`make emulate-full` didn't boot the first full card from the masters: a
black screen, and ares said `[PIF::main] invalid IPL2 checksum:
CIC-NUS-7101:... != cpu:...`. The image was 314.5 MB, both regions. ares
reads the card out of the ROM, and a ROM's address space ends near 252 MB
(0x10000000 to 0x1FC00000); past it, the boot code doesn't read back as
it should. Proven here: the same player with a 307 MB stand-in card gave
the same error; with a 7 MB one, it boots and finds its card.

So the full card's emulator images are one a region (Nelson, 11-03):
`cards/build/full-pal.img` and `full-ntsc.img`, each the feed, that
region's folder and the egg (the player only ever reads its own region's
folder), each about half. `make emulate-full` picks by `ARES_REGION`
(`ARES_REGION=PAL` for PAL's) and builds `hicart-full-pal.z64` or
`-ntsc.z64`. The real SD card is unchanged: the whole `cards/build/full/`
folder, both regions. The test and dev cards are small and keep one
image of both.

The images are made by `cards/scripts/card-images.sh <card>`, which
`encode-media.sh` runs after encoding and which writes the images' hashes
at the end of the manifest. Alone (with the feed: `make card-full-feed`, 11-03), it remakes them
from the card's folder without encoding again. The test card through it:
the same image and manifest, byte for byte, as its fixture.

## EMA-VFI, worth its time? The test (11-01, evening)

The question: does EMA-VFI earn its cost (the large model, run both ways
round and averaged, is about five times the small one)? Nelson, looking
this morning: often softer, where there's texture that should be easy to
follow. The likely cause: two predictions a fraction of a pixel apart,
averaged, are a tiny double exposure. So three EMA variants against RIFE:

- `ema-vfi`: large, both ways round, averaged (tile 4)
- `ema-vfi-small`: small, one way (tile 5)
- `ema-vfi-oneway`: large, one way (set as a clip's entry: tile 1)
- `rife-4.25` (tile 3)

PAL, twelve clips, chosen from the clip study's measures (no stop motion,
flashes or fast cuts; two each):

| Kind | Clip | What | Verdict |
|---|---|---|---|
| fast pan | 2014-05-11.Mgd9t9xadxV | a hand petting a cat on a plaid blanket | **RIFE.** All EMA soft on the pillow's crosshatch (out 118); one way too |
| fast pan | 2014-02-07.MaxBYmxxnIr | a glass head sculpture lit at night | **RIFE** over EMA (EMA blurry where the frames are sharp); but stop-motion-ish: nearest, in the treatment pass |
| slow pan | 2015-11-23.izrBBVvWQb5 | waves at night, gray | tie; large and small alike |
| slow pan | 2015-11-12.elLK0JWYqUB | a dog playing with a toy in a kitchen | tie, leaning RIFE: EMA loses detail when the camera's bumped |
| fast local motion | 2014-05-17.MXQz2IK7Wrt | wavy orange striped light over hands | tie |
| fast local motion | 2013-05-16.bEg9nFjOzqg | a rainbow umbrella spinning | **EMA small** (large the same): the background stays whole at the umbrella's edge, where RIFE tears. Seen playing only knowing where to look |
| fine texture | 2014-08-16.M3Ap35WJaWa | a hand on a lattice of white poles | tie |
| fine texture | 2014-04-15.MJIQhmVv9vx | bare branches over a fence, wind | tie (EMA blurs one small patch) |
| face | 2013-03-30.bIzQallXW67 | a face painted on a round red object, turning | tie |
| face | 2013-05-22.b9jtiLrX66M | a man's face in pink light, grinning | neither: every network fails; nearest or blend, in the treatment pass |
| 24 fps | 2013-06-08.bLdE1xzjmdF | a black cat on a quilt, hands | **RIFE**: on the quilt's strange pattern EMA fails badly (a blurry mess); RIFE holds |
| 24 fps | 2013-06-24.hzBhIr6Lvm3 | a framed painting, then a street at night | tie (RIFE a little firmer on the frame) |

How: set each entry's `pal:` to `ema-vfi-oneway` (the entry box), let it
make again; in Compare, step through the hardest stretch flipping
`e`, `3`, `4`, `5`. One verdict: which looks best, or "no difference in ten
seconds". The rule: a model that doesn't clearly win somewhere leaves the
comparison. Afterwards the entries go back to their guesses.

**The result** (Nelson, 11-01, 17:50 to 18:47): RIFE 3, EMA small 1
(subtle), ties 7, one for nearest or blend. Then a scan of many more
clips: RIFE generally the better look, EMA small worth having for the
rare clip. The large model never beat the small one; one way didn't
cure the softness, so it isn't the averaging: EMA's estimate of the
motion spreads out where it's unsure (a repeating pattern, motion blur
in the source), and in a clip of sharp frames that reads as blur. RIFE
commits to one answer and keeps the texture. Where EMA wins is the other
thing its attention was made for: what's in front of what, the
background coming out from behind something moving.

**Decided** (Nelson): the large model and one way go; EMA-VFI leaves the
comparison, which is the four tiles again (entry, nearest, blend, RIFE);
`ema-vfi-small` stays a method, for a clip where RIFE tears (set in the
entry by hand). PIPELINE 6: everything is made again, without EMA.

**What to watch for in the treatment pass** (Nelson, 11-01, 19:21, after
scanning many clips): it isn't just the umbrella. EMA small is better
wherever there's motion *behind* something with a repeating pattern in
front of it, like a fence. Those clips: `ema-vfi-small`.

## The restructure: source media, then three steps (Nelson, 11-02, evening)

So hi-player has the shape it'll have inside hicart, and so where a thing
lives says what it is. Settled together, 11-02, 9 p.m.

**The rule: what's committed is a source; every `build/` is derived, never
committed, and safe to delete.** A step reads what came before it from that
step's `build/`; only a small top-level Makefile knows the order.

    media/          the sources: test/vines (committed), full/ (ignored)
    mastering/      step 1, media → masters
      mastering/  tests/  pyproject.toml  uv.lock  README.md
      treatments.yaml  timing.yaml  cuts.yaml  ratings.yaml
      studies/clips  studies/region            ← studies/
      build/        masters/<card>/ (← masters/), models/ (← build/models/),
                    review/ and review-key (← build/review*)
    cards/          step 2, masters → what goes on the SD card
      scripts/      encode-media.sh, vine-sound.py, egg-media.py,
                    make-sd-image.sh (← scripts/), Dockerfile.media (← top)
      fixtures/test/  the committed test card: test/, test.img, test.manifest
                    (a source: frozen, already encoded, what the checks use)
      build/        test/ (a copy of the fixture), dev/, full/, *.img
    software/       step 3, the N64 program
      src/  tests/  assets/  filesystem/  fpga/  libdragon/  .libdragon/
      Makefile  Makefile.libdragon  scripts/ (the rest of scripts/)
      build/        the ROMs; and the card image they need, put here (a hard
                    link) before the libdragon container runs, since the
                    container sees only software/
    Makefile        the three steps, in order (make masters, cards, software)
    DESIGN.md  NOTES.md  README

- *ratings.yaml stays in mastering*, beside the page that edits it; a
  later card step reads it onto the card (Nelson).
- *The test card is a fixture*, so no `build/` is ever committed (Nelson:
  "build feels like it should be a thing that's safe to delete").
- *libdragon stays in software/*, as it will in hicart (Nelson); the
  container mounts software/ only.
- *Later:* EMA-VFI's weights fetched by a script (gdown, tested on the Mac).

**How:** one step at a time on the branch `restructure`, a commit each,
moves and path fixes only, nothing else changed; Nelson checks each on the
Mac before the next. NOTES' dated entries keep the paths they had then.

1. mastering (studies, masters, its build/): `uv run pytest`,
   `master review`, `master build --card test` (nothing to make).
2. cards (scripts, fixtures, build/): the test card's copy, `make verify`.
3. software (the rest, libdragon in it, the image put in its build/):
   `make verify`, the ROMs as before.
4. The top-level Makefile.

*Done, 11-02, 9 to 11 p.m.,* each step checked on the Mac before the next:
1 (mastering, its outputs moved by hand, not made again), 2 (cards; then
2½, the cards' own Makefile), 3 and 4 together. Two things changed from the
plan on the way: the software's test images (stream-test, two-decoders,
the FAT32 walker's) are made in a small tools container (`software/
Dockerfile.tools`: mkfs.fat, mtools), since the toolchain's has no mtools,
and they belong with the software's tests; and software reads only the
test card's image from the cards step, a hard link into `software/build/`
(libdragon's container sees only `software/`).

*Next, found on the way (Nelson):* the full card fails to encode 11 clips,
the sources under 20 fps (MPEG-1 has a handful of frame rates; the clip
study's encodes failed on the same 11). The fix is the plan's arrow: the
cards encoded from the masters (25 or 30 fps, every one), not the sources.
And the sound: mastering already makes it (`mastering/sound.py`), so the
cards step should only convert the masters' sound, not make it again.

## The cards from the masters (11-02, 11 p.m.; branch cards-from-masters)

Every card is encoded from its masters now, not the sources: the 11 Vines
under 20 fps that MPEG-1 couldn't take are 25 or 30 like the rest, and the
sound is mastering's, only converted (`vine-sound.py --master`). The
card's layout (Nelson: `vines/` beside `egg/`, as in media/full/):

    card:/vines/feed.txt
    card:/vines/pal/<name>.m1v .wav64 .seek      25 fps
    card:/vines/ntsc/<name>.m1v .wav64 .seek     30 fps, the same names
    card:/egg/

*Test first* (Nelson): the test card's masters (`master build --card
test`), encoded and looked at, before the full card. The player
picks the folder at boot (`media_region_dir()`: get_tv_type(), PAL to
pal/, NTSC and MPAL to ntsc/), and the tests find their clip by name in the
feed (`media_feed_find`; HI_CLIP_PATH is gone). The stream and two-decoders
tests name `vines/ntsc/` files. *Still to do:* the test fixture frozen
again from its masters, and the baselines recorded again (only after
looking at what changed: new encodes, new frame counts).

*verify-full against the old baselines* (11-03, just after midnight, in
Claude's rebuilt workspace), the fixture frozen from its masters: 7 of 13
differ. Expected, and good: PAL now plays 25 fps masters, so its frames are
held 2 vblanks each where 30 fps sources were held 1 or 2 (hard clip PAL:
1-vblank holds 315 -> 2; rewind PAL 77 -> 0, its A/V median +9.7 -> +3.2 ms);
the 2013 clip PAL 20 frames fewer over 10 passes (its master's length); the
frame hash, the stream test's traces and the two-decoders facts (new
bytes). *Not explained yet, look before recording:* the flip test FAILS:
the heap at press 3 (from Vine 0) is 8 bytes more used than at press 1
(2921448 vs 2921440; free and fragmented 8 less), where the old card gave
the same; the second pair is the same. Not growing, but a test that passed
now fails, so it's understood first. Also flip.c's comment ("2013-06-21 is
25 fps, so on NTSC ... 2 or 3 vblanks") is out of date: NTSC is 30 now.

*A first look at the 8 bytes* (00:30): the flip ROM built here with
mallinfo() printed at every press (not committed). In-use bytes (uordblks)
at presses 1 to 9: 2921440, 2921448, 2921448, 2921448, 2921432, 2921448,
then the burst, then 2921568; free chunks 24 or 25 throughout; the arena and
the top's spare (keepcost) the same. So it moves by 8 either way (press 5 is
8 *less* than press 1), it doesn't grow: not a leak, by the look of it. The
likely cause: the same requests landing in different free chunks, and
newlib's malloc keeping a split's remainder too small to be a chunk (under
16 bytes) inside the allocated one, which counts as used. The old card's
sizes happened to place them the same each time. Not proven yet: next, the
requests themselves at each press (a malloc wrapper, or the allocator's own
trace), and then whether the test should compare what was asked for rather
than what the allocator counts. Nothing recorded, nothing changed.

*Proven* (00:45): the flip ROM built again with malloc, calloc, realloc,
memalign and free wrapped (--wrap, as the layout trace does; not committed),
counting what's asked for, live, at each press. Presses 1, 2, 3, 4 and 6:
75 allocations, 2,920,122 bytes asked, the same multiset of sizes and
alignments; listed at presses 1 and 3, the very same allocations, six of
them at other addresses (two of 8 bytes; 116, 224, 768; and a 432-byte
memalign(16)). So nothing leaks and nothing is asked differently: the 8
bytes are where the allocator put the same blocks (a memalign's padding, or
a split's remainder too small to be a chunk, counted as used). The old
card's sizes happened to land them the same each time.

*For Nelson to decide:* the test compares the allocator's totals (used,
free, fragmented), which can move by a few bytes with no change in what's
asked. Its point (the flip test's comment) is "the heap the same at every
press from the same Vine". Proposed: the flip test compares what's asked
instead, with this wrapper (count, bytes, the multiset of sizes and
alignments), and prints the allocator's totals beside it as a record.

*Done* (00:30, Nelson's OK): `tests/alloc_count` (test-only, wrapped heap
calls, the blocks asked for and not freed); the flip test compares those
and prints `FLIP heap asked ...` per pair, as facts; the allocator's totals
beside, as a record. It passes. The front door and reopen tests still
compare the allocator's totals (mem_heap_same): they pass; the same change
for them is a small follow-up, when wanted.

*verify-full again* (00:40): 6 pass, 7 differ from the old baselines, every
difference explained: two-decoders, the frame hash, the stream test (new
bytes); hard clip PAL and rewind PAL (the even cadence: 25 fps on 50 Hz);
2013 PAL, 2 frames fewer a pass (its master is 163 frames, 6.52 s, made
from the source's 168 frames on a 30 fps grid; the old encode was 165, 6.6
s); the flip test (its new FLIP heap lines). Ready to record, with Nelson's
OK.


## Parked: questions about the picture and sound on the cart (Nelson, 11-01, late)

For a clear head, with measurements first: Claude does the groundwork
(measures, reads), Nelson makes a call or two at the end.

- *The encode:* can MPEG-1 at 224 be tuned to look better (the quality,
  the matrices, the rate) within what the console decodes in time?
- *Black level:* are we sure blacks come out black on the TV (the video's
  range, what the console's VI does with it)?
- *The audio's sample rate:* what headroom is there for more (the 44.1 kHz
  test, still to do)?
- *EMA-VFI's small weights fetched by a script* (gdown, tried on the Mac).

## Ratings, so the clips most like Alex come up most (Nelson, 11-01, 10 p.m.; built 11-02, branch `ratings`)

After watching every clip in the PAL pass: all of Alex's Vines are good,
some are great, and some feel very much *him*. He won't flip through all
266, so those should come up more often, while every clip still comes up
eventually.

- *A rating per clip:* out of 5, or a few tiers; the rubric to work out
  together.
- *Nelson's scheme:* each rating gives a number of copies; every clip goes
  into a list that many times; shuffle the list. Every clip is in it at
  least once; the best are in it most.
- *To think about:* a plain shuffle can put two copies of a clip side by
  side, so spread them out; the cart always starts on a highly rated one.
- *Where:* at card-build time (a fixed order, testable), or when the cart
  boots (a fresh order each time, seeded from the console's count).
- After mastering, with the folder clean-up and the card-building step,
  and before the title screen's design is settled.
- *Settled, 11-02, 1 a.m.:* 1 to 5, in `ratings.yaml`; weights linear to
  start, an input to the order; the order a fixed sequence from a seed
  (flipping back never surprises: it shows what was shown); a circle,
  first and last never the same clip; a new order always starts on a 5,
  so no separate "jump to a 5"; the simulator and the cart run the same
  algorithm. DESIGN, "Ratings, and the order", has the algorithm.
- *Still to do:* the order in C, on the cart (seeded at Start); the
  player asking for the file at a position (Nelson's callback idea).
- *The authorship rewrite* moves to the move into hicart (Nelson, 11-02):
  that rewrites all of this repo's history anyway, so it's done once,
  there.

## Parked: the shape of the whole project, for SF (Nelson, 11-01, 1 a.m.)

Written down so it can wait. Nothing here is decided; it's Nelson's vision,
to work through together, rested, before hi-player joins hicart.

- *Top-level folders mean one thing each:* source media; one folder per
  vertical of the build (gateware, firmware, software, mastering, cards);
  maybe one more that holds the build system tying them together.
- *Recreate that shape here first,* so the move into hicart is a move:
  the libdragon project under `software/`, `mastering/` beside it.
- *Masters belong to mastering* (they're its output), so they live under
  `mastering/`. The cards have their own build step that fetches the
  masters and lays out each card.
- *Build and compare, separate:* a fresh checkout makes the masters
  quickly; the comparison copies come from their own command (ahead of
  time, overnight), and the review page says so when one is missing.
- ~~*Maybe only EMA-VFI small in the comparison*~~: decided 11-01, none
  in it (above, "EMA-VFI, worth its time?").
- *The build's temporary files in a real temporary directory,* not
  beside the masters.
- *The build system as a whole:* today makefiles calling makefiles, grown
  as needed. It also has to program the FPGA, write the bitstream and the
  N64 software to flash, and restart the N64. To redesign together (doit
  came up before), when we're back.

## Parked: hardware work for after Montreal (back Nov 18)

No hardware changes until then (Nelson's call). Emulator-side work continues.
Each item says what it needs and why it's worth doing.

- **Respond before CMD12 completes** (MCU firmware only). `sd_read` in
  `firmware/mcu/src/sd.c` sends CMD18, then CMD12 with an R1B busy wait,
  and only then responds. The data is already in the SD buffer before
  CMD12. Respond as soon as the last block lands, then send CMD12 before
  handling the next command (report any CMD12 error on the next command).
  Measure first: time the two `sd_op_cmd` calls separately to see how much
  of the 342 µs fixed cost comes after the data.
- **Cold-read penalty.** The first command after idle is slower. Measure how
  much slower and after how long idle, to decide whether a keep-alive read
  is worth it.
- **Faster PI timings.** Still at the Mario 64 defaults (`0x80371240`). DMA
  is ~5 MB/s and the PI bus is now the bottleneck. Find the fastest settings
  the cart handles reliably.
- **SD buffer in PI domain 2.** That would let the buffer get its own
  timings without affecting ROM.
- **Sector-progress register** (gateware). Expose to the N64 how many
  sectors have landed in the buffer, so it can DMA sector 0 while 1..n are
  still arriving. The SD writer already tracks its address on the MCU side.
  The `sd_read_dma(handle, dst, first, n)` shape already allows for it.
- **Functional simulation of the cart in ares** (emulator work, not
  hardware, but a bigger project). Add the mailbox and the SD buffer to
  ares as a device, with the MCU's command handling behind it, so the cart
  build itself (`cmd.c`, `sd_cart.c`) runs in emulation. That would test the
  mailbox protocol and the real backend, which the behavioral simulation
  (2026-10-15) deliberately skips. Keep it alongside the fake: the fake
  stays the quick, protocol-free instrument for streaming designs.

Not parked, because it's N64-side software and testable in emulation: splitting
`cmd_send` into `cmd_start` / `cmd_busy` / `cmd_finish`. `cmd_start` must
assert that BUSY is clear, because the mailbox gateware silently drops a
command written while busy (`w_stb & ~host_busy`), and it latches ARG1/ARG2
when the doorbell reaches the MCU domain, so the args must not be touched
while busy. (Done on branch `fake-sd`, see 2026-10-15.)

## Reads badly: the list for the cleanup pass

Nelson's rule (2026-10-17): even the internal code has to be very readable,
shaped like a machine or a concept you recognize, so it can be reviewed.
Code of any shape can work, but code that isn't shaped like something you
recognize is hard to review. The async sequence should read almost like a
little story. Get it working first; then stand back, see what we had to
build, and make it clear. Until then, whenever either of us trips over
something, it goes here, so the cleanup pass starts from real friction.

Open:

- **`sd_card.c`, `sd_cart.c`, `sdhi.c`** (Nelson, 2026-10-17: "that's
  breaking my brain right now"). Two names a letter apart, and `sdhi`
  doesn't say it's the glue between FatFs and the card. To talk through
  another time.
- **The frame log's "held" counts draws, not what's on screen** (step 3).
  It's the vblanks between two pictures' `frame_log_show`, called when the
  picture is drawn. At a start both framebuffers are free, so frame 1
  could be drawn one vblank after frame 0 while the screen still held
  frame 0 for two: the log said "held 1". Since step 4 the A/V log prints
  how long pictures stayed on screen too (from its appearance events),
  and the two agree exactly (the loop draws right after a vblank now). Two
  instruments for one thing: they should be one.
- **The sync's test simulates the Vine's advance** (step 4; narrower
  since the sync, 2026-10-18): `tests/sync_test.c` has its own copy of
  `vine_advance`'s loop, because `vine_advance` takes real frames from a
  decoder. The copy now calls the same three sync operations in the same
  order, so only the loop itself (take, ask, reach) is copied, and with it
  the convention that a pass starts at frame 0 (accepted: a test restates
  what it tests). A Vine over a fake decoder would test the code that
  runs.
- **`vine_ready`'s sound condition never binds on our clips** (step 3): the
  2 pictures always take longer than the sound's second unit. Kept so
  being ready doesn't depend on that, but it's a guard nothing exercises.
- **`vine_sync_t`'s member names** (Nelson, 2026-10-18: to return to,
  not now). They should say what each one is as plainly as the four
  operations do.
- **The audio's loop length in seconds** (Nelson, 2026-10-18: maybe
  libdragon, not now). The Vine works it out itself,
  `v->audio->wave.loop_len / (double)v->audio->wave.frequency`; a wave's
  loop length in seconds may be generic enough for libdragon (DESIGN,
  rule 6).
- **The audio's wrap is still inferred** (Nelson, 2026-10-18 night: to
  design in the next few days). The sync flips the audio's pass bit when
  the mixed position goes back. It can't be fooled (between two calls the
  mixer writes far less than a loop), but the mixer is what loops the wave
  and knows when it does, the way the Vine knows when the video's pass
  begins. A mixer-level signal (likely at the wave's first sample) would
  end the last inference; mind that the mixer can run in interrupt
  context.

Resolved (2026-10-18 night, the video's pass begins explicitly; see that
entry):

- The sync inferred the video's wrap from the index going down, and
  `vine_sync_frame_due` worked out a frame's pass by running
  `vine_sync_video_reached` on a copy of the sync (Nelson: "it works, but
  it looks like a bug"). Now `vine_advance` says where a pass begins (one
  line: frame 0) and both sync calls are told.

Resolved (2026-10-18 evening, the player rewrite; see that entry):

- The player as a whole (Nelson, 2026-10-17 night: "hard to read...
  fragmented"): `player_play` is one function that reads top to bottom
  (open, pre-roll, start, the loop, close), with one helper left,
  `decode_ahead_and_load`, for the spare work three places share.
- The loop's helpers carried the frame budget (`mix`, `load`, `work`,
  `advance`, `spare`, `draw`, `start`, with `enter`/`relabel` around each
  step): each step is now followed by one line, `frame_budget_step(phase,
  worked)`; `frame_budget_idle` and `frame_budget_drawn` mark the other
  two moments.
- Frames came back from the RDP from three places (`pump`, `work`,
  close): now from the one place that needs them back, right before
  decoding (`decode_ahead_and_load`), plus the renderer's own close.
- The pre-roll print (two tick counts and a `first` flag in the loop): the
  frame log keeps the two times (`frame_log_opening`, `frame_log_ready`)
  and prints the line at the clip's first `frame_log_show`.
- The harness's pass counting (`start_pass`, `last_index`): out of the
  player altogether (2026-10-18 night). The playback test counts passes in
  its own answer to the player's question (`tests/playback.c`,
  `play_the_passes`), from `PLAYER_PASS_BEGAN`, which the Vine reports
  from where the sync notices the wrap; nobody compares pass bits.

Resolved (2026-10-18, the clock follow-up; see that entry):

- Who keeps the pass bits (step 4): the audio's in the Vine (`hear`), the
  frames' in their places (`rule_place_after`), the harness's from the
  current place. Now both bits and both wraps are in the sync
  (`src/core/vine_sync.c`), each wrap noticed in one place, the same way.
- `renderer_lead` hid a sharp edge (step 4): its comment now says what it
  does, that it assumes two framebuffers (asserted in `renderer_open`),
  and why there's no allowance for drawing.
- The speaker read the audio interface's registers and guessed whether a
  pending interrupt belonged to the buffer just finished: libdragon's
  `audio_get_unplayed_samples` now counts it as its own interrupt handler
  does.
- `take_next` inside `if (!take_next(v))` (a side effect in a condition)
  and two single-caller helpers in `vine_advance`: it reads top to bottom.

Resolved (2026-10-17 night, step 4: the heard clock; see that entry):

- `vine_advance` returned false for two reasons (step 2): nothing decoded
  yet, or the picture it took was late and let go. Now it returns whether
  a newer picture is current, and false always means the current one is
  held: nothing newer is due, or the decoder hasn't got that far (then
  spare time decodes). Let-go pictures are part of a true. One reason per
  line inside it, too.
- `vine_head` after a let-go picture (step 2): the head was the last
  picture taken, valid until the next call. Now the Vine holds two
  pictures it took, current and next, each with a reference;
  `vine_current_frame` is the one on screen.
- `speaker_time` returned -1 for "no sound playing" (step 2): gone.
  `speaker_heard` asserts a sound is playing, and a negative time means
  only "before the first sample".

Resolved (2026-10-17 night, poll-room; see that entry):

- Decoding ahead couldn't make room in the bitstream buffer (step 3), so
  pre-roll stalled silently once a clip's first pictures filled the 32 KB
  buffer. Now `video_poll` makes room when stuck with room in the picture
  queue, and a picture that can't fit asserts (fork e6604ba, on 42797e2).
- `mpeg1_poll`'s `if (!plm_video_out_full(...) && mpeg1_make_room(...) &&
  plm_video_poll(...))` (Nelson: hard to read): three reasons for being
  stuck in one condition, with a side effect inside the `&&`. Now one
  reason per line, in order (e6604ba).

Resolved (2026-10-17 evening, frames know their decoder; see that entry):

- `vine_picture_t` carried its decoder only because `video_frame_ref` /
  `unref` took the `video_t` too. Now a frame knows the video it came from
  and ref/unref take only the frame (fork 470c33e); `vine_picture_t` is
  gone and `vine_head` returns a `const video_frame_t *` (27fd131).

Resolved (2026-10-17 late morning, eager seeks; see that entry):

- The run followed its reader lazily (the loader or a blocking read
  noticed a seek, later). Now eagerly: every read moves the reader
  (`move_reader`), and a read outside the run starts it over right there,
  abandoning a transfer under way for the old run. The reader is always in
  the run or at its end, and `reader_distance` asserts it (3e5cc4e).
- `hi_stream_parms_t.units` counted slots: now `num_slots`, with
  `HI_STREAM_MAX_SLOTS` and the player's `PLAYER_*_SLOTS`. "Units" only
  means pieces of the file (85cf891).
- `transfer_step` and `hi_loader_finish` as `if`s on the state: now a
  `switch`, three states as three cases (Nelson's nit, 4000b2b).
- The SD layer's own counter that grows forever (`sd_read_seq` in
  `src/sd/sd_card.c`): kept. It's only an equality check ("is this handle the
  latest read?"), so it survives the wrap; Nelson: "I don't see that as a
  problem."

Resolved (2026-10-17 late morning, see that entry):

- `seq_of`, and sequence numbers that grow forever: the run is now where
  it starts, `first_unit`, `first_slot`, `length` (Nelson's U, S, N),
  and everything is "how far forward from the first unit"
  (`units_forward`). Every value has a known range (fa871f1).
- `transfer` and `transfer_t`, `transfer.t`, `t->s`: one struct, the
  transfer, with `stream`, `first_unit`/`num_units`,
  `first_sector`/`num_sectors`; `transfer_t` is gone. The stream's units
  are `file_units` (fa871f1).
- The room rule in two places: one function, `room()`, used by choosing,
  by the loader's ranking and by `make_room` (fa871f1).
- `choose_transfer` counting and replaying the room rule: one `min` of
  named bounds (fa871f1).
- `neediest_stream` changing streams: it only ranks; the runs follow
  their readers first, in `follow_readers` (fa871f1). (Since eager seeks
  the runs always follow their readers, and `follow_readers` is gone:
  3e5cc4e.)
- After a seek the run starts over at slot 0, not at the slot sequence
  numbers gave it (b887707).

Resolved (2026-10-17 morning, see that entry):

- `loader_poll` doing two jobs behind early returns: it now reads "if a
  transfer is under way, move it along; otherwise start one for the
  neediest stream" (31e1ff3).
- `plan`, `land`, `flight`: gone. The noun is **transfer**, in two parts,
  the card read and the copy; the functions are `start_transfer`,
  `start_copy`, `end_copy` (31e1ff3, ddfc9c4).
- `plan` changing the stream: `choose_transfer` changes nothing; room is
  made when the units arrive (69bd7b1).
- The read in flight touched from seven places: the transfer's state is
  one struct, touched only by the Transfers section, in story order
  (31e1ff3).
- The `s->open` check that couldn't fail: an assert now, and the reason
  the stream needn't know about the transfer is written where it's true
  (the run can't move under a transfer: 69bd7b1).

## 2026-10-24 (afternoon, later still): the clips, from the picture's side (branch `region-study`)

Nelson, after watching the region comparison on his phone: "we may have to
choose a method that is specific to the content": dropping looks fine on
the flickery, fast clips; interpolation is better on the gentle ones; RIFE
tears at the frame's sides on flickery content ("that's probably not gonna
fly"); ffmpeg's interpolation ghosts and warps. Judged at 224x224, where
some artifacts vanish, but still the method with the fewest. Then: study
the clips from the picture's side, while he walked.

**All 266, measured at 224x224** (`studies/clips/`: `measure_video.py`,
`clips-video.csv`; a line on what's in each, by eye, `descriptions.csv`;
the catalogue page, `catalogue.py`, not committed: it carries every clip's
frames):

- *Shape:* 221 at 480x480, 45 at 720x720; none rotated; by eye, none
  letterboxed (the edge measure found dark floors and skies, not borders).
- *Timing:* 145 at a steady 30 fps; 119 uneven, 99 of them from 2013. Three
  hold every frame twice or more, a lower rate inside 30
  (2014-05-10.MgJh3b1M9Fx, 2016-12-31.59e5v7jP9Tq, 2017-01-16.533p0Zx6qm0).
  Vine's stop motion (a short burst per tap) doesn't show as repeats; seven
  clips are stop motion by eye.
- *Cuts:* 21 with four or more new shots in a second.
- *Flashing:* 12 with six or more swings of the whole frame's brightness in
  a second, where the usual guidance for people sensitive to flashing
  starts (a screening, not that guidance's test): 2013-05-02.bQiTDPXDdOA,
  2013-05-30.bYpaIDwrBz6, 2013-06-01.b3B2LuAa1Pw, 2013-07-10.h7wUmdLYQqI,
  2013-07-24.hKTgguxLPmA, 2013-12-06.hx03j5HwAtQ, 2014-04-26.MvOEbmHMZ6i,
  2014-05-09.MgAb7hiH1BA, 2014-05-10.MgJh3b1M9Fx, 2014-07-15.MxVJWjMvDML,
  2016-05-01.ixWOBgjwE76, 2016-09-19.5nnax6zLBMA. Checked by eye: flares,
  white flashes, color cycling, glitch noise, the strobing hearts.
- *Motion that can't be followed* (forward and backward optical flow
  disagreeing on 15% of the frame or more): 13: TV static, fire, flipping
  pages, a propeller bent by the camera's rolling shutter, the hard clip.
- *Light:* 19 dark (mean luma under 45: flashlights in abandoned rooms,
  night streets); 12 with more than 15% blown to white.
- *Loops:* 17 whose last frame runs into the first, the loop made on
  purpose.
- *Our encodes* (255): median 446 KB; the largest picture median 9.1 KB, at
  most 24.9 KB (2013-10-30.hDjT2iniIPv), 18 above 16 KB: inside the 32 KB
  buffer. The largest picture follows the frame's detail (SI, r = 0.62)
  more than its motion (TI, 0.42).

**A first rule, to check by eye** (the catalogue's "guess"): drop where a
clip flashes, cuts fast, can't be followed, or is stop motion (42);
interpolate where its motion is smooth (198), by each frame's own time where
the rate is uneven, from its real frames where they're doubled; still,
where nothing much moves and any method looks the same (26).

**Not the answer yet** (Nelson, 10-25, through the catalogue). The
measures and the rule are a first pass, a starting point to evolve; we're
still looking for the measures that decide a clip's treatment. What his
eye found that the numbers missed:

- *"Still" clips that move.* The motion within the frame is an average over
  the whole frame, and it hides motion in part of it: laundry in a breeze
  by a red house, snow falling like particles over a static scene, a
  helicopter crossing a still sky. To try: the motion's spread or its
  fastest part (a high percentile of each pixel's flow, or the busiest
  tile), not its mean.
- *Staccato motion.* The spider around the glass dish moves in jerks, and
  the rule says interpolate; Nelson thinks drop. To try: how much the speed
  changes from one frame to the next, as a measure of its own.
- *A third treatment: blending,* for clips where motion interpolation
  warps or tears but dropping would hitch.

And the work ahead is long: hundreds of clips, each needing a choice per
region (the steady 30s need none for NTSC). How to spend the attention is
its own question: let the measures sort out the confident cases, and look
by eye only where they're unsure, with each choice written into the
treatment file the mastering step reads (the factoring of 10-25: masters
apart from the cart's encode).

## 2026-10-24 (afternoon, later): the region study, a first look (branch `region-study`)

Alex's console is PAL: 50 Hz. A first look at making the Vines 25 fps,
with no decisions taken: material to watch together. The scripts are in
`studies/region/` (its README).

**The sources are two populations.** Measured, all 266 (`studies/region/
clips.csv`): 145 at a steady 30 fps (2014 onward), and 119 with uneven
frame spacing, 99 of them from 2013 and 20 from 2014 (the gaps between
frames spreading 14 to 54% of their mean; average rates from 8 to 29 fps).
One clip is a steady 23.976, one a steady 20. So "30 to 25" covers a bit
more than half; the rest need a conversion that goes by each frame's time.

**Four clips, four ways each**, each shown as a 50 Hz TV shows it:
a strobing portrait (2014-04-26.MvOEbmHMZ6i, the background flashing
between hearts and dark), a moving handheld camera
(2016-05-01.ixWOBgjwE76, the hard clip), shirts on a line in a breeze
(2016-03-09.iHqapqzgrmb), and an uneven 2013 handheld garden
(2013-06-12.blXO7wF0uLJ).

- *Today,* unconverted: each 30 fps frame held 2, 2, 1 vblanks, a flutter
  about 17 times a second.
- *Drop to 25:* every picture crisp, but one frame in six skipped, a hitch
  5 times a second.
- *Blend* (ffmpeg's `framerate`): no hitch, but fast motion shows double
  images (the handheld pan: two trees, two houses).
- *Motion* (ffmpeg's `minterpolate`, motion-compensated): the smoothest on
  the shirts, but it invents shapes where the picture flashes (the
  hearts doubled and smeared) and ghosts on the fast pan.
- *RIFE* (v4.6, open-source neural interpolation; `rife-ncnn-vulkan` on
  the CPU through Mesa's software Vulkan driver, about 3 minutes for 6 s
  of 360x360): on the three steady-30 clips, clearly cleaner than ffmpeg's
  interpolation at the same moments: the pan crisp, the hearts single,
  a faint mix only where the background itself flashes. It needs evenly
  spaced input, so the 2013 clips weren't tried.

A crude measure of evenness on the shirts (`speed.py`: the optical flow
between new pictures over the vblanks between them; median change from
one step to the next): today 49%, drop 17%, RIFE 11%, blend 9%, ffmpeg's
interpolation 8%. It agrees with the eye on the patterns; it can't see
artifacts, and it misreads blended frames.

**To watch them fairly,** the screen should run at 50 Hz (a 60 or 120 Hz
laptop adds its own judder to 50 fps video).

**Next, if this direction holds:** RIFE for the steady 30s; for the
uneven 2013 clips, RIFE by each frame's time (one in-between at a time at
the right fraction) or a tool that does that itself; the paid tools
(Topaz Video AI, DaVinci Resolve's optical flow) on the same four clips,
to see if they beat RIFE; and the same question at 30 fps for NTSC, where
the steady 30s need nothing.

## 2026-10-24 (afternoon): ares and a 137 MB card; the PI, both sides (branch `emulate-full`)

**Can ares hold the full card?** Alex's card will be about 135 MB, glued
onto the ROM as the fake card. A stand-in: the test card's files behind a
130 MB filler (`0-filler.bin`, which sorts first, so every real file sits
past it), 143.7 MB of image, 280,640 sectors, in the front-door test ROM
(144 MB). ares loaded it, and the test passed: five trips through the title
and the Vines, the Vines returning 2,683 ms after they began, as on the
test card; memory settled.

But the first run printed nothing and timed out, and ares said why:
"[PI::busWrite] attempt to write to ISViewer: ROM is too big so ISViewer
is disabled." ISViewer is a window at the top of the ROM's first 64 MB;
a bigger ROM covers it. libdragon's `debug_init_emulog` tries ares's
emulator extensions first, which exist only in ares's homebrew mode, and
ISViewer second. With `ARES_HOMEBREW=1` the whole log came through, ending
`FRONT DOOR TEST PASSED`. So `make emulate-full` runs ares with
`--setting General/HomebrewMode=true` (ares keeps it for the runs after:
harmless, the log then goes out the other way). The full ROM, built with
the stand-in card as `cards/full.img`, booted and read `feed.txt` from
past the filler.

**The PI, both sides.** Nelson asked whether DFS reads could collide with
our I/O layer. On the N64's side, no: libdragon's PI queue (the fork) runs
every DMA in turn (ours by ticket, DFS's `dma_read`, a sound streamed from
ROM), and `io_read`/`io_write` wait for the queue to empty with interrupts
off. On the cart's side, he explained, and the gateware agrees: the PI
bridge is the only master in the 80 MHz domain; the SD buffer is
dual-port block RAM written from the 40 MHz domain. DESIGN's constraints
have it now.

## 2026-10-24 (after midnight): the cards by name, and the egg (branch `dev-card`)

**Three cards, each by name** (DESIGN, "The feed: a list on the card"),
after Nelson turned down a card chosen by a hidden condition: "I won't
remember how this stuff is built or what the condition is." `make
card-test`, `card-dev`, `card-full`; `make emulate` plays the test card,
`make emulate-dev` the dev card. The test card is in git; the dev and full
cards never are, because they carry the egg's song (Nelson: "Committing an
entire mp3 of a song is too far for me"; the Vines and the GIF are fine).
The dev card is 16.6 MB (32,448 sectors), the song 7.5 MB of it.
`make-sd-image.sh` learned folders; mtools stamps a folder it makes with
the clock unless `SOURCE_DATE_EPOCH` is set, so the script sets it.

**The egg:** Nelson's 2018 404 page for Alex's site, on the cart: hold L+R
on the title, B leaves. A rigged ROM (into the egg on its own, out at 9 s)
ran headless: 50 frames of 92x68, the song at 32 kHz stereo, moving at
4.02 s of song, closed cleanly.

**The copy mode crash.** The first build drew the copies in copy mode; the
display is 32-bit, and the RDP copies only onto 16-bit pictures. Nelson's
ares (paraLLEl-RDP) said so at once: "[unusual] [RDP] software triggered a
hardware bug; RDP crashed and will stop responding. Reason: Attempted to
use Copy mode on 32bpp surface." The ares here draws nothing and said
nothing; the rigged run passed. So: anything that draws is checked by
Nelson's eyes (or an ares that draws), never by a headless pass alone.

**The held frame.** Nelson saw a stall at the loop. The GIF's frames are
all 100 ms; its last two (48 and 49) are the same picture, pixel for
pixel, so frame 48 stayed up 200 ms, just before the jump back to frame 0
(the biggest change in the loop). The loop is now the first 49, named
(`EGG_LOOP_FRAMES`); I first had the screen compare frames and drop
repeats, and Nelson called it hacky, rightly. The card keeps all 50.

**The song** is 229.7 s and starts and ends in silence, so its loop (the
wav64's own) joins without a click; the orbit carries on through it, as
on the page.

**Nelson's picks**, from a preview of orbit ideas drawn as boxes in the
chat: the gradient a little darker (#262626 for #333333); the circle a
wide oval (1.25 times as wide, 0.72 as tall); the middle copy bumping on
the beat (10% bigger, falling by e^-6 by the next beat) and swaying 4
pixels each way once a bar; the oval as a ring with depth (the four drawn
farthest first, the near side up to 10% bigger, the far side 10%
smaller). All of it comes in with the orbit, so the first 4 s are still
the page's. Tried on A and Z switches and dropped: smooth motion (between
pixels, bilinear). Nelson: too smooth; he prefers the GIF's detail.
Whole pixels, point sampled.

**The beat:** 125.76 bpm, its first beat at 0.100 s, read from the song's
own clock (the mixer's position, less the audio latency, plus the display
latency, as the player times a Vine), so it can't drift from the song.
Nelson asked the better question: what if the band isn't on a grid?
Measured beat by beat: 299 of the grid's 481 beats have a clear hit near
them; the band sits up to 25 to 30 ms off the grid for stretches (1:00 to
1:20 about 25 ms behind it, 2:00 to 2:20 about 30 ms ahead), and comes
back; over the song, +0.8 ms a minute. The last minute scatters more (the
music, or the measure). Within what people notice (about 45 ms with the
sound first, more with the picture first). If it's seen slipping: a beat
map, every beat's time measured when the card is made, on the card.

**Checks:** the full checks passed on the branch three times (434 s,
480 s, and the last on the final egg), each with the one known layout
result (playback-2014-ntsc, one picture 2 vblanks late; both padded
builds pass).

**Open:** `emulate-full`: the full card would be about 135 MB glued onto
the ROM, and we don't know that ares loads one that big. On Nelson's Mac
`make emulate-dev` printed "Unable to block on application" from `open -W`
and returned while ares ran on: the same command `make emulate` always
used; not yet known whether that does it too. The egg on the real console
waits for the cart, after Nov 18.

## 2026-10-23 (near midnight): the feed, from the card's list (branch `feed-list`)

DESIGN, "The feed: a list on the card", step 2 (51ade1e). The pipeline
writes `cards/test/feed.txt` (the 11 names, in name order) and checks
each has its three files; boot reads it whole into one block of paths
kept for good. On the front door ROM, by hand: a card listing three
Vines plays and passes; one listing two stops at boot ("the feed: the
list names 2 Vines; it needs three or more"); both lists with `\r\n`
line ends and a blank line at the end.

Verify full: all PASS but the stream test, whose totals count every
sector the simulated card serves: boot now reads the list, 9 more
one-sector reads (3227 to 3236 reads in all); its own lines unchanged.
Re-recorded with Nelson's OK. playback-2014-ntsc LAYOUT: one frame shown
a vblank late at the plain build, none padded. Peak memory +1 KB (the
11 paths and their table).

## 2026-10-23 (late night): the layout, media/ in and cards/ out (branch `feed-list`)

DESIGN, "The feed: a list on the card", step 1, the tidy. Nelson: "I
just really want to control the explosion of folders"; media read-only.
Moved, nothing else: `media/*.mp4` to `media/test/vines/`, `sdcard/` to
`cards/test/`, `sdimg/sd.img` to `cards/test.img`, `media/MANIFEST.txt`
to `cards/test.manifest`, `build-media/` to `build/media-tools/`; new,
`media/full/` and `cards/full/`, each holding only a `.gitignore` that
ignores the rest. Every path that named them updated (the Makefiles,
the scripts, three comments in src/).

**Proof:** the pipeline re-run in the new layout: every file of the test
card, and its image, the same bytes (the manifest's one changed line is
the image's path); `make verify BASE=main`: all 11 ROMs' code the same
bytes. Top level now: assets, build, cards, filesystem, fpga, libdragon,
media, scripts, src, tests.

## 2026-10-23 (night, last): the level built; all 266 through the pipeline

**The level** (DESIGN, "The level", b060154): the 266 measured by
ffmpeg's EBU R128 meter: median −21.3 LUFS, the middle 80% from −41 to
−12, the quietest −62, the loudest −8.9. Ten across the range as a flip
walk, as they are and leveled: Nelson, "The leveled one is much better".
Three quiet ones at +12 dB and at the full lift: "we need the 12 dB cap
... For now, 12 dB works." At −21 LUFS, 55 clips are held by the +12 cap
and 35 by their peaks. The 11 here are mostly loud: gains from −11.6 to
+0.7 dB, 2015-01-10.OpUK2KHMMdA held by its peak at +9.2. Verify full:
all PASS but the stream test (the card image's bytes), re-recorded with
Nelson's OK.

**All 266 through the pipeline** (`videoconv64 --no-audio`, then
`vine-sound.py`; into the scratchpad, nothing committed), about 2 to 6 s
a clip:

- 255 clean. (One sound "failure" was the branch being switched under
  the run; re-run, fine.)
- **11 pictures fail**: early Vines (2013 to early 2014) with average
  frame rates of 8.3 to 19.2 fps, likely tap-to-record stop motion.
  `videoconv64` asks ffmpeg for the source's average rate
  (`fps=13.929`); ffmpeg rounds it to the nearest rate in its table, 15,
  and the MPEG-1 encoder refuses it ("MPEG-1/2 does not support 15/1
  fps"). From about 19.5 fps up, the rounding lands on a legal rate and
  the frames are dropped or repeated to it: two checked, their lengths
  right (2013-03-30.bIzgWg35ODU, 27.4 fps, 165 frames at 25: 6.6 s;
  2013-10-26.hpPTVxpBgqB, 19.5 fps, 156 at 23.976: 6.5 s).
- The rates the rest got: 145 at 30, 40 at 23.976, 31 at 29.97, 30 at
  25, 9 at 24. Pictures 50 to 576 KB, median 446. Seams: median 0; 39
  beyond 50 ms, up to 423 ms cut (the source's sound runs that much past
  its picture).

Nelson: the plan was always an encode per region, 25 and 30 fps (DESIGN,
"The frame budget, per region"), so no clip keeps a low or variable
rate: the 11 go away with it. Left as they are until then: none of them
is on the card yet.

## 2026-10-23 (night, later still): all 266, measured and heard

Nelson connected the folder of Alex's Vines on his Mac mini (back in
SF): 267 posts' metadata, 266 videos (the one without: id
927060056233623552, a numeric id, likely a later Twitter-era post). The
videos copied here (only read; nothing on his Mac changed) and measured
the way `scripts/vine-sound.py` sees them:

- *The sources:* every one has sound, AAC at 44.1 kHz: 179 mono, 87
  stereo. 221 at 480×480, 45 at 720×720. 145 at a steady 30 fps; the
  early ones (2013) at irregular average rates (21.2, 27.3 ...).
- *Where the sound begins:* 45 ms (the encoder's) on most, but 27 to 112
  ms in all: the step measuring each clip, not assuming, matters.
- *Levels:* median −24.6 dBFS (RMS of the sound); the middle 80% from −44
  to −14; the quietest near silent (−62 to −67, four of them); 18 peak
  at full scale (clipped in the source). Normalization (DESIGN, "Later")
  has a real spread to decide on.
- *Loops:* a first test (jump at the join no bigger than the clip's 99th
  percentile step, ends within 3 dB) flagged 53, most of them near
  silent, where it means nothing. With both ends louder than −40 dB and
  the jump under a tenth of that step: 8, plus 2014-05-11 (whose end,
  uncut, flows into its start; the seam cuts it 22 ms short). All nine
  rendered end to start, three times each, the silence left out. Nelson:
  "none of these sound like intentional loops, perhaps these are just a
  little less harsh than the others." So every clip is faded; the step's
  LISTEN flag and its no-fade list came out again.

The fades' length, by ear: 0, 1, 2, 5 and 10 ms, three loops each, on
2017-01-16.53EOTgtWJj0 (quiet, smooth), 2017-01-16.533p0Zx6qm0 (stops
loud, the biggest jump of the 11) and 2015-11-23.izrBBVvWQb5 (ends loud,
starts near silent). Nelson: "It has to be either 5ms or 10ms ... Both
are good. Shorter isn't better though." Kept at 5.

## 2026-10-23 (night, late): the sound's own step (branch `vine-sound`)

DESIGN, "What we do to Alex's Vines", step 1: the move. First, today's
pipeline re-run here, unchanged: every `.m1v`, `.seek`, `.wav64` and the
SD image the same bytes as committed (the manifest's libdragon line
aside: the media were made at ce53a16, the submodule is at b0c5fee).
29 s for the 11.

Then `scripts/vine-sound.py`, doing what `videoconv64`'s audio bridge
did (`vconv_audio.cpp`), stage by stage: ffmpeg decodes at 48 kHz stereo
(`aresample=48000`), the seam pads or cuts in Python to
`llround(frames / header fps x 48000)` samples, and `audioconv64`
converts with `--wav-resample 32000 --wav-mono --wav-seek`, the seek
file a timecode per I-frame. With `videoconv64 --no-audio`: every output
the same bytes, on the first try. The seams it prints match the 20th's:
2013 padded 52.0 ms, 2014 cut 22.2, 2015-01-10 cut 8.4, the rest padded
2.9 to 23.8.

Kept for byte-identity, and odd: the seek points' times are taken at the
source's average frame rate (`avg_frame_rate`, as videoconv64's analysis
reads it), not the picture's own: for 2013, 25.82 against the 25 it
plays at. The player doesn't seek a sound (it starts each from its
first sample), so it changes nothing today; noted in the script.

## 2026-10-23 (night, later): the loop's click

Nelson: 2017-01-16.53EOTgtWJj0 sometimes seems to click when it loops;
maybe in the original. Measured at 32 kHz mono, ffmpeg's decode, as the
cart's sound is made:

- The clip is quiet and smooth: about −27 dBFS, its biggest usual step
  between samples (p99) only 400. It stops mid-sound, at −1,439, and
  every pass begins with the encoder's 45 ms of zeros (1,439 samples),
  after the seam's 2.8 ms of padding: each loop drops straight into
  48 ms of silence and comes back out of it. The drop is several times
  any step in the sound itself: the click. On loud, busy clips the same
  drop hides.
- Five loops rendered as the cart plays it, and with a 5 ms fade where
  the sound stops and where it begins (in the scratchpad, not the repo).
  Nelson: the fades version "sounds so much better".

Do any of the 11 loop seamlessly, end into start (the encoder's zeros
left out)?

| clip | its last 10 ms | its first 10 ms | the jump | p99 step |
|---|---|---|---|---|
| 2013-06-21.huXPjbKqlra | −27.8 dB | −52.8 dB | 1,044 | 5,587 |
| 2014-05-11.MgpLzxVK7WH | −14.6 | −16.7 | 2,698 | 11,952 |
| 2015-01-10.OpUK2KHMMdA | −36.3 | −26.3 | 198 | 251 |
| 2015-11-09.elexwJPJhqJ | −20.6 | −26.9 | 5,482 | 6,304 |
| 2015-11-17.iuzDTwTeaQX | −8.5 | −23.1 | 372 | 9,636 |
| 2015-11-23.izrBBVvWQb5 | −10.9 | −47.1 | 7,445 | 7,613 |
| 2015-11-25.izEMVOi7uPJ | −25.7 | −23.5 | 2,087 | 365 |
| 2016-02-03.iJvmp96PD3z | −20.2 | −43.4 | 3,109 | 3,587 |
| 2016-05-01.ixWOBgjwE76 | −19.6 | −29.5 | 1,108 | 9,809 |
| 2017-01-16.533p0Zx6qm0 | −15.9 | −22.3 | 21,498 | 10,354 |
| 2017-01-16.53EOTgtWJj0 | −29.4 | −31.8 | 1,424 | 400 |

Most start far quieter than they end; only 2014 is close at both ends
with a small jump, and the seam cuts it 22 ms short of its end. Nelson's
view: none of them was made to loop. But these are 11 of the 267: the
sound's step measures every clip (DESIGN, "What we do to Alex's Vines").

## 2026-10-23 (night): the audio queue (branch `audio-latency`)

DESIGN, "The audio queue". `boot.c`'s `4` was a latency on libdragon's
old scale, 160 ms: 10 buffers of 512 samples. A temporary probe in
`speaker_mix` (856f4de, out again in a12ddeb) measured the floor, at 160
ms: the queue never fell below 8 of 10 (the hard clip PAL; 9 elsewhere),
and the loop's longest between looks at the speaker was 22.9 ms. Its
measure stays in the A/V log: the queue's lowest as a mix began, and the
longest between mixes.

(A `printf` from the player's close never reached the test log, though
`debugf` from the same spot did. Not chased.)

### 80 ms, measured (verify full at 33f1f78)

| | 160 ms | 80 ms |
|---|---|---|
| a flip, press to frame 0 | 137 to 155 ms | 65 to 72 ms |
| a flip in the burst | 234 ms | 166 ms |
| a Vine's frame 0 drawn, after its open | 242 ms | 160 ms |
| the queue at its lowest | 8 of 10 | 3 of 5 |
| longest between mixes | 37 ms | 37.8 ms |

Every playback, rewind, flip, reopen, stream and sync run passes, the
A/V facts within tolerance, peak memory 10 KB lower (the buffers). The
front door test failed on its memory: the heap 32 bytes higher once,
between the title's 4th and 5th coming up, then steady. The same build
with 12 trips: the heap identical all 13 times. So the slack of
"The front door test's 152 bytes" (below), moved by the layout, not a
leak; but the check trips whenever the layout moves it.

### The blip's crackle (Nelson, in ares on his Mac; on main too)

Only the blip, the first sound after boot. Measured in the front door
test, with a temporary trace from the blip on:

- The queue doesn't start dry: the first mix 0.4 ms after the blip, the
  queue full by 0.9 ms.
- The audio hardware's busy bit (AI status, read at every `speaker_mix`)
  showed it idle once, for 0.3 ms before the first buffer, and never
  again through the logo, the title and the Vines.
- Odd, unexplained: in the screens (the logo, the title) a buffer came
  free only every 32 to 96 ms at times by the CPU's clock (about 44
  buffers' worth short in each 2 s), where in the Vines one came free
  every 16 ms. The hardware busy throughout, so likely how ares keeps the
  CPU's time and the audio's in step while the screens spin on
  `display_try_get`, not a gap in the sound.

So the console never ran out of sound in ares. Likeliest: ares itself
warming up in its first moments (compiling the code it meets first) and
its own audio output on the Mac stuttering. Nelson can tell by ear:
reset the console in ares after the logo; a clean blip the second time
says warm-up. The real console settles it after Nov 18.

Nelson, by ear: it crackles at every reset too, so not a first-run
warm-up; a `wait_ms(100)` before the blip fixes it. Of the two changes
tried, the screens mixing every frame (d6f6326) doesn't fix it on its
own; the beat of black before the blip (909b402) does. Something about
the console's first tenth of a second after power on or reset, in ares
at least; still unexplained, and worth hearing on the real console with
and without the beat.

The front door test's memory check now asks for the heap settled, not
the same (6626da5): from the title's third coming up, at most one move,
of at most 256 bytes. Tested both ways with temporary allocations.

## 2026-10-23 (evening): the screen directs, the player plays (branch `screen-directs`)

Built in the steps of DESIGN's story of the same name, each talked
through: `playing` becomes `current` and the logs come out of
`update_speaker` (89399bf: the same bytes but the memory label's 7), the
parms struct (2133034), the two dials (c8777e3). Then two of Nelson's,
reading the loop: `renderer_try_draw` (b455207), and the question at the
bottom (5084ada).

### The question at the bottom

Before, the callback was asked between the world and the outputs, and
every answer but `PLAYER_KEEP_PLAYING` set `due` to false: a restart drops
the Vine's frames, a flip changes which Vine is current, a stop ends the
loop, so the frame judged due had gone stale. Nelson: what if the switch
were at the bottom? Now a turn is the world, the outputs, the work for
later, then the question, whose answer takes effect from the next turn.
Nothing it answers can make what was drawn stale, and `due` is never
rewritten. The event's meaning moves with it: a new frame went up this
turn (not: one is about to).

What changed: a turn that ends in a restart, a flip or a stop draws its
frame first, one more frame of the old pass or Vine (33 to 40 ms).
Measured by verify full at 5084ada:

| Run | Before | After |
|---|---|---|
| rewind NTSC, restart 1 | f93 held 16 vblanks while the Vine started over | f93 held 2, then f0 held 14 |
| rewind NTSC, restart 2 (mid-clip) | f46 held 16 | f46 held 2, then f47 held 14 |
| rewind NTSC, all | 237 frames, 232 held 2 | 240 frames, 235 held 2 |
| rewind PAL | 155 held 2 | 158 held 2 |
| the five playback runs | | one more frame held 2 in the frame log (the frame before the stop now has one after it); on screen, the same |

Each restart still takes 16 vblanks, and memory across both is still the
same. Unchanged: the frame hash (942 frames, 2fe70bd0: it hashes pictures
as they leave the decoder, so whether a frame is drawn can't move it),
the flip, reopen, front door and two-decoders tests. The hard clip NTSC:
LAYOUT, one frame shown a vblank late at this layout and none at either
padded one (as on 10-21).

New baselines, with Nelson's OK: rewind NTSC and PAL (beyond the two
near-ties a hold may move), and the four playback runs that passed with
their one frame as a near-tie (2013 PAL, 2014 NTSC, the hard clip PAL,
the hash NTSC; two of them also moved 0.1 ms of A/V median). Copied from
this run's facts, as `verify-baseline` does. The hard clip NTSC's stays:
its plain build's late frame isn't something to promise, and its one
frame shows as a near-tie.

## 2026-10-23 (afternoon): the front door, steps 1 to 4 (branch `front-door`)

Built in an afternoon, each step talked through first (DESIGN, "The front
door: the shape" and steps 2 and 3): `main` owns the order, the screens
live in `src/screens/` (logo, title, Vines), fades in `core/fade`, the
placeholder sounds from `scripts/placeholder-sounds.py`. Nelson, trying
it: "It works so well!", then with the sounds, "CLAUDE IT WORKS I LOVE IT
SO MUCH". Tuned by feel: B leaves the Vines (not START); the fades out of
the title and in and out of the Vines shortened (0.6, 0.2, 0.3 s);
PRESS START stops blinking at START (it could flash as it faded). Also:
`make emulate` on macOS opens ares with `open -n -W -a`, its output back
in the terminal (run as a bare binary it came up without the menu bar or
the keyboard).

Measured by the front door test: the title returns 618 ms after START
(its 0.6 s fade), the Vines 302 ms after B; the first Vine is ready about
100 ms after its open and its frame 0 drawn at about 250 ms (the audio
queue's wait: the picture waits for the sound to reach the speaker).

### The front door test's 152 bytes

With PRESS START held lit, the test's heap came up 152 bytes higher from
the title's third coming up on than at its second: once, during the
second trip's Vines, then steady. In four builds:

| Build | The heap |
|---|---|
| 3 trips, as committed | +152 in trip 2's Vines, steady through trip 3 |
| the same, read after every screen | the same +152 in trip 2, steady after |
| an allocation tracer linked in (malloc wrapped) | no +152; no allocation from trip 2 alive at the end |
| 8 trips | no +152: steady from the end of trip 1 through all 8 |

So it comes and goes with the code's layout, happens at most once, and
never grows: likely where the allocator places a block (a free chunk only
slightly bigger than asked for is handed over whole, and its slack counts
as used), which moves with the order things are freed in, and so with
timing. Not chased (Nelson agreed): instrumenting it makes it vanish, and
flipping (the flip test), reopening (the reopen test) and going in and
out (eight trips) all leave the heap the same. The test now makes five
trips and compares the title's coming up from the third time on: anything
that grows with each trip shows three times.

Worth doing sometime: a long soak in ares (say 50 trips, a burst of flips
in each, the heap at every title), answering the question that matters
for the gift directly: does memory stay bounded over hours of use.

## 2026-10-21 (after midnight): the decks as a conveyor

Nelson: "I just want to challenge ourselves to make something simple and
clear". acabe6d: `behind`, `playing` and `ahead`, three pointers into the
three decks, and `current`; a flip turns them by one and reloads the deck
that came round. Gone: a position in each deck, `deck_at`, `spare_deck`,
`apart`, `along`. A feed has three Vines or more (asserts); the rewind
test plays its clip in the feed.

**Proof:** the frame hash the same (942 frames, 2fe70bd0); the flip test's
facts as its baseline (press to frame 0: 136 to 155 ms, the burst's 236,
as before); smoke PASS. Verify full: the rewind runs' peak memory, 2,862
KB (three decks, as the sketch said), nothing else, memory across each
restart still the same: their baselines updated (ec1ce27). The hard clip
NTSC: LAYOUT (one frame shown a vblank late at this layout, PASS at both
padded ones).

## 2026-10-20 (late, after 11): the crash cut, steps 3 and 4: the flips, and the flip test

1. **Step 3: the flips.** `PLAYER_FLIP_NEXT` and `PLAYER_FLIP_PREVIOUS`:
   the active mark moves (the Vine that was playing stops and rewinds
   itself; the new one starts once ready); each neighbor of the new
   playing Vine is then in a deck, a missing one going into the empty deck
   or the one holding the Vine farthest away (closed, and the new clip
   opened at once). The logs count a flip as a restart. The feed wraps
   (Nelson): positions go round in a feed of three or more. The product's
   main polls the controller each turn: d-pad down next, up previous.
2. **Step 4: the flip test** (`tests/flip.c`, in the full tier): the feed
   from the first Vine; each Vine plays 20 frames, then the script
   presses: back (round the start, to the last), next (round the end, to
   the first), next twice, back, a burst of three presses on three turns,
   next. Every press: its frame 0 next, at its position. Press to frame 0:
   137 to 155 ms (the audio's latency: the old picture and sound end
   together, the new start together); the burst's last, a Vine that began
   loading at the press before, 236 ms. The heap at two presses from the
   same Vine (positions 0 and 1, each pressed from twice): the same to the
   byte. (Not across different Vines: their audio allocates differently.)
   Holds: 2013-06-21 is 25 fps, held 2 or 3 vblanks on NTSC as timing
   falls (15 or 16 held 3 across its two plays), so the test's facts are
   its own lines only. The frame on screen across a flip: about 11
   vblanks (16 for the burst).

**Verify full** (8d6720a, 306 s): everything PASS but two, both expected:
playback-2013-pal's peak 2,861 KB (baseline 2,827: 2013 is the feed's
first Vine, and with the feed wrapping its Vine behind, the last, is in a
deck now, one clip's open allocations more), and flip-ntsc (no baseline
yet). Both baselines wait for Nelson's OK.

## 2026-10-20 (later still): the crash cut, step 2: the feed and three decks

1. **0e0436d, step 2a:** `player_play(feed, count, start, ...)`; a deck for
   each Vine it can fill around the playing one (up to three, made once):
   the one after, the one before. Only the playing Vine is active; spare
   time steps the playing Vine, then the neighbor ahead, then behind. The
   event's `position`. A stream is told whether its Vine plays (the Vine,
   at start and stop: `hi_stream_set_playing`), and a not-playing stream's
   reads rank after every playing one's (a bit under the class bit). The
   product plays the feed (media.c, the card's clips in name order) from
   the first. The tests on one-clip feeds: verify full PASS against the
   current baselines (296 s), the frame hash the same (942 frames,
   2fe70bd0), peak 1,492 KB the same. The product in ares, 25 s: no
   assert, three decks, its first Vine ready 180 ms after open.
2. **step 2b:** the playback test plays its clip where it is in the feed,
   neighbors loading. Verify full: only the peak memory moves; holds,
   skips, A/V and the frame hash (942 frames, 2fe70bd0) as before:

   | run | peak used, before | with the neighbors |
   |---|---|---|
   | hard, NTSC and PAL, and hash | 1,492 KB | 2,862 KB |
   | 2014 NTSC (position 1) | 1,491 KB | 2,861 KB |
   | 2013 PAL (position 0: no Vine behind) | 1,491 KB | 2,827 KB |

   Heap 3,349 KB; the hard clip playing: 2,862 used, **487 KB free**
   (frag 8 KB); the arithmetic said about 515. 2013's 35 KB less is the
   behind deck's Vine not opened (a clip's open allocations, as the reopen
   test measured).

**Found: the first Vine starts later.** The hard clip alone (the rewind
run): ready 102 ms after open, frame 0 drawn 258 ms after. With its
neighbors loading: ready 258 ms, frame 0 at 410 ms (both regions alike).
While nothing plays, all six streams are in the not-playing class, so the
playing Vine's warm reads share the card with its neighbors' from the
start. Only at the player's start: a flip finds its Vine ready. A thought
for Nelson: rank by *active* instead of playing (the active Vine's streams
first, before it plays), which would also serve a press that lands on a
Vine still loading.

3. **300a76e, step 2c** (Nelson: active or playing, either): reads ranked
   by the *active* Vine (`hi_stream_set_active`, from `vine_set_active`; a
   walking find re-keyed too). The active Vine then started sooner, and a
   neighbor's step (opening its codecs, its first picture) landed in its
   first pass: f7 held 4. So spare time steps the neighbors only when the
   playing Vine's step had nothing to do. The hard clip NTSC in the feed:
   ready 105.5 ms after open, frame 0 drawn 258.3 ms (alone 102.1, 257.9);
   holds as its baseline.
4. **f642fcf, baselines** (Nelson's OK): the playback runs' peak memory
   (three decks), A/V medians within tolerance. Verify full against them:
   PASS (299 s), the frame hash the same (942 frames, 2fe70bd0); pre-roll
   ready 91 to 106 ms after open in every playback run.

## 2026-10-20 (late night, latest): the crash cut, step 1: asked once a turn (branch `crash-cut`)

Decks merged first (main 70113bf, fork `hi-player` b0c5fee). DESIGN, "The
crash cut: the story", talked through with Nelson (all five decided; the
d-pad, down is next; one press, one flip; the feed from the first clip).

1. **The fork's `crash-cut`, 873fdbe:** the VI's vblank handlers, 4 to 8.
   display and joypad take two, and the playback test's frame log and A/V
   log the other two, so a fifth (the renderer's count) asserted "Too many
   vblank handlers".
2. **9b7c41a:** the player asks before each new frame, as before, and
   whenever a vblank has gone by since it last asked (`renderer_vblanks`,
   counted by the renderer's own handler). The event's `PLAYER_NEW_FRAME`
   says a new frame is going up (its index, -1 otherwise, and
   `PLAYER_PASS_BEGAN`); the playback and rewind tests act only on those.
   The callback is `what_next`, not `on_frame`. A restart asked for while
   the Vine isn't playing changes nothing.

**Proof:** smoke PASS; verify full PASS (299 s, 11 runs) against the
current baselines; the frame hash the same (942 frames, 2fe70bd0), peak
1,492 KB the same; A/V medians within 0.3 ms.

3. **Then asked once a turn instead** (Nelson: "The main loop is getting
   weird again ... if we can avoid counting vblanks we should"). The count
   rested on a wrong claim of mine, that a caller polling every turn would
   see one press many times: `joypad_poll` makes the last state the
   previous one at each call, and a press is the difference, so it's
   reported once however often it's polled. So the question is part of
   every turn's world, the vblank count and its handler are gone, and the
   submodule is back at the fork's `hi-player` (b0c5fee); the fork's
   `crash-cut` (873fdbe) is dropped.
   78034d3. Proof: smoke PASS; verify full PASS (299 s) against the
   current baselines, the frame hash the same (942 frames, 2fe70bd0), peak
   1,492 KB the same, A/V medians within 0.3 ms. Against main, the change
   is the player's question and its callers: no renderer change, no fork
   change.

## 2026-10-20 (late night, later): decks, steps 2 and 3, and VIDEO_NEED_PICTURE

1. **Step 2, 72f064d: the deck lends its pool.** `vine_deck_alloc` makes
   it (`media.h`'s 224x224, `VINE_BUFFERED_FRAMES` ahead: the one place
   that says how far), `vine_deck_free` frees it, a Vine keeps its deck and
   lends the pool to its decoder. Verify full PASS against the seam's
   baselines (279 s): the frame hash the same (942 frames, 2fe70bd0), peak
   1,492 KB the same, A/V medians within tolerance (2013 PAL +9.9, baseline
   +10.2: the heap's layout moved, the pool made with the deck).
2. **The fork's b0c5fee: `VIDEO_NEED_PICTURE`** (Nelson: do it now). A take
   that finds no picture to decode into says so, instead of
   `VIDEO_NEED_DATA` (or `VIDEO_END` in file mode); pl_mpeg's poll records
   it (`plm_video_needs_picture`), and MPEG-1's poll stops there instead of
   making room in the bitstream buffer (full of bytes not yet decoded
   meanwhile, it would then have asserted that a picture didn't fit). The
   Vine never sees it: it takes only frames already waiting.
3. **Step 3, f290fdc: the reopen test** (`tests/reopen.c`, in the full
   tier; its message names the fork as "9xxxxxx": it's b0c5fee). Three
   runs in one deck: the hard clip alone, each frame drawn hashed by index;
   then twice the cut (the other clip, 2015-11-23, cut at f45: drawn, and
   at once closed and the hard clip opened in the same deck). Both cuts:
   the held picture intact while the hard clip warms, opens and decodes
   ahead; all 94 of the hard clip's frames drawn then hash as alone.
   Two decoders' new (c): 6 pictures taken and held, then the take says it
   needs a picture, 8 more times; one dropped, the takes go on, as alone.

**The mixer's hole** (the heap, in bytes, used / fragmented): the deck made
1,463,168 / 424; at the hard clip's first frame in run 1, 1,502,744; after
run 1 1,492,352 / 36,088. The mixer makes the speaker channel's sample
buffer (29,184 bytes) when the channel first plays, during the first
clip, after the clip's own allocations, and keeps it (every clip's audio
is the same format, so it's never made again). So the first clip's close
leaves a 36 KB hole under it. Nelson: fine as long as the hole is filled
again. It is: at each cut's first frame the heap is 1,527,840 /
600 (the next clip's open allocations, about 35.5 KB, fill it), the same
in runs 2 and 3, and after runs 1, 2 and 3 the heap is the same to the
byte. So the test compares against run 1, not the deck made.

**Verify full** (298 s, 11 runs): everything PASS but the two new lines'
runs: two-decoders (its new (c) line) and reopen-ntsc (no baseline yet).
The frame hash the same, peak 1,492 KB the same. New baselines for those
two wait for Nelson's OK.

## 2026-10-20 (late night): decks, step 1: the picture pool (branch `decks`)

DESIGN, "Decks own the memory" (brought up to date; the API talked through
with Nelson, his name "video picture pool"). The seam merged first (main
eedbd93, fork `hi-player` ce53a16).

1. **Fork `picture-pool`, 37dad41:** `video_picture_pool_t`
   (`video_picture_pool_alloc(codec, width, height, buffered_pics)`, `_free`),
   `video_parms_t.picture_pool`, `video_frame_t.pool` for `.video`. The
   references are counted in the pool by the video layer; the codecs'
   `frame_ref`/`frame_unref` go, `picture_pool_alloc`/`_free` come. MPEG-1
   takes its pictures once the header gives its size: lent, or its own (made
   then, freed at close, which still asserts every frame came back).
   pl_mpeg's header no longer allocates (`plm_video_set_pictures`; a decoder
   lent none, pl_mpeg's own player, allocates at its first picture). `fmv.c`
   keeps a `has_frame` flag. Asserts: a lent pool made for another codec,
   too small for the video, or already in use; freeing a pool still lent or
   referenced.
2. **d831cb0, the player:** the renderer can't ask a frame's video its
   colorspace any more, so the check moves: a Vine asserts, when its codecs
   open, that its clip is `media.h`'s 224x224 BT.601 TV, once a clip; the
   renderer's per-frame size and colorspace checks go (Nelson: "there's no
   reason to check it every frame").

**Proof** (nothing lent yet: a pool of its own, the same size, allocated at
the same moment): smoke PASS; verify full PASS against the seam's
baselines (282 s), the frame hash the same (942 frames, 2fe70bd0), peak
used 1,492 KB the same; within tolerance, the hard clip's A/V median +8.5
(baseline +8.6), two-decoders' decode 15.78 ms a picture (15.79).

Not in step 1: `VIDEO_NEED_PICTURE` (it changes what callers see; with
step 2 or 3, when pictures are lent). Weaker: `video_frame_unref` on a
frame with no pool returns (a codec that can't count references), so a
zeroed frame no longer asserts "not from video_take_frame".

## 2026-10-20 (night, latest): the leading silence, and the silence at the seam

Nelson: does the seam's padding make an audible gap? Measured each source
at its own rate (44,100 Hz, ffmpeg's decode, mono mix):

- **Every source starts with exactly 1,984 zero samples (45.0 ms)**, and
  the sound comes up at about sample 2,112 (47.9 ms): AAC's usual encoder
  delay, 2,112 samples, with the window's 128 samples of lead-in before
  it. The same count on all 11 Vines, 2013 to 2017, so it's the encoder's,
  not the recordings'. The edit lists start at media time 0 and say
  nothing of it. So the "no priming problem" above is wrong: on every
  clip the sound is likely about 48 ms late against the picture, a
  constant on top of everything the sync does. Its own look (what the
  reference is: the file as it plays, or the sound as recorded).
- **So every loop already had a gap**: the sound stops (mid-sound on most:
  none ends in zeros) and 45 ms of zeros follow before it comes back. The
  seam's padding adds to that: 9 of 11 clips padded, 2.8 to 23.8 ms (2013:
  52 ms); 2014 and 2015-01-10 cut, 22.2 and 8.4 ms.
- **How loud each is where it stops** (the last 20 ms, against the whole
  clip, dBFS RMS): most stop near their usual level; 2015-11-17 (-6.1),
  2015-11-23 (-6.6), 2017-01-16.533p (-13.1, its last sample at 0.885 of
  full scale) stop loud. Listening is the test: five passes of
  2017-01-16.533p and the hard clip, before and after, rendered as WAVs
  for Nelson (32 kHz mono, before VADPCM).

## 2026-10-20 (night, later): the seam, built (branch `seam`)

DESIGN, "The seam". Nelson: fine to change the tool and the fork.

1. **Fork `audio-match-video`, 00b78ad:** videoconv64's
   `--audio-match-video`, off by default: the audio extracted after the
   video's encode, to exactly its length (aresample, apad, atrim), cut or
   padded with silence. Without the flag the outputs are the same bytes
   (checked on the hard clip: m1v, seek, wav64).
2. **ce53a16:** the length at the rate the stream plays at. The first try
   took the analysis's rate, 25.82 fps for 2013 (its average: a variable
   frame rate), while the MPEG-1 header says 25; the pipeline's check
   caught it (204,495 samples against 211,200). Now the rate comes from the
   MPEG-1 sequence header.
3. **c510c2f, 74b50e4: the media.** First re-encoded with the old tools:
   every output the manifest's hash, so this environment reproduces it
   (Ubuntu 24.04, ffmpeg 6.1.1-3ubuntu5, x86_64). With the flag only the
   `.wav64` files change; the pipeline's check: all 11 within a sample of
   frames x 32,000 / fps.

**In ares** (quick check): 2014 NTSC's frames held 3, 0 (baseline 5), and
every pass's last frame held 2 like the rest; the hard clip's f93 held 2
at its seam, NTSC and PAL, no skips on PAL (baseline 1); smoke PASS.

**Not what the story said:** passes don't all start at +1.1 ms. 2014's
start +1.2, +2.2, +3.3 ... +9.6 ms: about 1.1 ms more a pass. The console
plays the audio at 31,995 Hz (the A/V log: "AI buffers ... at 31995 Hz")
and NTSC refreshes at 59.826 Hz, so a loop of 181,333 samples is 5.66755
s, 339.07 vblanks; the drift that runs through a pass goes on through the
wrap. The seam's jump (5 to 6 ms a pass before) is what's gone.

**Verify full** (498 s): the host tests, two-decoders, rewind (both) and
sync PASS; six FAILs, each against the old baselines and each what the
seam changes (padded runs the same):
- skips: 2013 PAL 10 to 0; the hard clip (and hash) NTSC 3 to 0, PAL 4 to 0.
- frames held 1: 2013 PAL 10 to 4; hard NTSC 13 to 5; hard PAL 317 to 315.
- 2014 NTSC frames held 3: 5 to 0.
- av median: 2013 PAL +11.2 to +10.2 ms; hard NTSC +8.2 to +8.6 ms.
- the stream test PASSES (every byte as FatFs reads it); its counts move
  because the `.wav64` files' sizes moved (2013's: 107,611 to 108,300
  bytes).

2013 on PAL, the variable-rate clip: 165 frames at 25 fps, 6.6 s; its
passes start alternately about +1 and +11 ms (+1.1, +10.9, +0.8, +10.6 ...
+19.8, +9.6), all within the sync rule's one vblank (20 ms on PAL). A pass
is about 329.5 PAL vblanks (6.6 s at 31,995 Hz over 49.92 Hz), so half a
vblank goes each pass: one frame held 1 every other pass (4 in 10 passes,
one of them a pass's last frame) where there were 10 skips and 10 held 1.


## 2026-10-20 (night): the seam measured: where each clip's audio and video lengths differ

Nelson: how to decide what, and how much, to trim or pad? Measured on
every clip first (`ffprobe`, the encoded files' headers, and the sources'
edit lists read box by box):

| clip | video | audio - video, our files | in the source's edit lists |
|---|---|---|---|
| 2016-05-01 (hard) | 94 @ 30 | -21.9 ms | -25.0 ms |
| 2014-05-11 | 170 @ 30 | +22.2 ms | 0 |
| 2015-01-10 | 153 @ 30 | +8.4 ms | 0 |
| 2015-11-09 | 110 @ 30 | -21.2 ms | -25.0 ms |
| 2015-11-23 | 181 @ 30 | -19.3 ms | -28.3 ms |
| 2016-02-03 | 169 @ 30 | -14.1 ms | -26.7 ms |
| 2017-01-16 (53E) | 161 @ 30 | -2.9 ms | -21.7 ms |
| 2013-06-21 | 165 @ 25 | about -52 ms | variable frame rate |

(the other three 30 fps clips alike: -15 to -24 ms in our files.)

**No priming problem.** Every clip's audio edit list starts at media time
0 (nothing to skip), and ffmpeg's decode starts exactly at the stream's
first sample (it matches an edit-list-ignoring decode at offset 0, exact
to the sample). So no clip's sound is late; sample 0 is frame 0's. (Wrong: see
"the leading silence", later the same night. The edit lists don't skip
anything, but they don't say the encoder's delay either.)

**The extra is all at the end.** The edit lists say how long each audio
plays (2014: 249,900 samples, 5.666667 s, exactly its 170 frames; the hard
clip: 137,077, 3.108322 s, 25 ms short of its 94 frames). ffmpeg trims
only whole AAC frames of the end, so its output runs 139 to 980 samples
(3 to 22 ms) past the edit's end: 2014's +22.2 ms is that, all of it.
`audioconv64` keeps the length (48 kHz to 32 kHz, to the sample).

**So the rule falls out of the files:** the audio plays as its edit list
says, and the loop is the video's (the frames: frames / fps): cut what
runs past the video's end, and what's missing before it is silence (the
authored audio ends up to about 28 ms before the picture does). One place
does it: the audio's extraction, to exactly the video's length.

**2013 is different.** Its source has a variable frame rate (mostly 33.3
ms frames, some 66.7, 100, 133 ms; 25.8 fps on average); ours is 165
frames at 25 fps, 6.6 s against the source's 6.507 s. Nelson: there are a
bunch of Vines like it. Its own look.

## 2026-10-20 (evening, latest): the start chosen, and the loop's shape (branch `start-phase`)

DESIGN, "Choosing the start, then the loop's shape". Talked through first
(Nelson: what the phase is, where `mixer_add_event` belongs, whether this
brings the speaker and the renderer together; then the loop's shape, his:
the world, then the outputs, then work for later). In commits:

1. **4931e96, the start, chosen.** The sync answers how long the mixer
   should wait before the first sample, so it's heard 1 ms before frame
   0's vblank (`vine_sync_start_wait`); `update_speaker` asks with the
   latencies read right then, and the speaker starts the channel on that
   sample (`mixer_add_event`). Simpler than the story's first draft (the
   Vine keeping a moment): worked out where it's used, nothing goes stale.
   The sync test: the arithmetic in 7,548 cases each for NTSC, PAL and 60
   Hz, 0 wrong; in the simulation, frame 0 1.00 ms after its audio, and
   the hard clip's first pass on NTSC holds no frame 1 vblank (at the
   worst phase, one: the story's estimate, confirmed).
2. **ba25818, the loop's shape.** The world (the facts, `vine_advance`,
   the caller's answer, which can restart before anything shows it), the
   outputs (the frame, then the speaker and the mixing), spare time once a
   turn (Nelson's flag, `ran_spare_time`, renamed from `spared` in review). The video before the audio, unlike the
   story's first drawing: the draw stays right after its facts.

**Measured** (quick checks): every pass 0 starts with frame 0 +1.1 to +1.2
ms after its audio, hard clip NTSC and PAL, 2014, rewind and each of its
restarts, the padded builds (before: +6.4 to +19.2 by luck). Frame 0 drawn
when it was (hard NTSC 257.9 ms, 2014 242.5). Rewind NTSC holds no frame 1
vblank (3 before); 2014 NTSC 5 frames held 3 (7 before). The heard
clock's self-check 0 steps off. Later passes start where each seam puts
them (hard clip pass 1 +16.1 ms): the seam is its own story.

The loop's shape changed no verdict. The frame log's "ready" is 1 to 2 ms
later: it's stamped where the speaker follows the Vine, now after the next
turn's world, and a probe puts that turn's `vine_advance` at 2.25 ms (its
first frame taken from the decoder), which used to come after the stamp.
(Why the first take costs 2.25 ms, against about 0.5 ms a frame after, is
not looked into.)

**Verify full** (5e96b15, 416 s): 5 FAIL, each at every layout alike, all
of the start's doing: rewind NTSC holds no frame 1 vblank (3); 2014 NTSC 5
frames held 3 (7); the hard clip PAL 316 frames held 1 (319, PAL's 2,2,1)
and rewind PAL 76 (78); the sync-test ROM's 4 new lines. Every other run
PASS, the frame hash the same, two decoders and the stream test too.

**New baselines** (Nelson, 18:54), full then smoke; then verify full
against them: **PASS in 280 s**, every run, the frame hash the same (942
frames, 2fe70bd0).

**The seams, seen while checking:** later passes start where each seam
puts them, and on 2013 PAL that's frame 0 up to about 31 ms after its
audio, more than a vblank. Main does the same (its passes +8.5, +30.3,
+31.9, +13.6 ... +23.8 ms; this branch +1.1, +22.8 ... +31.3, +13.0 ...
+16.4): the seam, in its own phase. Its own story.

## 2026-10-20 (evening, later): async opens, built (branch `async-opens`)

DESIGN, "Async opens: the story", rewritten with Nelson before building:
something sits between streams and transfers, shaped like file I/O (the I/O
story's "reads", named before we knew their shape), so the stream needn't
know the walker. In commits, each checked on its own:

1. **e2404ea, the walker's volume mounts at boot** (`fat32_mount_start`).
   Ready about 1 ms earlier: the boot sector's read moved to boot.
2. **c3ad724, `card_file.c`, changing nothing.** A find and a read, each
   living like a transfer; the stream reads through them, its open still
   waiting for its find. The stream test's 29 facts the same as step 1's,
   the card's trace included. `make card-file-test-host` in tier 0, five
   mutations of `card_file.c` each caught.
3. **58b9c3a, the open stops waiting for its find.** `hi_stream_found`;
   size, read and seek wait for the find (counted in `blocking=`); the Vine
   asks `hi_stream_found` first.
4. **2500ff8, step 5** (e2ed6da, brought over), and **a23349a**, its test's
   fake card taking time between stages.
5. Not done: **the prefetch size.** The player's numbers don't ask for it.

**The open, measured** (a temporary probe, the hard clip, main 94ede3c
against step 3; NTSC and PAL alike):

| | main | branch |
|---|---|---|
| `vine_open` | 9.7 ms | 0.39 ms |
| longest turn, open to playing | 9.7 ms (the open's own) | 5.4 ms (a decode step, open state) |

Main's next-longest turn is 5.3 ms, the same decode step: the open's block
is gone, and what's left is the decoder's. Ready the same (101.4 ms).
(Not looked into: what 0.39 ms of `vine_open` is.)

**A correction to 58b9c3a's message.** It says frame 0 is a vblank later
because the first sample lands in the next audio buffer. Both wrong: frame
0 is *drawn* a vblank later (257.9 ms against 241.2) but *appears* at the
same vblank as on main; what moved is the audio, heard about 10 ms sooner
(the start's audio latency 143.7 ms against 153.6). So the hard clip NTSC
starts at a new phase: at the start frame 0 appears 16.3 ms after its
audio (main 6.4); steadily, the A/V median is +4.8 ms (baseline +9.9), no
skips (baseline 2), 3 frames held 1 vblank. PAL and 2014 NTSC pass.

**Step 5, again, with the finds async.** The quick check's verdicts the
same as step 3's; ready about 1 ms earlier (100.5 ms), 2014's frame 0 0.8
ms earlier. This morning it cost 11 ms of pre-roll; that was the blocking
opens. The stream test reads the card more, as this morning (3,231 reads
against 2,253, the same bytes): its random pass seeks all the time, and a
prefetch already on the card is discarded. Its sequential reads stopped
blocking (1 each, the find, against 208, 39, 61).

**Verify full** (1a611a7, 362 s): 3 FAIL, the ones expected, every other
run PASS (the hard clip's 10 passes NTSC and PAL, 2013 PAL, 2014 NTSC, two
decoders, rewind PAL, the sync test), the frame hash the same:

- the stream test: its streams' counts (the sequential reads' blocking 207
  to 1, the random ones' about the same) and the card's totals (above);
- rewind NTSC, at every layout: the new start phase (no skips against 2, 3
  frames held 1, the A/V median +4.4 against +9.3);
- the frame-hash run, at every layout: shown late 2:0 against 2:1, the one
  late frame of the last baselines gone.

**New baselines** (Nelson, 17:19), full then smoke; then verify full
against them: **PASS in 302 s**, every run, no layout label, the frame hash
the same (942 frames, 2fe70bd0). What moved, besides the above: skips and
held-1 counts by one or two at the seams, A/V medians by tenths (the hard
clip 2x NTSC +9.9 to +4.8, rewind NTSC +9.3 to +4.4, 2013 PAL +11.1 to
+9.7).

## 2026-10-20 (evening): the walker, built (branch `walker`)

DESIGN, "The walker: the story". FAT32 only, complaining about anything
else (Nelson). In commits:

1. **ab4f4f1, the walker and its host test.** `src/fat/fat32.c`: a find
   asks for one sector at a time and is stepped with it. `make
   fat32-test-host`, in tier 0 (about 1.5 s): FatFs built for the host is
   the oracle; on 7 generated card images every file is mapped by both
   and must agree on every extent; missing, deleted and stale-long-name
   paths must be missing; other cases must find the same files; 6 refused
   cards must each say why (blank, exFAT, FAT16 alone and in an MBR, GPT,
   4096-byte sectors). The test fails if the images stop covering a file
   in 32 pieces, one in more (refused), or a refused card.
2. **8d62cf4, extents.** The walker's runs are the stream's extents: the
   stream's "run" is its cache.
3. **75a41d7, the switch.** `map_file` asks the walker through
   `card_disk_find`, blocking: a transfer with key 0 and its wait per
   sector, as FatFs's reads. The card comes up on whichever read is first.

**Does the test bite?** The walker broken 13 ways on purpose; the test
caught 12. The survivor drops the check for deleted entries, whose names
the long-name checksum already refuses. The first images didn't fragment
at all ("up to 1 piece a file"): mtools allocates after its last file
(FSInfo's free hint), as `make-stream-test-image.sh` already knew. With the
hint pointed back at the start, files land in 6, 11, 32 and 33 pieces.

**The open, measured** (a temporary probe, FatFs then the walker, the
smoke ROMs and the stream test):

| file | FatFs | walker |
|---|---|---|
| hard clip `.m1v` (first find: mounts) | 6.0 ms, 9 reads | 5.3 ms, 8 reads |
| hard clip `.wav64` | 5.0 ms, 8 reads | 4.8 ms, 8 reads |
| `frag.bin` (4 pieces, stream test) | 5.5 ms, 9 reads | 5.3 ms, 9 reads |

A read costs about 0.6 ms on the fake card, so the time is the reads, and
the walker reads what FatFs did: the boot sector (FatFs also FSInfo), the
root folder's sectors up to the name, one FAT sector. The hard clip is the
9th of 11 clips (11 entries each: long names), so its video is 6 folder
sectors in, its audio 7; the audio's find walks the folder from its start
again, as FatFs's did. Quick check: smoke PASS, 2014 NTSC PASS, ready 0.1
to 0.9 ms earlier, frame 0 the same.

So blocking, the walker is about as fast as FatFs. What it buys is the
shape: the open can be driven by transfers that come back. And nothing in
the product reads through FatFs now (it's only mounted); the stream test's
reference bytes still do, so every byte through the walker's extents is
checked against FatFs's (STREAM TEST PASSED).

**Verify full** (75a41d7, 332 s): every run PASS but the stream test,
whose card-wide totals moved by one read: `reads=2252 → 2253`, one more
single-sector read and DMA, so a new card trace. Its other 26 facts, every
stream's own transfers and trace, are the same, and STREAM TEST PASSED.
The extra read is the walker's mount (the boot sector): the test's
reference reads mount FatFs too, so both read it (the probe: the maps read
78 sectors with FatFs, 79 with the walker). In the player, nothing else
reads through FatFs, so only the walker mounts. Waiting for Nelson's OK to
record the stream test's new baseline.

**The card comes up at boot** (Nelson, 15:42; 85c45f1): `card_disk_mount`
brings it up, `boot` asserts it did (it's sealed in the cart). Quick check:
ready about 1 ms earlier; the hard clip PAL's A/V median +9.0 against
+11.2, with both paddings too. Not a regression: the steady offsets span
the same [0, 20] ms (min +0.0, p95 +19.4, max +20.0 in both); the clip
starts at another phase against the audio's buffers (pass 0's f0 offset
+18.9 against +17.4), and the median of that spread wraps. The probe's
runs showed the same +9.0.

**New baselines** (Nelson, 15:42), recorded after the card-at-boot change,
full then smoke; then verify full against them: **PASS in 341 s**. What
moved: the stream test's card totals (one more read, above); A/V medians
and p95s by tenths, the hard clip PAL's median +11.2 to +9.0 (the wrap
above); the hard clip NTSC's 10 passes, skips 3 to 4 and held-1 13 to 11
(at the seams: f93 let go at 3 of 9, held 1 vblank at 6), and in the
frame-hash run one frame that appeared a vblank after it was shown (2:1;
where, not found yet); decode ms per picture by hundredths. The frame
hash is the same (942 frames, 2fe70bd0).

**Open:** a Vine's second find re-reads the folder (DESIGN, the walker:
talked through, waiting for async opens).

## 2026-10-20 (afternoon): a Vine's life, built (branch `vine-states`)

DESIGN, "A Vine's life". In commits, each checked on its own:

1. **879d241, the states and the warm knob.** `vine_open` opens the two
   streams; `vine_work` opens the codecs once both have
   `VINE_*_WARM_BYTES` (4096) cached from the start. `blocking=0` for both
   streams in every run since: the codecs' header reads find their bytes.
2. **0c5a472, the Vine manages itself** (Nelson: Vines self-manage as far
   as possible; the main loop stays simple, no state machine in it). Its
   active mark (`vine_set_active`), `vine_restart`, and `vine_work` moving
   it warming, open, playing; `vine_advance` says no frame is due while it
   isn't playing, so the loop's turn is the same in every state.
3. **42ba5b3, the renderer opens once** before the loop, for what every
   Vine is (`media.h`: 224x224, BT.601 TV), asserting on a frame that
   isn't (Nelson); the A/V log starts watching before the loop and gets the
   clip's numbers when its audio starts. `follow` became `update_speaker`
   (Nelson: the name confused).
4. **f3bde3a, the measurement.** The frame log's clock for a clip's open
   starts after the renderer's setup (below).
5. **82f8c2c, spare time: the I/O's step, then the Vine's** (Nelson: so a
   read that lands is there for the Vine; and the card gets its next job
   before the decode). Neutral in the quick check.

**Where the pre-roll's 3.5 ms went** (a temporary probe in both versions,
rewind NTSC): the Vine's open 10.99 / 11.04 ms, from the open's end to ready
91.14 / 91.58 ms, open plus loop 102.1 / 102.6 ms, frame 0 drawn 244.2 /
244.2 ms, for the first version and the self-managing one. The "ready" mark
had moved by the renderer's open and the A/V log's start (~3 ms), which
came before `vine_open` but after the frame log's clock. The loop's own turn
costs almost nothing (282 spare-time turns against 514, longer each).
Main's "ready" (106.6 ms) included the renderer's open too.

**The reds: the loop seam, at a new start phase.** The clip starts at a
different moment against the vblanks (frame 0 a vblank earlier on the hard
clip NTSC, a vblank later on 2014), so every seam lands at another phase:

- 2014: its 9 long holds are all f169, the last frame of each pass (its
  audio is 22.2 ms longer than its video): main 5 held 3 and 4 held 4, now
  7 and 2 (29 vblanks held in all, against 31).
- The hard clip, two passes: its 2 skips are both f93, its last picture,
  at both seams (its audio is 21.9 ms shorter): main held it 1 vblank.
- Near-ties and the A/V median, as at every change of phase.

Away from the seams no frame is late. The fix for the seam itself is in
DESIGN (trim the audio's loop to the video's length).

**The quick check** for iterating (Nelson: smoke while iterating, full
before merging): verify smoke plus the 2014 clip NTSC, about 90 s.

**New baselines** (Nelson, 14:23): recorded after step 5, full and smoke
(1e5027d). Then verify full against them: **PASS in 336 s**, every run, no
layout label, the frame hash the same.

## 2026-10-20 (afternoon): I/O step 5 tried, not merged; a Vine's life next

Branch `io-rounds`: a67a915 (the stream test's waits after a cancel become
`while (!io_poll()) {}`, which holds either way; it passes in ares, and is
on `vine-life` too), e2ed6da (`io_poll` goes round until nothing changes;
host tests pass).

**Verify full on e2ed6da: FAIL (2) in 415 s.**

| | main | step 5 |
|---|---|---|
| pre-roll ready, hard NTSC / rewind NTSC | 106.6 ms | 117.8 ms |
| pre-roll ready, 2014 NTSC / 2013 PAL | 90.4 / 99.8 | 93.9 / 100.9 |
| frame 0, PAL hard / rewind | 253.9 ms | 273.9 ms (a vblank later) |
| 2014 NTSC frames held 3 | 5 | 7 (both paddings too: not layout) |
| stream test: card reads / copies | 2252 / 2243 | 3224 / 2368, the same bytes copied |
| stream test, sequential: transfers / blocking | 207 / 207 | 283 / 1 |
| playback hard NTSC: card reads = copies | | 940 = 940 |

Read from the code (`hi_stream.c`): a waiting read is re-keyed
(`update_read`, `io_set_key`) but never resized; it's canceled by a seek
(`move_reader`), by a blocked reader (`hurry_read` replaces a waiting
prefetch with a key-0 read of what it needs), or by close. Prefetches are
one unit (`PREFETCH_UNITS 1`, chosen 10-16 while the loader was
synchronous). With rounds a prefetch is on the card at once, so a blocked
reader can't replace it (two card reads where there was one), a seek finds
it on the card (its read thrown away), and the video stream's prefetches run
back to back through the audio stream's FatFs reads (the likely cause of the
pre-roll's 11 ms; not proven).

Nelson: one thing per call isn't something to design around; the stream
test isn't the proxy, the system is; pieces that only work together go in
together. Decided: step only between coherent points. The Vine's life
first (DESIGN), then the walker, then async opens, going round and the
prefetch size, judged together on the player against criteria written
first. Warming a stream: a knob per stream, tuned until the codecs' opens
make no blocking read (Nelson).

Also (Nelson, step 5's review): if the I/O layer ever has a wait, it waits
for one transfer (`io_wait(t)`), added when a second waiter for "this
transfer" appears. Paused.

## 2026-10-20 (midday): I/O step 4, FatFs's reads become transfers (branch `fatfs-transfers`)

DESIGN, "Step 1, and what follows", item 4. FatFs's disk read submits each
chunk with key 0 and polls until it's in; its status answers ready once
initialized, with no card command; the stream's open no longer waits for an
idle card; `io_move_admitted` goes (the stream test watches a canceled read
end with `io_poll`, which does one thing per call).

- **Which reads FatFs makes** (a probe, not committed): in the stream and
  rewind tests, one sector into its window, always unaligned (`win` sits 84
  bytes into `FATFS`, which is malloc'd), and the stream test's reference
  reads, 64 sectors into aligned memory. Several sectors into unaligned
  memory: never. Both cases make the same card reads as before.
- **Verify full** (7c91ce1): PASS (1 layout) in 378 s. stream-test PASS, so
  the card's trace is the same; the frame hash the same; rewind-pal LAYOUT
  (2 skips; `HI_PAD_BSS=4096` passes, `HI_PAD_TEXT=4096` fails on A/V
  median +11.3); 2014 NTSC passes outright now (its late frame moved with
  layout).
- **The move** (c5172d5, `src/sd/sdhi.c` to `src/io/card_disk.c`): not the
  same bytes as BASE, because the link goes folder by folder (core, stream,
  io, sd, logging), so the object lands elsewhere in the ROM. Checked
  instead object by object, built with `__LINE__` and `__FILE__`
  neutralized: 26 objects, 447 allocated sections, all identical. Only
  their order differs.
- **The rename** (6e05bb1): `card_disk_mount`, `card_disk_volume`,
  `CARD_DISK_PREFIX` (`card:/`), Nelson's pick; `sdhi` was a placeholder
  from the first version. Verify full on it: PASS (1 layout) in 375 s,
  stream-test PASS, rewind-pal LAYOUT (2 skips; both paddings pass).

## 2026-10-20 (morning): verify labels what moves with layout (branch `verify-layout`)

Nelson: make verify trustworthy, a failure should mean something's wrong;
keep the measurement to a minimum, and know what the check costs. DESIGN,
"A failure that moves with layout is labeled, not counted", has the rule.

**Verify full: PASS (2 layout) in 442 s** (the machine faster than last
night's 621 s: two-decoders 342 s beside another ares, under its new 900):

- `playback-2014-ntsc` LAYOUT: one frame shown 2 vblanks late (2:1,
  baseline 2:0); with `HI_PAD_TEXT=4096` PASS, with `HI_PAD_BSS=4096` PASS.
- `rewind-pal` LAYOUT: 2 skips (baseline 0); with the code moved still 2,
  with bss moved 1 (within tolerance): PASS. So the PAL skips move with
  layout, through bss or the heap, not the code.
- Everything else PASS; the frame hash the same.
- The layout checks: 4 padded runs, 87 s.

A padded build's emux lines read nothing without ares's homebrew mode
(verify doesn't turn it on); the facts don't use them.

## 2026-10-20 (overnight, 3:20 to 3:50): the three homes, swept

Nelson (3:19): merge, then run the sweeps overnight. Main 62c56dd (fork
d27a5d47d), with the layout tools from `layout-rewind` applied uncommitted
and removed after (the tree clean). The rewind ROM, NTSC, 64 placements
per sweep (0 to 8064 by 128); both sweeps took 29 minutes.

| sweep | pre-roll | slow (>= 108.5 ms) | play D-misses (median, max) | writebacks (median) | held 3+ |
|---|---|---|---|---|---|
| bss, last night: prototype + small data placed | 106.1 to 109.7 ms | 2 (2304, 4992) | 1.05 M, 3.24 M | 333 k | 0 |
| bss, main now | 105.9 to 109.5 | 2 (2304, 4992) | 0.87 M, 3.07 M | 293 k | 0 |
| text, main now | 106.4 to 106.9 | 0 | 0.70 M, 1.39 M | 229 k | 0 |

- The block, with the buffer living in it, does as well as the
  prototype's swap, a little better: the same pre-roll spread, fewer
  misses and writebacks.
- The same two slow bss placements as last night, by the same amounts:
  the third mechanism (not the data cache, not the keys; NOTES on
  `layout-rewind`), untouched by this.
- The text sweep moves the code, the rodata (the decoder's tables) and
  the data; the block, the small data, bss, the heap and the stack keep
  their slots (the padded ELFs: `.sdata` and `.bss` at the same addresses
  at paddings 0, 128 and 4096, the small data's fixed start doing it). The
  pre-roll stays within 0.5 ms over all 64, and every frame is on time.
  (Corrected the morning after: the first version said bss moves too.)
- **The tables.** `qtable0`'s slots per text padding (8 slots per 128
  bytes; the other tables move with it). With `qtable0` on the stack's hot
  slots (12 placements): play D-misses median 0.97 M, writebacks 366 k. On
  the block's slots (9): 0.68 M, 233 k. Elsewhere (43): 0.65 M, 218 k. So
  the tables cost when they meet the stack, not the block, and only in the
  play's misses: the pre-roll and the holds don't move.
- The bss sweep's big play spikes (2560: 2.80 M misses, 1.96 M
  writebacks; 6784: 3.07 M, 2.24 M; six more over 2 M) are something else
  in the bss or the heap meeting a hot line (bss padding doesn't move the
  tables or the code). Not traced. Every frame on time in those too.

## 2026-10-20 (~3:00): three homes in the data cache, built (branch `decoder-block`)

Nelson (2:46): write the fix that was agreed, build it, check the frame
hash, run the full verify, so the morning starts fresh. DESIGN D has the
design. Fork `decoder-block` (9aa84977e n64.ld, d27a5d47d mpeg1 and
pl_mpeg), from main's fork (dc67791); hi-player `decoder-block` from main
(91c55af).

**Why** (the traces on branch `layout-rewind`, NOTES there, 2026-10-20
from midnight to 2:30; with the 10-19 layout hunt here): the decoder's two
structs, left to the heap, landed on the same cache slots as the stack's
hot frames (slots 398 to 472) or as libdragon's small data (the RSP
queue's cursor against `bit_index`, the 10-19 culprit); the small data,
left to the layout, met the stack too. Measured over 64 placements of the
rewind ROM, the prototype (decoder aligned, plus the bit reader swapped
onto the stack during a slice) and then the small data placed took the
slow pre-rolls from 5 to 2 and the play's data-cache writebacks from
669 k to 333 k (median). The swap is gone here: the buffer struct lives in
the block, next to the decoder, for its whole life.

**Built:** `mpeg1_decoder_t { plm_video_t video; plm_buffer_t buffer; }`,
904 bytes, from `memalign(8192, ...)`: slots 0 to 56. pl_mpeg's new init
and deinit functions build both structs in it; create and destroy are now
allocate + init and deinit + free. A static assert keeps the block under
2048 bytes. The small data starts 2048 bytes into the 8 KB period. The
file path (`video_open` on a filename) builds the same way; hi-player only
opens readers, so that path is compiled, not run.

**Verify full** (621 s; every run 15 to 30% slower in real time than the
last verify, the machine's load): FAIL (3).

| run | result |
|---|---|
| frame hash | 942 frames, `2fe70bd0`: the same |
| rewind NTSC | PASS, A/V median +5.0 ms (baseline +4.5; main +12.8, FAIL); pre-roll ready 106.5 ms (main 112.5) |
| rewind PAL | FAIL, skips 2 (baseline 0). Also seen with the same n64.ld line on `layout-rewind` (main has 1). Not shown to move with layout |
| playback 2014 NTSC | FAIL, one frame shown 2 vblanks late (2:1, baseline 2:0): the clip's known layout miss (10-19, came and went with data paddings alone) |
| two-decoders | FAIL, timed out at 600 s before its last timing case. Every check it reached passed; decode ms per picture 17.99 / 15.74 / 18.60 against the baseline's 17.99 / 15.78 / 18.66 (emulated time). It took 523 s last verify. Rerun alone (the same ROM, a 1200 s limit, 382 s): PASS, every check, and the last case 17.32 ms against 17.35 |
| everything else | PASS |

**The tables, where they are in this build** (`hicart-rewind.elf`, slots
of 512): `qtables1` 398 to 429, `qtable0` 434 to 449, on the stack's hot
frames; `PLM_VIDEO_MACROBLOCK_TYPE*`, `..._ADDRESS_INCREMENT` and
`PLM_VIDEO_ZIG_ZAG` 13 to 48, in the block; the DCT size and motion tables
467 to 493. About 2.6 KB in one run (`0x800778e0` to `0x80078308`), in
rodata. They move with code, not with data or bss paddings. Nelson, after
the build: the tables are the other source of these evictions; evaluate
them. Claude said they're the natural fourth home, with room between the
small data and the stack. Corrected after measuring: the small data takes
slots 128 to 273 in this build (sdata 1208 bytes, sbss 1120), so the gap
up to the stack's hot frames (from about 398) is about 2 KB: the whole run
doesn't fit there. The AC loop's own tables (`qtable0`, `qtables1`,
`qtables2`, `qtables34`, `tbl` in `plm_video_decode_block`: about 830
bytes, the ones read per coefficient) do. Not built; to decide fresh.

**By Nelson's rule** (the frame hash, and verify passes or fails only on
layout): the hash is the same; two-decoders was the time limit; the 2014
miss is that clip's known layout miss; rewind PAL's 2 skips are the one
judgment call (seen with this linker line before, not shown to be layout).

## 2026-10-20 (~2:30): the small data placed; what's left isn't the cache

Fork `decode-placement` 223538945: n64.ld starts the small data (sdata,
then sbss: every small global, libdragon's RSP queue cursor among them)
2048 bytes into the 8 KB period, slots 128 and up. hi-player
`layout-rewind`: HI_PAD_BSS (with the small data fixed, HI_PAD_DATA moves
nothing after it), HI_PAD_TRACE_PREROLL (the trace covers the first
pre-roll alone).

64 .bss paddings (0 to 8064 by 128), rewind NTSC:

| | pre-roll | slow (>= 108.5 ms) | play D-misses (median, max) | writebacks (median) |
|---|---|---|---|---|
| before (data sweep) | 106.1 to 114.5 ms | 5 | 1.61 M, 4.63 M | 669 k |
| decoder placement | 106.1 to 109.7 | 3 | 1.34 M, 5.95 M | 405 k |
| + small data placed | 106.1 to 109.7 | 2 (2304, 4992) | 1.05 M, 3.24 M | 333 k |
| same, keys back to runway (branch `keys-runway-exp`) | 106.0 to 109.6 | 2 (2304, 4992) | 0.99 M, 3.25 M | 303 k |

- The two slow left are not the data cache: traced over the pre-roll
  alone, bss 2304 (109.7 ms) misses 28 k, its fast neighbor bss 2432
  (106.4) 43 k; instruction misses the same; the slow one's pre-roll is
  306 k cycles longer. And not the keys: the runway sweep has the same two.
  A third mechanism, placement-dependent; unknown.
- In the fast neighbor, libdragon's RSP queue contexts (`rspq_ctx`,
  `lowpri`, `highpri`: .bss objects, not small data) fight each other:
  675 k evictions over the play, nearly all clean.
- The plain build: rewind NTSC 106.5 ms PASS; rewind PAL FAIL on skips
  (2 against a baseline of 0; main has 1).
- Nelson, reading the fork: the bit reader's heap/stack swap makes the code
  harder to understand and debug. Agreed; the clear version is a fixed
  home for it in the decoder's aligned block (no swap), and maybe it's not
  needed at all with the small data placed.

**Nelson (2:13): we're in a tar pit of profiling.** Each change means
another long run; step 3 has been blocked on it. Claude agreed it led
there, and proposed: playback is fine in every layout seen (all frames on
time, A/V within a few ms), so the pre-roll's 3 to 8 ms shouldn't gate
anything; step 3's one red mark is the rewind A/V median, which picks a
side of a spread that always covers one vblank (0 to 17 ms), so verify
could measure "steady A/V within one vblank" (the done criterion) instead,
Nelson's call; the placement work becomes its own track, judged fresh,
with small sweeps.

## 2026-10-20 (later, ~1:30): a prototype fix, measured over all 8 KB

Nelson: build the fix tonight so tomorrow isn't blocked; he reviews it
after. Fork branch `decode-placement` (23c083bec), hi-player
`layout-rewind` (1b4c5c4). Nelson, on how: the cache is direct-mapped, so
the problem isn't too much data, it's placement by luck; the fix places
things on purpose.

**The instructions missing most** (the slow aligned build D, by pc):
`plm_buffer_has` loading `length` and `bit_index` (400 k, 308 k); the AC
loop's table loads (`qtable0`, 279 k); a ping-pong in the polling loop,
`plm_video_poll` and `plm_video_out_full` reading two `plm_video_t`
fields while `vine_work` and `vine_advance` save and restore registers on
the stack (196 k each, the same count); prologues and epilogues in
decode_block and showbits. The stack's hot lines: 0x3ff8e0 to 0x3ffd80
(slots 398 to 472 of 512), four of them taking 74% of its evictions.

**The prototype**, two changes in pl_mpeg.h:

- `plm_video_t` allocated aligned to 8 KB: always slots 0 to 52, while the
  stack's hot frames, under the top of RAM, take the last slots.
- The bit reader copied onto the stack while a slice decodes (in
  `plm_video_poll`), and back: within a few hundred bytes of the frames
  that read it, so it can't share a slot with them.

**Measured** (the rewind ROM, NTSC; 64 data paddings, 0 to 8064 by 128,
code held at HI_PAD_TEXT=16000, i.e. as the plain build):

| | pre-roll | slow (>= 108.5 ms) | play D-misses (median, max) | writebacks (median) |
|---|---|---|---|---|
| before | 106.1 to 114.5 ms | 5 of 64 | 1.61 M, 4.63 M | 669 k |
| prototype | 106.1 to 109.7 ms | 3 of 64 | 1.34 M, 5.95 M | 405 k |

- The decoded pictures are the same: 942 frames, 2fe70bd0.
- The plain step-3 rewind build: 107.7 ms, both rewind runs pass.
- Even at the placements that miss most, playback is fine (A/V median
  +4.5 to +4.9 ms, every frame on time): it's the pre-roll that's
  sensitive.

**Not a fix yet, by Nelson's rule** (the spread must collapse). Traced,
the slowest left (data 8064: 109.7 ms) has the stack fighting libdragon's
own hot variables, which move with our data: the RSP queue's
`rspq_cur_pointer` and `rspq_cur_sentinel` (written per command), `ovl_id`
and the defcalls, `rspq_syncpoints_genid` and friends, rdpq's trace
state, `__vi_cfg`, the profiler's counters, the kernel's accounting; and
the static tables still against the stack (qtable0, qtables1, 2). A fast
neighbor (data 4096) misses 0.93 M in the whole play, where builds before
the prototype missed 3.4 M and more: the decoder's structs are gone from
the top pairs.

**Open, for Nelson:** placing libdragon's hot variables too. The general
tool is a linker section (say `.hotdata`) placed on chosen slots, holding
the RSP queue's cursor and the other per-command and per-frame variables;
the decoder's tables could go into its aligned block (copied at open).
Then the hot set is: the decoder's block (slots 0 up), the hot section
(after it), and the stack (the last slots).

## 2026-10-20 (after midnight): the rewind pre-roll's 6 ms, found

Branch `layout-rewind` (tools: 76d1a67). Nelson, before his shower: "We
should start tracking it down now", and: how do we know a fix is a fix
and not the problem going latent? Agreed: judge by the spread over many
layouts, never one build (as the bit reader's fix was proven).

**Sweeps don't reach it.** The rewind ROM, padded, over 16 data paddings
(0 to 240) and 16 code paddings (0 to 480): every pre-roll 106.2 to 106.8
ms. The padding file itself moves our code by 384 bytes and our data by
528 (nm, against the plain build), and the sweeps never came back round to
where the plain build sits. Homebrew mode changes nothing (plain: 112.5 in
both; padded: 106.8 in both).

**Aligning like the plain build reproduces it.** The caches repeat every
16 KB (instructions) and 8 KB (data):

| build | text pad | data pad | code | data | pre-roll |
|---|---|---|---|---|---|
| A | 16000 | 0 | as plain | 144 B off | 106.9 ms |
| B | 16000 | 8048 | as plain | as plain | 114.5 |
| C | 7808 | 8048 | 8 KB off (I-cache) | as plain | 114.4 |

In B's pre-roll window: +10.4 k data-cache misses, +9.6 k writebacks,
+713 k cycles (7.6 ms), instruction-cache misses unchanged. The data
cache. A heap-recording build (HI_PAD_TRACE) with only its data aligned
like plain is fast (107.5); with both code and data aligned (text 6944,
data 7936) it's slow (110.1). So three things are involved: one that
never moves (the stack), one that moves with our data (the heap), one
that moves with the code (static tables).

**Named** (that last build, scripts/dcache-conflicts.py, over the play):

- stack <-> `plm_video_t` (848 B, plm_video_create_with_buffer): 608 k
  and 580 k evictions, most writing the stack's dirty line back;
- stack <-> `plm_buffer_t` (52 B, plm_buffer_create_with_capacity: the
  bit reader's bit_index, length, bytes): 442 k and 424 k;
- stack <-> the 108-byte block before it (mpeg1_open_reader) and the
  buffer: 350 k each way;
- `plm_video_t` <-> `qtable0.12` (static): 247 k and 218 k;
  `plm_buffer_t` <-> `tbl.11` (static): 45 k each way.
- Misses by function: plm_video_decode_block 1.11 M, plm_buffer_has 792 k,
  plm_video_decode_macroblock 277 k, plm_buffer_showbits 232 k.

So the decoder's hot state lives in three places the layout places
independently: its stack frame (top of RAM, fixed), its structs (heap,
moved by our data), its tables (moved by the code). In 8 KB of
direct-mapped cache, whether they share lines is luck. Step 3 didn't
cause it: it moved the code, and with it the heap, onto a bad alignment.

**Open, for the day:** the fix that removes the mechanism, not this
alignment. Ideas: the decoder's per-call state in locals (as the bit
reader's fix did for bit_index: plm_buffer_has is the second-worst);
the hot structs and tables kept together in one block under 8 KB, placed
away from the stack's hot lines. Proof: the aligned builds (B, C, D and
a sweep around them) all fast, and decode_block's misses down in all.

## 2026-10-20 (just after midnight): step 3, keys are "runs out at", held

Branch `runs-out-at` (4a894e1). Verify full: everything passes but two
rewind runs' A/V median: NTSC +12.8 ms (baseline +4.5), PAL +11.4 (+9.2).
Not merged; not chased tonight.

- Playback runs: every stream's reads the same as step 2's, the card's
  request set the same, the interleaving changed (expected: this step is
  meant to change near-tie choices).
- The rewind ROM alone pre-rolls ~6 ms later at its first open (NTSC
  112.5 ms against 106.7; PAL 112.4 against 106.4). The same clip in the
  playback ROMs pre-rolls as before or slightly sooner (hard NTSC 106.4
  against 106.6). In rewind NTSC the card's request order is identical to
  step 2's: the choices didn't change, the time did.
- Starting later moves the audio's phase against the vblanks. The steady
  A/V offsets spread across one vblank either way (p5 +0.4/+0.6, p95
  +16.5/+16.4, max +16.8 in both), and the median lands on the other side
  of that spread. Each pass's start is in fact ~2.6 ms closer to zero.
- Suspects: (1) cost per read: runs_out_at runs at every reader move,
  with get_ticks() (interrupts off) and a 64-bit division by a rate
  where TICKS_PER_SECOND is a runtime value (`__boot_consoletype ? ...`);
  the rewind runs' video try_read misses fell (212 against 356), which
  fits each spin costing more, but the playback ROMs didn't slow. (2) The
  rewind ROM's layout. A cheap test for (1): work out ticks per byte at
  open, so a key costs a multiply and get_ticks(); if the rewind pre-roll
  comes back to ~106.7 ms, it was (1).

**Then (Nelson in the shower, Claude by hand; none of it committed):** it's
(2), layout. The rewind runs only, built from the working tree:

| build | pre-roll ready | NTSC median | verify |
|---|---|---|---|
| step 3 (4a894e1) | 112.5 ms | +12.8 | FAIL |
| ticks per byte worked out at open (a multiply) | 111.2 | +12.6 | FAIL |
| no clock read at all (key = runway in ticks) | 107.7 | +4.5 | PASS |
| the multiply, plus three counters (no behavior change) | 106.6 | +4.5 | PASS |

The last build reads the clock as often as step 3 and passes. Its
counters: over the whole NTSC run, 1679 reader moves reached update_read
(784 of them to the same offset), 90 re-keyed a waiting read, plus about
320 reads submitted: some 400 clock reads in ~4 s, far too few to cost
6 ms. So the rewind ROM's first pre-roll moves by ~6 ms with code
placement alone, and the steady A/V median, spread across one vblank, flips
side with it. Open: where in the pre-roll those 6 ms go (the opens? the
first decodes?): a lead like the D-cache hunt's, for a day with the
tools out.

## 2026-10-19 (late night): step 2, cancel waits for a copy

Branch `cancel-waits` (82cd917). `io_cancel` on a copy under way waits for
that one DMA and frees the slot; close is a cancel. Nelson: "Amazing. Yes,
please!"

**Verify full:** every fact passes but the stream test's card totals,
re-recorded: the same reads, 3 fewer copies (2246 to 2243), and so a
different request set. That's close's change: a read still on the card
when its stream closes is now discarded, not copied. The same in the hash
run (939 reads, 938 copies, against 939 and 939).

- Every stream's transfer trace is the same as step 1's in every run but
  two: hard NTSC, where the video stream did one more transfer (783
  against 782: one more unit, one more card read), most likely the run's
  end landing a moment later against the card (io.c and hi_stream.c
  moved code); and two-decoders, whose streams' split moved by one or two
  transfers each (its facts pass), as between main and step 1.
- `io:` lines: no cancel waited for a copy in any playback or rewind run;
  2 waited in two-decoders, 45 µs in all.

## 2026-10-19 (late night): step 1, the streams on the I/O layer

Branch `io-layer`, built in pieces Nelson watched from his laptop: `io.h`
alone; `io.c`; host tests; `io_move_admitted`; the streams. Nelson's moves
along the way: the canceled state (and new: submitted once, done and
canceled final), the I/O layer's fields grouped as `t->io`, reserving on
submit. Claude's: the admitted transfer's card read and copy in the I/O
layer's own slot (so cancel lets go of the owner at once), `io_poll` one
thing per call as today (going round is DESIGN step 5), compound literals
instead of a constructor, and `io_move_admitted` for open and close
(Nelson: fine as a temporary shim; it goes in steps 2 and 4).

**Host tests** (`make io-test-host`, verify tier 0): 12, on a fake card
that finishes when told. Two deliberate breaks (the tie rule; freeing the
slot after the callback instead of before) each failed the right test.

**Verify full** (6aef7de): everything passes but the stream test's case 4,
changed by design. The proof that step 1 chooses as today, beyond the
facts:

- Every stream's transfer trace (each stream's units, in order) is the
  same as main's in every playback and rewind run.
- The fake card's request set is the same everywhere. Its global trace
  (how audio and video interleave) differs in three runs (2014 NTSC, hard
  PAL, hash NTSC). That's timing, not choice: the old code's own global
  trace took 6 different values over 7 padded builds of identical code
  (the layout checks earlier tonight), with the set always the same.
- The stream test's traces are the same for read, random, try_read and
  both seeks.
- two-decoders: its two streams split one transfer differently (648/251
  against 647/252); its facts pass. Probably timing, as above; not proven.

**Re-recorded: `stream-test`, the three "back" lines** (and the card's
totals, up by exactly 3 × 16 reads). Case 4 is the reader going back past
what a read's reservation dropped: now a seek (the read canceled, the
run refilled from the start: 16 more transfers), where the old loader
dropped the arriving units and kept the start. DESIGN, "Reserved slots".

**Also seen:** two-decoders, one clip twice, 18.65 ms a picture (baseline
18.66): the 3 ms gap seen on `restart-readers` (21.2 to 21.8) is gone
with this layout. More evidence it was a cache collision between the two
decoders.

## 2026-10-19 (late night): the I/O story, reviewed before step 1

Talked through with Nelson before building the I/O layer; DESIGN's I/O
story now says it. Who moved what:

- **Folders** (merged, 8d7cfd0): `src/stream/` for streams, with
  `stream_reader` renamed `readers` (Nelson: the old name is awkward);
  `src/sd/` the device alone; `src/io/` arrives with step 1.
- **Streams, reads, transfers** (Nelson, correcting Claude's draft, which
  had reads waiting at the entrance): a read runs one or more transfers;
  the transfer waits at the entrance, with the read's key.
- **Keys are updated** at the moments the stream already handles (Nelson;
  the story had it: "the handle moves its key"). Claude saw that this makes
  step 1 exactly today's choice: runway in ms, given at those moments, is
  what today's loader computes fresh.
- **Reserved slots** (Nelson): valid, reserved, free. Replaces Claude's
  "copy or discard?" question between the card read and the copy.
- **Blocking is built at the edge** (Nelson): no layer offers a wait; the
  blocker makes its transfer must 0 and calls the I/O layer until its own
  condition holds. FatFs's disk read can do the same, so FatFs's reads
  become transfers (Nelson), which ends opens waiting for an idle card.
- **Keys, not deadlines** (Nelson, twice: first "transfers have keys", then
  "reads don't have deadlines either"): nothing works to finish by a time,
  so nothing is called a deadline. A deadline would earn its name with
  slack stealing. **0 is the most urgent key** (Nelson). Claude: "runs out
  at" needs a clock that never wraps (`get_ticks()`, 64-bit; the 32-bit
  counter wraps every ~91 s).
- **Cancel:** step 1 keeps today's abandon so verify proves the structure;
  the waiting cancel comes in the very next commit (Nelson: as soon as
  possible).
- **Reads of several steps:** at most two transfers per unit (one table
  sector, one data), since a cluster is at least a unit.
- **One 64-bit key** (Nelson: "I'm so tempted"): the class in the top bit,
  so numeric order is the designed order. Then Nelson's step further: the
  I/O layer needn't know the classes at all, only "lowest first"; must and
  should become the key maker's convention, and the key maker explains
  keys in the logs (Nelson: the bummer of leaving deadlines). Claude named
  the one thing that would bring classes back into the I/O layer (slack
  stealing) and the alternative not chosen (asking for keys at admission).

## 2026-10-19 (night): rewinding through the readers; wav64_rewind

Branch `restart-readers` (on `restart`, 2fe5624; fork `wav64-rewind`, on
`rewind`). Nelson, reviewing `restart`: the Vine recorded `audio_start`
(the audio stream's read position once wav64 had read its header) and
seeked both streams by hand, which ties the Vine to how wav64 lays out its
file. His call: no knowledge that a WAV64's data starts after a header may
leak into the Vine or the player; "if we have to just create a Wave 64
rewind that does absolutely nothing except execute one seek call to the
position just after the header", do that. And the player's answer as a
switch, in the form `while (next != PLAYER_STOP)`.

**What changed.**
- Fork: `wav64_rewind(wav)` seeks the WAV64's reader to its first sample
  (`base_offset`) and nothing else; a preloaded WAV64 has no reader left,
  and it does nothing.
- `stream_reader.c`: a reader that moves (the video reader's rewind, the
  wav64 reader's seek) moves its stream too (`hi_stream_seek`), so the
  loader starts there at once, as `hi_stream.c` already says ("the run
  follows its reader, the moment it moves"). A seek to the very end leaves
  the stream where it is, as a read there does.
- `vine_rewind`: `video_rewind`, then `wav64_rewind`. No `hi_stream_seek`,
  no `audio_start`; `hi_stream_read_position` had no other caller and is
  gone.
- `player_play`: the answer is a switch; STOP ends the loop by its
  condition.

**Checked before relying on it.** The fork's `mpeg1_rewind` calls the
reader's rewind (reader mode), and `plm_video_rewind` reads nothing. Our
clips' audio is VADPCM (format 1, mono, 32 kHz; `start_offset` 264, 288 or
480), not raw: with our reader (no `dma_async`), every VADPCM read path
seeks and then reads at the same offset with nothing between, as the raw
one does, so moving the stream at the seek instead of at the read changes
nothing. `audio_start` was exactly `base_offset`: the open reads the
32-byte header, then `start_offset - 32` bytes of extended header, and
the codec's init reads nothing more. So the stream positions are the
same, in the same order.

**Verify:** tier 0 PASS. Full: FAIL (2), both "shown late 2:1, baseline
2:0" (`playback-2014-ntsc`, `playback-hash-ntsc`: one frame appeared 2
vblanks after it was shown); everything else passes, the rewind tests
included, and the frame hash is the baseline's (942 frames, `2fe70bd0`).
Not re-recorded. Layout check: the same code with `HI_PAD_DATA` 16, 32,
48 and `HI_PAD_TEXT_END` 16 shows 2:0 in every 2014 and hash run, so the
miss moves with layout alone (the same 2014 miss as on `rewind`, entry
below). In those padded runs the 2014 clip's holds move too (3:6 4+:3 at
16 and 48 against the baseline's 3:5 4+:4), which the exact rule would
also fail: these facts are layout-sensitive on that clip. Also seen:
two-decoders, one clip twice, 21.20 ms a picture against the baseline's
18.66 (passes).

**Then (869623a): a seek lands inside the file.** Nelson, reading
`sr_move`: why skip the stream at offset == size? Only that case got
there, and wav64 ignores what a seek returns, so a bad seek would read
from the old position silently. Now the reader always moves its stream,
and `hi_stream_seek`'s assert stops a seek outside the file. Smoke PASS.

**The old code at seven layouts (Claude, by hand).** `restart` (2fe5624),
2014 clip, NTSC: plain, `HI_PAD_DATA` 16/32/48, `HI_PAD_TEXT_END`
16/32/48. All seven PASS against `playback-2014-ntsc`, holds identical in
every one (`1:11 2:1679 3:5 4+:4`, shown late `2:0`), decode ("ahead")
17.42 to 17.85 ms. The new code, plain: 17.64 ms, inside that range, yet
one frame shown late; padded, the late frame goes but the holds move. So
the old code is steady under data nudges where the new code isn't, and
decode time doesn't explain it. Two caveats: these nudges move data, not
code, and the new code's code placement differs (player, vine, reader).
Agreed with Nelson: hold the merge, don't chase it tonight. First place
to look: the player's switch, the one change that runs every frame of a
normal play.

**Then, commit by commit (Nelson: "let's run the check").** Same 2014
run, plain layout: the rewind change alone (ebdc842) PASS, the switch
alone (1db16c6 on 2fe5624) PASS, the branch's tip (869623a) PASS. The
exact commit verify failed on (113533d, the same ROM as verify's) FAIL,
one frame shown late, so the method reproduces it. Holds are `3:5 4+:4`
in all four. So the late frame needs both changes at 113533d's placement,
and the seek fix (a few bytes of code) makes it go: it moves with code
placement, not with what the code does. Layout.

Branch `restart` (from main 13a2605; fork `rewind`, 9a53354da). Nelson
approved finishing stop and rewind as he headed out for a walk.

**The carry.** The `rewind` branch's two commits, cherry-picked: the code
(cc84283, was fa83128) applied cleanly; NOTES (123d287, was adf4049)
conflicted only on where its entry goes. It's under 2026-10-18 late night,
where the commit times and DESIGN's references put it. In DESIGN, the
open that doesn't block now points at "Decks own the memory", open item 2,
and the decoder's open item is closed. The `rewind` branch is untouched:
the carried commits have new IDs.

**The decoder bug: a rewind in the middle of a picture.** The poll decodes
a picture a slice at a time, so a rewind can come inside one. Traced with
temporary prints (not committed): the pass-end restart came in the middle
of a P picture. That picture's start had already moved frame_backward into
frame_forward, and the rewind left it so: both named buffer 5. With two
buffers for three roles, a later P picture was decoded over its own
reference, and the emits of f6 and f15, both from buffer 5, found it
referenced and were skipped. With prints on every picture the timing
moved, and the rewind came in the middle of a B picture instead (its
redirect leaves frame_current on the free buffer and loses the real one:
harmless, but the same half-move).

The fix, in the fork (9a53354da): `plm_video_rewind` puts an abandoned
picture's references back as they were before it began (frame_forward
from the saved old one for an I or P picture, frame_current from the
saved one for a B picture). The emit asserts instead of skipping: a
picture is only decoded into an unreferenced buffer, and nothing
references it before it's emitted, so a referenced one there is a bug,
never a picture to drop. Without the fix, that assert fires in the hash
build's run 2.

**Measured.** Hash build: `frames: 96 hash=b36466f4`, `49 29cfa295`, `96
b36466f4`; nothing held 3 or more. Run 2 is exactly run 1's first 49
frames (a temporary print of run 1's hash at 49 frames: `29cfa295`), and
it's the same with the per-picture prints' timing. The normal rewind test
passes (NTSC re-recorded, below); `playback-hash-ntsc` 942 frames,
`2fe70bd0`.

**Verify:** tier 0 PASS (4 s), smoke PASS (25 s), full PASS (386 s). The
two layout misses on `rewind` (PAL 2-pass one frame held 3; the 2014 clip
one frame shown late) are gone on main.

**Re-recorded: `rewind-ntsc`.** Each of its three runs now starts 12-16 ms
behind and catches up by showing one frame for 1 vblank (f10, f18, f48):
held `1:3 2:229` against `1:0 2:232`, one near-tie more than the two
allowed. With the old decoder (06fb02474) on this branch it's the same;
with the fork the `rewind` branch was built on (8e077cd5a) the baseline
comes back exactly (starts +0.4 to +1.6 ms). So it's main's faster AC loop,
not the fix. `rewind-pal` passes as recorded, with one skip (f93, as run 1
reaches its pass's end, a pass-end let-go like the playback runs'; with
the old decoder too).

For Nelson, kept as they are: `PLAYER_RESTART` as an answer to the
player's question, and the player stopping the speaker beside `vine_stop`
(the speaker isn't in a Vine).

## 2026-10-19 (late afternoon): the bit reader in locals

Branch `bitreader` (fork `bitreader`, 7e9f96721, comment 06fb02474). Step 1
of the layout hunt's fix (below): `plm_video_decode_block`'s AC loop loads
the buffer's `bytes` and `bit_index` into locals, reads its bits from them
(`plm_buffer_showbits_at`, which `plm_buffer_showbits2` now calls too), and
stores the position back once when the loop ends (and on the invalid
coefficient's early return). Nothing else in pl_mpeg changes.

**Same pictures:** the hash build gives 942 frames, `2fe70bd0`, as before.
verify-smoke PASS (21 s), verify-full PASS (377 s; the two-decoders,
stream and sync tests in it).

**The sweeps** (hard clip NTSC, 2 passes, as in the hunt). One thing to
read them by: the fix made the program's code 32 bytes smaller (text
429880 -> 429848), so bss starts 32 bytes earlier and the bands trade
places. The old
slow layouts are now the even multiples of 64; they cost 18.17-18.22 ms
instead of 21.42-21.47.

| code pad | ahead before | ahead after | ready before | ready after | D-wb k before | D-wb k after |
|---|---|---|---|---|---|---|
| 0 | 18.09 | 18.21 | 106.6 | 107.5 | 366 | 979 |
| 32 | 21.42 | 18.09 | 146.7 | 106.7 | 2064 | 365 |
| 64 | 18.09 | 18.20 | 106.7 | 107.4 | 368 | 980 |
| 96 | 21.43 | 18.09 | 146.7 | 106.6 | 1979 | 367 |
| 128 | 18.10 | 18.21 | 106.7 | 107.4 | 255 | 868 |
| 160 | 21.45 | 18.10 | 146.8 | 106.5 | 1979 | 254 |
| 192 | 18.11 | 18.22 | 106.6 | 107.3 | 257 | 868 |
| 224 | 21.45 | 18.11 | 146.4 | 106.5 | 1982 | 256 |
| 256 | 18.05 | 18.17 | 106.2 | 107.0 | 377 | 876 |
| 288 | 21.47 | 18.05 | 146.2 | 106.1 | 1986 | 376 |
| 320 | 18.11 | 18.18 | 105.9 | 107.0 | 260 | 878 |
| 352 | 21.45 | 18.11 | 146.1 | 106.0 | 2147 | 259 |
| 384 | 18.08 | 18.19 | 106.0 | 106.8 | 264 | 1087 |
| 416 | 21.45 | 18.08 | 146.1 | 106.0 | 2073 | 265 |
| 448 | 18.09 | 18.19 | 106.1 | 106.7 | 265 | 989 |
| 480 | 21.46 | 18.10 | 146.1 | 106.0 | 2075 | 263 |
| 512 | 18.10 | 18.21 | 106.1 | 106.8 | 385 | 996 |

| data pad | ahead before | ahead after | ready before | ready after | D-wb k before | D-wb k after |
|---|---|---|---|---|---|---|
| 0 | 18.09 | 18.21 | 106.6 | 107.5 | 366 | 979 |
| 16 | 18.21 | 18.20 | 107.7 | 107.1 | 783 | 782 |
| 32 | 21.82 | 18.10 | 149.7 | 106.7 | 2132 | 357 |
| 48 | 18.40 | 18.34 | 110.0 | 108.9 | 849 | 849 |
| 64 | 18.12 | 18.22 | 107.0 | 108.1 | 436 | 988 |
| 80 | 18.26 | 18.21 | 108.9 | 107.8 | 802 | 798 |
| 96 | 21.62 | 18.11 | 148.4 | 106.8 | 1980 | 386 |
| 112 | 18.40 | 18.30 | 112.0 | 110.2 | 742 | 841 |
| 128 | 18.11 | 18.34 | 106.8 | 109.5 | 273 | 899 |

No frame held 3 or more in any run. Decode time is now 18.05-18.34 ms a
frame over all 26 layouts (it was 18.05-21.82); the best layouts are no
faster than before, the worst are 3.5 ms faster, and pre-roll's 40 ms swing
is 4 ms. **Not flat**, though: 0.1-0.3 ms of swing is left.

**The trace, same addresses both sides.** The traced build's data pad 48
now lands exactly where the hunt's slow pad 16 did: the cursor at
`0x8008362c`, `plm_buffer_t` at `0x8018b628`, the same slot. So this is
the old collision, before and after:

| | ahead ms | writebacks | cursor line evicted by the bit reader's | and back |
|---|---|---|---|---|
| before (hunt, data pad 16) | 21.97 | 2,366,527 | 872,720 (all dirty) | 872,893 (868,962 dirty) |
| after (data pad 48) | 18.28 | 1,389,300 | 377,369 (all dirty) | 377,512 (252,147 dirty) |

The pair still trades, but 377 K times, not 873 K: the AC loop no longer
writes that line, so it doesn't trade per coefficient. By slot distance
(the cursor's slot minus `bit_index`'s; all four traced layouts each side):

| distance | before ahead ms | after ahead ms |
|---|---|---|
| 0 | 21.97 | 18.28 |
| 1 | 18.25 | 18.20, 18.22 |
| 2 | 18.03 | 18.10 |

Distance 1 is the cursor against the next line of `plm_buffer_t` (`length`,
`has_ended`: read, not written), and the fix didn't touch it: 255,952
evictions before and 255,949 after.

**What's left, and where from.** Two things move with layout now:

1. The cursor and the bit reader still meet outside the AC loop:
   `plm_buffer_has` at the top of every block, the DC coefficient, the
   macroblock's own reads (type, pattern, motion), all between
   `rspq_write`s (`rsp_mpeg1_block_begin`, the dequant, the
   coefficients). That they're per block is from reading the code: the
   trace counts evictions by line and misses by pc, not the two together.
   The layouts where the pair meets (377 K trades at distance 0, 256 K at
   1) run 0.11-0.18 ms slower than the one where it doesn't.
2. The stack against `hi_stream.c`'s `streams` (the loader's `room`,
   `hi_loader_poll`, `neediest_stream`): 130 K to 392 K dirty evictions
   across these four layouts, since bss moves and the stack doesn't. The
   loader polls in idle time too, so not all of it is decode time; some of
   the 0.11-0.18 ms above may be this.

**Step 2 would not make it flat.** Sending a block's coefficients in one
command (gathered into a small local array in the loop, one `rspq_write`
at the end; a `rsp_mpeg1.S` change) stops the cursor moving per
coefficient, which is fewer stores and fewer command words, but the cursor
is still written once or twice a block and the bit reader still read and
written between them, so the per-block trading stays. What would flatten
item 1 is a larger pl_mpeg change: the macroblock (or the slice) keeps the
position in locals, so the buffer's line is touched per macroblock, not per
block. Proposed, not built. The leftover is at most 0.3 ms a frame (1.6%
of decode, 1% of the frame, with 13 ms of it idle), and a code change can
still flip a build between the ends of it, but no longer by 3.5 ms.

**The profiler, off (A/B, not kept).** With the decoder's `PROFILE_START`
and `PROFILE_STOP` compiled out (mpeg1.c and pl_mpeg; the code sweep
again): ahead 18.08-18.19 ms against 18.05-18.22 with them, the same
within 0.03; data-cache misses down 400-700 K, instruction-cache misses up
about 200 K, writebacks the same. So the per-block profiling costs nothing
worth turning off. `LIBDRAGON_PROFILE 0` for the whole library doesn't
build: `src/profile.c` calls `emux_detect` and friends, whose header it
includes only when the profiler is on (an upstream bug, small).

**Surprises:**

- ares saves every `--setting` into its settings file, so a setting left
  off a command line is whatever the last run used. The first verify-full
  after the fix failed its three NTSC runs: they booted PAL (49.92 Hz),
  left over from a PAL run. `scripts/ares-test.sh` now passes the region
  and homebrew mode every time, defaults too (50c30d4).
- `scripts/ares-test.sh` could find the last run's `DONE` in its log
  before ares had opened (and emptied) it, and call a run that never
  happened finished: 0 s, an empty log. Four of today's sweep runs
  (reruns into old logs). It empties the log first now (72f3ea7).
- Two `ares-test.sh` started at once without `DISPLAY` share one Xvfb,
  and the first to finish kills it under the other. The sweep and verify
  bring their own X server, so only hand-run parallel runs meet it. Not
  fixed.

## 2026-10-19 (afternoon): the layout hunt

Branch `layout`. The swing in decode time that follows code size around
(about 18% on the hard clip, and 40 ms more pre-roll: "the 512-byte
thing", 10-18 above) is the CPU's data cache, not its instruction cache.
Two small things the decoder writes for every coefficient, the MPEG-1 bit
reader's position and libdragon's RSP command cursor, sometimes land on
the same line of the data cache, and then each coefficient throws the
other out, writeback and all.

**The instruments** (all kept, none in an ordinary build):

- `tests/layout_pad.c` with `HI_PAD_TEXT`, `HI_PAD_TEXT_END`,
  `HI_PAD_DATA` (Makefile.libdragon): runs of zero bytes linked into the
  playback test at the start of our code (everything after moves), at the
  end of all code (code stays; rodata, data, bss and the heap move), or at
  the start of our data (code, rodata, libc's and libdragon's data stay;
  ours, bss and the heap move). A padded build also counts cycles, cache
  misses and writebacks over the play with ares's profiler (emux.h, ares in
  homebrew mode, `ARES_HOMEBREW=1` for `scripts/ares-test.sh`): one
  `emux:` line. Its slot is `PROFILE_SLOT_USER`: slot 0 is libdragon's
  audio slot, and the mixer's own start/stop on it made the first
  counts nonsense.
- `scripts/layout-sweep.sh KIND FIRST LAST STEP`: builds every padding,
  runs them in ares two at a time, prints one line each.
- `scripts/ares-dcache-trace.patch` (ares 0aafd85, the one verify runs;
  under 40 lines; built here beside it as `ares-dcache-trace`): with
  `ARES_DCACHE_TRACE=file`, every data-cache miss inside the play's
  profiler slot is counted by the line it evicts and the line it brings
  in, and by the pc. Without the variable it runs exactly as ares does
  (same cycles, same counts). `HI_PAD_TRACE=1` makes the playback test
  print every heap call, and `scripts/dcache-conflicts.py ELF TRACE LOG`
  names both lines of each eviction by the objects in them. A whole run
  is three commands, at the top of the script.

**The sweep** (hard clip NTSC, 2 passes; ahead = decode ms per frame,
ready = pre-roll ready after open; misses and writebacks over the play, in
thousands). Code padding, 32-byte steps (functions are 32-aligned, so
that's the smallest move):

| pad | ahead ms | ready ms | held 3+ | I-miss k | D-miss k | D-wb k |
|---|---|---|---|---|---|---|
| 0 | 18.09 | 106.6 | 0 | 2048 | 1946 | 366 |
| 32 | 21.42 | 146.7 | 0 | 1697 | 3349 | 2064 |
| 64 | 18.09 | 106.7 | 0 | 2054 | 1950 | 368 |
| 96 | 21.43 | 146.7 | 0 | 1760 | 3181 | 1979 |
| 128 | 18.10 | 106.7 | 0 | 2080 | 1956 | 255 |
| 160 | 21.45 | 146.8 | 0 | 1764 | 3179 | 1979 |
| 192 | 18.11 | 106.6 | 0 | 2130 | 1727 | 257 |
| 224 | 21.45 | 146.4 | 0 | 1717 | 3360 | 1982 |
| 256 | 18.05 | 106.2 | 0 | 2059 | 1973 | 377 |
| 288 | 21.47 | 146.2 | 0 | 1760 | 3194 | 1986 |
| 320 | 18.11 | 105.9 | 0 | 2125 | 1734 | 260 |
| 352 | 21.45 | 146.1 | 0 | 1637 | 3513 | 2147 |
| 384 | 18.08 | 106.0 | 0 | 2126 | 1742 | 264 |
| 416 | 21.45 | 146.1 | 0 | 1688 | 3364 | 2073 |
| 448 | 18.09 | 106.1 | 0 | 2131 | 1743 | 265 |
| 480 | 21.46 | 146.1 | 0 | 1689 | 3368 | 2075 |
| 512 | 18.10 | 106.1 | 0 | 2035 | 1981 | 385 |

**The period is 64 bytes**, and the slow layouts write back six to eight
times as many data-cache lines. Instruction-cache misses go *down* in the
slow layouts (less idle time spinning), so the code is not it.

**Code or data:** the two paddings that leave the code where it is swing
just the same (16-byte steps):

| pad | end of code: ahead ms | ready ms | D-wb k | start of our data: ahead ms | ready ms | D-wb k |
|---|---|---|---|---|---|---|
| 0 | 18.09 | 106.6 | 366 | 18.09 | 106.6 | 366 |
| 16 | 18.21 | 107.6 | 793 | 18.21 | 107.7 | 783 |
| 32 | 21.44 | 146.8 | 2064 | 21.82 | 149.7 | 2132 |
| 48 | 18.21 | 107.7 | 792 | 18.40 | 110.0 | 849 |
| 64 | 18.09 | 106.7 | 368 | 18.12 | 107.0 | 436 |
| 80 | 18.21 | 107.6 | 793 | 18.26 | 108.9 | 802 |
| 96 | 21.45 | 146.7 | 1980 | 21.62 | 148.4 | 1980 |
| 112 | 18.22 | 107.8 | 681 | 18.40 | 112.0 | 742 |
| 128 | 18.10 | 106.6 | 255 | 18.11 | 106.8 | 273 |

No frame was held 3 or more in any run. So it's data, and something in
bss or the early heap (the data padding leaves rodata and libc's and
libdragon's .data put).

**Why 64:** the heap starts where bss ends, and early on it hands out the
framebuffers, 64-byte aligned. A padding moves bss and the blocks before
the framebuffers; the framebuffers and everything allocated after them
(the decks, the decoder) only move when the padding crosses 64. So
padding by 32 slides bss 32 bytes against the decoder's memory, and 64
puts it back. Code size moves everything after it the same way, which is
why a code change of any size could flip it.

**The culprit, named** (`dcache-conflicts.py` on a slow and a fast traced
build; the trace's own bss shifts layouts, so these are data paddings 16
and 48 of the traced build, 21.97 and 18.03 ms ahead):

- Slow: line `0x80083620` (bss: `rspq_rdp_dynamic_buffers`,
  `rspq_cur_sentinel`, `rspq_cur_pointer`, the cursor every
  `rspq_write` reads and moves) and line `0x8018b620` (heap: the last
  bytes of the `mpeg1_t`, then `plm_buffer_t` from `0x8018b628`, whose
  first field is `bit_index`, the bit reader's position) are
  `0x108000` apart, a multiple of 8 KB: the same slot (`0x162`) of a
  cache that has one line per slot. 872,720 evictions one way and 868,962
  the other, all dirty: per coefficient, `plm_buffer_showbits2` /
  `plm_video_decode_block` advance `bit_index`, and
  `rsp_mpeg1_block_coeff` writes a command and moves the cursor. Writebacks
  over the play: 2.36 M slow against 0.66 M fast; the pair alone is
  1.74 M dirty evictions, more than the 1.70 M difference (the fast
  layout has smaller conflicts of its own).
- The slot arithmetic predicts all four traced layouts: the cursor's slot
  minus `bit_index`'s is 0 (pad 16: slow), 1 (pads 0 and 32: the cursor
  meets the next line of `plm_buffer_t`, which is read but not written,
  and `bit_index` meets `rspq_syncpoints_genid`, read: half the cost,
  18.25 ms), 2 (pad 48: a line of `plm_buffer_t` nobody touches in the
  loop: fast).
- The swing, 3.9 ms a frame over 188 frames, is 0.74 s: about 40 CPU
  cycles for each of the 1.74 M, a plausible price for a writeback and a
  refill.

Conflicts in every layout, smaller and steady: the stack against
`hi_stream.c`'s `streams` array (about 300 K dirty evictions, in the
loader's `room`, `neediest_stream`, `hi_loader_poll`; plausibly the
10x idle-poll swing of 10-17), `plm_video_t` against the VLC table
`qtable0` (175 K, half dirty), and the bitstream buffer against itself and
the stream cache (the copy into it). Also seen: `LIBDRAGON_PROFILE` is on
by default, and the decoder's per-block `PROFILE_START`/`STOP` read
`__profile_counters` and `__acct_system_ticks` (they show up in the
conflict lists). Worth one measurement with it off in the fork.

**The fix (proposed, not built).** Placement can't fix it: aligning
either object moves the collision somewhere else, and any change to bss
or the early heap brings it back. The fix is for the decoder's inner loop
to stop writing memory for every coefficient:

1. In the fork's pl_mpeg, keep the bit reader's position in a local
   through a block: `plm_video_decode_block` loads `bit_index` (and
   `bytes`) into locals, reads its bits from them, and stores the position
   back once at the end of the block. A local whose address isn't taken
   can stay in a register; today it's memory, touched for every
   coefficient right after the cursor (the slow layout's hottest miss is
   `lw v1,0(a2)`, loading `bit_index`, one instruction after
   `sw a0,-30676(gp)` stores `rspq_cur_pointer`). Then a collision with
   the cursor costs a refill per block, not two dirty misses per
   coefficient.
2. Only if the sweep isn't flat after 1: hand a block's coefficients to
   the RSP in one command (gathered into a small local array during the
   VLC loop), so the cursor is read and moved once per block. That's a
   ucode change in `rsp_mpeg1.S`, and fewer command words besides.

**How to prove it:** the frame hashes don't change (`HI_FRAME_HASH=1`,
the hash build: same pictures); the sweeps go flat (`text 0 512 32` and
`data 0 128 16`: ahead within a few hundredths of a ms, writebacks flat);
`dcache-conflicts.py` on the formerly slow traced layout shows no pair of
written lines trading places per coefficient; and verify stops failing on
layout (the smoke PAL p95 of 10-18, the two layout failures on `rewind`).

**On hardware:** the VR4300's data cache is the same shape (8 KB,
direct-mapped, 16-byte lines, indexed by virtual address), so the effect
is real there, at whatever a dirty miss costs over RDRAM. Watch the frame
budget's `ahead` across cart builds: a jump of about 3 ms a frame with no
decoder change, or pre-roll about 40 ms slower (which a flip's press
timeline would feel), is this. The cart ROM has its own code, bss and
heap, so whether it's in a slow layout today is its own question; the
playback test's answer doesn't carry over. Until the fix, a decode-time
comparison between two builds on hardware means nothing unless both
are known to be in the same layout state.

## 2026-10-19 (afternoon): the I/O story

Branch `io`, DESIGN only, no code. Talked through with Nelson over his
first morning and early afternoon at Goretti's, while he paced. DESIGN has
the story, "I/O: the story"; this is where it came from.

- **Mapping as a phase of a read** (Nelson): not "map everything at boot"
  as the mechanism (3 seconds that would be hard to make go away), but
  reads that skip what's cached, with how much to prefill as a knob. The
  minimal prefill, where every file begins, he accepted because a name scan
  can't be made incremental cheaply. He's skeptical of FatFs's efficiency
  and its synchronous model, and expects not to use it at runtime in the
  end; **FatFs as the test oracle** was the part he took to at once.
- **Push with handles, keyed by deadlines** (Nelson's pushback on an
  arbiter that asks every requester what it needs: he wants a component he
  can think about on its own, not bound up with streams). Deadlines don't
  go stale, so a queue with handles works; earliest deadline first is the
  loader's least-runway rule in absolute time.
- **Two classes, must and should** (from his question about neighbors);
  **(class, key) ordering** was his observation, once should work turned
  out to carry its own tie-break (the direction of travel).
- **A chain's deadline is the chain's** (Nelson's wrinkle): every step
  carries it as an ordering key; any splitting of it is the read's
  business, never the queue's.
- **The entrance and the pipeline** (Nelson: "once something reserves a
  buffer, it has to get out of the way"): only admission is ordered; the
  card and the DMA serve admitted transfers in order. He brought the
  gateware lever (a buffer-offset argument, two halves) and the bitstream
  size vs CIC timing concern.
- **Completions as callbacks, not state** (Nelson's pushback on polling
  handles, naming a tendency of Claude's to reconstruct facts after the
  fact instead of using them when they're known; and a completion that can
  submit the next transfer at once keeps the card busy). Bounded: delivered
  only inside the I/O call on the main loop.
- Agreed to build only what today needs (one buffer slot, SD transfers, the
  two classes) and to keep FatFs's lookups as blocking reads until our own
  walker agrees with it.
- **Nelson's review notes, the same afternoon** (folded into the story):
  canceled means never told, so cancel returns only once the requester's
  memory is safe (it waits out a DMA already running, the one bounded block
  in cancel). He turned down an asynchronous "canceled" completion (every
  layer would have to know about cancellation, and object lifetimes would
  suffer) and a canceled DMA left to finish with the I/O layer guarding
  overlapping destinations ("memory written for some indeterminate time
  after cancel makes me very uncomfortable"); "every time we introduce
  blocking, our opponent scores a point", so the wait is counted from the
  start, and the contract can grow a "canceled" completion later. Also
  his: completions of other transfers arrive during a blocking wait (two
  rules make it safe), and one I/O call does everything that's ready,
  until a pass changes nothing.
- **Nelson's review, about 4 pm:** a blocking read inside a completion would
  need the I/O layer to be reentrant, his reason for forbidding it. He
  wanted completions to be able to cancel ("if you can start a transfer
  from a completion, I really want to allow canceling from one"): a pass
  delivers, then starts, so while a completion runs the DMA engine is idle
  and its cancel never waits. If delivery timing ever changes, that cancel
  would wait for one DMA, "a small price, but a real one"; two asserts
  (reentrancy, and an idle DMA engine during delivery) keep both rules loud.

## 2026-10-18 (later that night): decks own the memory

Branch `io`, DESIGN only, written the next afternoon. DESIGN has the
design, "Decks own the memory"; this is where it came from, talked through
with Nelson in the small hours, pacing and then in bed.

- Started from what flipping needs to reopen a deck with a different clip,
  and the fork's rule that every reference must be dropped before
  `video_close`.
- **"Close waits for its frames to come back" turned down** (Nelson): he
  wants to operate with the fewest constraints possible, since "every
  constraint we accept is one we design against forever." The cost isn't
  the milliseconds but the bookkeeping: a pending intention that something
  has to remember. He cited the line about debugging needing twice the
  cleverness it took to write the code, applied to juggling constraints.
- **A half-reinitialized decoder turned down** (Nelson): `video_open` is
  where the header is read and the one-time setup happens; re-pointing a
  decoder is more invasive than factoring its memory out.
- **The decks own the memory** (Nelson's idea, first as one free list all
  decoders draw from, scoped per deck after the starvation point): the
  picture pool and the decoder's working memory, a decoder made on it. He
  liked that it also guards against fragmentation.
- His two questions, answered from the fork's code: `video_open_reader`
  already takes the codec explicitly, so a memory object the codec makes
  keeps the video layer generic; with no free picture MPEG-1 doesn't decode
  and `video_take_frame` returns `VIDEO_NEED_DATA`. He suspected an
  overloaded status; it gets its own.
- Kept apart from stop and rewind (built the same night on `rewind`): a
  rewind keeps the decoder, its header and buffers, and frames on loan
  survive it.

## 2026-10-18 (late night): starting over (stop and rewind)

Branch `rewind`; carried onto main as `restart` the next evening
(2026-10-19, above). Nelson, late at night, before flipping: the mechanism
first, a way to stop a Vine and send it back to its start, in two steps
(the crash cut does both at once; a slide later keeps the frozen frame up
between them). What's built:

- `vine_stop` halts the clock; the current frame stays, still drawable.
  `vine_rewind` (stopped Vines only) lets go of the Vine's two frames,
  `video_rewind`s the decoder, and puts both streams' readers back at the
  clip's beginning (`hi_stream_seek`, new; the audio's to where the open
  left it, in its header). The Vine is then loading, and the same pre-roll
  as at the open makes it ready.
- The player starts a Vine over on `PLAYER_RESTART` (`pre_roll_and_start`
  serves the open and the restart). The frame log, the A/V log and the
  frame hash mark a restart (the frame up meanwhile is counted apart; the
  heard clock's check doesn't step across it; the hash prints a line per
  run from the start).
- `tests/rewind.c` (`build/hicart-rewind.z64`): a whole pass, restart at
  the next pass's start; half a pass, restart at f47 (decoder and streams
  mid-file); a whole pass, stop. In smoke (NTSC) and full (NTSC, PAL).

Measured (ares, fake card):

- **Starting over takes 16-18 vblanks on NTSC, 13-14 on PAL** (~270-300
  ms): stop, rewind and the pre-roll from an empty cache. No frame held 3
  in the runs after (NTSC 2:232; PAL 1:79 2:153), A/V at each restart's
  frame 0 within 2 ms of the open's, the heard clock's check 0 steps off,
  memory the same across both restarts (used, free, top chunk).
- **Rewinding never blocks.** `video_rewind` reads nothing (the reader's
  position goes to 0; the bitstream buffer empties). `hi_stream_seek` only
  moves the reader: outside the run, the run starts over and a transfer
  under way for it is abandoned, never waited for.
- **Opening a Vine blocks about 17 ms**, NTSC and PAL alike: the video
  stream's open 5.7 ms (FatFs maps the file), `video_open_reader` 4.2 ms
  (one blocking 4 KB read for the header), the audio stream's open 4.8 ms,
  the wav64 open 1.9 ms (one blocking read). That's a vblank of stall if a
  deck took a new clip mid-playback: open question 2, the deck-memory work.

Found: **the decoder can drop a picture after a rewind while frames from
before it are still held.** With the frame hash on (it keeps each frame
until a draw after it finishes, and no draw happens during the pre-roll),
the run after the pass-end restart lost f6 and f15: never emitted (its
hash line says `frames: 47`, f0 to f48 without those two, and the frame
log shows f5 and f14 held 4). Traced with temporary prints (not
committed): pl_mpeg decoded the P picture f6 into picture buffer 5, which
still held f3 (taken, and referenced by the hash), and then didn't emit it
because its buffer was referenced (`plm_video_poll`, the reference
rotation's emit: "if (!plm_video_is_frame_referenced(self, out))"). So a
held frame's pixels were written over, and a frame was dropped instead of
waiting. Without the hash (only the renderer's short loans) it doesn't
happen in this test, and runs 1 and 3 take the same frames either way (96
frames, `b36466f4`). The fix is in the fork's decoder (after a rewind,
never decode into a referenced buffer; wait instead of dropping), not made
here. To see it: `make -f Makefile.libdragon rewind HI_FRAME_HASH=1`, run
in ares. (Fixed 2026-10-19 evening, above: the rewind came in the middle
of a picture and left two references on one buffer.)

Verify: tier 0 passes. Smoke and full each fail one check, both layout:
the PAL 2-pass run has one frame held 3, and the 2014 clip one frame shown
2 vblanks after its show (both 0 in the baselines). With 64, 160 or 400
bytes of padding added to `boot()` (an experiment, not committed), both
match their baselines exactly, and `playback-hash-ntsc` (942 frames,
`2fe70bd0`) passes: the change's code is never on the playback path but
moves everything after it. Nelson's call: re-record those two, pin the
decoder's hot code (the 512-byte effect), or loosen the two exact rules.
(Both gone on main, 2026-10-19 evening, above.)

## 2026-10-18 (late night): the flipping story

Branch `flipping`, DESIGN only, no code. Talked through with Nelson after
midnight on his first night back at Goretti's, while he paced. DESIGN has
the story, "Flipping: the story"; this is where it came from.

- **Crash cut first, the experiment second** (Nelson: "I'll only know it
  when I see it"; the experience needs room to be tried, but the machinery
  under it has to be built first). The crash cut carries the decks, the
  pre-roll inside a playing loop and the press timing; the experiment
  (slides, fades, two Vines on screen) waits until it has taught us how the
  decks behave.
- **The active bit** (Nelson's idea, refined in the same conversation: he
  first said "want play", then "active"): whoever decides only says which
  Vine should be active; each Vine moves toward it by itself, like a
  thermostat. Nothing marks a Vine ready, and hammering stops being a
  special case.
- **The projectionist and the director** (Nelson's split, for step 2):
  the player keeps the machinery and the rules (one playing, at most two on
  screen); a director is the policy (input, which Vine is active, where
  frames go, animation and feel). Experiences are compared by swapping
  directors, not branches (Nelson: branches would get confusing as soon as
  the plumbing changes).
- **Found while writing it down:** the press-to-picture time is mostly the
  audio interface's queue (frame 0 waits for its first sample, ~110-160 ms
  after the start, measured at step 4), so the queue is the term to look at
  for a fast flip; and the player only asks its question while a Vine plays,
  so while the active Vine is still loading a press would go unseen (both
  open questions in DESIGN).
- Not tonight, from the same conversation: ending the audio's loop at the
  video's length (the seam stall) is a puzzle for a rested day.

## 2026-10-18 (night): the video's pass begins explicitly

Branch `player`. Nelson, reading `vine_sync_frame_due`: it copied the sync
and ran `vine_sync_video_reached` on the copy to learn which pass a frame
is in. It worked (the copy's answer is read on the next line; the real
sync is untouched), but it looked like a bug, and it was an inference: the
video's wrap deduced from the index going down. Something knows where a
pass begins: `vine_advance`, which takes every frame from the decoder,
including one it then lets go. So it says so, once, where a frame is
taken: `v->next_begins_pass = v->next.index == 0;` (the decoder counts
from 0 again at each loop). If the decoder ever marks it, only that line
changes.

- Both sync calls are told: `vine_sync_frame_due(s, index, begins_pass,
  ...)` works out the frame's pass in one line (the current frame's, or
  the next if it begins one), and `vine_sync_video_reached(s,
  begins_pass)` flips the video's bit. The sync no longer keeps the
  current index: it only ever used it to infer the wrap.
- The video starts in the pass before the audio's (`video_pass = true` at
  init, commented): frame 0 begins a pass, which flips it into the
  audio's. Every pass, the first included, begins the same way, so
  `vine_advance` no longer special-cases the first frame.
- The audio's wrap stays inferred, for now, on purpose (Reads badly).

Shown unchanged:

- A host fuzzer fed the old sync (index inference, first frame special-
  cased) and the new one identical runs through a model of
  `vine_advance`: 10,000 runs (24-30 fps, 50-60 Hz, audio ±60 ms against
  the video, mixer 0.02-0.3 s ahead, display queue 1-3, decoder 1-4x with
  stalls): 17.7 M frame_due decisions, 0 vblanks differ (current frame,
  next frame held, pass begun), 39,786 passes begun, frame 0 let go 242
  times, 88,304 vblanks before the first sample.
- The host sync test's output is identical, line for line (its direct
  checks now reach frame 0 first, as the Vine does).
- `make verify`, `verify-smoke` (16 s) and `verify-full` (293 s) PASS
  against main's baselines: hold histograms and the frame hash as before;
  A/V medians within noise (smoke NTSC +4.8 vs +4.9, PAL +8.7 vs +8.8;
  full hard clip PAL +9.5 vs +9.8).

## 2026-10-18 (night): the player asks one question

Branch `player`. Nelson: the player shouldn't be tracking and limiting
passes; it needs a way to be told to stop (later, to flip), and inferring
a loop by watching a frame counter jump back is gross: the place that
notices the wrap should say it.

- `player_play(clip, on_frame, ctx)` (`src/core/player.h`). Once for each
  new frame of the playing Vine, before drawing it, the player calls
  `on_frame(ctx, event)` and does what it answers: `PLAYER_KEEP_PLAYING`,
  or `PLAYER_STOP` (that frame isn't drawn; the player closes and
  returns). `player_event_t` is the frame's index and `kinds`, bits of
  what's happening on it; today one, `PLAYER_PASS_BEGAN`. Nelson chose the
  names (`kinds` deliberately, to try it). `passes` and `PLAYER_FOREVER`
  are gone; the player counts nothing.
- `PLAYER_PASS_BEGAN` comes from the Vine (`vine_current_begins_pass`):
  true for the first frame shown and for the first frame after the video
  wraps. `vine_sync_video_reached` now returns whether that was the wrap
  (the one place it's noticed), and `vine_advance` keeps it for the frame
  that ends up current, so a pass begun by a frame let go on the way is
  begun by the frame shown instead. `vine_current_pass` is gone.
- The product (`src/core/main.c`, `keep_playing`) always answers keep
  playing: the seed of reading the buttons. The playback test
  (`tests/playback.c`, `play_the_passes`) counts passes, marks each loop in
  the frame log and checks memory there, and stops as pass HI_PASSES + 1
  begins: the same frame the old pass block stopped at, with the same log
  lines in the same order.
- The sync test checks the new return value: the wrap said once, at frame
  0 (a check prints only when it fails, so the test's output is
  unchanged).

Shown unchanged against main's baselines: `make verify-smoke` PASS in 23
s (near-ties and A/V medians within tolerance); `make verify-full` PASS in
286 s, every run, including the frame hash, the stream test and two
decoders (279 s, running beside another ares).

**The smoke tier, fixed** (the same branch, next commit). Its playback
runs are now kind `playback-short`, with no A/V p95: two passes are about
190 frames on PAL, so the p95 is about the 9th-latest frame, and layout
alone moved it past the 2 ms tolerance on the rewrite (+17.3 against
+19.4, NOTES above). The median stays; the full tier's 10-pass runs keep
the p95. The two smoke baselines lost their p95 line and nothing else.
Each run now has its own timeout in `scripts/verify.sh`: two decoders
gets 600 s (about 160 s alone, 280 s beside another ares; 300 timed out
once). Smoke PASS in 15 s, full PASS in 284 s.

## 2026-10-18 (evening): the player, rewritten to read top to bottom

Branch `player`. Nelson (from the Uber to Goretti's): rewrite the player
from scratch to be "extremely clear"; what made it unclear was many
functions used once, short names that don't say what they're for, bodies
that are mostly logging, and no whitespace between the logic and the
logging. Clarity first; shaped to grow into several Vines and flipping.

- `src/core/player.c`: `player_play(clip, passes)` (was `hi_video_play`)
  is one function: open the Vine and the renderer, pre-roll, start the
  audio, the loop, close. One helper, `decode_ahead_and_load`, because
  spare work happens in three places (pre-roll, nothing due, waiting for a
  framebuffer). No side effects in conditions: the framebuffer wait gets a
  framebuffer before the loop and again at its end; decode and load are
  two statements.
- Logging: each step is followed by one line for the frame budget; the
  other logs have a line of their own where something happens.
  `frame_budget.h`'s API is now `frame_budget_step(phase, worked)`,
  `frame_budget_idle()` and `frame_budget_drawn()` (was `enter`,
  `relabel`, `frame`). The pre-roll line moved into the frame log
  (`frame_log_opening`, `frame_log_ready`, printed at the first show).
  Every log prints what it printed before.
- Frames the RDP has finished are released in one place, right before
  decoding (the decoder is what reuses them). Between two draws there's
  always a spare round, since the next framebuffer isn't free until the
  frame before has gone up, so lent frames never pile up.

Shown unchanged:

- Same bytes: the stream test, two decoders and the sync test ROMs are
  identical to main's (`make verify BASE=origin/main`: 3 the same).
- `make verify-full`: every playback run PASSes (hard clip NTSC and PAL,
  2013 PAL, 2014-05-11 NTSC, the hash build: 942 frames, 2fe70bd0), and
  so do the stream test and the sync test. Two decoders timed out at
  300 s running beside another ares; its ROM is byte-identical to main's,
  so that's the machine's load, not this change (the timeout is
  `ARES_TIMEOUT`, `scripts/ares-test.sh`).
- `make verify-smoke`: NTSC PASS; PAL FAILs by 0.1 ms: its A/V p95 is
  +17.3 ms against the baseline's +19.4 (tolerance 2.0), with two frames
  trading held 1 and held 2 (allowed). Found why: layout, not the code.
  The new build is 160 bytes shorter, so libdragon and all the data sit
  160 bytes lower, and decoding is 17% slower (ahead 21.76 ms per frame
  against 18.57; pre-roll ready 146 ms after open against 106). With 160
  bytes of padding put back in `boot()` (an experiment, not committed),
  decoding is 18.59 ms, pre-roll 106.3 ms, the holds match the baseline
  exactly and the A/V median and p95 are within 0.1 ms. Padding by 512 to
  8192 bytes changed nothing: what matters is the alignment within 512
  bytes, not within the 16 KB instruction cache. That narrows the
  layout effect of "the clock follow-up" (decode time swinging about
  20%), and the smoke p95's tolerance is tighter than layout noise on two
  passes (about 186 frames, so p95 is about the 9th latest).

## 2026-10-18 (afternoon): each program its own main; make verify

Branch `verify`. Nelson: main should converge on the product, with testing
distinct; and checks should cost what a change's risk calls for, so we can
iterate faster.

**Mains.** `src/core/main.c` is the product: `boot()`, `boot_display()`,
`hi_video_play(clip, PLAYER_FOREVER)`. The tests' mains are in `tests/`:
`playback.c` (HI_PASSES passes, default 10, then the summaries),
`stream_test.c`, `two_decoders.c`, `sync_test_rom.c`. The #ifdefs were all
in main.c, so every source now compiles once, with the same flags, and a
ROM is a main plus its parts, the card picked at link time. The card's
summary goes through the card (`sd_report`), so the playback test also
builds for the cart: `build/hicart-playback-cart.z64`, for hardware
measurements after Montreal. `build/hicart-fake.z64` is now the product on
the simulated card (`make emulate`); the 10-pass run that used to be "the
fake ROM" is `build/hicart-playback.z64` (`make ares-test`).
With PLAYER_FOREVER the player counts no passes (nothing grows forever),
so the frame log gets no loop markers; nobody reads them in the product.

Shown unchanged against main (7375075), the full set in ares: the frame
hash (942, 2fe70bd0), the sync test, the stream test's traces and two
decoders identical; the playback runs differ as layout does (a near-tie
or two, PAL hard clip skips 3 -> 4, A/V medians within 0.8 ms). Those
runs, with the same ROMs, are what the full baselines recorded: ares is
deterministic for a given ROM, so a re-run of unchanged code compares
exactly.

**make verify.** Tiers, measured here (2 cores):

| tier | command | runs | wall time |
|---|---|---|---|
| 0 | `make verify` | builds, host sync test | 0-4 s (up to date / one file changed), 12 s from clean |
| 0 | `make verify BASE=<ref>` | + same bytes, both trees built | 15 s |
| 1 | `make verify-smoke` | playback 2x hard NTSC + PAL, sync ROM | 15 s |
| 2 | `make verify-full` | 8 runs | 4.5 min (two decoders alone is 2.5-4.5 min of it) |

Same bytes: both sides build with `-D__LINE__=0 -D__FILE__=__func__`
(asserts embed their file and line), so a comment-only change or a moved
file compares equal; checked both ways (a comment above every line of
vine.c and hi_stream.c: same; against main: every ROM differs, two new).
Builds in copies (a worktree for BASE, the working tree copied with its
uncommitted changes), never in build/, so neutralized objects can't leak
into a real build. It needs the toolchain locally (N64_INST, objcopy): in
this workspace, not through the libdragon CLI's container.

A real change is caught: the sync's dial at +10 ms fails the smoke tier on
both playback runs (A/V median +4.9 -> +2.2 NTSC, +8.8 -> +0.9 PAL) and the
sync test.

In this workspace: `export N64_INST=/opt/libdragon
ARES=/home/claude/n64leak/ares148/build/rundir/bin/ares`; the Makefile then
runs Makefile.libdragon directly instead of through the CLI.

Gotchas met building it: after the workspace restarts, a dead Xvfb leaves
its lock in /tmp (/tmp/.X98-lock) and a new one won't start, so ares
segfaults with no display; verify.sh removes the lock when no server is
running. And `wait` with no pids waits for the X server too, which never
ends; verify.sh waits on its runs' pids.

## 2026-10-18 (afternoon): the files, by what they're for

Branch `files`. Nelson: "organize our files... so that the implementation
itself is easy to see." He named the groups; "logging" rather than
"instruments", for its role: data leaving the implementation to be
collected elsewhere.

    src/core/     main.c, player, vine, vine_sync, renderer, speaker
    src/sd/       hi_stream, stream_reader, sd_card, sd_dev.h, sd_cart,
                  sd_fake, sdhi, cmd, regs.h
    src/logging/  av_log, frame_log, frame_budget, frame_hash, mem_probe
    tests/        stream_test, sync_test, sync_test_host.c, two_decoders

- **Each module's `.h` sits beside its `.c`**; `include/` is gone.
- **Every project include names its folder**: `"core/vine.h"`,
  `"sd/hi_stream.h"`, `"logging/av_log.h"` (found from `src/`), and
  `"tests/sync_test.h"` (from the root), even within a folder. So a
  file's include lines say which groups it touches: in `player.c`, the
  `logging/` lines are the measuring.
- **The ROMs are in `build/`**: `build/hicart.z64` is the one for the
  cart, `build/hicart-fake.z64` the one for ares. n64.mk links the ROM at
  `<path>.z64` from `build/<path>.elf`, so their ELFs (and symbols) are in
  `build/build/`; the link maps are `build/*.map`.
- **Objects mirror the sources** under each build's directory
  (`build/src/core/main.o`, `build/fake/src/core/main.o`, ...).
- **Older entries below keep the paths they were written with**
  (`src/vine.c` is now `src/core/vine.c`, and so on); the cleanup list
  above uses the new ones.

Shown unchanged, against main (0ab60c1):

- **The code is the same, byte for byte.** Built with the old link order
  (the old `src/*.c` alphabetical order) and the old `__FILE__` names
  (`-fmacro-prefix-map`, new path to old), every ROM's loadable bytes
  (`objcopy -O binary` of the ELF) are identical to main's: cart, fake,
  frame-hash, stream test, two decoders, sync test. So what moves in
  ares below is layout, not code.
- **The real build links in folder order** (core, logging, sd, tests)
  and its asserts name the new paths, so code and strings sit at other
  addresses (the fake ROM's card image starts 4 KiB later). As with
  every layout change (the 20% decode swing in "the clock follow-up"),
  near-ties move:
  - hard clip NTSC: frame log identical (held 1:12 2:924); on screen,
    one first frame held 1 instead of 2; A/V median +8.0 → +8.1 ms;
    the run ends 3 card reads sooner.
  - hard clip PAL: skips 4 → 3, held 1:319 → 1:320; A/V median
    +10.5 → +9.0 ms (p95 +19.4 both).
  - 2013 PAL: held 1:11 → 1:10; median +10.2 → +10.9 ms.
  - 2014-05-11 NTSC: holds identical; median +8.4 both; the seam's last
    frame held 3 or 4 in a different order across the passes.
  - Frame hash identical: 942 frames, 2fe70bd0. Sync test (ares and
    host), stream test (same traces) and two decoders all pass; decode
    18.01 → 18.03 ms per frame alone.

## 2026-10-18 (afternoon): the sync takes positions and latencies

Branch `clock`. Nelson: positions should be reported raw, and the sync
should take the latencies separately and do the compensation itself.

- `speaker_mixed()`: where the mixer has written the audio up to, seconds
  within the loop, raw. `speaker_heard`, `last_mixed`, `looped` and the
  negative-time fix are gone; `speaker_mix` only mixes.
- `vine_advance(v, mixed, audio_latency, video_latency)`, the three read
  together at the call, before a framebuffer is obtained.
- `vine_sync_audio_reached(s, mixed)`: the mixed position going back is
  the wrap, by any amount (the same test as the video's). The old
  half-a-loop threshold kept clear of noise in the heard time; the mixed
  position has none (it only moves when the mixer writes, never back but
  at the wrap).
- `vine_sync_frame_due(s, index, audio_latency, video_latency)`: one
  target, mixed − audio latency + video latency + dial, the audio heard
  when a frame obtained now appears, measured from the start of the mixed
  position's pass. It can be negative (just after the mixer wraps, the old
  pass's end still coming out; before the first sample) or past the
  loop's end; the rule's comparison already works on that line (a frame
  of the other pass is a loop earlier or later), so nothing normalizes it.
  The speaker's "add a loop if negative and it has looped" is that same
  shift, done once, in the one place that knows the passes.

Shown unchanged:
- Fuzzer (old pipeline: speaker_heard's arithmetic, the looped flag and
  the old sync; new: raw mixed, both latencies, the new sync; identical
  random inputs: 24-30 fps, 50-60 Hz, 16-44.1 kHz audio ±60 ms against the
  video, 2-10 AI buffers up to 300 ms, a display queue of 0-2 frames,
  random moments, a decoder 1-4× real time with stalls): 82 million
  decisions, 2 differences, both one frame whose time is within 10 ns of
  the target (the old arithmetic rounds the latency in float samples).
  Coverage: 0.5 M decisions before the first sample, 1.6 M with the mixer
  wrapped and the heard audio not yet. Dropping the audio latency, or the
  audio's wrap, from the new sync makes 88% and 45% of decisions differ.
- In ares, on the same readings: a TEMP build ran the old pipeline beside
  the new one at every call (the old sync, the heard time with the looped
  flag): 1.57 M decisions on the hard clip NTSC and PAL and 2014-05-11,
  0 differences.
- Sync test: every old line identical on the host; new checks for the
  wrapped mixer, the first sample, and the latencies (a mixer 0.3 s ahead
  and three frames queued put the same frame on screen at every vblank as
  0.1 s and one: cadences, both seams, the first pass).
- ares against fc6317f (hard clip NTSC and PAL, 2013 PAL, 2014-05-11
  NTSC, hash build): frame-log summaries and hold histograms identical,
  frame hash identical (942 frames, 2fe70bd0), ares sync test identical
  line for line (plus the new lines); A/V pass starts within 0.1 ms, steady
  medians the same except PAL +10.7 → +10.5 ms (taken over a different set
  of frames: which vblanks fall mid-mix moved, 29 → 25 unknown).

**Finer than the histograms.** An A/V dump (HI_AV_DUMP: the vblank at
which each frame appeared) shows what the hold histograms can't: on the
NTSC hard clip, the frames held 1 (30 fps drifting against 59.826 Hz: one
in ~80, where a frame's time crosses a vblank's) move by a frame or two
between builds. fc6317f against 6e9acbc, at 6 of the 12; this step
against fc6317f, at the same 6, the other way. The frame's time is within
about 0.1 ms of the target there (the drift is 0.1 ms a frame), so reading
the latencies a few µs or a scanline (63 µs) differently tips it. The
shadow build above shows the arithmetic agrees on identical readings;
what moves is when the readings are taken. Every other frame appears at
the same vblank.

**The 936 of 937** (the latency switch, fc6317f): it's the last frame of
the run. f93 of the tenth pass appeared at vblank 1876 at 6e9acbc; at
fc6317f the run stops before it appears (the harness ends the run when
the next pass's frame 0 comes due, which now happens a vblank sooner).

## 2026-10-18 (afternoon): the latency pair

Branch `clock`; fork 9d668dd, 8e077cd; d97f4d7. The two questions the
clock asks libdragon, in seconds, as a pair:

- `audio_get_output_latency()`: until a sample written now is heard. It
  replaces `audio_get_unplayed_samples` (same count, divided by the output
  frequency). The speaker and the A/V log use it. Shown unchanged against
  269bb53: frame holds, frame hash and sync test identical; A/V within the
  noise floor (PAL pass starts all 0.2 ms earlier, as the vine_sync commit
  also moved them: the start lands at a slightly different moment). The
  float arithmetic differs from the integer one by under 0.002 samples.
- `display_get_output_latency()`: until a frame obtained next and shown at
  once appears: the next vblank that can show a frame, plus one for every
  frame queued ahead of it (still being drawn, or shown and waiting).
  Which vblanks can show a frame is one function in display.c now
  (`vblank_shows_frame`: full interlace's second field can't; the fps
  limit drops some), used by the vblank handler and by the latency.
  Nothing calls it yet.

**It doesn't agree with `renderer_lead`, so the loop still uses
`renderer_lead`.** Compared at every call in a run: whenever the frame
drawn last is still queued (the RDP still drawing it, or drawn and
waiting for its vblank), the display says one vblank more, and it's
right: with two framebuffers the next frame can't be drawn until that
one is up. That's 3% to 16% of calls depending on the run (6% NTSC hard
clip, 16% PAL hard clip). Otherwise the two agree to the scanline step
(63 µs; they were read a few µs apart). Never 2 vblanks.

What the switch would do: a frame could come due a vblank earlier, but
it then waits for the framebuffer and goes up at the same vblank, and
the target of the decision (heard time at that vblank) is the same
either way. Measured with the switch made (not committed): frame log,
frame hash and sync test identical; A/V medians within noise; the hash
build's seam frame flips f92/f93 as it always does. So it's the true
answer and costs nothing measurable, but it changes when the decision is
taken. Nelson's call.

**Switched** (Nelson's OK, afternoon): the loop passes
`display_get_output_latency()`; `renderer_lead` and `vblank_period` are
gone, and the renderer's two-framebuffer assert now gives only the U/V
buffer's reason. When the previous frame hasn't flipped yet, the decision
is now taken a vblank earlier; no visible effect against 6e9acbc: frame
log, frame hash (942, 2fe70bd0) and sync test identical on every run. The
A/V log saw one frame fewer appear on the NTSC hard clip (936 of 937, one
fewer held 2, the seams and first frames the same; most likely the last
frame at the run's end, not checked), and the PAL
steady median moved 11.1 → 10.7 ms with the pass starts 0.3 ms later
(where the vblanks fall against the mixes moved; 0.4 ms of a 20 ms field).

## 2026-10-18 (midday): the clock follow-up

Nelson's review of `clock` (Sunday morning, from the Waymo and the gate)
left a list; this is that list, except the player's shape, which is
proposed first and not built yet. Branch `clock`; fork branch `clock`.

- **Words** (705ff2f): audio and video; the unit of video is a frame
  (libdragon's `video_frame_t`); "picture" only inside the decoder; the
  renderer counts draws. DESIGN's Vine story says the same, with a
  paragraph naming them. The picture hash is the frame hash
  (`HI_FRAME_HASH=1`, "frames: N hash=H").
- **The Vine's sync** (9243aea): `src/vine_sync.c` replaces `vine_rule.c`.
  The Vine tells it where the audio and the video have reached and asks
  whether the next frame is due (`vine_sync_audio_reached`,
  `vine_sync_frame_due`, `vine_sync_video_reached`). Both pass bits
  (bool) and both wraps live there, each wrap noticed in one place the
  same way (its position went back). It starts before frame 0, in pass 0.
  The test drives those three operations as `vine_advance` does, and runs
  on the host: `make sync-test-host` (milliseconds); `make sync-test` is
  the ROM.
- **`vine_advance` top to bottom** (7d6c142): no single-caller helpers, no
  side effect in a condition.
- **The renderer** (82e8529): `renderer_lead`'s comment says what it does
  and that it assumes two framebuffers; `renderer_open` asserts two (the
  lead and the blit's one U/V buffer); `vblank_period`;
  `renderer_release_drawn`.
- **`audio_get_unplayed_samples`** (fork 1183757; 6de197b): libdragon
  counts the samples the AI hasn't played, leaving out a buffer it just
  finished exactly as its interrupt handler does (FULL clear: one slot
  done; BUSY clear: the other). The speaker and the A/V log call it; the
  register addresses and the "just switched" guess are gone.
- **DESIGN rule 6** (fbdc256): the project is application code; anything
  generic goes in the fork, in its subsystem, upstream-shaped.

**How "no behavior change" was shown.** Byte-identical ares logs aren't
on offer: the pure rename alone moves emulated timing by a sample or two
(code and strings move), so each commit was compared with that rename as
the noise floor, on the hard clip NTSC and PAL, 2013 on PAL (25 fps on 50
Hz), 2014-05-11 on NTSC (audio 22 ms longer), the hash build and the sync
test. Final against the baseline (347b17e):

| run | held (base) | held (final) | A/V median, p95 | self-check |
|---|---|---|---|---|
| hard clip, NTSC | 1:12 2:924 | 1:12 2:924 | +8.1, +15.9 ms (same) | 0 steps off |
| hard clip, PAL | 1:319 2:616 | 1:319 2:616 | +10.9, +19.4 / +19.5 | 0 |
| 2013, PAL | 1:11 2:1628 | 1:11 2:1628 | +10.2, +18.9 / +18.8 | 0 |
| 2014-05-11, NTSC | 3:5 4+:4 (the seam) | 3:5 4+:4 | +8.4, +16.0 (same) | 0 |

The frame hash is unchanged (942 frames, 2fe70bd0) and the sync test's
output is line for line the rule test's. The one wobble: the hash build's
last frame at a seam flips between f92 held 2 and f93 held 1 from build
to build (the hard clip's audio is 21.9 ms short, so its last frame sits
on the edge), and it did so for the pure rename too. The sync itself was
checked against the old rule directly: a host fuzzer fed both the same
random turns (24-30 fps on 50-60 Hz, audio up to 60 ms longer or shorter
than the video, turns at random moments in the field, a decoder 1-4x real
time with stalls): 7.3 million decisions, 0 differences.

**Found: code layout moves decode time by ~20%.** The renderer commit
(comments, a rename, one assert) made decoding ahead 21% slower in ares
(17.98 to 21.84 ms per frame, idle 13.3 to 9.4), and pre-roll 43 ms
later; the next commit put it back to the digit. Nothing in the decoder
changed: the VR4300's caches are direct-mapped, and moving code moves
which hot loops evict each other. So a decode-time difference between two
builds means little unless it's bigger than this. Worth a look later
(where libdragon's hot decode loops land; aligning or ordering them).

**A mixer loop count: not added.** The mixer wraps a looping channel's
position in two places (`mixer_advance` for resident or cached loops,
`mixer_large_loop_wrap` for streamed ones), so a per-channel count of
loops would be easy to keep. It would replace the speaker's `looped` flag
(the mixed position going down) with the mixer's own count. But the sync
would still notice the audio's wrap from its time going back, as decided,
so the wrap would still be noticed in two places, not one. For one place
the speaker would hand the sync an unwrapped time (seconds since the
start) and the sync would take the pass from it by division: a change to
the sync's shape, for Nelson to decide.

## 2026-10-17 (night): step 4: the heard clock

Branch `clock` (hi-player d2118da, off main 912aa3c; fork `clock`
06608f5, off `hi-player` e6604ba). Built as in the story shown to Nelson
(20:32), with his two changes: there's no separate must(v), since `vine_advance` takes
what it needs itself, never waits, and says whether a newer picture is now
current (when the decoder is behind it says no, the current picture is
held, and the loop's spare time decodes first); and `vine_head` became
`vine_current_frame`. Frame 0 waits for its sound (Nelson: yes). The Vine
takes and releases pictures, no peek; the offset dial starts at 0.

**The loop** (`src/player.c`; the helpers carry the frame budget):

    pre_roll(v);
    start(v);                   // speaker_play(vine_sound(v)); vine_start(v)
    while (true) {
        pump();                 // mix, take pictures back from the RDP
        if (!advance(v)) {      // vine_advance(v, speaker_heard(), renderer_lead())
            spare(v);           // decode ahead and load, both, every turn
            continue;
        }
        (the harness: a new pass when the current picture's pass bit flips; ten, then stop)
        draw(framebuffer(v), vine_current_frame(v));
    }

**The rule** (`src/vine_rule.c`, a pure function; `vine_advance` applies
it at heard + lead + dial):

    double rule_time(rule_picture_t picture, rule_sound_t sound, double fps) {
        double t = picture.index / fps;
        if (picture.pass == sound.pass) return t;
        // A pass apart. The one earlier in the loop is the one that wrapped.
        if (t < sound.time) return t + sound.loop;   // the picture is a pass ahead of the sound
        else return t - sound.loop;                  // the sound is a pass ahead of the picture
    }
    bool rule_due(rule_picture_t picture, rule_sound_t sound, double fps) {
        return rule_time(picture, sound, fps) <= sound.time;
    }

A picture's pass bit flips when its index goes down (`rule_place_after`);
the sound's when heard goes down by more than half a loop (`hear` in
`vine.c`). Never more than half a loop apart, so "a pass apart" is never
ambiguous.

**What else changed.**
- *Speaker:* plays the sound once, and it loops by itself (wav64 loop: the
  loop is the audio's length, from its header). `speaker_heard()`: seconds
  heard within the loop, to the sample: the mixer's position minus what's
  still in the AI's buffers (the queued ones, and the current one's length
  register), read with interrupts off, the A/V log's arithmetic, now
  shared (`speaker_unheard_samples`). Negative before the first sample;
  negative after the mixer has gone round means the previous pass's tail
  is still coming out, so the loop's length is added (the wrap is where
  heard goes down). `speaker_time` and its -1 are gone.
- *Renderer:* `renderer_lead()`, how long until a picture drawn now
  appears: the time to the next vblank, from where the display is in its
  field (the VI's current half-line against its total; libdragon's vblank
  interrupt is at line 2), with no allowance for drawing (below). The fps
  limiter is gone: a picture is shown (`display_show` from the RDP's
  callback) at the vblank after the RDP finishes it. The RDP's time per
  frame is measured and printed at close.
- *Vine:* current and next, each taken with a reference and released;
  `vine_advance(v, heard, lead)`, no libdragon `video_sync`.
- *Fork:* `video_take_frame` replaces `video_next_frame` (take/release,
  DESIGN change C; no compatibility wrapper). fmv.c takes and releases;
  the videoplayer example only calls `fmv_play` and links (its clip can't
  be downloaded here). Two-decoders takes and releases too.
- *A/V log:* offsets and self-check steps are taken the short way round the
  loop (the sound no longer restarts), and it now prints how long pictures
  stayed on screen: the first ones, the last of each pass, and all.
- *Rule-test ROM* (`make rule-test`, `make ares-test-rule`).

**The rule's tests** (`src/rule_test.c`: a simulated display, sound and
decoder around the real `rule_due`; ares and host agree, RULE TEST PASSED):

| test | result |
|---|---|
| 30 fps on 60 Hz | every picture held 2 (118 shown) |
| 24 fps on 60 Hz | 3,2,3,2,... (47 held 3, 47 held 2) |
| 30 fps on 50 Hz | 2,2,1,... (79 held 2, 39 held 1) |
| 25 fps on 50 Hz | every picture held 2 (98 shown) |
| 30 fps on 59.826 Hz (drift) | 2998 shown: 18 held 1, the rest 2, none let go |
| seam, audio 21.9 ms shorter (hard clip, 94 pictures) | away from the seam all 2; the last picture held 1 at 4 seams, let go at 2 |
| seam, audio 22.2 ms longer (2014-05-11, 170 pictures) | away from the seam all 2; the last picture held 3, 3, 4, 3, 3 |
| late decoder (pictures 40-49 ready only at picture 50's time) | picture 39 held 22 vblanks, 40-49 let go, 50 shown, then all 2 |
| first pass (sound's first sample at 150.3 ms) | frame 0 up at the first vblank after it (16.4 ms after), held 2, then 2 |

The places check the pass bits and both wraps (picture a pass ahead of the
sound, and the sound a pass ahead of the picture).

**Found: an allowance in the lead made pictures early.** The first build
allowed 4 ms for drawing (a picture drawn closer to a vblank than that
would appear at the one after). Offsets came out -16.6 to +4 ms (median
-8): a field early. A TEMP build logged heard + lead at every draw
against the heard time the A/V log saw when the picture appeared: 92%
appeared exactly one field (16.6 ms) before the lead said, the rest as
said. Why: heard + lead jumps by a field where the allowance starts, so
that's the moment pictures come due, 4 ms before a vblank, and the RDP
needs only ~1.4 ms: they make that vblank. With no allowance a picture
comes due at a vblank and has the whole field to be drawn; only one drawn
in the last couple of ms before a vblank (the loop busy) would appear a
field later than said. None did (show-to-appear 1 vblank for every
picture). (The first build also kept the time of the last vblank with a
vblank handler: libdragon allows 4, and the display, the joypad, the
frame log and the A/V log already use them, so it asserted. The VI's line
counter needs none.)

**Measured** (ares, hard clip 2016-05-01, 10 passes; the normal build
unless said; on screen from the A/V log's appearances):

A/V offset, heard time minus the picture's time when it goes up (positive:
the picture after its sound):

| | before (steps 2-3) | NTSC | PAL |
|---|---|---|---|
| start (pass 0, frame 0) | -103 (PAL -120) | +15.4 | +11.7 |
| seams (frame 0, passes 1-9) | -112 to -127 (PAL -79 to -139) | +1.2 to +16.2 | +3.6 to +17.9 |
| steady (frame 3 on), median | -85 to -120 by build and pass phase | +8.1 | +10.9 |
| steady, min to max | (p5 to p95: -133 to -99) | +0.1 to +16.8 | +0.1 to +20.0 |

("Before": the afternoon's table, "the clock, measured and read", and
step 3's medians.) The picture-hash build: start +16.0, steady median
+8.2, 0.0 to +16.8. Between 0 and a field, by the rule: a picture goes up
at the first vblank at or after its time, so the offset is the wait for
that vblank, spread evenly over the field (median half a field). The
seams' frame-0 offsets step 1.8 ms a pass on NTSC (the loop, 3.1114 s,
isn't a whole number of fields). The heard clock's self-check: 0 of ~900
steps off by more than 1 ms. The dial at -8 ms would center the offsets
on 0 (±8), if wanted.

What ares can't show: the A/V log sees the sample at the DAC and the
field the VI scans out next. ares presents the field at once; a TV scans
it top to bottom over ~16 ms (the picture's middle ~8 ms after the vblank)
and may add its own processing delay; and the host's audio output has
latency of its own. That's the clapperboard's to measure (DESIGN item 6),
and the dial's to correct.

Held, on screen (the frame log says exactly the same now):
- *NTSC:* held 1:12 2:924 3:0 4+:0. Frames 0-5 of the first pass all 2.
  The seam: the hard clip's audio is 21.9 ms shorter than its 94 pictures,
  so the last picture is shortened, held 1 at 6 seams, and let go at the
  other 3 (picture 92 held 2, then frame 0: the frame log's 3 skips). The
  other 6 held 1 are the refresh drift (59.826 Hz: one every ~172
  pictures). Nothing held 3. Hash build: the same counts.
- *PAL:* held 1:319 2:616 3:0: the 2,2,1 cadence (frames 0-5: 2 1 2 2 1
  2); 4 skips, all at seams (the last picture let go).

Frame 0 and its first sample: frame 0 goes up at the first vblank after
its first sample comes out, 15.4 ms after it on NTSC, 11.7 on PAL (16.0 in
the hash build): within a field, as the rule says.

Start latency (open to frame 0 on screen): ready 107.5 ms after open
(step 3: 148.4), frame 0 drawn at 260.9 (step 3: 150.1), on screen at the
next vblank (every picture appears one vblank after it's drawn), so by
277.6 ms against step 3's 166.8: about 110 ms more. Pre-roll got 41 ms
quicker (not chased: a pre-roll turn does what step 3's did, mix, load,
take back, decode, but decodes before loading now; step 3's builds
already differed by 35 ms here, normal against hash), and then frame 0
waits ~153 ms for its sound: the 10 AI buffers of 512 samples (160 ms)
mixed at the start come out first. Fewer AI buffers would shorten that,
16 ms each.

Pictures: the first 941 the Vine takes hash to 1d600477, the same as
steps 1-3 (a TEMP print at 941; the hash build itself prints 942
2fe70bd0: the Vine holds the next picture too, so it has taken one more by
the end).

The rest:
- *Streams:* wav64 140 transfers, fe3c2f22 (139, 544a37ca before: the sound
  no longer restarts each pass); m1v 783, 3b829692; one blocking read each
  (the opens), in every build. Card set 60258b94.
- *The RDP:* 937 pictures lent, 937 taken back (PAL 936; the hash build
  937). A frame takes it 1.38 ms on average, 2.63 at the most (PAL 1.45 and
  2.55).
- *Frame budget* (ms per 33.3 ms frame): decoding ahead 17.9, idle 13.3,
  taking 0.5 (before, poll-room's runs: ahead 21.3, next 0.5, idle 10.1).
- *Stream test* passes (card trace 7e701feb).
- *Two-decoders* passes: every pair as alone (the different-matrix ones
  too), refs (a) and (b). Timing as before: 18.00 and 15.73 ms per picture
  alone, 18.69 and 17.39 in turns (step 3: 18.03 alone, 18.6-18.7 and
  17.3 in turns). The test now releases each frame as soon as it has
  hashed it, so its decoders may run 4 ahead instead of 3 + 1; a variant
  holding the last frame until the next take, as `video_next_frame` did,
  gives 18.78 and 17.47. (A first run, with an earlier build of this
  branch, printed 20.9 and 18.8 in turns; not reproduced since.) Also
  fixed: the test's printout overflowed past 11.45 s (`TICKS_TO_US` in 32
  bits): that first run printed 0.75 ms per picture for hard + hard.
- All ROMs build clean (cart, fake, stream test, two-decoders, rule test,
  with and without HI_PICTURE_HASH), and the fork's own videoplayer links.

**Found by the rule's tests: audio longer than the video.** Shorter audio
(the hard clip) shortens or lets go of the last picture: invisible. Longer
by more than a vblank (2014-05-11, +22.2 ms) holds the last picture 3,
sometimes 4 vblanks at every seam (the sound's tail plays under it): a
visible stall by the definition of done. Not the default clip. Remedies:
trim the sound's loop to the video's length (wav64's loop end, once the
video's length is known from the first pass: only possible when the audio
is longer, which is the case that needs it), or pad/trim at encode.

## 2026-10-17 (night): poll-room: decoding ahead makes its own room

Branch `poll-room` (hi-player 9f48f13 and 72f1cae; fork `poll-room`
e6604ba, on step 3's 42797e2, off `hi-player` 87f6de8). Nelson approved
(20:00) the three follow-ups to step 3's open question, after reading
42797e2: make `mpeg1_poll` readable, add the assert it was missing, and
fix the instrument the fix had disturbed.

**1. `mpeg1_poll` reads as its reasons for being stuck**, one per line, in
order, no side effect inside a condition:

    if (plm_video_poll(mp1->v))
        return 1;
    // Stuck. A full picture queue is a reason: wait for a frame to be taken.
    if (plm_video_out_full(mp1->v))
        return 0;
    // Otherwise the bitstream buffer may be full of bytes already decoded:
    // make room, and try once more. [...] Only when stuck: making room
    // copies every byte not yet read, too costly for every step.
    if (!mpeg1_make_room(mp1)) {
        mpeg1_assert_picture_fits(mp1);
        return 0;
    }
    return plm_video_poll(mp1->v) ? 1 : 0;

**2. A picture too big for the buffer asserts, instead of a silent wait.**
`mpeg1_make_room` returned true whenever the buffer was full, even when
every byte in it was still unread (nothing to discard), so the retry could
loop forever. It now says whether it made room. When it can't, the buffer
is either not full (waiting for data, normal) or full of one compressed
picture that will never fit: `mpeg1_assert_picture_fits`, the assert taking
a frame already had, now one helper for both paths. Tested: with the
bitstream buffer cut to 4 KB (temporary, `video_parms_t::reader_buffer_size`),
the hard clip stops in pre-roll, where only decoding ahead runs, with
"unread < b->capacity" ("too small for a compressed picture"), before
"pre-roll: ready" prints. Without the assert that run would wait forever.

**3. The picture hash is a build option, and never waits on the RSP.**
`make fake HI_PICTURE_HASH=1` (include/picture_hash.h, src/picture_hash.c;
the scratchpad patches hashpatch3/4.py are retired). The old instrument
hashed each picture right after the Vine took it, after an `rspq_wait`:
waiting on *everything* queued on the RSP, which is more the further the
decoder runs ahead. That's why 42797e2 made the hash build hold 18-21
frames for 3 vblanks: the instrument measured by stopping the world, and
the fix put more in flight. Now a picture is hashed once the RDP has
finished a frame queued after the picture was taken: the RSP runs one
queue in order, so the picture was decoded by the time it reached that
frame's commands. The hash holds a reference to the picture until then
(a drawn picture: exactly as long as the renderer holds it, so no extra
wait), reads it uncached (the data cache may hold lines of whatever that
buffer held last time), and hashes in the order taken (display order,
skipped pictures too), with the same FNV-1a, so the numbers stay
comparable. Hooks: the Vine (a picture taken), the renderer (a frame
queued, frames drawn), the loop (finish after `renderer_close`).
- *Proof against the old instrument*, the same code (main 3d30477, fork
  87f6de8, no poll-room), hard clip, NTSC: old 941/1d600477, new
  941/1d600477.
- *Compiled out it costs nothing:* the normal build's .text is the same
  size and differs in six instructions, all assert line numbers (`li
  a1,N`) moved by the added `#include`s. (9f48f13's message says four;
  it's six.)
- Without poll-room the new hash build held 0:5:933:1:0 (old instrument:
  0:5:934:0:0); the 1 is frame 0's log "held 3", on screen 2 (it appeared
  at vblank 8, frame 1 at 10: the A/V log's appearance dump).

**Measured with poll-room** (hard clip, ares, fake SD; K is the pictures
waiting before the start, 2 as built; "on screen" read from the A/V log's
appearance dump, HI_AV_DUMP):

| build | K | ready / frame 0 drawn (ms after open) | held 0:1:2:3:4+ | first pass, on screen |
|---|---|---|---|---|
| normal NTSC | 2 | 148.4 / 150.1 | 0:5:934:0:0 | all 2 |
| padded layout | 2 | 148.4 / 150.1 | 0:5:934:0:0 | all 2 |
| picture hash | 2 | 113.6 / 115.2 | 0:5:934:0:0 | all 2 |
| PAL | 2 | 147.8 / 149.5 | 0:316:623:0:0 | f0 2, then 2,2,1 |
| normal NTSC | 3 | 193.2 / 197.5 | 0:6:933:0:0 | all 2 (the log: f0 1) |
| picture hash | 3 | 147.0 / 151.2 | 0:5:934:0:0 | all 2 |
| normal NTSC | 4 | 228.7 / 230.9 | 0:6:933:0:0 | all 2 (the log: f0 1) |
| picture hash | 4 | 173.2 / 175.4 | 0:5:933:1:0 | all 2 (the log: f0 3) |

- **Normal playback is unchanged by poll-room:** frame events e5ad1458 and
  held 0:5:934:0:0, the same as the same code with the fork without it;
  the padded build plays identically.
- **No frame held 3 in steady state in any build** (with the old
  instrument, 18-21 in the hash build). The "held 1"/"held 3" for frame 0
  in some rows are the frame log counting draws, not the screen (on the
  "Reads badly" list): on screen frame 0 is held exactly 2 at K = 2, 3 and
  4 in every build, PAL included.
- **K = 3 and 4 no longer hang.** K stays 2: on the normal build 3 and 4
  only add 45 and 80 ms before frame 0, and 2 is already clean.
- **Pictures** 941/1d600477 in every hash build (K = 2, 3, 4). The hash
  build's frame events with poll-room, 53fc7cc9, are the old instrument's
  without it.
- Streams: wav64 139 transfers, 544a37ca, everywhere; m1v 775-777 (only
  the count at close moves); one blocking read each (the opens). 940
  pictures lent, 940 taken back, everywhere. A/V steady medians -92 ms
  (normal), -85 (hash), -88 (PAL), within the ranges seen before.
- Stream test passes (card trace 7e701feb). Two-decoders: every pair as
  alone, the different-matrix ones included; tests (a) and (b) pass;
  18.03 ms per picture alone, 18.71 in turns.
- All four ROMs build clean, with and without HI_PICTURE_HASH. (The fork's
  own build prints one warning, libdragon's rdpq.c:854 unused variable,
  not ours.)

## 2026-10-17 (evening): step 3: pre-roll

Branch `pre-roll` (hi-player 94441cb; fork `pre-roll` 87f6de8, off
`hi-player` 470c33e). Built as in the story Nelson approved (18:29): the
Vine is started only when it's ready. Before the loop, the player makes
it ready (`while (!vine_ready(v)) { pump(); work(v); }`), with nothing
on screen and no sound; then today's loop runs unchanged (today's clock,
"frame 0 restarts the sound", libdragon's `video_sync`).

    bool vine_ready(vine_t *v) {
        return video_frames_waiting(v->video) >= VINE_READY_PICTURES &&
            hi_stream_cached_ahead(v->sound_stream) >= VINE_READY_SOUND_BYTES;
    }

**What it needed.**
- *Fork:* `video_frames_waiting(v)`, the frames `video_poll` has decoded
  that `video_next_frame` hasn't returned; the one it last returned isn't
  counted. MPEG-1 counts its output queue; other codecs assert (they can't
  count, and answering 0 would make a player wait forever).
- *Streams:* `hi_stream_cached_ahead(s)`, the bytes cached from the read
  position on (exact at the file's short last unit, going round the file).
  To reach the sound's stream without a hack, the Vine now opens and closes
  its own two streams, and a reader wraps a stream its owner opened
  (`hi_stream_video_reader(s)`, `hi_stream_wav64_reader(s)`); the reader's
  close still prints the stream's stats, in the same format and order. A
  stream keeps its name (for that line) and accepts the `sdhi:/` prefix,
  which the reader used to strip. two_decoders.c opens its streams the
  same way.
- *The sound's threshold:* one unit (4 KB, 250 ms) cached past its reader.
  Derived from where the extra blocking read came from: without pre-roll,
  a TEMP log of the sound's reads showed it reading 576 bytes at a time,
  ~265 apart (16 KB/s), starting at byte 480 when the sound starts; it
  blocked at byte 3593, ~200 ms after the start, on its second unit,
  because the loader (least runway first) kept serving the video while the
  decoder filled its queue. Pre-roll removes most of that catch-up (up to
  2 pictures are left, ~40 ms), and a unit is the smallest amount the cache
  deals in that covers it. On the hard clip it never binds: with it at 0,
  the same runs are ready at the same moment, with the same one blocking
  read.

**Choosing K** (ares, hard clip, NTSC; "F0" are the first pass's first six
pictures, frame-log holds, which count draws; "held 3" is anywhere in the
run). Builds: *normal* (the frame-event hash and the F0 print patched in),
*hash* (every picture hashed too), *padded* (normal plus 512 bytes after
player.c's start, to move the code), *plain* (nothing patched).

| K | ready after open | F0 holds (normal / hash / padded) | held 3 (n/h/p) |
|---|---|---|---|
| 0 (no pre-roll) | 20 ms; frame 0 drawn at 104 | 3 3 2 3 2 3 / 3 2 2 2 3 2 / - | 4 / 2 / - |
| 1 | 102 ms (78 hash) | 3 2 3 2 2 3 / 2 3 1 3 2 2 / as normal | 3 / 2 / 3 |
| 2 | 147 ms (109 hash, 106 plain) | all 2 / all 2 / all 2 | 0 / 0 / 0 (plain 0) |
| 3 | hangs | | |
| 4 | hangs | | |

- **K = 2**: frame 0 on screen for exactly 2 vblanks and nothing held 3,
  in every build, plain included. In the plain build the frame log says
  frame 0 "held 1": frame 1 was drawn a vblank after frame 0, because both
  framebuffers were free. The screen still held frame 0 for 2. The A/V
  log's show-to-appear counts say so (one more 1-vblank latency than the
  drift's five, no 3s; frames appear in order, one per usable vblank), and
  a build that dumps every appearance showed it directly in a run where
  the log said "held 1": frame 0 appeared at vblank 12 (one after it was
  drawn), frame 1 at 14.
- **K = 1** isn't enough: frame 1 is still decoded in a race with the
  clock (held 3 at the start in every build).
- **K = 3 and 4 hang.** 3 pictures waiting means I, P, B, B decoded, and
  decoding the second B needs the next picture's start code in the
  decoder's 32 KB bitstream buffer: byte 33,293 on the hard clip. In
  reader mode only taking a frame makes room in that buffer
  (`mpeg1_next_frame_status`); decoding ahead doesn't, so pre-roll stalls
  for good. Every clip fits K = 2 (worst 2015-11-23, 25,928 bytes) and all
  but the hard clip fit K = 3. A fix (fork branch `poll-room`, 42797e2):
  `video_poll` makes room too, only when stuck with room in the picture
  queue. With it, K = 3 and 4 work (ready 195 and 231 ms; frame 0 on
  screen for 2, the log saying "held 1"; held 3: 0 in normal and padded),
  and the normal build plays exactly as without it (K = 0: the same
  frame events, fdcc8096). But the hash build then holds frames 3 vblanks
  in steady state (18-21 per run, at any K, against 0-2 without it): its
  `rspq_wait` per picture waits on the deeper decode-ahead the fix allows.
  Not merged; for Nelson to decide (below).

**The start latency:** frame 0 drawn 104 ms after open without pre-roll
(the take loop decodes frame 0 itself); with K = 2, 107-148 ms depending on
the build (ready at 106-147; frame 0 is drawn 1.5-6.5 ms after). That's
what a flip would cost if a neighbor weren't made ready in advance.

**Blocking reads:** the sound's extra one is gone. Before: wav64
blocking=2 in step 2's own runs in these builds (base, normal and hash)
and in K = 0; after (K = 2): 1 in every build, the open's (the header). The
video's 1 is its open too.

**The rest, against step 2** (K = 2):
- *Pictures:* 941/1d600477 (hash build).
- *Streams:* wav64 139 transfers, 544a37ca, identical everywhere. m1v: hash
  build 780/9c13e482, normal 774-782 (a transfer is always the next unit,
  one at a time, so only the count at close moves: the loader a little
  further ahead, or not).
- *Card set:* hash build 80c05c4a (step 1/2's), plain ac5d4136 (step 2's
  normal run after frames-know-their-decoder), PAL 1d46efb6 (step 2's).
- *A/V steady median:* -90 ms (hash), -120 (plain), -87 (PAL): in the
  ranges each build shows on step 2 itself (in the same harness: -115.5
  normal, -86.6 hash). It moves with the phase each pass's restart lands
  at, not with pre-roll.
- *PAL:* held 0:0 1:316 2:623 3:0 4+:0; frame 0's 1 is PAL's 2,2,1 cadence
  (30 fps on 50 Hz), no 3s.
- 940 pictures lent to the RDP, 940 taken back. Stream test passes (card
  trace 7e701feb). Two-decoders: every pair as alone, the different-matrix
  ones included; tests (a) and (b) pass.
- Frame events differ, as they must: the start is different.

**For Nelson to decide: the fork's `poll-room` fix.** Without it, being
ready depends on the clip: K pictures in decode order must fit the 32 KB
bitstream buffer, and a clip with a bigger first GOP would make pre-roll
wait forever (no assert says so). Neighbors decoding ahead with nothing
taken (flipping) hit the same wall. With it, that's gone, and the normal
build is unchanged, but the picture-hash build, our picture-identity
instrument, stops being a clean timing reference (its `rspq_wait` per
picture). Options: merge it and hash pictures where the CPU doesn't wait
on the RSP; leave it out and assert in `mpeg1_poll` when stuck on a full
buffer (so it fails loudly); or raise the bitstream buffer (32 KB per
decoder, three decks).

## 2026-10-17 (evening): frames know their decoder

Nelson, reading step 2: `picture->video, &picture->frame` is a code smell;
`vine_picture_t` existed only so the renderer could pass the decoder to
`video_frame_ref`. Fixed at the root, in the fork (470c33e on branch
`frame-owner`): `video_next_frame` stamps each frame with the video it came
from (`video_frame_t::video`, next to `picture_id`), and
`video_frame_ref(frame)` / `video_frame_unref(frame)` take only the frame.
In hi-player (27fd131, on `vine`): `vine_picture_t` is gone, `vine_head`
returns a `const video_frame_t *`, the renderer lends plain frames, and
`renderer.h` no longer includes `vine.h`. The fork's videoplayer example
still compiles (its sample video can't be downloaded here).

**Proof** (ares, hard clip, against step 2):
- *Picture-hash build:* identical to step 2: pictures 941/1d600477, frame
  events e7c6e308, held 0:5:932:2:0, m1v 777/185bddf7, card set 1d46efb6,
  940 lent / 940 taken back.
- *Stream test:* identical (every stream trace, card trace 7e701feb), passes.
- *Two-decoders ROM:* every pair as alone, the different-matrix pairs
  included; tests (a) and (b) pass (the held picture's buffer reused 1
  picture after its release).
- *Normal build, NTSC:* not identical to step 2: held 0:5:933:1:0
  (against 0:5:934:0:0), frame events 1e3b1663, m1v 782/3e0ae025 (780),
  card set ac5d4136; 940 lent / 940 taken back; A/V steady median -115.8
  ms (-115.6). The one frame held 3 is **L0 f1, the clip's start** (DESIGN
  item 4, pre-roll): found by changing only the constant in frame_log.c's
  "print frames held 4+" to 3, which keeps the code the same size, and that
  build reproduced the run exactly (same frame-event hash, same 782
  transfers). The same code with frame_log.c made longer (a held-3 print
  added) plays exactly step 2's numbers (29136540, held 0:5:934:0:0, m1v
  780/9c13e482). So it's code layout moving the start's race, as seen
  before (2026-10-17 morning, "the frame held 3"); the video stream's two
  extra transfers are the loader a little further ahead at close (one
  transfer per unit, always the next unit in the run, so the first 780
  are step 2's).

## 2026-10-17 (evening): step 2, the player as one Vine

Branch `vine`, on main 26d7d92 (fork 3dbaa98, unchanged). Built as Nelson
approved the story (17:46): today's behavior in the shape DESIGN's Vine
story describes. No behavior change: same clock (the mixed position),
same libdragon `video_sync`, same "frame 0 restarts the sound" (now in the
loop), same fps limiter, same wait, step 1's lending to the RDP.

**The pieces.**
- `src/vine.c` (`include/vine.h`): the decoder, the sound, their two
  streams (opened into a deck's memory), the clock. `vine_open`,
  `vine_close`, `vine_info`, `vine_work`, `vine_advance(v, time)`,
  `vine_head`, `vine_sound`, `vine_start`. It never draws and never
  touches the mixer; it logs a picture it lets go (`frame_log_skip`).
- `src/renderer.c`: the blitter, the framebuffers, the fps limiter, and
  the pictures lent to the RDP (moved from player.c as they were).
  `renderer_open/close`, `renderer_framebuffer`, `renderer_draw`,
  `renderer_take_back`.
- `src/speaker.c`: the mixer channel. `speaker_mix`, `speaker_play`,
  `speaker_stop`, `speaker_time` (seconds of the playing sound, mixed, as
  today; negative when no sound plays, which is today's "no clock").
- The deck (`vine_deck_t`): the memory a Vine plays from, allocated once
  by its owner. For now the two streams' caches.
- `src/player.c`: the loop, `hi_video_play`:

        while (true) {
            pump();
            take_picture(v);                                // must
            int index = vine_head(v)->frame.index;
            if (index == 0 && !start_pass(&passes, last_index)) {
                break;                                      // ten passes played
            }
            last_index = index;
            mix();
            surface_t *fb = wait_for_framebuffer(v);        // may
            draw(fb, vine_head(v));
            if (index == 0) {
                restart_sound(v);
            }
            frame_budget_frame();
        }

  The helpers are the story's steps with the frame budget around them
  (the budget and the frame log are the loop's).

**Where the code differs from the story, and why.**
- *Slot is a deck* (`vine_deck_t`): a stream's cache is made of slots
  already (`num_slots`), and the deck's fields would have been "a slot's
  slots".
- *`vine_head` returns a `vine_picture_t`* (the frame and its decoder),
  not a `video_frame_t`: the renderer has to reference the picture
  (`video_frame_ref`), which takes the decoder. (Since gone: frames know
  their decoder, see "frames know their decoder" above.)
- *`vine_info`* is new: the renderer and the A/V log need the clip's size,
  colorspace and frame rate.
- *`renderer_framebuffer()`* for the story's `framebuffer_free()`: every
  renderer function starts with `renderer_`.
- *The pass check* stays where today's was: frame 0 of the eleventh pass is
  taken (and hashed: 941 pictures) but not shown, so the loop is
  `while (true)` with the break, not `while (passes < 10)`.
- One instrumentation detail moved: the frame log's loop marker uses the
  last picture *shown* before frame 0; today it was the last *taken*. They
  differ only if the last picture of a pass is let go; no run lets any go
  (skips 0).

**Proof** (ares, fake SD, 2016-05-01, against step 1's runs):

| | step 1 (26d7d92) | step 2 |
|---|---|---|
| NTSC frame events | 29136540 | 29136540 |
| NTSC held | 0:5:934:0:0 | 0:5:934:0:0 |
| NTSC streams | 544a37ca, 780 / 9c13e482 | same |
| NTSC card set | 80c05c4a | 80c05c4a |
| lent / taken back | 940 / 940 | 940 / 940 |
| pictures (hash build) | 941 / 1d600477 | 941 / 1d600477 |
| held (hash build) | 0:5:932:2:0 | 0:5:932:2:0 |
| m1v, card set (hash build) | 777 / 185bddf7, 1d46efb6 | same |
| PAL frame events | e59cb29e | e59cb29e |
| PAL held | 0:315:624:0:0 | same |
| PAL streams, card set | 544a37ca, 777 / 185bddf7, 1d46efb6 | same |
| memory (open / playing / closed holes) | 1,463 / 1,492 / 705 KB | same |
| stream test | passes | identical, passes |
| two-decoders ROM | passes | passes |

What differs, and why:
- *Card trace* (the order audio and video reads land): timing, as before;
  each stream's reads are identical.
- *Budget phases* move by up to 0.05 ms/frame (NTSC: other 0.14 -> 0.19,
  audio 0.88 -> 0.83, idle 13.68 -> 13.61; total 33.37 -> 33.36). The
  sync step now runs inside `take_picture` (FB_NEXT), and code moved.
- *Idle polls* 891,531 at 3 us each -> 1,665,676 at 1 us each: the same
  idle time, spun in cheaper polls. Code layout again (the poll's cost
  swings with where the code lands, NOTES "eager seeks").
- *A/V offsets*: same ranges (NTSC steady median -115.6 ms against -117.2,
  min/max -137.9/-94.7 against -136.8/-93.5; PAL -96.9 against -106.1,
  -144.3/-74.6 against -143.4/-74.3); the offset wanders with the
  display's pace (NOTES "the clock, measured and read").
- *Frame-event hash of the hash build* (e7c6e308): layout timing, as in
  every hash build; its held counts are identical.

**Next** (DESIGN, "Built so far, and next"): pre-roll (step 3), then the
new clock (step 4), then flipping (step 5).

## 2026-10-17 (evening): step 1, pictures with references

Branches `peek-pop` (fork, 85b7b7f, off `hi-player`) and `peek-pop`
(hi-player, dadaf93), for review. Step 1 of the Vine plan (DESIGN, "The
Vine: the story"): "a picture has two holders; whoever lets go last sends
it back to the decoder." Nelson is reconsidering the API's shape (peek and
pop, or take and release), so this builds the mechanism, which is needed
either way, under provisional names, and leaves the consumer side
(`video_next_frame`), h264, fmv.c and the examples as they are.

**The problem was real, every frame.** The blit queues commands the RDP
runs after the CPU has moved on, and `video_next_frame` gave the previous
picture back to the decoder at its next call. Counting, at that call,
whether the RDP had finished the frame that drew the previous picture: it
hadn't at **940 of 941 takes**. The decoder could then decode into a
buffer the RDP was still reading; whether it ever did depends on which
free buffer it picked and when the RSP got there. It worked because the
RDP is fast.

**The mechanism (fork, libdragon change C in DESIGN).**
- pl_mpeg's 0/1 lock per picture is now a reference count. The output
  queue references each picture it holds; the consumer the picture it took;
  `video_frame_ref` adds one, `video_frame_unref` drops it. A buffer is
  reused only at 0 (the existing redirect for I/P pictures and the
  free-buffer search for B already skip referenced buffers).
- Rewind drops the queue's and the consumer's references instead of
  clearing every lock, so a picture referenced elsewhere stays intact.
- Close asserts that nothing is still referenced (its memory is freed).
- The queue's capacity still counts the consumer's picture, as before;
  an extra reference only keeps a buffer busy.
- Only MPEG-1 implements it; `video_frame_ref` asserts for other codecs.
- A frame says which picture it is: the codec stamps `video_frame_t::
  picture_id` (pl_mpeg's buffer number) when it hands the frame out, and
  ref/unref use it directly (Nelson found the first version's lookup, a
  fake pl_mpeg frame holding only the Y pointer, hacky; follow-up commit).

**The RDP side (player.c, "Pictures lent to the RDP").** Presenting a
frame lends its picture: `video_frame_ref` when the blit is queued, and the
frame ends with `rdpq_detach_cb(rdp_frame_drawn, disp)` instead of
`rdpq_detach_show()`. The callback runs under interrupt when the RDP has
finished everything before the frame's full sync (rdpq.c,
`__rdpq_interrupt`, lines 425-447; rdpq_attach.c lines 174-186 for
`rdpq_detach_cb` and `rdpq_detach_show`): it shows the framebuffer, as
`rdpq_detach_show` did, and counts the frame as drawn. It never touches the
decoder. The main loop drops the references of drawn frames
(`rdp_take_back`): at the top of the loop, while waiting for data, and
before each decode-ahead step, which is when a free buffer is needed.
Closing waits for the RSP and RDP, takes everything back, and checks.

**Proof (ares, fake SD).** First the fork alone, with main's player (which
doesn't use the new calls): identical everything (pictures 941/1d600477,
stream traces, frame events 29136540, held 0:5:934:0:0, card set
80c05c4a). Then the branch, 2016-05-01:

| | main | branch |
|---|---|---|
| NTSC frame events, held | 29136540, 0:5:934:0:0 | same |
| NTSC streams (wav64, m1v), card set | 544a37ca, 780/9c13e482, 80c05c4a | same |
| PAL frame events, held | e59cb29e, 0:315:624:0:0 | same |
| PAL streams, card set | 544a37ca, 777/185bddf7, 1d46efb6 | same |
| picture-hash build: pictures, held | 941/1d600477, 0:5:932:2:0 | same |
| pictures lent to the RDP / taken back | | 940 / 940 |

Only the card trace's audio/video interleaving and the picture-hash
build's frame-event hash differ: timing, as before (the hash build's events
move with code layout). The stream test is identical and passes.

**Two new tests** (two-decoders ROM, section 4; all pairs still pass,
including the different-matrix one):
- **(a) hold:** reference picture 5 of the hard clip, then take 40 more
  pictures, decoding ahead as far as the decoder can before each (until it
  can't: the queue full or no buffer free). The held picture hashes the same
  throughout, no picture comes out in its buffer, every picture is as
  alone; after the reference is dropped, the buffer is reused by the very
  next picture (1-2 after, by timing). So a reference holds against the
  decoder at full pressure, and dropping it gives the buffer back.
- **(b) rewind:** reference picture 40 (the frozen picture), with pictures
  queued ahead, rewind, take the new pass's first 24 pictures decoding ahead
  in full: indices 0.., every one as pass 1's, none in the frozen buffer,
  the frozen picture intact. So rewinding keeps a referenced picture, and
  decoding around it is still correct.
- **Negative control** (references made no-ops, not committed): both fail.
  In (a) a picture comes out in the held buffer two pictures later and the
  held picture changes; in (b) the new pass's picture 1 lands in the frozen
  buffer. So the tests can see the hazard.

**Found on the way (for flips, not now):** libdragon's YUV blitter copies a
picture's interleaved U and V into one internal buffer that the RDP reads
later (yuv.c, `yuv_tex_blit_setup`), so two pictures drawn in one frame
would share it. Added to the Vine story's open questions.

**Built:** all four ROMs (no `***`, errors or warnings), and the fork's
videoplayer example's program (its sample video can't be downloaded
here). Names to settle with Nelson; then fmv.c, h264 and the examples.

## 2026-10-17 (late afternoon): stream memory belongs to its owner

Branch `stream-memory`, for review. Nelson approved it after we talked
through memory (three equal Vine slots, allocate by lifetime).

**What changed.** `hi_stream_open` allocates nothing. `hi_stream_parms_t`
carries the slots, `HI_STREAM_SLOTS_SIZE(n)` bytes aligned to
`HI_STREAM_SLOTS_ALIGN` (16, the data cache line: the copy into the slots
is a DMA, and a cache line shared with other data could be written back
over it; the DMA itself only needs 8). Whoever opens a stream owns that
memory: the player allocates its two (24 video slots, 10 audio) at open
and frees them at close, after the streams are closed; the stream test
uses one 16-slot buffer for all its tests (one stream open at a time); the
two-decoders ROM gives each decoder its own. The fixed pool is gone (512
KB at the first open: 4 streams × 32 slots, whatever a stream asked for),
and with it `HI_STREAM_MAX_SLOTS` and the default cache size: a stream's
size is its owner's decision. `HI_STREAM_MAX` is 6, three Vines (the
stream structs are small: 1 KB of heap went to the two new ones).

**Same behavior** (ares, fake SD, against main 74d22e8):
- 2016-05-01, NTSC: stream traces (544a37ca, 9c13e482), frame events
  (29136540), held counts (0:5:934:0:0) and card set (80c05c4a)
  identical. The card trace differs: the order audio and video reads
  interleave, timing, as seen all day.
- PAL: identical, card trace included (e59cb29e, 5db41d5b).
- With every picture hashed (the slow build): pictures 941/1d600477 and
  held counts (0:5:932:2:0) identical; the video stream ends 1-4
  transfers short of main's (776 against 777-780 across runs) and the
  frame events differ. Logged transfer by transfer (a TEMP patch in both
  builds): the branch's 776 are exactly main's first 776, same units, same
  order; main's run just got 4 units further ahead before the player
  closed. Timing again, in the build where timing is the most sensitive.
- Stream test: identical, passes. Two-decoders ROM: passes, every pair
  picture for picture as alone, the qmat pairs included.

**Memory** (mem_probe, 4 MB, with a TEMP probe for the largest malloc
that succeeds):

| point | main: used / free / largest | branch: used / free / largest |
|---|---|---|
| clip open | 1,839 / 1,544 / 1,607 KB | 1,463 / 1,919 / 1,982 KB |
| playing (peak) | 1,868 / 1,516 / 1,579 KB | 1,492 / 1,891 / 1,954 KB |
| clip closed | 1,299 / 2,085 KB, 569 KB in holes | 787 / 2,596 KB, 705 KB in holes |

375 KB more free, as expected (512 KB reserved, 136 KB used). While
playing, the free memory is one block: the largest malloc is the whole
free space (the heap stats undercount the top by about 63 KB). After
closing, the holes are the clip's memory freed under things allocated
after it that stay (the stream memory is freed now, so the holes grew).
That's what rule 5's check (enter, leave, enter again) will look at once
there's a second screen to leave to; in the two-decoders ROM, a decoder
closed and opened again lands back in its own hole.

## 2026-10-17 (afternoon): two decoders side by side

Branch `two-decoders` (and the fork's branch of the same name), for
review. Nelson's question: is it safe to use more than one video decoder,
taking turns, and what does it cost? The check, before flipping exists,
that we can decode the pictures we want to draw. Measurement only: the
player plays as on main (below).

**The instrument:** `make two-decoders` (`make ares-test-two-decoders`),
src/two_decoders.c. It opens two video decoders with their streams, same
parameters as the player (4 pictures ahead, a 24-slot stream), and decodes
them in turns: three rounds of decode-ahead (one slice per `video_poll`,
A then B), then one picture from each. Every picture's Y plane is hashed
and compared with the same clip decoded alone, 941 pictures per decoder.
The hard clip alone reproduces the player's picture baseline (941
pictures, 1d600477), so it hashes what the player hashes. Its card has one
extra file, qmat.m1v: the hard clip with its intra quantization matrix
times 1.5 in every sequence header (scripts/make-two-decoders-image.sh;
sdcard/ untouched). Its pictures are wrong by design but deterministic.

### 1. Is it correct? Now yes; before the fix, no

**With the fork as it was, the decoder opened first decoded every picture
with the other decoder's matrices.** In a pair with qmat, the first-opened
decoder got 941 of 941 pictures wrong, from picture 0, in both orders; the
last-opened one was fine. Pairs whose clips share matrices (hard + hard,
hard + 2015-11-23) were all correct, which is why our own media would
never have shown it: all 11 clips carry the same pair.

Why: the RSP holds one pair of quantization matrices, in the MPEG-1
overlay's saved state (rsp_mpeg1.S, `INTER_QUANT_MATRIX`,
`INTRA_QUANT_MATRIX`), and a decoder sends its own only when it decodes
its sequence header (pl_mpeg.h, `plm_video_decode_sequence_header`), which
happens once, at open: repeated sequence headers are skipped, and a rewind
keeps the header. So whoever opened last owns the RSP's matrices for good.

Nothing else on the RSP carries over between decoders: the rest of the
saved state (IDCT block, pixel block, block addresses) is set for each
block, and `plm_video_poll` stops between slices, never inside a
macroblock. Interleaving at slice granularity, the finest the API allows,
gave identical pictures for every same-matrix pair, and for every pair
once the matrices were fixed.

**The fix (fork b950692):** pl_mpeg remembers whose matrices the RSP has;
before decoding a slice, a decoder sends its own again if they aren't the
loaded ones. One decoder alone never resends. With it, all four pairs
pass, both orders of qmat included.

### 2. Matrices: what the fix costs

**Negligible.** Alternating every slice, a decoder resent its matrices
about 1,100 times per 300 pairs of pictures (about 4 per pair: `take`
decodes several slices in one call, so not every slice switches). The CPU
spent 21 µs per resend, 0.04 ms per picture, but that's mostly waiting on
a full RSP command queue, a wait the next command would have had anyway:
the pair's time per picture was 18.60 ms without the fix and 18.62 ms
with it, within noise. (Counted with a temporary counter, not committed.)

### 3. Memory: one more Vine's video costs 547 KB

| | heap used | |
|---|---|---|
| test start (console, subsystems) | 760 KB | |
| first decoder open | 1,820 KB | +1,060: the stream pool (512) and the decoder (547) |
| closed again | 1,273 KB | the pool stays; a 547 KB hole |
| pair: A open | 1,821 KB | +548: reuses the hole exactly |
| pair: B open | 2,368 KB | +547 |

**A decoder is 547 KB:** 7 picture buffers of 73.5 KB (224×224 YUV 4:2:0;
3 references plus `buffered_pics` = 4) and the 32 KB bitstream buffer.
**The stream pool is 512 KB, fixed:** 4 streams × 32 slots × 4 KB,
allocated at the first open whatever is open; the player's streams use 24
(video) and 10 (audio) of their 32.

The player today (normal fake build, 4 MB): heap 3,384 KB; 758 KB with
the display; 1,839 KB with the clip open; peak **1,868 KB playing, 1,516
KB free**. So two more decoders fit (1,094 KB, leaving about 420 KB), a
third doesn't. Each extra Vine also needs its audio (small) and two
streams, and the pool holds 4: today it's room for **two Vines in all**,
not three. Ways to make room, if neighbors need it: size the pool by the
slots streams use (34 per Vine, 136 KB, instead of 256 KB reserved), or
open a neighbor with fewer pictures ahead (2 instead of 4 saves 147 KB).

### 4. Time: taking turns costs 2.6-3.5% per picture

| | ms per picture (284 per decoder, after 16 warm-up) |
|---|---|
| hard clip alone | 18.00 |
| 2015-11-23 alone | 15.76 |
| hard + hard, in turns | 18.63 (alone: 18.00, +3.5%) |
| hard + 2015-11-23, in turns | 17.31 (mean alone: 16.88, +2.6%) |

The matrices are about 0.04 of the 0.4-0.6 ms. Taking turns in groups (3
slices of A, then 3 of B) cut the extra to 1.0-1.2%, but changing the
loop's shape also moved the hard clip alone from 18.00 to 18.73 ms, so
these are small effects, at the size where code layout and loop shape
matter too (as seen earlier today). My guess for the rest is the CPU caches
swapping two decoders' state, bitstreams and tables, unverified. Turns by
the picture rather than the slice should cost less; worth knowing when the
scheduler decides how fine its turns are.

### 5. Limits hit

- **4 streams** (`HI_STREAM_MAX`, include/hi_stream.h:35): two Vines with
  video and audio. The test opened two video streams only.
- **The pool reserves 32 slots per stream** whatever the stream asks
  (above): 512 KB for what uses 272 KB with two Vines.
- **The loader** served two video streams without trouble (0 dropped, 0
  abandoned, no `blocking` reads after the opens), ranking by runway; both
  streams count as playing, since `playing` isn't built yet.
- **One-Vine singletons** elsewhere, fine while one Vine plays: the frame
  log, the A/V log and the frame budget are global, the player has one
  blitter and one mixer channel.

### The player is unchanged

With the fixed fork installed, the normal and picture-hash builds of the
player (hard clip, NTSC) match main: pictures 941 / 1d600477; frame events
29136540; held 0:5:934:0:0; streams wav64 139 / 544a37ca and m1v 780 /
9c13e482; card set 80c05c4a (its trace's order of audio and video reads
moves with timing, as before). The picture-hash build's clip-start
held-3s are the known start (DESIGN item 4).

## 2026-10-17 (afternoon): the clock, measured and read

Branch `av-findings`, for review. The "still to find out" list from
DESIGN "Decided (2026-10-17): the clock, and who owns what", answered by
reading the code and measuring in ares (hard default clip, NTSC, and PAL
where it matters). Reading and measuring only: the player plays as on
main (frame log and stream traces identical; stream test passes).

### 1. How far apart picture and sound are today

**The picture leads the sound by about 115 ms** (NTSC; PAL about 105
ms), far beyond the ~40 ms target. It isn't a constant: each pass starts
somewhere between 80 and 140 ms off, depending on how much audio is
queued when the player restarts it at frame 0, and drifts by ±9 ms
within the pass.

| | NTSC (59.826 Hz) | PAL (49.920 Hz) |
|---|---|---|
| start (pass 0, frame 0) | −103 ms | −120 ms |
| each later seam (frame 0) | −112 to −127 ms | −79 to −139 ms |
| steady (frame 3 on): median | −117 ms | −106 ms |
| steady: p5 to p95 | −133 to −99 ms | −137 to −81 ms |

(Negative: when the picture appears, the sound coming out of the DAC is
from that much earlier in the clip.)

How it's measured: a new, permanent A/V log (`src/av_log.c`, 8a0da61,
fab14eb). At every vblank a handler sees which framebuffer the VI will
scan out next (`vi_read(VI_ORIGIN)`: display.c's handler ran first and
picked it; the register is written after all handlers), and when it holds
a new picture, records the picture's index and the audio as the console
sees it: samples mixed on the channel, AI buffers still queued, bytes left
in the AI's current buffer. Heard = mixed − unheard; offset = heard time −
picture time (index / fps). The summary prints each pass's start, the
spread, and a self-check: between two pictures of a pass the heard clock
must move exactly as much as the vblanks did (0 of ~860 steps off by more
than 1 ms, NTSC and PAL). Cost: 8.5 µs per vblank, measured.

Where the 115 ms comes from: the AI holds 10 buffers of 512 samples (16
ms each at 31,995 Hz; `audio_init(AUDIO_HZ, 4)` asks for 4/25 s of
headroom, audio.c:279, and the mixer cuts it into 512-sample buffers,
mixer.c:337), and `mixer_try_play` keeps 9 or 10 of them full
(mixer.c:2577-2582): 128-160 ms mixed but not yet heard. The player
restarts the audio when frame 0's show is *queued*, and the picture
appears 2 vblanks later (the 30 fps limiter in display.c:215 holds it):
that's the ~33 ms between the queue (~150 ms) and the offset (~115 ms).
The within-pass drift is the video's pace: frames are paced by the display
(2 vblanks at 59.826 Hz is 33.43 ms, not 33.33), with a frame held 1 now
and then to catch up.

What it can't tell us: anything after the DAC. ares's own audio output on
the host (here a dummy driver; on Nelson's Mac, CoreAudio's buffer) adds
delay the N64 never sees, so in ares the sound is even later than this. A
TV's picture processing delays the picture, which would partly cancel.
This is the console's side; the clapperboard clip (DESIGN item 6) is the
end-to-end check.

One thing it found in its own first version: the player checked for a
free AI buffer, then called the mixer, which checks again; a buffer freed
in between was mixed outside the log's bracket, leaving its position a
buffer stale. Now `player_mix` calls the mixer only when a buffer is free
(the call would return at once otherwise), so every call that mixes is
bracketed. Nothing audible changes.

### 2. A sample-precise heard clock

**Read the AI's length register: it's the bytes left in the buffer now
playing, and in ares it counts down sample by sample.** Unheard =
(buffers queued − 1) × 512 + AI_LEN / 4, where "queued" is
`audio_get_queued_buffers()` (the full-buffer bitmask, audio.c:88 and
:523), which counts the buffer playing too. The self-check above is the
evidence it's exact to well under a millisecond.

- ares: AI_LEN reads return `dmaLength[0]` (ai/io.cpp:7), decremented by
  4 per sample (ai/ai.cpp:46). Only a *status* read brings the AI up to
  date with the CPU (`cpu.forceSynchronize()`, ai/io.cpp:18), so read the
  status first, then the length.
- One wrinkle: a buffer the AI finished while interrupts are off (the
  vblank handler runs with them off) is still counted as queued until
  audio.c's AI handler runs (audio_callback, audio.c:121-184): its
  interrupt is pending (MI_INTR bit 2). With the next buffer just
  started, subtract one. (In ares, about one vblank in a thousand also
  shows it pending with the buffer nearly done; that one isn't.)
- The exact version belongs in libdragon's audio.c, which knows all of it
  (its `playing_queue`, audio.c:82, is private): one function, with
  interrupts off, returning the samples queued but not yet played. That's
  the speaker's "how much has been heard."
- Real hardware: to confirm after Montreal that AI_LEN counts down the
  same way (and at what granularity).

### 3. The audio looping by itself

**It works, through our streams, with no gap.** `wav64_set_loop(wav,
true)` makes a full-file loop (wav64.c:427-431); the mixer wraps the
channel's position at the end (mixer.c:2353-2372) and VADPCM re-seeds at
position 0 with a zero state, exactly like the file's start
(wav64_vadpcm.c:166-170). An experiment (not committed: start the audio
once at the first frame 0, never restart it, show every frame) played 10
passes, NTSC and PAL:
- the wav64 stream had the same 2 blocking reads (both at startup) and
  0 try_read misses, 140 transfers (139 without looping): going back to
  the file's start is reading on, since the loader's run had already
  come round the circle;
- the heard clock was continuous across all 10 audio wraps (the
  self-check's only jumps are the wraps themselves), and the AI never
  had fewer than 8 buffers queued (NTSC; 7 PAL).

And, as expected without a set point yet, the video slid against the
looping audio by **+24 ms per pass** (NTSC 24.2, PAL 24.3): the audio is
21.9 ms shorter than 94 frames, plus the display's pace. That's what the
set point will absorb, about a vblank per pass at the seam.

**The loop length can't be set from the video's length, except where the
audio is the longer one.** The loop must lie within the audio:
`loop_len <= loop_end <= len` is asserted (wav64.c:293-297). The audio is
shorter than the video in 9 of our 11 clips (measured this morning, in
DESIGN's "Decided (2026-10-17)"), so a loop can't be stretched to the video's length without
padding the audio at encode. For 2014-05-11 (+22 ms) and 2015-01-10 (+8
ms), `loop_end` could trim it to the video's length.

### 4. The video's length in frames, at open

**Nothing at open says it; the first pass does, in time.** The MPEG-1
sequence header has size, rate and bit rate but no frame count
(pl_mpeg.h:3376); the `.seek` file lists keyframes only (count, offsets,
frame indices: vconv_seek.cpp:139-147) and is a compressed asset ("DCA5").
The options:
- **The first pass (free).** The decoder decodes ahead across the loop, so
  it has decoded the next pass's frame 0, and knows the last index, before
  that frame 0 can be the head: exactly when the set point first needs to
  compare across the seam. The fork would report it (say, in
  `video_info_t` once known).
- Count picture start codes over the file at open: the hard clip's .m1v is
  304 KB, 75 units, ~117 ms of card time per Vine.
- A number written at encode.

### 5. `video_rewind`

**It drops the pictures decoded ahead.** `mpeg1_rewind` releases the
picture it holds and rewinds the reader (mpeg1.c:323-337);
`plm_video_rewind` empties the output queue and unlocks every buffer
(pl_mpeg.h:2925-2941). Test (not committed): at frame 40 of pass 1,
decode ahead as far as it goes (14 more polls), rewind, and take 8
frames: indices 0 to 7, each picture's hash equal to pass 1's frame of
the same index. The restart after it is a cold start (frame 0 held long,
the clip-start problem, DESIGN item 4).

Design note, not a change: rewind unlocks *every* buffer, including the
picture last returned. "Stop means back to the start" can't rewind while
the stopped Vine's frozen picture is still being drawn (the slide-out):
the next decode may write into it. The rewind waits until the picture is
off screen, or the picture is kept somewhere else.

### 6. A released picture and the RDP

**There's no guarantee; it works because the RDP is fast.**
`video_next_frame` releases the previous picture (mpeg1.c:279-283), and
the decoder's next free buffer is the lowest-numbered one that is neither
a reference nor locked (pl_mpeg.h:3126-3138): a B-picture just shown is
free at once. The decoder writes pixels from the RSP
(`store_pixels`, DMAOutAsync, rsp_mpeg1.S:462-468, 568). The blit's end,
`rdpq_detach_show`, is a SYNC_FULL with display_show as its callback
(rdpq_attach.c:174-186). On the RSP, SYNC_FULL waits only for the
*previous* SYNC_FULL's interrupt, sends this one to the RDP, holds back
further RDP submissions, and goes straight on with the queue
(rsp_rdpq.S:544-604): the decoder's commands run while the RDP may still
be reading the picture. Making the RSP wait for the RDP is what
`rdpq_fence` is for (rdpq.h:1543-1562); nothing in mpeg1.c or
pl_mpeg.h uses it.

Why it holds today: the blit's RDP commands are sent before the decoder's
come up in the queue, the RDP reads the picture top to bottom in about 2
ms, and the decoder writes it top to bottom over ~18 ms: the reader starts
first and is faster. It stops holding if the RDP has more to do before the
blit (several Vines, an animated flip).

What peek/pop needs: a popped picture goes back to the decoder only once
the RDP has finished every draw of it, e.g. released from the SYNC_FULL
callback of the frame that drew it last (`rdpq_detach_cb`, which is what
`rdpq_detach_show` already is), or one frame later. An `rdpq_fence`
before decoding would work too, but makes the RSP spin.

## 2026-10-17 (midday): the hard clip is the benchmark; the picture, pixel for pixel

Branch `hard-clip`, for review. Two small things Nelson asked for after
merging `async-loader`.

**The default clip is 2016-05-01.ixWOBgjwE76** (e424638), the hardest 30
fps clip (a landscape filmed from a moving car, sped up). Why it's the
benchmark and not the 2013 clip: the 2013 clip is 25 fps, which a 60 Hz
screen can only show as a 2, 3, 2, 3, 2 cadence, so frames held 3 are
expected there and hide frames that are late. At 30 fps every frame should
be held exactly 2 vblanks: a frame held 3 is a late frame. The stream test
keeps the 2013 files; they're its fixtures, not the benchmark.

Proof it changes nothing but the default: the default build plays exactly
what `HI_CLIP=2016-05-01.ixWOBgjwE76` played on main (3c3fa86): stream
traces, frame events, held counts, card traces, and with every picture
hashed, pictures; NTSC and PAL.

**The picture is shown pixel for pixel** (e954fc8). The blitter zoomed the
224×224 picture to fit the screen keeping its aspect ratio: 240×240,
filtered. Nelson: "I would hate to continue to filter them." Now
`.zoom = YUV_ZOOM_NONE`: centered on the 320×240 screen, unscaled, with a
black border, 48 px left and right, 8 px top and bottom. (320×240 has
square pixels on a 4:3 screen, so the picture stays square.)

Confirmed from the RDP's command stream, not a picture: ares here can't
draw the RDP's output ("Vulkan init failed: No RDP rendering support"),
so the framebuffer stays black and a screenshot shows nothing. A TEMP
patch logged one shown frame's RDP commands (`rdpq_debug_log`):

- before: two fills, x 0–39 and 280–319, full height, and the picture as
  116 textured triangles (scaled and filtered) over x 40–279, y 0–239;
- after: four fills, rows 0–7 and 232–239, columns 0–47 and 272–319 in
  between, and the picture as 224 one-row texture rectangles, (48, 8) to
  (272, 232), each 224 texels to 224 pixels.

The RDP's filter mode is still bilinear: libdragon's YUV path always sets
it (it's how the half-resolution chroma gets upsampled). Whether that
shifts the luma by a fraction of a texel at 1:1 depends on where the RDP
samples, which this ares can't show; worth a look on the cart.

Cost. `blit` in the budget is CPU time to queue the blit, a precompiled
block: 0.10 ms either way. What changed is downstream. A wait for the RSP
and RDP right after the blit (TEMP, 40 frames) went from 4.9 ms to 2.1 ms,
and the decoder got faster: `ahead` 19.94 → 17.70 ms per frame, `idle`
11.61 → 13.87 (p5 1.08 → 2.64). Ares doesn't draw the RDP here, so this is
its model of the command stream, not the hardware's fill rate; the real
number needs the cart.

**Baselines** (e954fc8, fake SD, 10 loops, 950 frames):

| | NTSC | PAL |
|---|---|---|
| pictures (hash build) | 941, 1d600477 | 941, 1d600477 |
| frame events | 29136540 | e59cb29e |
| held 0:1:2:3:4+ | 0:5:934:0:0 | 0:315:624:0:0 |
| held, hash build | 0:5:932:2:0 | 0:313:626:0:0 |
| stream wav64 | 139 transfers, 544a37ca | 139, 544a37ca |
| stream m1v | 780 transfers, 9c13e482 | 777, 185bddf7 |
| card trace / set | 4b139731 / 80c05c4a | 986034a7 / 1d46efb6 |
| ms/frame: ahead, idle | 17.70, 13.87 | 17.81, 13.84 |
| idle p5, p50 | 2.64, 14.53 | 0.00, 17.66 |
| busy p50, p95, max | 18.91, 30.58, 57.33 | 18.87, 31.74, 57.44 |
| loader polls | 2748 worked (28 µs), idle 1 µs | 2743 (28 µs), 1 µs |

The decoded pictures didn't change (the hash is of the decoded Y planes,
before the blit). The video stream's trace differs from e424638's
(779 → 780 transfers): the player closes at the same place, with the
loader one transfer further ahead, because there's more idle time. The
frame events in the normal builds are identical to before.

What the held counts say. NTSC: no frame held 3. The 5 frames held 1 are
the refresh drift (DESIGN item 3): the screen runs at 59.826 Hz, not 60,
so the sync drops a vblank about every 172 frames (950 / 172 ≈ 5.5). In
the hash builds (slower), the frames held 3 are frames 0 and 5 of the
first pass (NTSC) and frame 6 (PAL): the clip's start, DESIGN item 4.
PAL plays this 30 fps clip at 50 Hz as a 2, 2, 1 cadence (315 held 1),
as it must until there are per-region encodes (item 3).

Kept as history, not as the baseline: the 2013 clip's numbers in the
entries below.

## 2026-10-17 (late morning): eager seeks

Branch `async-loader`. Nelson asked which he'd choose if behavior didn't
have to stay the same, lazy or eager; eager, for three reasons: the reader
is then always in the run or right at its end (no path has to remember to
call `follow_reader` first, and `room` and `runway_ms` never see a reader
outside the run, where their subtraction would underflow); the cause and
the effect sit together (the reader moves, the run follows, in one place);
and the state tells the truth. "This makes sense to me. Please implement
eager." Two small things from the same review came first.

**Three states, three cases** (4000b2b). `transfer_step` switches on the
transfer's state; `hi_loader_finish` waits for the part it's in, then the
next, until none is under way (Nelson's nit).

**`num_slots`** (85cf891). `hi_stream_parms_t.units`,
`HI_STREAM_MAX_UNITS` and the player's and stream test's `*_UNITS` cache
sizes counted slots, places in memory; now they're `num_slots`,
`HI_STREAM_MAX_SLOTS`, `*_SLOTS`. "Units" only means pieces of the file.

Both proved together (base d1fd96d): stream test identical; 2013 and
2016-05-01 stream traces, frame events, held counts, card sets and, with
every picture hashed, pictures identical. Only the card trace (the
interleaving of audio and video reads) differs, from timing, as before.

**Eager seeks** (3e5cc4e). Every read moves the reader (`move_reader`).
A read outside the run starts it over right there, empty, at the reader.
`follow_reader`, `follow_readers` and the blocking read's call are gone;
the ranking is pure; `reader_distance` asserts the invariant. A transfer
under way for the old run is **abandoned** (a flag on the transfer): if
the card is still reading, no copy is started; if the copy is running, it
finishes and the run doesn't grow. The stray copy may land in slot 0,
where the new run starts. That's safe, and the comment says so where it's
true: the new run is empty and can't grow until the transfer is over,
because there's one at a time. Loader stats count abandoned transfers
apart from dropped ones (the reader went back *inside* the run, the old
case, unchanged). A blocking read's missing unit is asserted to be the
run's end.

New stream tests 5 and 6: a seek while the card reads, and while the copy
runs (the stray copy then lands in slot 0 of the new run). Each checks the
transfer is abandoned once and not dropped, the stream's transfers don't
count it, nothing is cached at the seek right after, and the new run then
fills with the right bytes. The copy test stops between the two parts by
polling until the poll does something (the card read ends, the copy
starts), so which part the seek lands in doesn't depend on timing.

Proof (base d1fd96d): stream tests 1-4, per-stream traces identical
(tests 5 and 6 add reads, so the card's own trace changes); 5 and 6 pass
on all three files. Playback has no seeks (the loop is reading on), and
reads the same: 2013 and 2016-05-01 in NTSC, 2016-05-01 in PAL, stream
traces, card sets, pictures (bb5aa614/1651, 1d600477/941) identical, 0
abandoned; card traces differ in interleaving (timing).

With every picture hashed, 2016-05-01 held one more frame 3 vblanks
(3:1 -> 3:2) and its frame events differ. A print of every frame held 3
put both at frames 0 and 2 of the first pass: the clip's start (DESIGN
item 4), which moves with code layout, as this morning.

**Felt wrong, checked: idle polls in the picture-hash builds.** With
eager seeks, an idle poll there took 9-10 us instead of 1-2 (1.58M polls,
16.7 s over the 2013 run; the frame budget's idle and load didn't move,
since an idle poll is charged to idle anyway). In the normal builds it's
1 us, as before. It's layout: shifting `hi_stream.o` (the held-3 print,
which patches `frame_log.c`, linked just before it) brings it back to
2 us; shifting the code after `player.o` by 512 bytes doesn't change it.
Nothing to fix in the loader; worth knowing that one build's poll cost can
swing by 10x with where the code lands.


## 2026-10-17 (late morning): the cache, by where its run starts

Branch `async-loader`. From Nelson's reading of the loader this morning:
"`seq_of` is maybe the most confusing expression I've ever seen in code",
and "when something grows unbounded in a system where everything else is
bounded, regardless of whether it takes five and a half years or a million
years, it says to me that conceptually the shape of the thing is wrong."
He worked out himself why the sequence numbers were there (reading the
start of the file again after its end), and his test for the code is
ownership: could he explain it with a straight face, and extend it.

**The run is where it starts** (fa871f1). Three numbers, Nelson's U, S, N:
`first_unit` (the file unit it starts at), `first_slot` (the slot holding
it), `length`. Everything is measured as "how far forward from the first
unit, going round the file" (`units_forward`): a unit is cached if that's
less than the length, its slot is `first_slot` plus that, the next unit
to load is `first_unit + length`, the runway is the length minus the
reader's distance. A transfer ending adds to the length; making room moves
the front forward; a seek starts the run over, empty, at the reader. Each
number stays in a known range; nothing grows. Why a unit's slot isn't
just its number modulo `num_slots`: with 4 slots and a 10-unit file, the
run 8, 9, 0, 1 would land in slots 0, 1, 0, 1. The cache section of
`hi_stream.c` starts with that.

With it, the rest of the list: one function for the room rule (`room()`),
`choose_transfer` as one `min` of named bounds, the transfer as one struct
with one name, and `neediest_stream` only ranking (the runs follow their
readers first, in `follow_readers`).

**Proved like a refactor** (ares, fake SD, base eb110c8): 2013 and
2016-05-01 in NTSC, 2016-05-01 in PAL, identical stream traces, frame
events, held counts and card traces; with every picture hashed, pictures,
frame events, stream traces and card sets identical, and the card trace's
interleaving of audio and video reads different. A log of every card read
showed why: the same 1731 reads, each stream's in the same order, with
four audio reads landing a few video reads later in two of the ten loops.
That's timing: an idle poll now takes about 1.7 µs instead of 5.8 (the
ranking no longer divides by the file's units several times per stream);
a poll that works, about 26 µs instead of 30. Stream test identical.

**After a seek, slot 0** (b887707). An empty run can sit anywhere in the
slots. It used to restart where sequence numbers put it; now it starts at
slot 0, simpler to say, and the first transfer after a seek isn't cut
short at the slots' end. Only the stream test's random reads change: the
same sectors in fewer transfers (315 → 299, 304 → 291, 310 → 308).
Playback reads the same (2013 and 2016-05-01; 2016-05-01 in PAL too).

Still open, on the list: the run follows its reader lazily (the eager
version is Nelson's call); `hi_stream_parms_t.units` means slots; the SD
layer's own counter.

## 2026-10-17 (morning): the transfer, told in order; the copy in the background

Branch `async-loader`, for review together with Nelson. He asked (from
the list above) for the loader to read like a story, then for async DMA.
Each step was proved before the next (ares, fake SD: stream traces, card
traces, a hash of every picture, a hash of every frame event).

**The story.** A transfer brings a few units from the card to the end of
one stream's run, in two parts: the card read, then the copy (a DMA from
the SD buffer into the slots). Its state is one struct, with a field
saying which part it's in, touched only by the Transfers section of
`hi_stream.c`, in the order things happen:

    start_transfer   choose what to bring; start the card read
    start_copy       the card read is done: make room; start the copy
    end_copy         the copy is done: the run grows

`transfer_step` moves it one step without waiting (the loader);
`hi_loader_finish` waits through both parts (a blocking read, open,
close). A blocking read is a transfer started and finished on the spot.

**1. Restructure (31e1ff3).** No behavior change: identical stream and
card traces and pictures; the stream test identical. (Its frame events
once differed: "The frame held 3", below.) First, two stream-test fixes
(88eaa7e, a1f58b0): its random sizes made each test depend on the
previous one's timing, so a layout-only change looked like a behavior
change. Each test is now seeded, and a missed `try_read` is retried with
the same size.

**2. Room is made when the units arrive (69bd7b1),** not when the
transfer is chosen: choosing changes nothing. Same results as step 1.
Moving it showed the run can't move under a transfer (it starts over
only when none is under way), so the old check is an assert. What can
happen: the reader goes back inside the run while the card reads, and
there's no room without dropping what it now needs; then the units are
dropped (`dropped` in the loader stats). Stream test 4 (d25aa0b) does
exactly that and checks the cache still holds the start, byte for byte.

**3. The copy in the background (ddfc9c4).** `sd_read_dma_start` /
`_ready` / `_wait` in both backends, shaped like the read; libdragon's
PI ticket says when it's done. Nothing touches the PI under the DMA:
starting a card read, init or status asserts (it would overwrite the
buffer being copied), and every other PI access in the program
(mailbox registers, ISViewer, ROM) goes through `io_read`/`io_write` or
the PI queue, which wait for the DMA. The units being copied are past
the run's end, so nothing reads those slots until `end_copy`.

| ms per frame | sync (10/16) | async read (10/16) | step 2 | step 3 |
|---|---|---|---|---|
| load, 2013 | 1.69 | 0.88 | 0.89 | 0.10 |
| load, 2016-05-01 | 1.58 | 0.83 | 0.84 | 0.10 |
| a poll that worked | ~1,590 µs | ~420 µs | ~425 µs | ~30 µs |
| idle p5, 2016-05-01 | 0.00 | 0.68 | 0.00 | 0.83 (0.97*) |

\* after the accounting fix below. The DMA was all of what remained: with
the copy waited for inside `start_copy` (temp experiment), load stays at
0.84. Pictures identical; 2013's frame events identical; PAL identical to
step 2; stream test identical but `try_misses`; 0 dropped. 2016-05-01's
video stream ends with 779 transfers instead of 782: the same transfers
in the same order through the 779th; the player closes at the same read
position, with the run 2 units less far ahead.

**Accounting (24410b7).** A mixer call with nothing to mix (every buffer
queued) is charged to the phase it came from, like the other no-work
polls. The spin called the mixer more often as polls got cheaper, and
"audio" had grown into "idle"'s time: 2016-05-01 audio 2.48 -> 0.85,
idle 9.91 -> 11.53; 2013 audio 3.38 -> 0.99, idle 14.73 -> 17.11. Frame
events unchanged.

**The frame held 3.** Step 1's run of 2016-05-01 had one frame held 3
vblanks (held 1:6 2:932 3:1, was 1:5 2:934 3:0); step 2 too. It follows
the code's layout, not its logic: step 1 with a print added to the frame
log's summary (which runs after playback) plays 3:0, and so does step 2
with a debug print in the loader; step 3 plays 3:0 as is. Any change
moves the decoder's code (libdragon links after ours), so the timing
moves. I couldn't pin down that one frame: instrumenting it makes it go
away. Where the frames held 3 can be seen (the picture-hash builds,
which make every frame cost more), they're frames 0 and 2 of the first
pass, in every build (the old loader, step 1, step 3): the start of the
clip, while the decoder is catching up (DESIGN "Still open" 4; the first
frame takes 41-66 ms). None was mid-clip. Pre-roll is the fix. (The 5
frames held 1 are the drift, DESIGN 3: 59.826 Hz.)

**What felt wrong:** `neediest_stream` starts runs over (on the list);
and timing on the hard clip moves with code layout by a frame here and
there, so single-run frame-event hashes on 2016-05-01 aren't a refactor
proof on their own: pictures, stream traces and the card trace are.

## 2026-10-16 (night): the loader stops waiting for the card

Branch `async-loader`, built while Nelson rested on the couch; for review.
DESIGN "Still open" 7 is the design; this is its first piece.

**1. The framebuffer wait no longer blocks.** It spins, pumping the mixer
when neither decode-ahead nor the loader has work (Nelson: async
completions and the mixer need attention at any time). A poll that finds
nothing is now charged to the phase it came from
(`frame_budget_relabel`), so "idle" still means free time. Frame logs and
stream traces unchanged; idle 15.9 and 10.5 ms a frame as before. (While
spinning, the loader's count of idle polls measures the spin, not a cost.)

**2. The card read is asynchronous.** One transfer in flight at most (the
card does one read at a time; its buffer holds only the latest). A poll
either starts one (planning it at `hi` and claiming room, then
`sd_read_start`) or, once `sd_read_ready`, lands it (the DMA, still
synchronous, then `hi` moves). A blocking read that misses lands what's in
flight first; opening a stream does too (FatFs reads the card); a transfer
whose stream closed or seeked meanwhile is dropped when it lands
(`hi_loader_stats.dropped`).

| | sync | async read |
|---|---|---|
| load, 2013 (ms/frame) | 1.69 | 0.88 |
| load, 2016-05-01 | 1.58 | 0.83 |
| idle p5, 2016-05-01 | 0.00 | 0.68 |
| a poll that worked | ~1,590 µs | ~420 µs (start ~20, land ~820: the DMA) |

Same units loaded in the same order (every stream trace identical), same
frame logs, 0 dropped; video `try_misses` go up (3 -> 161, 65 -> 483) since
data lands a poll later, always covered. Stream test passes byte for byte;
its "start cached at rewind" went from 2/2 to 0/2: the test reads flat out
with one poll per read, and a transfer now takes two polls, so it outruns
the prefetch.

**Next: async DMA** (step B): start it, keep the ticket, land when
`dma_finished`; that's most of the remaining ~0.85 ms. Needs an async
variant of `sd_read_dma` in both backends.

**Build fix: `-MP`.** Removing `ram_file.h` left `.d` files that still
listed it, so `make` refused to build those objects ("No rule to make
target"), and my build check (grepping for "error") missed make's `***`
line: the stream-test runs after `ram_file` was removed may have used a
stale ROM (the stream code didn't change in that branch). `CFLAGS += -MP`
gives every header an empty rule, so this can't happen again; on a machine
that built before, one `make clean` clears the old `.d` files.

## 2026-10-16 (evening): bigger transfers? Not while synchronous

With the watermark in, `PREFETCH_UNITS` swept (no code change kept), 10
loops each, ms per frame:

| transfer | load, 2016-05-01 | load, 2013 | held 3+ (2016-05-01 / 2013) |
|---|---|---|---|
| 8 sectors (kept) | 1.58 | 1.69 | 0 / 0 |
| 16 sectors | 1.45 | 1.54 | 1 / 0 |
| 32 sectors | 1.38 | 1.47 | 2 / 1 |

Bigger transfers save 0.13-0.2 ms a frame (the model said at most ~0.3:
only the fixed 342 µs is amortized), but while the loader is synchronous
each wait gets longer, and on the hard clip's thin frames (5% have no idle
time) that shows up as frames held 3. Async removes the waits; after that,
size only sets how long an urgent read might wait behind a transfer in
flight. Nelson: settle what drives the state machine before writing async
(DESIGN "Still open" 7).

## 2026-10-16 (evening): the cache is a watermark

Branch `watermark`. Decided with Nelson: the watermark wins on simplicity,
and after "what the loader's time is made of", on speed too. A stream's
cache is now one run of units going round the circle, `[lo, hi)` in
sequence numbers (unit `q % units`, slot `q % num_slots`): loads extend it
at `hi`, room comes from dropping `lo` once the reader has passed it, the
next unit to load is `hi`, the runway is `hi` minus the read position. A
read outside the run (a seek) starts it over at the reader; a `try_read`
miss now moves the read position too (the reader is there, so that's where
the loader should bring data). One transfer is one DMA into contiguous
slots. `find`, `victim`, `first_missing` and the slot states are gone.

No look-behind: the read position is where the last read began, and
everything we read reaches back less than that (measured for our audio,
mono VADPCM: 1,950 of 1,953 reads start behind the previous read's end, by
at most 445 bytes, inside the read before; the only long jumps back are
the loop restarts, which the circle covers). If a future reader needs to
reach further back, it declares how far at open (a property of its codec),
rather than a knob.

| clip | idle poll | loading poll | load phase, ms/frame |
|---|---|---|---|
| 2013 | 43 -> 1 µs | 1,721 -> 1,586 µs | 2.46 -> 1.69 |
| 2016-05-01 | 43 -> 1 µs | 1,724 -> 1,590 µs | 2.35 -> 1.58 |
| 2016-02-03 | 43 -> 1 µs | — -> 1,601 µs | 2.13 -> 1.38 |

Same units loaded in the same order (every stream trace matches the set's),
same frame logs (60 and 50 Hz, the hard clips), the same pictures
(`bb5aa614`, `1d600477`), and the stream test passes byte for byte. A
loading poll is now within ~25 µs of the card's cost model.

## 2026-10-16 (evening): what the loader's time is made of

Branch `loader-split`. Step 4 starts by asking where the loader's ~2.4 ms a
frame goes. The cost model (342 µs + 152.8 µs a sector) predicts ~1.5 ms;
the rest was unexplained. `hi_loader_poll` now counts and times its polls
by outcome (`hi_loader_stats`, printed after the run):

| clip | polls that loaded | polls that found nothing |
|---|---|---|
| 2013 | 1,723 × 1,721 µs = 1.80 ms/frame | 24,932 × 43 µs = 0.66 ms/frame |
| 2016-05-01 | 918 × 1,724 µs = 1.68 ms/frame | 13,977 × 43 µs = 0.65 ms/frame |

**About 15 polls a frame find nothing to do, at 43 µs each: 0.65 ms a
frame, over a quarter of the loader's time.** That's the set's scans
(`first_missing` and `runway_ms` call `find` for every unit of every
window), now run on every pass of the wait loop. Nelson's concern about
idle polls, measured: making "nothing to do" cost ~nothing is worth more
than bigger transfers could ever win back (at most ~0.3 ms a frame, the
fixed costs). A loading poll is 1,721 µs against the model's 1,564 for 8
sectors: ~160 µs of bookkeeping on top of the card.

## 2026-10-16 (evening): the video streams too; the RAM copy is gone

Branch `video-stream`. Streams part 2, step 3. The player's video reads
through a stream (24 units, ~1 s of runway at 96 KB/s, plus the decoder's
own 32 KB buffer), and the `VIDEO_NEED_DATA` wait gives the loader a turn
(Nelson spotted it: with streamed video, nothing else brings that data in;
it would have hung). `ram_file.c` is removed: nothing reads from RAM copies
any more.

**Every picture is identical** to the RAM reader's (per-picture Y hashes):
`bb5aa614` over 1,651 pictures (2013 clip), `1d600477` over 941
(2016-05-01). Memory at clip open: 1,947 KB used (was 2,512 KB; the 578 KB
copy is gone), 1,482 KB free.

| run | held 1 / 2 / 3+ | video misses / blocking | audio blocking | load | idle (avg / p5) |
|---|---|---|---|---|---|
| 2013, NTSC | 0 / 1001 / 648 | 3 / 1 | 1 | 2.46 | 15.9 / 0.3 |
| 2013, PAL | 5 / 1644 / 0 | 3 / 1 | 1 | 2.46 | 15.9 / 3.0 |
| 2016-05-01, NTSC | 5 / 934 / 0 | 65 / 1 | 2 | 2.33 | 10.3 / 0.0 |
| 2016-02-03, NTSC | 10 / 1679 / 0 | 35 / 1 | 1 | 2.13 | 9.9 / 0.0 |

(ms per frame; "misses" are `try_read`s that found nothing, covered by the
loader; the one video blocking read is the open.) Each file is read about
once per pass. Every frame is still held 2 vblanks at 30 fps (the 1s are
the refresh drift), but the margin is thinner: the loader's synchronous
card waits cost ~2.3 ms a frame (8-sector transfers, ~1.7 ms each on the
fake card), and on the hardest clips 5% of frames have no idle time left.
That's step 4: bigger transfers (fewer fixed costs), then async.

**Where the loader runs** (for the scheduler, Nelson: we'll have to
re-architect the loop once there are several decoders):

| where the loop spends time | loader gets a turn? |
|---|---|
| top of every frame (mixer, loader) | yes |
| `video_next_frame` returning NEED_DATA | yes, now |
| `video_next_frame` decoding the frame to show (queue empty, ~20 ms) | no; bounded |
| the framebuffer wait | yes, beside decode-ahead |
| blocked in `display_get` | no, by design: only when nobody has work |
| the mixer's own reads | no turn; a miss loads by itself (counted as blocking) |
| opening a clip | no; the open's blocking reads are by design |

## 2026-10-16 (evening): the audio streams from the card

Branch `audio-stream`. Streams part 2, step 2. `src/stream_reader.c`:
libdragon's readers over streams (`hi_stream_video_reader`,
`hi_stream_wav64_reader`; each opens its own stream and prints its stats at
close). The player's audio now streams (10 units, 40 KB, ~2.5 s at 16 KB/s);
the video still reads its RAM copy. The frame budget has a `load` phase for
`hi_loader_poll`.

**Where the loader runs** (reviewing it with Nelson): first it ran in the
framebuffer wait only once decode-ahead had nothing left to do. Nelson: then
the loader starves whenever the decoder is behind (a stream low on runway
waits behind a decoder refilling its queue), and the logic read unclearly.
Now decode-ahead and the loader each have a helper that times itself (like
`player_mix`), the wait runs both every time round (`|`, not `||`) and
blocks only when neither has anything to do, and the loader also gets a turn
at the top of every frame, next to the mixer. The hard clip's second
blocking read (starvation) went away; 1 left, at open.

**wav64 doesn't read strictly forward.** Its VADPCM decoder seeks to X,
reads 576 bytes, then seeks to X+~265 and reads 576 again, so each read
starts ~300 bytes behind where the last one ended. The stream's read
position was the *end* of the last read, so a read reaching back across a
unit boundary found that unit outside the window and maybe evicted: 129
blocking reloads in 10 loops, and a stall. Now the read position is the
*start* of the last read (where the consumer is), and what it just read
stays in the window (Nelson's "keep a unit back", without a knob): 1
blocking read in 10 loops (the open), and the card is read about once per
pass (279 transfers, 2,182 sectors). The stream test still passes.

**The bytes are right:** with a log line per read, the stream and the RAM
reader give the same 4,103 reads, byte for byte (`78282f36`). Without the
logging, timing shifts which read comes last (4,103 vs 4,102).

**Results** (10 loops, frame budget ms per frame):

| clip, console | held 1 / 2 / 3 / 4+ | audio blocking | load | idle |
|---|---|---|---|---|
| 2013, NTSC | 1 / 1000 / 648 / 0 | 1 | 0.30 | 16.9 |
| 2013, PAL | 5 / 1643 / 1 / 0 | 1 | 0.30 | 16.9 |
| 2016-05-01, NTSC | 5 / 934 / 0 / 0 | 2, then 1 | 0.26, then 0.39 | 11.2, then 11.4 |

**Found on the way: a clip's first frame.** How long frame 0 stays up
depends on tiny timing differences: with the same player code, builds that
differed only in debug output held it 4 vblanks (twice) or 1 (twice). While
frame 0 is on screen, frame 1 is decoded cold, and a cold decode can run
past three vblanks (the benchmark's first frames: 41-66 ms); after the
loader change, the 2013 run at NTSC landed on 4 again. Steady state
is unaffected; but every flip starts a clip, so this is part of the flip
design (DESIGN "Still open" 4).

## 2026-10-16 (evening): the frame budget, measured in the player

Branch `frame-budget`. Streams part 2, step 1: before the player reads
through streams, where does a frame's time go? `src/frame_budget.c`: the
player loop is always in one phase (other, next, ahead, idle, blit, audio),
each switch charges the time since the last one to the phase being left
(CPU counter; RSP and RDP run alongside), and the summary prints per-frame
averages plus the spread of **idle** (blocked in `display_get` with the
picture queue full: the loop's free time) and **busy** (everything else).
`HI_CLIP=<name>` picks the clip at build time (default: the 2013 clip, so
the baselines hold; a stamp makes the switch rebuild `main.o`).

Fake-SD build, still reading from RAM, ares at 60 Hz, 10 loops, ms per frame:

| clip | fps | held 1 / 2 / 3 / 4+ | skips | ahead | idle | idle p5 | audio | blit | next |
|---|---|---|---|---|---|---|---|---|---|
| 2013-06-21 | 25 | 0 / 1002 / 647 / 0 | 0 | 21.3 | 17.2 | 2.7 | 0.9 | 0.1 | 0.5 |
| 2016-05-01.ixWOBgjwE76 | 30 | 6 / 933 / 0 / 0 | 0 | 20.2 | 11.6 | 1.0 | 0.8 | 0.1 | 0.7 |
| 2016-02-03.iJvmp96PD3z | 30 | 9 / 1680 / 0 / 0 | 0 | 21.1 | 10.9 | 3.0 | 0.8 | 0.1 | 0.5 |
| 2015-11-25.izEMVOi7uPJ | 30 | 9 / 1460 / 0 / 0 | 0 | 16.2 | 15.9 | 10.2 | 0.8 | 0.1 | 0.3 |

(The 2013 row is the same at 50 Hz, where it holds 2 vblanks a frame; the
frame logs and trace are unchanged by the instrumentation.)

- **The hardest Vines play perfectly at 30 fps on NTSC:** every frame 2
  vblanks, except the short frames from the 59.826 Hz drift (one per ~172
  frames, as predicted), and no skips.
- **About a third of the frame is free on average** (11 ms of 33.3 for the
  hardest clips), but on the thinnest 5% only 1-3 ms: the picture queue
  covers those.
- **Decoding is the frame** (16-21 ms in `video_poll`); audio is under 1 ms,
  queueing the blit 0.1 ms.
- **The cache question isn't about speed:** an idle loader poll (16-65 µs
  for 1-4 streams of 16 units) is under 1% of the free time, and the worst
  case measured (4 × 32, 195 µs) under 2%. So set vs watermark is a choice
  for simplicity (Nelson), not performance.
- **Neighbor pre-decode:** a clip's first frame is 41-66 ms of decode, about
  4-6 frames' worth of the hardest clip's free time each.

## 2026-10-16 (late afternoon): the Vines live on the card only

Branch `sd-media`. Decided with Nelson: no media in `rom:/`. The config
flash is a W25Q128 (16 MB), and the game gets its upper half, 8 MB; with
media packed in, the cart ROM was already 5.9 MB with eleven clips. Now:

- **`sdcard/`** holds the encoded Vines (what goes on the card);
  `scripts/encode-media.sh` writes there and `make-sd-image.sh` builds
  `sdimg/sd.img` from it.
- **`filesystem/`** is the ROM's own assets (title screens, the 404 easter
  egg, a "can't read the card" screen): needed in the first second, before
  the card is up. Empty for now.
- **Every build opens the Vines from `sdhi:/`** (`HI_MEDIA_PREFIX`). The
  cart build reaches the card through the MCU, so it no longer plays
  anything in ares; `make emulate` and `make ares-test` now run the fake-SD
  ROM (the `-fake` targets are gone).

Proof: `sd.img` rebuilt from `sdcard/` is byte-identical (`8dc8d6ac`), and a
full `encode-media.sh` rerun changes nothing (manifest, encodes, card).
Fake-SD frame logs at 60 and 50 Hz, trace `e20e58ad` and the stream test
are unchanged. ROM sizes: cart 393 KB (was 5.9 MB), fake SD 7.7 MB.

## 2026-10-16 (late afternoon): ten more Vines, and what they cost to decode

Branch `media-vines`. Nelson picked ten 30 fps Vines (2014-2017: busy,
flickery, calm) into `media/`; `scripts/encode-media.sh` encoded them with
the usual settings (the 2013 clip's outputs kept their hashes; same ffmpeg,
6.1.1-3ubuntu5). These are the NTSC set: 30 fps as recorded. PAL encodes
(25 fps) come with the retiming decision (DESIGN "Still open" 3).

**Decode cost** (a throwaway benchmark ROM in ares: each clip decoded flat
out from RAM, `buffered_pics` 1, `rspq_wait` per frame; decode only, no
blit, audio or loader), ms per frame, first frame listed apart:

| clip | mean | p95 | worst | > 33.3 | worst 4 in a row | first |
|---|---|---|---|---|---|---|
| 2016-02-03.iJvmp96PD3z | 19.1 | 25.3 | 36.1 | 1 | 29.4 | 65.5 |
| 2016-05-01.ixWOBgjwE76 | 18.6 | 28.9 | 33.5 | 1 | 31.0 | 54.1 |
| 2014-05-11.MgpLzxVK7WH | 18.2 | 26.4 | 28.6 | 0 | 28.2 | 55.9 |
| 2015-11-17.iuzDTwTeaQX | 17.0 | 25.8 | 29.5 | 0 | 25.1 | 54.7 |
| 2015-01-10.OpUK2KHMMdA | 16.4 | 24.0 | 35.5 | 2 | 31.0 | 47.4 |
| 2015-11-23.izrBBVvWQb5 | 16.3 | 22.6 | 34.8 | 1 | 26.9 | 63.0 |
| 2017-01-16.53EOTgtWJj0 | 14.9 | 23.3 | 26.1 | 0 | 19.0 | 45.8 |
| 2017-01-16.533p0Zx6qm0 | 14.7 | 24.0 | 26.6 | 0 | 21.5 | 40.9 |
| 2015-11-09.elexwJPJhqJ | 14.4 | 22.8 | 27.0 | 0 | 20.8 | 41.2 |
| 2015-11-25.izEMVOi7uPJ | 13.8 | 21.3 | 23.4 | 0 | 17.9 | 49.1 |
| 2013-06-21 (25 fps) | 19.6 | 28.1 | 32.0 | 0 | 27.5 | 66.1 |

Every clip decodes inside the 30 fps budget (33.3 ms) with ~14-19 ms to
spare on average; a few single frames go over, but no 4 in a row do (the
player's queue is 4). A flip pays 41-66 ms for the first frame. Bytes per
picture only loosely predict cost (correlation 0.65). **Hard:**
2016-05-01.ixWOBgjwE76 (heaviest stretch, 10 I-frames in 3 s) and
2016-02-03.iJvmp96PD3z (highest mean, worst frame). **Typical:**
2015-11-23.izrBBVvWQb5. **Calm:** 2015-11-25.izEMVOi7uPJ. (The benchmark
printed with `printf` at first; buffered output never reached ares's log,
which looked like a hang. Use `debugf`.)

Tests unchanged: frame logs at 60 and 50 Hz, fake SD trace `e20e58ad`, stream
test output identical. The ROM build is now 5.9 MB (media in `rom:/`), the
fake-SD build 13 MB (with the 7 MB card).

## 2026-10-16 (afternoon): ares at 50 Hz, like Alex's console

Branch `pal-test`. Alex's N64 is PAL; every ares run so far was 60 Hz.
`ARES_REGION=PAL` makes `scripts/ares-test.sh` pass ares
`--setting Boot/Prefer=PAL`: our ROMs are region free (header byte 0x3E is
0), so ares's preference picks the console. (A `P` region byte alone
didn't do it here; I didn't dig into why.) `main.c` now prints a `TV:`
line, so every log says which console it ran on.

Results, both ROMs (ROM and fake SD), 10 loops:

| console | TV line | held 1 | held 2 | held 3 | 4+ |
|---|---|---|---|---|---|
| default | NTSC, 59.826 Hz | 0 | 1001 / 1002 | 648 / 647 | 0 |
| PAL | PAL, 49.920 Hz | 6 | 1643 | 0 | 0 |

Same `skips=0`, same fake SD trace. At 50 Hz our 25 fps clip is 2 vblanks a
frame, except 6 frames held 1: PAL's real refresh is 49.920 Hz, so 2
vblanks are 40.06 ms against a 40 ms frame, and the sync drops a vblank
every ~312 frames (events 313, 628, 943, 1259, 1574, plus the first frame).
Options in DESIGN "Still open" 3 (encode at the console's real rate, or
scale the audio rate at playback). Nelson's plan stands: an encode per
region (25 fps PAL, 30 fps NTSC), so NTSC at 30 fps is the budget to
design against.

## 2026-10-16 (midday): streams, step 3 part 1 (cache + loader, tested)

Branch `streams`. `src/hi_stream.c` (`include/hi_stream.h`): a file on the
SD card through a small cache of 4 KB units, and the loader. Nothing uses it
yet; the player still reads from RAM.

**Decided with Nelson this morning:** 8-sector transfers and an 8-sector
blocking minimum to start; the file's place on the card mapped once at open
(any number of pieces; don't assume contiguous); memory allocated once (one
pool for 4 streams × 32 units, reused by every open). **A file is a circle**
(Nelson): prefetch past the end continues from the start, so a decoder that
loops finds the start cached, and no one tells the stream it loops.
`video_set_loop` stays the only place looping is decided.

**How.** At open, walk the cluster chain once through FatFs (`f_lseek` into
each cluster, read `fil.clust`) and keep it as runs of sectors; after that
no FatFs in the data path, and units DMA straight from the SD buffer into
the cache. `hi_stream_try_read` copies what's cached (0 = not yet, never
touches the card); `hi_stream_read` loads what's missing first.
`hi_loader_poll` does at most one transfer, for the stream with the least
runway (ms cached ahead of its read position), synchronous for now.
Eviction drops the unit furthest behind the read position; the window is
as many units as the cache holds, going round the circle.

**Proof: stream-test ROM** (`make ares-test-stream`; fake SD). Reads each
file three ways and compares every byte with FatFs: blocking reads of odd
sizes twice round; 300 blocking reads at random offsets; and try_read fed
by `hi_loader_poll`, three times round, rewinding at the end like a looping
decoder. Files: our .m1v and .wav64 (1 piece each) and `frag.bin`, which
`scripts/make-stream-test-image.sh` puts in 4 pieces on a copy of the card
(clusters 26, 28, 30, 32-33; mtools needed its FAT32 next-free hint reset
to reuse the holes). All PASSED. With the loader feeding try_read, each
file is read once per pass (e.g. the .m1v: 3,507 sectors for 3 passes of
1,129), only the very first read misses, and the start was already cached
at every rewind (2 of 2, all three files).

Normal ROMs unchanged (`skips=0, held 4+:0`, trace `e20e58ad`).

**Next (part 2):** stream readers for wav64 and video, the player polling
the loader (Nelson: wake the video side only when there's something new),
then sweep the sizes with the fake card. Open question: the ROM build
reads media from `rom:/`, not the SD card; streams need a ROM backend there,
or the hardware build moves to the card.

**Reviewed with Nelson after lunch.** The interface is right; the
implementation stays open (DESIGN "Still open" 2: set vs a ring with a
watermark, or the set with incremental reductions). Measured the loader's
bookkeeping: an idle poll costs 16 µs (1 stream × 16 units) to 195 µs
(4 × 32), growing as streams × window × slots; Nelson: an idle poll should
be virtually free. Also from the review: design against 30 fps clips, and
Alex's N64 is PAL (50 Hz) while ares has run at 60 Hz (DESIGN "Still open"
3). Extent fields renamed `start` / `count` (were `sector` / `sectors`);
stream test unchanged.

## 2026-10-16 (late morning): reader_blocking gone

Fork branch `open-fill`. The parked idea, done (Nelson: the repeated
"blocking or not" choice in the load callback felt wrong once looping
lived there too). Open reads with the blocking read until the whole
sequence header (start code + at most 136 bytes) is in the buffer, decodes
it with no load callback installed, and only then installs the callback,
which only ever uses `try_read`. LD_SAR comes before the header, so it's
read too.

Same frame log (`skips=0, held 4+:0`), same trace, every picture identical,
also with 64-byte blocking reads at open plus the 0 / 2 KB `try_read`; an
LD_SAR=4:3 copy of the clip reads as aspect 1.3333.

After lunch, reviewing it with Nelson: the "is the whole header here?"
check moved into pl_mpeg (`plm_video_header_in_buffer`, fork 6d65418),
sharing its 136-byte constant with `plm_video_decode_sequence_header`, so
the bitstream knowledge stays in the bitstream library (Nelson). Why not
just retry `plm_video_has_header` on partial data: it looks for LD_SAR only
once, and a failed scan moves the read position. How long open blocks is
the reader's choice (`read` may return as little as one byte), so on a
flip that's the stream reader's call, in hi-player, not the fork's.
Rechecked: frame log and trace unchanged, and the same per-picture hash
(`bb5aa614` over 1,651 pictures, a new hash patch, so not comparable to
the earlier `ea5993a9`) on main's libdragon, on this branch, with the
stingy reader, and with the LD_SAR copy (aspect 1.3333).

## 2026-10-16 (late morning): the invisible loop

Fork branch `video-loop` (nelgau/libdragon 67f2a75, three commits: frame
index from the stream, the free-buffer fix, looping), hi-player branch
`video-loop`. The loop plan from this morning, built.

**Result** (hardware path and fake SD, 10 passes):

| | before | now |
|---|---|---|
| frame log | `skips=2-3, held 4+:9` | `skips=0, held 4+:0` |
| held 1 / 2 / 3 vblanks | 5 / 988 / 644 | 0 / 1001 / 648 |

Every frame is shown, each for 2 or 3 vblanks (25 fps on 60 Hz), across
every loop. The skips went too: they came from the audio starting at open,
~66 ms before the first frame.

**What changed.**
- Decoder: `video_set_loop` (MPEG-1, reader mode). At the end of the data
  it rewinds the reader and keeps decoding; the repeated header is skipped.
- Frame index from the stream: GOP time code + temporal reference, parsed
  as the decoder goes. Our clip has 2 GOPs (0:00:00:00 closed, 0:00:04:03
  open). Equal to the count on all 1,660 frames (player assert, before the
  rewrite).
- Player: take a frame, then sync on its own index, then show; frame 0
  starts a pass and showing it starts the audio (every pass, including the
  first). The player's frame counter and loop point are gone.

**Bug found on the way** (Nelson: "if it feels wrong, bring it back"; I
fixed it because it's one line, but it's worth a look). With the decoder
looping, the queue was mostly *empty* (0 pictures waiting 659 of 1,660
times, against 3 waiting 90% of the time before), though nothing was
held. Counting why `video_poll` stopped: "no free output buffer" 947 times.
Watching the buffers at each pass start: the three references migrate,
pass by pass, from buffers 0-2 into the extra buffers 3-6 (`ref=07` → `0e`
→ `1a` → `58` → `70`), and `plm_video_find_free_b_buffer` only searched
3 and up, so the base buffers were lost for good. Rewinding (which unlocks
everything) hid it. Fix: any buffer that's neither a reference nor locked
is free. After: the queue is full 1,587 of 1,660 times (96%).

**Proof.**
- Every picture identical to file mode, 1,650 of them (`hash=ea5993a9`),
  indices 0..164 repeating. Same with a reader whose `try_read` alternates
  "not yet" and 2 KB (NEED_DATA everywhere, including mid-GOP-header).
- Fake SD `trace=e20e58ad`, unchanged (reads only at open).
- Each fork commit checked on its own: with the first two (no looping)
  and the old player, playback is unchanged (`skips=2-3, held 4+:9`) and
  the stream-derived index equals the player's count on every frame.
- Not checked yet: the A/V offset at the seam (audio starts when frame 0
  is submitted; it appears at the next vblank, and the mixer has buffered
  audio). Needs a way to measure against the 40 ms target.

## 2026-10-16 (morning): the loop plan, queue depth, frames that know their index

**Plan (talked through with Nelson this morning; DESIGN "Loop").** The
decoder loops itself (`video_set_loop`), each frame carries its index, the
player takes a frame first and then asks the sync controller what to do
with it, and audio *starts* (not restarts) when frame 0 is shown, every
pass including the first. The fork's video API is ours now: change it
cleanly and update libdragon's own callers, no compatibility wrappers.

**Queue depth** (temporary probe, 4 loops): at `buffered_pics = 4` the
queue holds 3 waiting pictures plus the one on screen (`plm_video_out_full`
counts the current one). It sat at 3, i.e. full, for 602 of 664 frames.
At the end of every pass it drains 3 → 2 → 1 → 0 over the last three
frames (nothing left to decode), so frame 0 starts cold; at the start of a
pass it takes ~7 frames to refill. With the decoder looping, 3 waiting
frames are 120 ms of cushion against the 66 ms the first I + P costs.

**Frame API** (fork branch `frame-api`, nelgau/libdragon 613b18c):
`video_status_t video_next_frame(video_t *v, video_frame_t *frame)`,
where `video_frame_t` is the picture (`yuv_frame_t yuv`) plus `int index`.
Replaces `bool video_next_frame`, `video_next_frame_status` and
`video_get_frame`. The codec owns the whole frame, index included
(Nelson: one source of truth; a first version had `video.c` count frames
for codecs without an index hook, which would go wrong as soon as a codec
loops on its own). MPEG-1: the index is tagged as each picture enters
pl_mpeg's output queue, so it travels with pictures decoded ahead. h264:
counted inside `h264.c`. `fmv.c` updated; the videoplayer example builds
and links (its media download is blocked here). Player: takes the frame from
`video_next_frame` and passes it to `player_present`; the frame log
records `frame.index`.

**Proof.**
- The player asserts `frame.index == frame_idx` on every frame: held for
  all 1,660 frames, 10 loops, both ROMs (skips included).
- Every picture identical: 1,650, `hash=ea5993a9`.
- Hardware path `skips=3, held 4+:9`; fake SD `skips=2, held 4+:9`,
  `trace=e20e58ad`, both the same as the RAM-source runs (the hardware
  path's skips=2/3 is the usual noise).
- **Nelson to check (likely in Montreal):** the videoplayer example
  (h264, through `fmv.c`: playback, pause, seek, loop). Neither runs here;
  both compile and link.

**Faster test runs.** ares paces itself to its audio output; emulated time
doesn't depend on it. `scripts/ares-test.sh` now runs unpaced
(`Audio/Blocking=false`; `ARES_REALTIME=1` restores pacing): a 10-loop run
went from 80 s to 59 s with an identical frame log, and building plus
running both ROMs takes 100 s. This workspace has 2 cores, so two
independent runs can go side by side; more needs a bigger machine (after
Montreal, with the bench).

## 2026-10-15 (bedtime): where the loop stall goes

Reference for step 3 first: with the RAM source nothing touches storage
during playback, so `skips=2, held 4+:9` is the I/O ceiling. Streams over
the cache should reproduce it exactly; any difference is the cost of
streaming. (Not the ceiling for the player: the loop stall and the two
skips are scheduling, not I/O.)

Timed the loop point (temporary patch, hardware path, 4 loops, all three
loops within 1%):

| step | time |
|---|---|
| last show → END returned | 113 µs |
| `video_rewind` | 90 µs |
| audio stop + play | 45 µs |
| **decode frame 0** | **66.5 ms** |
| present frame 0 | 1.1-1.5 ms |
| show-to-show across the loop | 68.2-68.7 ms (≈ 4.1 vblanks) |

So the stall is entirely decoding frame 0 from a cold decoder. With B
pictures, pl_mpeg outputs the first I picture only once the next reference
(a P) is decoded too, so that's two pictures (I + P) back to back, with no
decode-ahead to hide them: the queue drained during the last frames, while
the player polled the decoder ~169 times with nothing left to decode. For
comparison, `next_frame_status` averages 0.75 ms during playback, because
decode-ahead hides the cost.

This is the case for the parked continuous-feed loop: the reader wraps to
offset 0 instead of ending, so the decoder runs straight into the next
pass and decodes its I and P during those idle polls. Open question: how
the player knows where a pass starts (frame count from the media pipeline,
or the GOP time code going back to 0).

## 2026-10-15 (late night): the player reads through readers (DESIGN step 2)

Branch `ram-source`. The player now opens video with `video_open_reader`
and audio with `wav64_load_reader`, and decodes with
`video_next_frame_status` (on NEED_DATA it holds the frame and keeps the
audio going). The readers come from `src/ram_file.c`: the whole file read
into RAM at open, freed by the reader's close. Readers only, no second
path (Nelson's pick); step 3 swaps the RAM copy for streams. A clip that
doesn't fit asserts with its size.

**Proof.**
- Every picture identical to file mode: 1,650 pictures, `hash=ea5993a9`.
- Hardware path: `n=1660 skips=2, held 4+:9` (one run gave skips=3, the
  usual ±1 timing noise). The 9 long holds are still the loop point, now 4
  vblanks instead of 5 (rewind no longer refills a 128 KB file buffer).

**Fake SD, both consumers on the card** (was the bad case):

| | before (main) | RAM source |
|---|---|---|
| frame log | `skips=28, held 4+:36` | `skips=2, held 4+:9` (same as ROM) |
| SD reads | 7,561 (7,377 single-sector) | 29 (20 of 64 sectors), all at open |
| card busy | 3,582 ms | 80 ms |

As DESIGN predicted: the audio single-sector reads and the refill stalls are
gone. The first version read 1 KB at a time (677 reads, newlib's FILE
buffer); `setvbuf(_IONBF)` makes the one big `fread` reach FatFs whole.

**Memory (4 MB).** Clip open 1,535 → 2,109 KB used (+686 KB of files, −96 KB
because the video buffer is 32 KB instead of file mode's 128 KB); peak 2,133
KB, 1.3 MB free. Closing leaves 1,347 KB in holes (was 773): the
fragmentation experiment matters more once clips flip.

## 2026-10-15 (night): the last picture, fixed

Fork branch `mpeg1-tail` (nelgau/libdragon f6d69fe, one commit on top of
`hi-player`). Three end-of-stream bugs in pl_mpeg.

**Where exactly.** Dumped the last picture and compared it with ffmpeg's
decode, macroblock by macroblock: only the bottom row is wrong, and only from
its second macroblock on (row 13: `64 10 17 16 14 26 31 20 13 18 22 19 22
19` dB). That's Nelson's stripe: our encode has one slice per row, and the
last slice is 7 bytes of data with nothing after it (no end code). The
stream ends, in decoding order, with that B picture.

**Why.**
1. `plm_buffer_showbits` (libdragon's 64-bit VLC fast path; upstream reads
   bit by bit) returned 0 for all 64 bits when fewer than 64 were left, so
   the whole last slice was decoded from zeros. Its first macroblock came
   out right by luck (a still corner of the picture).
2. `plm_buffer_peek_non_zero(23)`, the "more macroblocks in this slice?"
   test, returned FALSE when fewer than 23 bits were left, so the slice
   ended early (also upstream).
3. The end-of-stream flush only output the last reference picture if the
   last decoded picture was I or P (also upstream). Ours ends with a B,
   whose backward reference (the final P) is the last frame to show: never
   output, hence 164 pictures against ffmpeg's 165.

**Fix.** Past the end of the data, bits read as 0 (1 and 2), which is what
`plm_buffer_read` already does; always flush the pending reference (3).
Each step measured separately (2 loops, last pictures vs ffmpeg): 1 alone
fixes macroblocks 1-8 of the row; 1+2 the whole row (picture 56.4 dB, the
row 58); 1+2+3 adds the final P (56.4 dB).

**Proof.**
- All 10 passes, file mode: pictures 0-162 of every pass byte-identical to
  before; the last B and the final P now each have one hash on every pass
  (before, the bad rows showed whatever was left in the buffer).
- Reader mode now gives exactly the same pictures as file mode, last ones
  included (`hash=ea5993a9` in both).
- Video-only fake SD: `trace=0eadfd26`, unchanged.
- New frame-log baseline (it's a fix, so it moves): hardware path
  `n=1660 loops=10 skips=2, held 4+:9` (was n=1650: 165 frames per pass).

**Also learned.**
- I was wrong earlier (on the unmerged push branch) that zero-padding the
  file didn't help: 16 zero bytes after the stream fix 1 and 2 on the old
  decoder. A media-pipeline fix was possible, but it wouldn't have
  recovered the final P.
- Reader mode had a latent version of bug 1 mid-stream: if data stopped
  within 8 bytes after a picture's last slice, that picture could decode
  wrong. Fixed by the same change.
- **All 9 frames held 4+ vblanks are the loop point**: the last frame
  before each loop is held 5 vblanks (`L1 f164 held 5 LOOP` ... `L9`).
  That's the loop stall, and it's now the whole gap to "no frames held
  4+". (It was there before too, on f163.) Next target.
- Upstreaming 2 and 3 (pl_mpeg) and 1 (libdragon): Nelson's call.

## 2026-10-15 (evening): MPEG-1 reader mode (libdragon change B, second try)

Fork branch `mpeg1-reader` (nelgau/libdragon b4c8f8b, three commits on top
of `hi-player`). Replaces the push version (fork branch `mpeg1-push`, kept for
reference, not merged).

**Why not push.** Push worked, but with no bytes at open, `video_get_info`
was only valid after the first frame. The player had to decode frame 0
early and remember not to decode another (a "pending frame" flag), right
where loops and flips happen. Passing the first bytes to open didn't feel
right either, because then the caller has to know the header is at the front.
Nelson: "We almost want something like a reader for video." pl_mpeg
already pulls its data through a load callback (an `fread` in file mode), so
a reader is file mode with a different source, the same move as wav64's
reader. Push had turned the decoder's existing pull around.

**What it is.**
- `video_open_reader(codec, reader, parms)`. `video_reader_t` has `read`
  (may block; used only at open, to decode the header), `try_read` (never
  blocks; used while decoding), `rewind`, optional `close`. Both reads
  return bytes, or `VIDEO_READ_END`; `try_read` can also return 0 for "not
  yet", so "no data yet" and "end of stream" can't be confused.
- Open blocks for the header, like file mode, so info is valid right after
  open in both modes. No pending frame.
- `video_next_frame_status` (FRAME / NEED_DATA / END); `video_next_frame`
  wraps it. h264 untouched.
- Fixed 32 KiB buffer (`reader_buffer_size`); asserts instead of hanging if a
  picture can't fit.
- Rewind: the reader goes back to 0; the decoder keeps the header it already
  decoded and skips it, so a loop never needs a blocking read.
- `try_read` is called at a clean point: pl_mpeg checks that the whole next
  picture is in the buffer before decoding it, so the callback only runs
  between pictures (Nelson caught that I'd overstated this).
- Side fix: pl_mpeg reads an optional `LD_SAR` aspect tag (videoconv64
  writes it for non-square pixels) by seeking back to 0, which ring buffers
  skipped. Reader mode now reads it too. Our clips don't have it.

**Don't rescan (Nelson's concern).** Each retry rescanned the whole partial
picture for the next start code: busy waiting, since the answer can only
change when bytes arrive. Fix: a failed scan remembers how far it got, and
the next one continues from there (`plm_buffer_has_start_code_resume`).
Same result as a full scan. I first also added a gate (after NEED_DATA, ask
the reader directly and skip the decoder unless bytes arrived), counting
delivered bytes on the side. Nelson found the counter hacky; with resume,
a retry with no new bytes is already almost free, so the gate is gone
(third commit). Nelson: gating, i.e. waking the video "process" only when
there's something to consume, belongs in our scheduler.

**Proof.**
- File mode: hardware path `skips=2, held 4+:9`; video-only fake SD
  `trace=0eadfd26`. Unchanged after each commit.
- Reader mode (temporary test: clip in RAM; blocking read hands out 64 bytes
  per call, so the header takes 3 reads; `try_read` alternates "not yet" with
  2 KB): ~1,800 NEED_DATA per run. All 1,640 pictures hashed (Y plane, after
  `rspq_wait`, uncached): identical to file mode except the last picture of
  each pass, as with push. Same after the gate and resume.
- Scanning (temporary counter): 12.6 MB scanned over 10 passes of the 578 KB
  clip before, 5.78 MB after, i.e. each byte exactly once, like file mode.
  Time in NEED_DATA calls: 1.73 s before; 1.28 s with gate and resume; 1.19 s
  with resume alone (same bytes scanned). What's left is the scan itself,
  about 0.2 µs per byte; file mode pays the same inside frame calls.
- `LD_SAR`: a copy of the clip with `LD_SAR=4:3` prepended reads as aspect
  1.3333 in reader mode, pictures identical.

**Last picture, new clues** (bug still parked):
- Nelson has seen it on screen: "a horizontal stripe of one or two
  macroblocks high" at the bottom of the last frame. Our encode has one
  slice per macroblock row, so it looks like the last slice or two never
  get decoded.
- In reader mode the wrong last picture alternates between two hashes from
  pass to pass: the undecoded rows show whatever an earlier picture left in
  that buffer.
- The missing 165th picture: at end of stream, `plm_video_poll` flushes the
  final reference picture only if the last decoded picture was I or P. Our
  stream ends with a B, so the final P is never emitted.

**Direction check.** This one feels right: audio and video take data the
same way, the decoder pulls exactly as it always did, and the waiting policy
lives in our player. Small choices to revisit if they chafe: `rewind`
instead of wav64's `seek` (the decoder only ever goes back to 0), and the
reader type isn't shared with wav64 (Nelson: not yet).

## 2026-10-15 (afternoon): wav64 read strategies (libdragon change A)

Fork branch `wav64-reader` (nelgau/libdragon, commit a7045e4, on top of
`hi-player`). Step 1 of DESIGN.md, part A.

- Every codec read (raw, VADPCM, Opus, ULC) goes through `wav64_io_seek` /
  `wav64_io_read` / `wav64_io_dma_async` instead of `lseek`/`read` on the fd
  and ROM special cases.
- Behind them, a public `wav64_reader_t`: `seek` + `read` (cursor, like
  lseek + read), optional `close`, optional `dma_async` (returns a DMA
  ticket, or 0 to fall back to seek + read). Built-in file and ROM readers;
  `wav64_load_reader()` for ours.
- **Deviation from DESIGN.md:** a seek/read cursor instead of pure read-at.
  Opus reads frame after frame relying on the fd's hidden position, and the
  open path peeks and seeks back, so a cursor makes the conversion
  one-for-one (and provable). Our streams read at a position too.
- Side effect, ROM path only: when the ROM reader can't DMA (mismatched
  parity), the raw codec now waits for the buffer's previous DMA before
  reading through the cache. VADPCM already did this; it closes a latent
  race and can't affect our files.

**Proof (ares, 4 MB):**

| | before | after |
|---|---|---|
| hardware path (audio from ROM: async DMA + attack cache) | `skips=2, held 4+:9` | identical |
| audio-only fake SD (video from ROM) | 7,223 reads, `trace=8fb86cd5 set=7fef8576` | identical |

Opus and ULC compile but weren't exercised (our audio is VADPCM).

**Follow-ups (Nelson's review):**
- `internal_open` split into front doors (`open_by_name`, `wav64_loadfd`,
  `wav64_load_reader`) and a core that only knows readers. Verified
  unchanged.
- The core seeks to 0 before the header instead of requiring readers to
  start there. Audio-only trace unchanged (no SD I/O). The hardware path
  moved from `skips=2` to `skips=3` (stalls identical), but adding a
  5/20/100 µs delay at load, with no I/O, moves it back to 2. That startup
  skip is sensitive to start timing, like the slice counts: treat ±1 skip
  at startup as noise, and use the traces for proof.
- Built-in readers own their state (allocated in `fdreader_make`, freed by
  their `close`), so `internal_open` takes only `(wav, reader, name, parms)`
  and knows nothing about files. One ~16-byte allocation per sound.
  Verified unchanged.

## 2026-10-15 (afternoon): Memory, measured (branch `mem-probe`)

**ares was emulating 8 MB.** Its Expansion Pak setting defaults to on, so
every run before this had twice the RAM a stock console has. Alex's console
may not have the pak, so `scripts/ares-test.sh` now passes
`--setting Nintendo64/ExpansionPak=false` unless `ARES_EXPANSION_PAK=1`.
Playback numbers are identical at 4 MB (`skips=2, held 4+:9`).

**Heap at 4 MB** (`mem_probe`, printed after the frame-log summary; the
heap is 3,460 KB, the rest is code, data and stack):

| point | used | free |
|---|---|---|
| boot | 1 KB | 3,459 KB |
| subsystems (RDPQ, YUV, audio, mixer, codecs) | 158 KB | 3,301 KB |
| display (2 × 320×240 × 32 bpp) | 758 KB | 2,701 KB |
| clip open (decoder pictures, 128 KB bitstream buffer, audio, blitter) | 1,535 KB | 1,924 KB |
| peak while playing | 1,560 KB | **1,900 KB** |
| clip closed | 787 KB | 2,672 KB, of which 773 KB in holes |

**Takeaways.**
- About 1.9 MB is free during playback; the streams need roughly 250 KB.
  Plenty of room without the Expansion Pak.
- Closing a clip leaves 773 KB of free memory in holes (`fragmented`), not
  one block. Opening and closing a decoder per flip would fragment the heap
  over time. **Allocate decoders and stream buffers once and reuse them
  across clips.**

## 2026-10-15 (late morning): Tidy the player; how to prove a refactor (branch `tidy-player`)

**Change.** Groundwork for the streaming work, no behavior change:
- Frame log moved out of `main.c` into `frame_log.c/.h`.
- Mailbox soak test removed (nothing called it; it's in history and in hicart).
- `hi_video_play` moved to `player.c/.h` and split into `player_open` / `player_sync` /
  `player_loop_point` / `player_present` / `player_close` around a
  `player_t`, with named constants. Same calls in the same order, and the
  same heap allocations in the same order (where pl_mpeg's buffer lands
  decides the bounce-buffer path, so it affects the I/O).

**How we proved it.** The fake card now prints two fingerprints of its
requests: `trace` (ordered) and `set` (any order).

- Hardware path (`rom:/`): `skips=2, held 4+:9`, exactly the original
  baseline. The extra startup frame seen on `fake-sd` is gone, more evidence
  it was code-layout noise.
- Fake SD, audio and video both from the card: the counts and fingerprints
  move between builds even when the logic is identical. Audio and video
  requests interleave by timing, and with `FF_FS_TINY` FatFs reloads its one
  shared sector window differently, so even the number of reads shifts by a
  few (7,564 vs 7,561). Adding the fingerprint code alone changed the frame
  log of the baseline commit. **With two consumers on the card, the I/O
  trace is not a stable oracle.**
- Strict check: a temporary build (not committed) of the baseline and the
  refactor with audio from `rom:/`, so only video touches the card. Both
  issued the identical 258 reads: `trace=0eadfd26 set=40801921`. Frame logs
  differ by two held frames (timing noise).

**Lesson for the streaming work.** To prove a refactor of one consumer, take
the other consumer off the card. The new loader also changes this: once one
scheduler decides the order of reads, interleaving stops being an accident
of decode timing.

**Also found.** libdragon's MPEG-1 codec implements neither `seek` nor
`seekfast`, so `video_seek` returns -1 and the `.seek` files we generate
aren't loaded for MPEG-1. The sync controller's SEEK_AND_RENDER path is a
no-op for our clips.

## 2026-10-15: Simulated SD card for ares (branch `fake-sd`)

**Why.** No hardware until mid-November, so we need an instrument for SD
streaming designs: an emulator build that runs the real driver path (FatFs,
`sdhi_disk_read`) against a simulated card that times like the real one.

**The seam is the SD card, not the mailbox.** The mailbox is a hardware
transport (ping, future commands). The fake is a *behavioral simulation* of
the SD card: it reproduces the card's effects as the N64 sees them (what
lands in the SD buffer, and when) and never sees a command ID. Top to
bottom:

- FatFs → `src/sdhi.c` (disk callbacks). Calls `sd_init`, `sd_status` and
  the read handle, never the mailbox. `sdhi_disk_read` behaves exactly as
  before: 64-sector chunks, bounce buffer for destinations that aren't
  8-byte aligned.
- `include/sd_card.h` / `src/sd_card.c`: the SD card API. `sd_init()`,
  `sd_status(&bits)`, and a handle for one read: `sd_read_start(r, sector,
  count)`, `sd_read_ready(r)` (non-blocking), `sd_read_wait(r)`,
  `sd_read_dma(r, dst, first, n)`. Bool returns mean "error", throughout.
  `sd_card.c` enforces every rule, in shared code that both builds run, so
  the cart and the fake can't drift:
  - one read (or other card command) in flight: starting a read, init or
    status while the device is busy asserts;
  - a read is 1..`SD_BUFFER_SECTORS` (64) sectors;
  - no DMA before the read finished, or after it failed;
  - no DMA from a superseded read (each handle carries a sequence number;
    the buffer only holds the latest read);
  - the DMA'd sectors lie inside the read; the destination is 8-byte aligned.
- `include/sd_dev.h`: six device primitives with SD-card semantics: init,
  status, start a read of n sectors at sector s into the buffer, busy, did
  the last read fail, DMA bytes out of the buffer at an offset. They don't
  check anything; `sd_card.c` already has. Exactly one backend is linked:
  - `src/sd_cart.c`: the cart. `cmd_start` / `cmd_busy` / `cmd_finish`
    (`cmd.c`, which keeps its own BUSY assert) and PI DMA from the SD buffer.
  - `src/sd_fake.c`: the simulated card, emulator builds only.
- The fake build doesn't compile or link `cmd.c`, `sd_cart.c` or `soak.c`
  (the soak test pings the mailbox), so nothing in it references `cmd_*` or
  `CMD_*` (checked with `nm`).

**Timing model of the simulated card.**

- A read of n sectors is busy for 342 + 52.8·n µs from its start (the
  hardware fit below). Then the "buffer" holds sectors [s, s+n).
- DMA out of the buffer is a real PI DMA from the image in ROM at
  s·512 + offset, same cache handling as the cart. Same PI domain and
  settings as the real buffer, so ares times it like the real thing.
- Init and status complete immediately (never measured; only init is slow
  on hardware, and it runs once at mount). Status reports present, and
  ready only after init, like the MCU, so FatFs takes the same init path it
  takes after a cold boot. A read before init fails.
- One fake-only assert: a read past the end of the stored image (the image
  is trimmed, below). It's about the image, not a rule of the card.

Checked in ares that a doubled `sd_read_start` and a DMA from a superseded
read both assert (from `sd_card.c`).

**The image** (`sdimg/sd.img`, committed, 1.8 MB). Built by
`scripts/make-sd-image.sh`, which `make media` now runs after encoding (its
hash is in `media/MANIFEST.txt`; `Dockerfile.media` gains mtools and
dosfstools). FAT32 with 32 KiB clusters, holding everything in
`filesystem/`. Cluster size matters: FatFs reads at most one cluster per
`disk_read`, so it sets the size of each SD read. 32 KiB is what SDHC
cards ship with, and equals the 64-sector buffer. FAT32 needs at least
65525 clusters, so the volume is nominally 4 GiB; everything after the last
used cluster is zeros and is trimmed. Fixed volume ID, timestamps from a
fixed epoch, sorted copy order: two builds at different times gave the same
sha256. No partition table (real cards have an MBR; that only costs one read
at mount). It's committed rather than built at ROM time because it's small
and this keeps mtools/dosfstools out of the toolchain image.

**Why not DFS for the image.** DFS packs files at 2-byte alignment (the
image landed at PI `0x1005e77e`), so every 512-byte DMA would straddle two PI
pages, unlike the page-aligned real buffer, and ares charges a page latency
for each page touched. Instead `make build-fake` appends the image to the
ROM with `n64tool --align 4096` and the fake finds it with
`rompak_search_ext(".img")`. That's a libdragon private API (we declare its
prototype ourselves); if it ever changes, the fake asserts at mount. The
fake ROM's DFS is the normal one.

**How to run.**

- `make ares-test`: cart build (`rom:/`), 10 loops, prints summary.
- `make ares-test-fake`: builds `hicart-fake.z64` and does the same.
  `make emulate-fake` just opens it in ares.
- `scripts/ares-test.sh <rom>` waits for the new `DONE` line (timeout
  `ARES_TIMEOUT`, default 300 s), fails on assert or crash, and prints the
  summary. On Linux without a display it starts Xvfb. It relies on ares
  printing the ROM's debug output to stdout, which is verified on Linux ares
  v148 only.

**Results** (ares, 10 loops, committed media):

| build | skips | held 1 / 2 / 3 / 4+ | loop point | SD reads (1-sector / 64-sector) | SD busy | DMAs (512 B) | DMA time |
|---|---|---|---|---|---|---|---|
| cart build (`rom:/`) | 3 | 0 / 989 / 637 / 10 | held 5 | — | — | — | — |
| fake SD | 28 | 3 / 943 / 625 / 40 | held 6 | 7561 (7377 / 144) | 3582 ms | 13601 (13517) | 2143 ms |
| fake SD, audio from ROM (scratch experiment) | 5 | 26 / 960 / 619 / 29 | held 6 | 258 (74 / 144) | 699 ms | 6298 (6214) | 1218 ms |

In the fake run, the 4+ holds are the 9 loop points (held 6), plus f26 and
f107 held 4 in every loop the ROM lists (it prints the first 20), plus f0
in most loops shown and one f27. That matches what Nelson saw on hardware reading
from SD: the loop point held ~7 and refill stalls around f26/f107 (pl_mpeg
refills 128 KB at a time). Same places, slightly smaller loop-point hold.
ares is deterministic: the same ROM gives identical numbers run to run. An
earlier version of this branch (fake seam at the mailbox, same timing) gave
`skips=29, 4+:34` and 7564 reads: the same picture, moved by code layout
(see below).

**What the fake shows.**

1. **Audio streaming is 97% of SD reads.** wav64 can't DMA from a file
   that isn't in DFS, so it falls back to `lseek` + `read` per mixer
   refill, and FatFs (`FF_FS_TINY`, one shared sector window) turns most of
   those into a 1-sector read at ~395 µs each. Reading the audio from ROM
   drops reads from 7561 to 258 and simulated busy time from 3.6 s to 0.7 s
   over ~66 s of playback. Skips drop from 28 to 5, but the f26/f107 stalls
   stay (every loop, and nothing else): those are the video refills.
2. **Video refills are mostly bounce-buffer DMA.** pl_mpeg's destination
   isn't 8-byte aligned, so each 64-sector read is DMA'd out one sector at a
   time through the bounce buffer: 99% of DMAs are 512 B. A 128 KB refill is
   ~15 ms of SD busy plus ~33 ms of 512-byte DMAs, about 3 vblanks.
3. Obvious levers, all testable here now: buffer audio in bigger reads (or
   keep it in ROM), give pl_mpeg an aligned destination (or bounce in larger
   pieces), and overlap the SD wait with decoding using the read handle.

**Cart-build ROM no longer matches the old baseline exactly**
(`skips=2`, `1:1 … 3:638 4+:9`). The difference is one startup frame:
`L0 f0 held 4`, one more skip, and one fewer 1-vblank hold; the 9 loop
points are unchanged. It's code layout, not behavior. The commit that only
splits `cmd_send` still gives the exact baseline. On an earlier version of
this branch I added a never-executed padding function to a commit that
matched the baseline, sized so libdragon's code landed at the same addresses
as on the branch head: same result, `L0 f0 held 4`, `skips=3`. So moving
libdragon's code by a few hundred bytes is enough to change the startup
frame, and any baseline compare across code changes has this noise. Linking
our objects after libdragon would make it go away for app-only changes; not
done.

**Where the fake is less faithful than it looks.**

- ares's PI DMA has a ~32 µs fixed cost against ~5 µs on hardware
  (reference table below). The bounce path does one DMA per sector, so the
  fake overstates its cost by ~27 µs per sector, about 25%. 64-sector DMAs
  are barely affected.
- No cold-read penalty, no init time, no card-to-card variation.
- I don't know your card's format. If it's exFAT (SDXC, >32 GB) it likely
  has 128 KiB clusters, and FatFs would issue different reads. Worth
  checking (`diskutil info` / `minfo`) and matching in `make-sd-image.sh`.

**Not verified.** `make media` in Docker (Docker Hub is blocked here; the
script ran natively on the same Ubuntu 24.04 / ffmpeg 6.1.1, reproduced every
committed hash, and produced the `sd.img` hash in the manifest).
`ares-test.sh` on macOS.

**Open questions for Nelson.**

- Names: `sd_card.h` (`sd_init`, `sd_status`, `sd_read_*`), `sd_dev.h`
  (`sd_dev_*`), `sd_cart.c` / `sd_fake.c`. Bool-means-error everywhere
  (following `cmd_send`) reads oddly in `if (sd_init())`.
- Keep the `sd_read_t` handle? It's where async designs and the
  sector-progress register would go, but nothing overlaps yet.
- The rompak private API vs. DFS and its 2-byte alignment (above).
- Is FAT32 with 32 KiB clusters what your card has?
- Functional simulation of the cart in ares (parked, above).

## 2026-10-14 (evening): Slice count, and how little margin we have

**Problem.** Nelson ran `make media` on his laptop (Docker, amd64 emulation
on Apple Silicon). Same ffmpeg package, same libdragon commit, same source
hash, but a different `.m1v` (and therefore `.seek`).

**Cause.** `videoconv64` doesn't set `-threads`. ffmpeg's mpeg1video encoder
splits each picture into one slice per thread, and the default thread count
is cores + 1, capped at the number of macroblock rows (14 at 224 px).
Re-encoding here with `--ffmpeg-opts "-threads N"` for N = 1..17:

- N = 3 (this 2-core workspace's default) reproduces our committed `f583978d`.
- N ≥ 14 reproduces Nelson's `6b1606bd` exactly, so his Docker VM has ≥ 13
  cores.
- Every other byte of the pipeline matched across machines, including under
  emulation. The `.wav64` stays the same except that it embeds the video's
  seek points, so it shifts only when keyframe offsets do (seen at N = 1).

**Correction to the entry below.** That entry blamed ffmpeg 4.4.2 vs 6.1.1
for the original 2-vs-6 skips difference. With 6.1.1 at 14 slices, ares
gives `skips=2, 4+:9`, exactly Nelson's original numbers. His libdragon
container almost certainly also ran 14 slices. The ffmpeg version did
change the bitstream, but slice count alone explains the timing gap.

**Is slice count a lever?** No. 10 loops in ares, from ROM:

| threads | slices | skips | held 4+ | mid-clip stalls (4+ minus 9 loop points) |
|---|---|---|---|---|
| 1 | 1 | 11 | 34 | 25 |
| 2 | 2 | 2 | 9 | 0 |
| 3 | 3 | 6 | 14 | 5 |
| 5 | 5 | 4 | 19 | 10 |
| 7 | 7 | 2 | 9 | 0 |
| 10 | 10 | 2 | 9 | 0 |
| 12 | 12 | 2 | 9 | 0 |
| 13 | 13 | 2 | 9 | 0 |
| 14 | 14 | 2 | 9 | 0 |

Not monotonic. The high-motion frames (f26/f27/f71/f107) sit right at the
decode deadline, and tiny differences in where the encoder spends bits push
them over or not. Picking a "lucky" slice count would be overfitting to one
clip. The real fix is margin in the player (decode ahead into the output
queue when there's slack, so a spike has buffered frames to cover it), and
this table is a good regression test for that.

**Decision.** Pin `-threads 16` (one slice per macroblock row, the
conventional MPEG layout; 14 slices at 224 px). This reproduces Nelson's
local output byte for byte. The manifest now records `Ubuntu 24.04` rather
than the point release, so it doesn't diff between 24.04.4 and 24.04.5.

**Still floating.** `ubuntu:24.04` is a moving tag. If a future point
release ships a new ffmpeg build, the version line in the manifest changes
and the hashes may too. The manifest is the detector; pin by digest if that
ever bites.

## 2026-10-14: Media pipeline (branch `media-pipeline`)

**Problem.** Nelson's build and Claude's build of the same commit ran
differently in ares (Nelson: 2 skips / 9 frames held 4+; Claude: 6 skips /
14 held 4+). Swapping ROMs showed ares is deterministic across machines and
the difference was in the ROM. The toolchain matched (GCC 16.2.0 on both),
so the culprit was the encoded video: Nelson's libdragon container
(Ubuntu 22.04) has ffmpeg 4.4.2, Claude's workspace has ffmpeg 6.1.1.
Different encoders produced different MPEG-1 bitstreams (565K vs 568K),
with slightly different decode cost at the high-motion frames f26/f27/f71.

**Decision.** Encoding becomes a deliberate step, separate from the ROM build:

- `make media` builds a small image from `Dockerfile.media` (Ubuntu 24.04,
  ffmpeg 6.1.1, always `linux/amd64`) and runs `scripts/encode-media.sh`.
- The script builds `videoconv64`/`audioconv64` from the libdragon
  submodule, encodes `media/*.mp4` into `filesystem/`, and writes
  `media/MANIFEST.txt` (ffmpeg version, libdragon commit, flags, input and
  output hashes).
- Encoded files and the manifest are committed. The ROM build
  (`Makefile.libdragon`) no longer runs ffmpeg; it packs `filesystem/`.
- `make clean` no longer deletes `filesystem/*` (it's source now).
- The libdragon toolchain image no longer needs ffmpeg, so
  `Dockerfile.libdragon-ffmpeg` / the `libdragon-ffmpeg` image are now optional.
  Left in place for now; switch `.libdragon/config.json` back to the plain
  image whenever convenient.

**Verified (Claude's workspace).**
- Docker Hub is blocked from Claude's workspace, so the image itself is
  untested there. The workspace is the same OS + ffmpeg package
  (Ubuntu 24.04, ffmpeg 6.1.1-3ubuntu5, x86-64), so the script was run
  natively instead.
- Re-encode is reproducible: `.m1v` sha256 `f583978d…57436`, identical to
  the earlier build.
- ROM built from committed files, 10 loops in ares:
  `skips=6 back=0, held 1:1 2:980 3:638 4+:14`, loop point held 5 every
  loop. Identical to the earlier run. (Superseded: see the evening entry
  above. Now `skips=2, 4+:9` with 14 slices.)

**To check on Nelson's laptop.**
1. `make media` builds the image and reproduces the hashes in
   `media/MANIFEST.txt` (amd64 emulation on Apple Silicon; slower, fine).
   First attempt: m1v/seek mismatch, caused by slice count (evening entry).
2. `make build` + ares gives `skips=2, 4+:9`.

## Reference: SD read timing model (measured 2026-10-14, hardware)

Linear fits, residuals ≤ 1.5 µs:

| | fixed | per 512 B block |
|---|---|---|
| `cmd_send(CMD_SD_READ, n)` (mailbox → card → done) | 342 µs | 52.8 µs |
| PI DMA, cart buffer → RDRAM | 5 µs | 100.3 µs |
| PI DMA in ares (from ROM) | 32 µs | 97.3 µs |

- 52.8 µs/block ≈ 4-bit bus at 20 MHz: blocks stream back to back.
- The 342 µs fixed cost is mostly the card's internal access time; a faster
  SD clock won't reduce it much (card choice might, e.g. A1/A2).
- PI timings are the Mario 64 defaults (`0x80371240`: LAT=64 PWD=18 PGS=7
  RLS=3); faster settings are untested on this cart.
- The first command after idle is slower (card wake-up); model separately.
- Fake card for emulator builds: `T_cmd(n) = 342 + 52.8·n µs`; DMA stays real.
