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
- **Temperature.** Stock, it reads its thermocouples through an opamp
  into the microcontroller's own ADC, poorly. The Unified Engineering
  "Better thermocouple interface" board replaced that: four MAX31850K
  chips on one 1-wire bus, soldered to the pads the cold-junction sensor
  used. Four channels: two for the oven's own probes, two run outside the
  chassis, free for anything. The chips compensate their own cold
  junction. Four was a choice, not a limit.
- **Firmware.** The community firmware, then changes of our own (below,
  "The firmware"): telemetry over a serial line, and programming through
  the same lines with a USB-serial adapter. The controller enters
  programming mode by a key held at power-on, which always felt risky:
  could a bad flash leave it unable to take another? (It can't; see "The
  firmware".)
- **The port.** A USB port in the back panel, for the serial line. The
  steel is thick, and with no drill press the hole was drilled out as a
  ring of small holes and filed by hand, until fingers went numb.

## The guides followed

- esden's write-up, short and long:
  https://esden.net/blog/2017-11-27-upgrading-a-t962a-reflow-oven/ and
  https://forum.1bitsquared.com/t/upgrading-a-t962a-reflow-oven/126
- The Unified Engineering firmware's wiki, and its thermocouple board:
  https://github.com/UnifiedEngineering/T-962-improvements/wiki and
  https://github.com/UnifiedEngineering/T-962-improvements/wiki/Better-thermocouple-interface

What they add, worth keeping:

- The masking tape gives off harmful fumes when hot. There is more of it
  hidden behind the "ruler" cover above the drawer.
- The earth wire often doesn't reach bare metal under the powder coat:
  check continuity from the earth pin to the drawer rails, and scrape
  the coat at the screws until there is. Then a GFCI/RCD can trip on a
  fault.
- Disconnect the heater relay's control wire while flashing.
- A reader found a dangerous state after a firmware upgrade: blank
  display, heater on. A 10k pull-up from ~RESET to 3V3 fixed it. Check
  for this on the next oven before trusting it unattended.
- Use the middle third of the tray, put scrap PCB under the board so the
  tray doesn't sink its heat, and preheat to about 40°C.
- The wiki has a convection mod with a hot-air fan, and a page on
  controlling the system fan; read them before designing the baffles.

## The firmware

Nelson's fork, https://github.com/nelgau/T-962-improvements (master), is
built on Helmut Raiger's fork of the Unified Engineering firmware, which
brought the serial shell and logging. Nelson's changes, Oct 2020 to Feb
2021:

- **The thermocouples:** all four channels read from the 1-wire board,
  and the cold junction no longer added twice (the MAX31850K's reading
  already includes it). The control temperature is the plain average of
  the left and right probes.
- **The PID:** the setpoint and temperature had been truncated to whole
  degrees, and the profile interpolated in whole seconds; both became
  floats, so the setpoint moves smoothly and the PID stops chasing steps.
- **A preheat, in the firmware:** a reflow first warms to the profile's
  first setpoint, then holds there for a set time (two minutes at the
  last commit; five for a while) before the profile starts.
- **The fan:** its minimum speed settable from the shell.
- **Telemetry:** tagged lines (`[REFLOW] START`, `BEGIN <phase>`,
  `LOG ...`, `END`) with every probe, the setpoint, heater and fan.
- **`remote.py`:** a live plot of a reflow over serial (matplotlib). It
  reads the older comma-separated log, not the tagged lines the last
  commit made, so it was mid-change. Its `set_profile` sends `select
  profile` and `set setpoint`, commands the shell doesn't have; the
  shell's `save <name> <values>` (up to 48 comma-separated setpoints, one
  per 10 s) is the command that would have done it.
- **Safety and sanity:** fan and heater forced off in the bootloader,
  shorter beeps, flashing with lpc21isp's `-control -verify`.

**Recovery is safe.** The controller is an NXP LPC214x. Holding F1 at
power-on makes the firmware jump to the chip's bootloader, which is in
ROM; lpc21isp's `-control` can also drive reset and the ISP pin from the
serial adapter, and esden did it by hand by grounding n_ISP and pulsing
n_RESET. A bad flash can't take the ROM bootloader with it.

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
  takes commands (below, "The firmware, redone").
- **The port hole**, with a knockout (chassis) punch or a step drill bit
  rather than a ring of holes and a file.
- **Profiles sent over serial**, so none are hard-coded: the shell's
  `save` command already takes one; the program on the computer just
  has to send it.

## The firmware, redone

The 2020 work stays as it is, under a name that says so; the rebuild
starts clean beside it:

- On GitHub, `master` is renamed `mods-2020`, and a new `master` starts
  at `00ba609`, Helmut Raiger's last commit (his fork brought the serial
  shell, which we keep). The mods come back one at a time, each tested.
- **A preheat of its own.** The walls reaching equilibrium is a fact
  about the oven, not about the profile: the preheat gets its own
  temperature, and holds until the probes stop changing (for example,
  under half a degree a minute for a few minutes), not for a fixed time.
  Then every profile starts from the same state.
- **Profiles sent over serial**, never hard-coded.

## The board

A board of our own, on standoffs on the side wall of the electronics
compartment (away from the chamber), held by a small sheet-metal
bracket. It replaces the loose USB-serial adapter of the first oven and
the thermocouple board soldered to the controller's pads.

- **A microcontroller** between USB and the oven's controller: an RP2040
  or an STM32, not yet chosen. (The RP2040: a ROM bootloader, and Raspberry
  Pi's debug-probe firmware already bridges USB to serial. An STM32 with
  USB: fewer parts, its flash on the chip.)
- **The thermocouple chips on our board**, read by our microcontroller,
  so any chip will do. Four channels at least: two for the oven's
  probes, two on panel-mount jacks for probes from outside. The
  MAX31850K is sufficient; better chips (MAX31856, MCP9600/9601) are
  options.
- **One connection to the controller: its ISP header.** UART0, reset
  and ISP. Over UART0 the link is framed (packets with a checksum and a
  type), end to end: one USB serial port on the computer, and a program
  there (the remote) that sends commands and receives telemetry and log
  messages. No shell: anything typed by hand goes through the remote.
  Frames are COBS-encoded with a CRC-16, and end with the only zero byte
  on the wire, so a receiver that loses its place drops what it has and
  starts again at the next zero. Telemetry carries a sequence number
  (gaps are marked, not resent); commands carry an ID, are acknowledged
  and resent on a timeout, and are written so doing one twice is
  harmless.
  Our microcontroller passes frames through, and answers the ones meant
  for it, the controller's requests for temperatures among them. No
  soldering onto the controller's parts, and the mod unplugs.
- **Until the framing exists**, the rebuild keeps Helmut's text shell
  for bring-up; the framed link replaces it.
- **Flashing through it.** Our board drives reset and ISP, so it knows
  when the controller is being programmed, and passes the bootloader's
  bytes straight through.
- **Power.** Some versions of the header have a sixth pin with 3.3 V;
  the traced schematic shows five. If there's no power on the header,
  or the controller's regulator (an LM2575 to 5 V, then an AMS1117 to
  3.3 V) can't spare it, one wire to the 5 V rail and our own regulator.
  The oven must work without a computer, so the board is powered by the
  oven, not by USB.
- **Other mods it could carry**, to choose before rev A: the system fan
  control, ...
- **The smarts stay outside the oven.** USB on the back panel; anything
  networked (a Raspberry Pi, the Mac) sits beside it. The protocol is
  the same over any wire.

Considered and set aside: two USB serial ports on the computer, a
text console beside a data port (one framed port and the remote do
both jobs, with less firmware on our board); MAX31850Ks on the controller's 1-wire pad (no
firmware change, but locked to that chip), and our microcontroller on
the controller's I²C bus, where its EEPROM is (its own wire, but
soldered to the pull-ups). The controller's second UART isn't free: its
pins, P0.8 and P0.9, drive the fan and the heater.

## Safety

- **Reflow control stays on the controller.** Our board measures,
  relays and reports; nothing it does can turn the heater on.
- **Losing the thermocouples is a panic.** If readings stop, after a
  very short timeout (no valid reading for one second, four of the
  controller's 250 ms cycles: one corrupted frame is noise, a second of
  silence is a failure): lamps off, fan on, the error on the display, and
  it stays that way. No button clears it, only cutting the power.
- **Check before heating.** At power-on, the controller confirms it can
  reach every thermocouple, or refuses to heat at all.
- Check the reset pull-up (above, "The guides followed") on the new
  oven before trusting it unattended.

## Making the parts

Sheet metal from a service (SendCutSend, or JLC's), drawn in Fusion 360
(its sheet-metal tools export the flat pattern): the board's bracket,
the baffles, the fan deflector, a plate for the USB port. Stainless 304,
with stainless screws, so dissimilar metals never come up. A simple
part first, to learn the service before the real ones. The new oven gets
bought when the work is ready for it; it can wait in its box.

## Other ovens

- **Controleo3**, sold assembled: as understood, natural convection only,
  with a servo that opens the door for the cool-down. It might do; hot
  spots are the worry, on a board with a dense BGA beside larger copper.

Whether an oven is needed at all depends on rev A: if JLC's assembly
works, the oven is for the boards built here, and rework wants a hot-air
station.
