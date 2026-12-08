# The build, as it was on 2026-12-07: an inventory

> **A snapshot, not the design.** This records the build as it was at
> master 1d00bca, 2026-12-07, taken before the build was redesigned
> (NOTES, "2026-12-07: the build, an inventory"). Nothing in it is
> decided: decisions go in NOTES. Once the build changes, this file is
> history, not a description of how things work; read the Makefiles and
> NOTES for that.

Taken read-only: nothing was changed to make it.

Every item is marked one of three ways:

- **used**: part of how things worked on that day.
- **cruft?**: looks dead, duplicated or stale. Nothing gets removed without Nelson's word.
- **ask**: can't be told from the code; a question for Nelson.

The questions are collected at the end.

---

## 1. The front door: the top `Makefile`

| Item | What it does | Mark |
|---|---|---|
| `.DEFAULT_GOAL := build` | A bare `make` builds the player's ROM (through the catch-all) | used |
| `masters` | `cd mastering && uv run master build` | used |
| `art` | Draws the title screen with `cd art && uv run title/title.py`, stamped by `art/build/.title` | used |
| `card-test`, `card-dev`, `card-full`, `*-feed`, `card-test-encode`, `media-image` | Passed to `cards/Makefile` | used |
| `send-gateware` | `make -C gateware send` (bitstream to FPGA SRAM) | used |
| `program-gateware` | `make -C gateware program` (bitstream to flash, offset 0) | used |
| `program-software` | `make -C software/bringup program` (bring-up ROM to flash at 8M) | used |
| `program-testrom` | `ecpprog … -o 8M $(TESTROM)`; `TESTROM ?= roms/sm64.z64` | used |
| `n64-up` | `send-gateware`, then power off and on through the iBoot | used |
| `n64-down` | Power off through the iBoot | used |
| The catch-all `%:` | **Any other name** first makes `card-test` and `art`, then runs that target in `software/player`. So `make verify`, `make emulate`, `make build`, `make clean`, `make program` and `make run` all mean the player's | used, but see below |
| The catch-all, side effect | A typo (`make verfy`) still makes the test card and the art, then fails in the player. `make clean` cleans only the player | cruft? (a design question, not a bug) |
| Bench naming | Two verb sets side by side: `send-`/`program-` here, `send`/`program`/`run` in gateware and the player | ask (naming, for the design) |

## 2. The magic constants (every copy)

| Constant | Where | Mark |
|---|---|---|
| ecpprog device `-d s:0x0403:0x6010:FT5YLSVU -I B` | **7 copies, in 5 files**: top `Makefile`, `gateware/Makefile` (×2), `software/bringup/Makefile`, `software/player/Makefile` (×2), and `gateware/src/hicart/platform/rev_a.py` (in Python) | used; duplicated |
| `FT5YLSVU` (the FTDI serial number) | Inside that string: the bench board's FTDI chip. Does the gift board's FTDI have a different serial (or none)? | ask |
| ROM offset `-o 8M` | Top `Makefile`, `bringup/Makefile`, `player/Makefile` | used; duplicated |
| Bitstream offset | Implicit: `program` writes at 0 (no `-o`) | used; worth writing down |
| `-S` | "send to SRAM" (vs. writing flash) | used |
| `ftdi://ftdi:2232h:FT5RTNBA/1` at 3,000,000 baud (the board's own FT2232H: its serial port, where the logging will come out) | **5 copies**, all Python: `debug/serial.py`, `debug/wishbone.py`, `debug/ila.py`, `design/uart.py`, `design/uart_write.py` | used by the debug designs (missed at first; added the same day, from Nelson's answer) |
| `IBOOT_N64` (env var, the iBoot hostname) | `scripts/set_power_state.sh`; also read **raw** by `player/Makefile` `run` with `curl` (no check: if unset, it curls `http:///?s=0`) | used (the script); the raw copy is cruft? |
| `ECPPROG` (env var) | `rev_a.py` reads it; `player/Makefile` has `ECPPROG ?= ecpprog`; the other Makefiles ignore it and call `ecpprog` directly | used, inconsistent |
| nextpnr `--seed 0` | `rev_a.py` `toolchain_prepare` | used (this is the seed the seed-sweep would vary) |
| ecppack `--compress --freq 38.8` | `rev_a.py` | used (38.8 MHz SPI config clock) |
| yosys `-abc9` | `rev_a.py` | used |

## 3. The gateware: `gateware/`

| Item | What it does | Mark |
|---|---|---|
| `pdm` + `pyproject.toml` + `pdm.lock` | Python 3.10 exactly (`~=3.10.0`), in-project venv | used (pdm → uv is an open question) |
| `.install.stamp` | `make install` runs `pdm install` when `pyproject.toml` or `pdm.lock` change | used |
| Amaranth deps written `@main`, then pinned by `[tool.pdm.resolution.overrides]` (amaranth v0.5.10, amaranth-soc 3e3d8b72, amaranth-stdio bb39058b, minerva 6109879e) | The real pins live in a pdm-only table; uv would need its own (`override-dependencies`) | used; matters for pdm → uv |
| `[tool.pdm.scripts._.env]`: `YOSYS`, `NEXTPNR_ECP5`, `ECPPACK` set to the yowasp versions | Amaranth finds the WebAssembly tools **only under `pdm run`**. Run outside pdm, it would look for native yosys/nextpnr | used; must carry over to any replacement |
| `yowasp-yosys ~=0.68`, `yowasp-nextpnr-ecp5 ~=0.11.1` | The FPGA toolchain, from pip: no Docker needed for it | used |
| `pyftdi ~=0.53.3` | Used by the debug designs (UART, remote, ILA) on the host side | used |
| `setuptools>=67.0` | A runtime dependency, probably for an old Amaranth need | ask / cruft? |
| `pytest ~=7.1.3` (dev) | Old but works | used |
| `make build` → `build/top.bit` | Depends on every `.py` under `src/hicart` **plus** the two firmware `.bin`s; runs `pdm run python -m hicart.design.cart` | used |
| The firmware `.bin` rules in `gateware/Makefile` | `../firmware/cic/build/cic.bin:` has **no prerequisites**: it builds the firmware only when the `.bin` is missing. Change `firmware/mcu/src/*.c` and `make -C gateware build` keeps the old firmware | used, but **a real gap** (rebuilding on a firmware change was on Nelson's list) |
| The firmware paths in Python | `n64/cic.py` and `sys/subsystem.py` open `"../firmware/…/build/*.bin"`, relative to the **current directory**, so the design builds only when run from `gateware/` | used; a cd-dependence to fix |
| `send`, `program` | ecpprog with the magic string | used (through the top Makefile) |
| `run` | `send`, then the power cycle (the same as the top's `n64-up`) | cruft? (duplicate) |
| `test` | `pdm run pytest`, the whole suite | used |
| `HICART_TEST_CIC` (env var) | `tests/n64/test_cic.py` is skipped unless it's set: the long test | used → a separate target |
| `GENERATE_VCDS` (env var) | `utils/sim.py`: writes waveform files from the sims when set | used (debugging); worth a documented knob |
| `uninstall`, `clean`, `help` | Housekeeping | used |
| `gateware/README.md` | **Empty** (0 bytes) | cruft? (or fill it) |
| Other designs: `design/flash.py`, `ila.py`, `remote.py`, `uart.py`, `uart_write.py` | Each is `python -m hicart.design.X`: builds, **sends** the bitstream itself (`do_program=True`, through `rev_a.py`), then runs a host tool (serial reader, Wishbone remote, ILA display). No Makefile target reaches them | ask: still bench tools Nelson uses? |
| `controller/hyperram.py` + `tests/controller/test_hyperram.py` | Not used by any design (the board has no HyperRAM wired, Nelson says). Its test still runs in `make test` | ask: keep, or retire? |

## 4. The firmware: `firmware/`

| Item | What it does | Mark |
|---|---|---|
| `runtime/runtime.mk` | Shared rules: rv32i_zicsr, `-Os`, crt0 + `link.ld` + the program's `memory.ld`, dependency files, rebuild on rule change. Clean and careful | used |
| `cic/Makefile`, `mcu/Makefile` | Two lines each: `TARGET :=` and the include | used |
| `PREFIX ?= riscv64-unknown-elf-` | The toolchain name (from Homebrew's riscv-tools) | used |
| `disassemble`, `symbols`, `size` | Inspection targets | used (handy) |
| `TOOLCHAIN.md` | A record of the gcc Nelson built with: GCC 11.1.0, Homebrew, `/usr/local/Cellar` (an Intel-Mac path, January 2022) | ask: is that still the compiler on Nelson's Mac? |

## 5. The N64 software: `software/`

| Item | What it does | Mark |
|---|---|---|
| `software/libdragon` (submodule) | Your fork, branch `hi-player`, at b0c5feea3 | used |
| `software/.libdragon/config.json` | The libdragon CLI's settings: image `dragonminded/libdragon:latest`, vendored `libdragon/` | used; `:latest` is **unpinned** (the image could change under you) |
| `LIBDRAGON_CLI_VER = 12.2.1` | Pinned, but written twice (bringup and player) | used; duplicated |
| `N64_INST` | Player only: set → local toolchain (Claude's workspace); unset → the CLI's Docker container (Nelson's Mac) | used |
| `software/bringup/Makefile` `build`, `program`, `emulate` | Builds `hicart.z64` always in the container (no `N64_INST` path, unlike the player) | used |
| `bringup` `run` | `program`, then `make -C ../.. n64-up` | used |
| `bringup` `libdragon-install/start/stop` | CLI housekeeping (also in the player: two copies) | used, duplicated |
| `bringup/media/2013-06-21.huXPjbKqlra.mp4` + the mp4→mp1 rules in `Makefile.libdragon` | `DFS_FILES` is empty, so the build packs neither. But the program plays the same Vine from the SD card (`main.c`: `sdhi:/2013-06-21.huXPjbKqlra.m1v`), so the mp4 is the source of what the video loop plays | the mp4: used (Nelson); the mp1 rules: cruft? (corrected the same day) |
| `software/player/Makefile` (its build, emulate, tests, verify tiers, host tests) | The player's own world, careful and working | used; **leave as is** |
| Player knobs | `ARES`, `ARES_APP`, `ARES_REGION`, `BASE`, `TIER`, `HOST_CC`, `NPX`, `DOCKER`, `V` | used |
| Player images | `hi-player-tools` (Dockerfile.tools); the cards' `hi-player-media` | used (names from the old repo; harmless) |
| Player `program` | Flashes the **player** ROM at 8M | used? ask (is this how the player goes to the cart today?) |
| Player `run` | Flashes the player ROM, then sends **`software/player/fpga/top.bit`**, then curls the iBoot | **cruft, and a trap**: see below |
| `software/player/fpga/top.bit` | A committed bitstream, unchanged since hi-player's **first commit (2026-10-14)**. Through the top's catch-all, `make run` sends this old bitstream, not the gateware's | cruft? (strongly) |
| Player scripts | `verify.sh`, `verify_facts.py`, `ares-test.sh`, image makers, `workspace-setup.sh`: wired in. `layout-sweep.sh`, `dcache-conflicts.py`, `ares-dcache-trace.patch`, `placeholder-sounds.py`: investigation tools, named in NOTES | used; leave alone |

## 6. Media, mastering, cards, art

| Item | What it does | Mark |
|---|---|---|
| `mastering/` (uv, Python ≥3.11) | Step 1 | used |
| `cards/Makefile` + `Dockerfile.media` | Step 2, in Docker | used |
| `art/` (uv, Python 3.13 exactly) | The title screen | used |
| `media/Makefile` | ffmpeg: `vines/output/video/high/*.mp4` → MPEG-1 at 256×240, no audio. From before mastering and cards existed | cruft? |
| `media/vines/fetch.sh`, `protocol.md` | Fetching the Vines from the source | ask: one-time history, or still a step? |
| Python versions | gateware 3.10, mastering ≥3.11, art 3.13: three projects, three Pythons, two tools (pdm, uv) | used; for the design |

## 7. `scripts/` (the bench)

| Item | What it does | Mark |
|---|---|---|
| `set_power_state.sh` | The iBoot: `--state 0/1`, `--silent` exits quietly when `IBOOT_N64` is unset | used |
| `run_in_ares.sh` | `open -a ares` on a Mac. Used only by bringup's `emulate` | used (barely) |

## 8. Elsewhere

| Item | Mark |
|---|---|
| Top `README.md`: the Homebrew taps (`nelgau/fpga` for ecpprog, `riscv-software-src/riscv` for riscv-tools). Nothing about pdm, uv, Docker or the libdragon CLI | used as far as it goes; outdated (on the list) |
| `hardware/lib/nelgau-kicad-lib` (submodule) | not build; noted only |
| `roms/` (gitignored, `sm64.z64` the default `TESTROM`) | used |
| **No** combined flash image (bitstream + ROM) for the gift cart exists yet | gap (on Nelson's list) |
| **No** "flash only if changed" record exists: every `program-*` writes the flash | gap (on Nelson's list) |

---

## Observations (Claude's, not decisions)

1. **The firmware isn't rebuilt when it changes.** The gateware's bitstream depends on the `.bin`s, but nothing makes the `.bin`s depend on their sources. At this snapshot, a firmware edit needs a `make -C firmware/mcu` by hand (or a clean).
2. **`make run` at the top sends an October bitstream.** It falls through to the player's `run`, which sends `software/player/fpga/top.bit`. It's the same kind of trap as the bench lesson of 2026-12-06 (NOTES).
3. **The ecpprog string has seven copies** in five files (one in Python), and the iBoot call has two forms (the script and a raw curl).
4. **The gateware design reads firmware by a path relative to wherever it's run.** It works only from `gateware/`: one of the "cd-ing around" things.
5. **pdm does real work beyond installing**: the version pins and the yowasp tool variables live in pdm-only tables. Moving to uv means carrying both over, and proving the bitstream comes out the same.

Everything else looks like it works and is just spread out.

## Questions for Nelson (any order, any pace)

1. `FT5YLSVU`: the bench board's FTDI. Will the gift board have its own serial (so the device string becomes a per-board setting)?
2. The debug designs (`flash`, `ila`, `remote`, `uart`, `uart_write`): still tools Nelson reaches for, worth targets? Or history?
3. HyperRAM controller and its test: keep, or retire?
4. Player `program`: is that how the player ROM goes onto the cart today, or does it always go through the SD card + bring-up path?
5. Player `run` and `software/player/fpga/top.bit`: remove them, in the design?
6. `media/Makefile` and the bring-up's mp4: remove them, in the design?
7. `media/vines/fetch.sh`: still a step, or done once?
8. `firmware/TOOLCHAIN.md`: is GCC 11.1.0 from Homebrew still what's on Nelson's Mac (and is the Mac Intel or Apple Silicon)?
9. `setuptools>=67.0` in the gateware's dependencies: does Nelson remember why?
