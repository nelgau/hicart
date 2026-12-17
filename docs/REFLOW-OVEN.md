# The reflow oven

The boards are hicart's, and so is the oven that builds them: this whole
project is how electronics got learned, and the oven is part of it.
These notes keep what was learned the first time, so the next oven
starts from it.

## The first one (2020-21)

A T962A, bought during the pandemic and modified to reflow the dev board
(the board that later booted Mario 64). It was thrown out in the moves
since. What was done to it:

- **The tape.** The stock tape inside came out; Kapton went in.
- **The chassis ground.** It wasn't grounded out of the box; it was
  grounded.
- **Temperature.** Stock, it reads its thermocouples with the
  microcontroller's own ADC, poorly. A small board with a Maxim
  thermocouple chip (SPI) replaced that, with four channels: two for the
  oven's own probes, two run outside the chassis, free for anything. The
  chip can be read many times a second, and reads finely. Four was a
  choice, not a limit.
- **Firmware.** Changed to report the temperatures over a serial line, for
  telemetry, and roughly; programming went through the same serial lines
  and a USB-serial adapter. The controller enters programming mode by a
  button combination on the front, which always felt risky: could a bad
  flash leave it unable to take another?
- **The port.** A USB port in the back panel, for the serial line. The
  steel is thick, and with no drill press the hole was drilled out as a
  ring of small holes and filed by hand, until fingers went numb.

## What made it work

- **Preheat the oven before the board goes in.** Hot walls give heat
  instead of soaking it up, and the controller no longer had to run the
  lamps flat out for most of the ramp: that kept parts, connectors among
  them, from melting.
- **Profile at the board, not the air.** A thermocouple held to the board
  by the smallest square of aluminum tape that would do (more tape is
  more thermal mass, and a slower, wronger reading) and a lot of Kapton
  over it; then run the profile and watch that probe. The method came
  from a presentation found online, NASA's perhaps.
- **The oven's own probes say little about the board.** They hang high,
  near the middle of the chamber in height, front and back, measuring the
  air; plotted side by side they disagree, and more so with the fan.

## The fan, and the heat's shape

The fan pulls cold air in at the back (it can't move hot air without
damage); the hot air leaves underneath. Pulsed slowly, by PWM in the
modified firmware, it gives some convection. But it blows into the middle
of the chamber from the back, and the back runs colder than the front.
The oven is built to heat by infrared from its quartz lamps, not by moving
air; the aim is to make it more of a convection oven.

## Next time

- **Baffles under the lamps**, so they don't shine straight onto the
  board and more of the work is done by moving air. Planned before, never
  tried. Sheet metal made to a drawing: cut and bent by a service
  (SendCutSend, or JLC's own sheet metal).
- **A deflector in front of the fan inlet**, sending the cold air along
  the side walls instead of through the middle; it should set the air
  turning. A rectangle of aluminum, bent at the top, two holes. Two
  probes, front and back, would show whether it evens the heat out.
- **More probes inside**, for the heat's distribution, and how the fan,
  the baffles and the deflector change it. Adding them means taking the
  chamber's insulation apart.
- **Better firmware**, written with Claude: telemetry, and an oven that
  takes commands. Perhaps not over USB.
- **The port hole**, with a knockout (chassis) punch or a step drill bit
  rather than a ring of holes and a file.
- **Before flashing: check how it recovers.** (Claude's note, to confirm
  on the board: the T962A's controller is, as far as Claude knows, an NXP
  LPC2000-series part, whose bootloader sits in ROM and is entered by
  holding a pin low at reset; if so, a bad flash can always be reflashed,
  unless code-read protection is set.)

## Other ovens

- **Controleo3**, sold assembled: as understood, natural convection only,
  with a servo that opens the door for the cool-down. It might do; hot
  spots are the worry, on a board with a dense BGA beside larger copper.

Whether an oven is needed at all depends on rev A: if JLC's assembly
works, the oven is for the boards built here, and rework wants a hot-air
station.
