#!/usr/bin/env bash
#
# Claude's cloud workspace, set up to build and check the player as on
# Nelson's Mac (NOTES, "The checks": "In this workspace: N64_INST=/opt/
# libdragon, ARES=..."). A workspace can be replaced and lose all of it; this
# puts it back:
#
#   1. the packages: what ares and the builds need; Xvfb, since ares runs
#      headless here (ares-test.sh and ares-shot.sh start a private one);
#      and Mesa's software Vulkan (lavapipe), since ares's RDP is Vulkan
#      and there's no GPU here: without it ares draws nothing
#   2. libdragon's toolchain, the prebuilt one (DragonMinded's continuous
#      release, a .deb), in /opt/libdragon
#   3. our libdragon fork (software/libdragon), built and installed there,
#      with its tools
#   4. ares v148 (the version the checks were proven on: it prints the ROM's
#      debug output on stdout), only its N64 core, in ~/ares148
#
#   software/player/scripts/workspace-setup.sh      then, in each shell:
#   export N64_INST=/opt/libdragon ARES=$HOME/ares148/build/ares   (the script prints it)
#
# Each step is skipped if it's done already, so running it again is cheap.
# Linux (Ubuntu) only; on the Mac, the libdragon CLI's container and the
# ares app do this.

set -euo pipefail

SOFTWARE="$(cd "$(dirname "$0")/../.." && pwd)"   # software/, where libdragon is
PREFIX="${N64_INST:-/opt/libdragon}"
ARES_DIR="${ARES_DIR:-$HOME/ares148}"
ARES_TAG=v148
JOBS="$(nproc)"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO=sudo

step() { echo; echo "[setup] $*"; }

# --- 1. Packages ---------------------------------------------------------------

step "packages"
$SUDO apt-get update -q >/dev/null
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends \
    build-essential git curl ca-certificates cmake ninja-build pkg-config python3 \
    xvfb xauth x11-utils imagemagick mesa-vulkan-drivers mtools dosfstools ffmpeg \
    libgtk-3-dev libsdl2-dev libao-dev libopenal-dev libpulse-dev libasound2-dev \
    libudev-dev libxrandr-dev libxi-dev libgl-dev libglu1-mesa-dev libpng-dev \
    libavcodec-dev libavformat-dev libavutil-dev libswscale-dev libswresample-dev \
    >/dev/null

# --- 2. The toolchain ----------------------------------------------------------

if [ -x "$PREFIX/bin/mips64-elf-gcc" ]; then
    step "the toolchain: in $PREFIX already"
else
    step "the toolchain: downloading libdragon's prebuilt one"
    deb="$(mktemp -d)/toolchain.deb"
    curl -sSfL -o "$deb" \
        https://github.com/DragonMinded/libdragon/releases/download/toolchain-continuous-prerelease/gcc-toolchain-mips64-x86_64.deb
    $SUDO dpkg -i "$deb" >/dev/null
    [ -x "$PREFIX/bin/mips64-elf-gcc" ] || { echo "[setup] the toolchain didn't land in $PREFIX" >&2; exit 1; }
fi
export N64_INST="$PREFIX"

# --- 3. Our libdragon fork ------------------------------------------------------

LIBDRAGON="$SOFTWARE/libdragon"
if [ ! -f "$LIBDRAGON/Makefile" ]; then
    step "libdragon: the submodule"
    git -C "$SOFTWARE/.." submodule update --init software/libdragon
fi
want="$(git -C "$LIBDRAGON" rev-parse HEAD)"
if [ -f "$PREFIX/.hi-player-libdragon" ] && [ "$(cat "$PREFIX/.hi-player-libdragon")" = "$want" ]; then
    step "libdragon: $want installed already"
else
    step "libdragon: building and installing $want"
    make -C "$LIBDRAGON" -j"$JOBS" install tools-install >/dev/null
    echo "$want" > "$PREFIX/.hi-player-libdragon"
fi

# --- 4. ares -------------------------------------------------------------------

ARES="$ARES_DIR/build/ares"
if [ -x "$ARES" ]; then
    step "ares: $ARES already"
else
    if [ ! -d "$ARES_DIR/.git" ]; then
        step "ares: $ARES_TAG, fetching"
        git clone -q --depth 1 --branch "$ARES_TAG" https://github.com/ares-emulator/ares "$ARES_DIR"
    fi
    step "ares: building (the N64 core only; a while on a small machine)"
    cmake -S "$ARES_DIR" -B "$ARES_DIR/build/cmake" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DARES_CORES=n64 -DARES_SKIP_DEPS=ON -DARES_ENABLE_LIBRASHADER=OFF -DARES_ENABLE_USBHID=OFF \
        -DENABLE_CCACHE=OFF >/dev/null
    cmake --build "$ARES_DIR/build/cmake" -j"$JOBS" >/dev/null
    built="$(find "$ARES_DIR/build/cmake" -type f -name ares -perm -u+x | head -1)"
    [ -n "$built" ] || { echo "[setup] ares built, but no binary found" >&2; exit 1; }
    # Beside its own files (rundir: its shaders, its database), linked to one fixed path.
    ln -sf "$built" "$ARES"
fi

step "done. In each shell:"
echo "    export N64_INST=$PREFIX ARES=$ARES"
