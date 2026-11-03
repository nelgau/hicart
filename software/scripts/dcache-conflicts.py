#!/usr/bin/env python3
#
# Which data fights over the CPU's data cache: joins ares's eviction counts
# (scripts/ares-dcache-trace.patch, ARES_DCACHE_TRACE=file) to the objects
# of the program, so a pair of hot objects that map to the same cache line
# shows up by name (NOTES 2026-10-19, "the layout hunt").
#
#   scripts/dcache-conflicts.py ELF TRACE [LOG]
#
#   ELF    the program's ELF (build/build/hicart-playback.elf)
#   TRACE  the file ares wrote
#   LOG    the run's log, for heap blocks: with HI_PAD_TRACE=1 the playback
#          test prints every allocation ("alloc:" lines, tests/layout_pad.c)
#
# A run, start to end (N64_INST and an ares with the patch, as ARES):
#   make -f Makefile.libdragon playback HI_PAD_DATA=0 HI_PAD_TRACE=1
#   ARES_HOMEBREW=1 ARES_DCACHE_TRACE=$PWD/trace.txt ARES_LOG=run.log \
#       scripts/ares-test.sh build/hicart-playback.z64
#   scripts/dcache-conflicts.py build/build/hicart-playback.elf trace.txt run.log
#
# Prints the pairs of lines with the most evictions, each line named by the
# objects with bytes in it (the line evicted <- the line brought in, and how
# many of those evictions wrote a dirty line back), then the functions with
# the most misses. A heap block is named by its size and the function that
# allocated it; a line in no object near the top of RAM is the stack's.
#
# The VR4300's data cache is 8 KB, direct-mapped, 16-byte lines: two lines
# 8 KB apart (or any multiple) share a slot, and if both are written in the
# same loop each access evicts the other, writeback and all.

import bisect
import collections
import os
import signal
import subprocess
import sys

signal.signal(signal.SIGPIPE, signal.SIG_DFL)     # quietly, into head

N64_INST = os.environ.get('N64_INST', '/opt/libdragon')
NM = f'{N64_INST}/bin/mips64-elf-nm'
ADDR2LINE = f'{N64_INST}/bin/mips64-elf-addr2line'

elf, trace = sys.argv[1], sys.argv[2]
log = sys.argv[3] if len(sys.argv) > 3 else None


def function_names(addresses):
    out = subprocess.run([ADDR2LINE, '-f', '-e', elf] + [f'{a:08x}' for a in addresses],
                         capture_output=True, text=True).stdout.split('\n')
    return out[0::2]


# Objects: the ELF's data symbols, then the heap blocks from the log.
objects = []    # (start, end, name), physical addresses
for line in subprocess.run([NM, '-n', '-S', elf], capture_output=True, text=True).stdout.splitlines():
    f = line.split()
    if len(f) == 4 and f[2] in 'bBdDrRgGsS':
        start = int(f[0], 16) & 0x1fffffff
        objects.append((start, start + int(f[1], 16), f[3]))
heap = []
if log:
    for line in open(log, errors='replace'):
        if line.startswith('alloc: '):
            f = line.split()     # alloc: ADDR SIZE align A from CALLER
            heap.append((int(f[1], 16) & 0x1fffffff, int(f[2]), int(f[6], 16)))
callers = dict(zip([c for _, _, c in heap], function_names([c for _, _, c in heap]))) if heap else {}
for start, size, caller in heap:
    objects.append((start, start + size, f'heap {size} B from {callers[caller]}'))
objects.sort()
starts = [o[0] for o in objects]
reach = []      # reach[i]: the furthest end of objects[0..i]
for _, end, _ in objects:
    reach.append(max(end, reach[-1] if reach else 0))
heap_end = max((s + n for s, n, _ in heap), default=0)


def objects_in_line(line):
    """The objects with bytes in the 16-byte line at physical address line."""
    names = []
    i = bisect.bisect_right(starts, line + 15) - 1
    while i >= 0 and reach[i] > line:
        start, end, name = objects[i]
        if start < line + 16 and end > line and end > start:
            names.append(name)
        i -= 1
    if names:
        return ' + '.join(reversed(names))
    if line >= heap_end and (line & 0x3fffff) >= 0x3f0000:
        return 'stack'
    return f'{0x80000000 | line:08x}'


evictions = collections.Counter()
dirty = collections.Counter()
misses = collections.Counter()
total_misses = collections.Counter()
for line in open(trace):
    f = line.split()
    if f[0] == 'evict':
        pair = (objects_in_line(int(f[1], 16)), objects_in_line(int(f[2], 16)))
        evictions[pair] += int(f[4])
        if f[3] == '1':
            dirty[pair] += int(f[4])
    elif f[0] == 'miss':
        misses[int(f[1], 16)] += int(f[3])
        total_misses[int(f[2])] += int(f[3])

print(f'misses {sum(total_misses.values())}: '
      f'{total_misses[2]} evicted a dirty line, {total_misses[1]} a clean one, {total_misses[0]} an empty one')
print('\nevictions   dirty  evicted <- brought in')
for pair, n in evictions.most_common(24):
    print(f'{n:9d} {dirty[pair]:7d}  {pair[0]} <- {pair[1]}')

by_function = collections.Counter()
pcs = list(misses)
for pc, name in zip(pcs, function_names(pcs)):
    by_function[name] += misses[pc]
print('\n   misses  in')
for name, n in by_function.most_common(16):
    print(f'{n:9d}  {name}')
