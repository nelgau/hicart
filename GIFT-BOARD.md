# The gift board

The board Alex gets: v1 (`hicart/hardware/cart-ecp5`) stripped to what plays
his Vines, re-laid out to fit the N64 shell Nelson bought. Planned in
Montreal (2026-11-06), to be drawn in SF. These notes live here until
hi-player joins hicart, then move with it.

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
- **The cart IRQ line** to the FPGA: one trace, unused for now.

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

## Gateware questions for SF (not the board, but they touch it)

- **Clock domains.** Today: `host` at 80 MHz (PI bridge, seq bus, flash
  controller) and `sys` at 40 MHz (soft cores, SD), with the mailbox and
  the sector buffer crossing between them. Nelson's idea: the soft cores
  and the PI bus in one domain, only the flash controller fast, joined by a
  Wishbone clock-domain crossing; then the mailbox and the sector buffer
  cross nothing. A third shape to measure: everything in one domain,
  around 60 MHz, no crossings at all. v1 already booted with the flash at
  60 MHz (the prefetcher covers it); the cost is margin on the soft cores
  (Minerva's fmax was about 71 MHz) and coarser PI sampling (16.7 ns
  instead of 12.5). A refactor: proven unchanged first, on v1, in SF.
- **SD NAND** (solderable, no socket) only if there's a way to fill it
  after JLC assembles the board without bringing back the USB parts. For
  now, microSD and tape.
