"""The order the cart shows the clips in (NOTES, "ratings"; DESIGN, "The
order"): from each clip's rating, the weights, and a seed.

Picture a clock with a tick for each flip. A clip rated r comes up
weights[r - 1] times a lap: that many pins, evenly round the clock, the
set turned by a random amount (its phase), each pin nudged a little (its
jitter, so the 5s don't come round in the same order every lap). Read the
pins round the clock: that's the order. It's a circle: after the last
flip, the first. It starts at a random pin of the best-rated clips.

So: every clip comes up every lap; a clip's showings are spread round the
lap, the seam between the last flip and the first included; one seed is
always one order, so flipping back shows what was shown.

The cart does this in C, the review page's flip simulator in JavaScript
(order.js), this file in Python: all three must give the same order for
the same inputs, so it's all 32-bit integers, and every step is written
out below, in the order it's done.

    U       sub-ticks a flip (pins are placed finer than flips)
    L       the lap: the sum of every clip's weight
    C       the clock: L * U sub-ticks
    next()  xorshift32 (Marsaglia's 13, 17, 5) on a 32-bit state; a seed
            of 0 becomes GOLDEN, since xorshift never leaves 0

    for each clip i, in the list's order:
        k     = weights[rating[i] - 1]
        slice = C // k
        phase = next() % slice
        for j in 0 .. k - 1:
            q      = slice // 2
            jitter = next() % q - q // 2        (0 if q is 0)
            pin    = (j * slice + phase + jitter) mod C      (0 <= pin < C)
    sort the pins by (pin, i, j); the order is their clips
    top    = the highest rating any clip has
    starts = the places in the order where a clip rated top is
    s      = starts[next() % len(starts)]
    the order, turned to start at s
"""

U = 1024
GOLDEN = 0x9E3779B9
MASK = 0xFFFFFFFF
LIMIT = 1 << 30         # C under this: every sum above stays in 32 bits, signed


class XorShift32:
    def __init__(self, seed):
        self.x = (seed & MASK) or GOLDEN

    def next(self):
        x = self.x
        x ^= (x << 13) & MASK
        x ^= x >> 17
        x ^= (x << 5) & MASK
        self.x = x
        return x


def lap(ratings, weights):
    return sum(weights[r - 1] for r in ratings)


def check(ratings, weights):
    if len(weights) != 5 or not all(isinstance(w, int) and w >= 1 for w in weights):
        raise ValueError("five weights, each a whole number, 1 or more (every clip comes up)")
    if not ratings or not all(isinstance(r, int) and 1 <= r <= 5 for r in ratings):
        raise ValueError("a rating for each clip, 1 to 5")
    if lap(ratings, weights) * U >= LIMIT:
        raise ValueError("the lap's too long for 32 bits")


def order(ratings, weights, seed):
    """The clips' indexes, flip by flip, for one lap (a circle)."""
    check(ratings, weights)
    rng = XorShift32(seed)
    clock = lap(ratings, weights) * U
    pins = []
    for i, r in enumerate(ratings):
        k = weights[r - 1]
        slice_ = clock // k
        phase = rng.next() % slice_
        for j in range(k):
            q = slice_ // 2
            jitter = rng.next() % q - q // 2 if q else 0
            pins.append(((j * slice_ + phase + jitter) % clock, i, j))
    pins.sort()
    out = [i for _, i, _ in pins]
    top = max(ratings)
    starts = [n for n, i in enumerate(out) if ratings[i] == top]
    s = starts[rng.next() % len(starts)]
    return out[s:] + out[:s]
