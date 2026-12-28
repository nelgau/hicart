#!/usr/bin/env python3
"""scene_order.py: the order the title shows its scenes in, checked at build.

    scene_order.py [--seed N] SCENE.scene ...

Each scene's file says whether it wants to be live at its start and its end
(docs/TITLE.md, "Step 4c"; its shot.json): live (it must be), either, or
still. At every change of scene one side is the still, so a scene that must
end live can't be followed by one that must start live; the rest are only
preferences, which never stop an order. The order is found, not hoped for: the scenes shuffled from the
seed, then the order built one scene at a time, trying them in the shuffled
order and backing up from a dead end, the last scene's change back to the
first included. So it always finishes, and finds an order whenever one
exists. The title does the same at boot (src/scene_order.c, part 2), so with
the same seed this prints the order the cart will show.

Exits 1, saying why, when the scenes allow no order. One scene alone never
changes, so it always does.
"""

import struct
import sys

# The scene file's shape (glb2scene.py, write_scene_file): the version in the
# header, and the scene's start and end in its record.
HEADER = ">4sII"
SCENE_BEFORE_EDGES = ">4f16f3f2f3sB3sB3f3s3s"
EDGES = ("live", "either", "still")
LIVE = 0

# The seed the title uses until the EEPROM gives it one (docs/TITLE.md,
# "Later").
FIXED_SEED = 1


def edges(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, version, _size = struct.unpack_from(HEADER, data)
    if magic != b"HISC" or version != 5:
        sys.exit(f"scene_order: {path}: not a scene file this reads (version {version}, not 5)")
    at = struct.calcsize(HEADER) + struct.calcsize(SCENE_BEFORE_EDGES)
    return data[at], data[at + 1]


def follows(ended, starts):
    """Whether a scene that ends `ended` can be followed by one that starts
    `starts`: not when both must be live."""
    return not (ended == LIVE and starts == LIVE)


def xorshift32(state):
    state ^= (state << 13) & 0xFFFFFFFF
    state ^= state >> 17
    state ^= (state << 5) & 0xFFFFFFFF
    return state


def shuffled(count, seed):
    """0 to count - 1, shuffled (Fisher-Yates) by xorshift32 from `seed`, as
    src/scene_order.c does it."""
    order = list(range(count))
    state = seed or 1
    for i in range(count - 1, 0, -1):
        state = xorshift32(state)
        j = state % (i + 1)
        order[i], order[j] = order[j], order[i]
    return order


def find_order(marks, seed):
    """An order of the scenes (indices) in which every change works, the
    last back to the first; or None."""
    count = len(marks)
    if count == 1:
        return [0]
    tries = shuffled(count, seed)
    path = [tries[0]]
    used = {tries[0]}

    def extend():
        if len(path) == count:
            return follows(marks[path[-1]][1], marks[path[0]][0])
        for s in tries:
            if s not in used and follows(marks[path[-1]][1], marks[s][0]):
                path.append(s)
                used.add(s)
                if extend():
                    return True
                path.pop()
                used.discard(s)
        return False

    return path if extend() else None


def main():
    args = sys.argv[1:]
    seed = FIXED_SEED
    if args[:1] == ["--seed"]:
        seed, args = int(args[1]), args[2:]
    if not args:
        sys.exit(__doc__.split("\n\n")[1])
    marks = [edges(p) for p in args]
    names = [p.split("/")[-3] + "/" + p.split("/")[-2] if p.count("/") >= 2 else p for p in args]
    order = find_order(marks, seed)
    if order is None:
        must_end = [names[i] for i, m in enumerate(marks) if m[1] == LIVE]
        must_start = [names[i] for i, m in enumerate(marks) if m[0] == LIVE]
        sys.exit("scene_order: no order works: a scene that must end live can't be followed by one that must "
                 f"start live, and these scenes allow nothing else (must end live: {', '.join(must_end)}; "
                 f"must start live: {', '.join(must_start)}). Mark one \"either\" or \"still\" (its shot.json).")
    print(f"scene_order: {' -> '.join(names[i] for i in order)}" + (" -> (again)" if len(order) > 1 else ""))


if __name__ == "__main__":
    main()
