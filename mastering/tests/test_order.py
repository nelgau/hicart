"""The order the cart shows the clips in (mastering/order.py)."""

import json
import random
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from mastering import order

JS = Path(__file__).resolve().parents[1] / "mastering" / "order.js"
LINEAR = [1, 2, 3, 4, 5]


def ratings(n=266, seed=1):
    """Ratings spread evenly, as if Nelson had rated every clip."""
    r = random.Random(seed)
    return [r.randint(1, 5) for _ in range(n)]


def gaps(seq, clip):
    """The flips between one showing of a clip and its next, round the circle."""
    at = [n for n, c in enumerate(seq) if c == clip]
    return [(b - a) % len(seq) or len(seq) for a, b in zip(at, at[1:] + at[:1])]


@pytest.mark.parametrize("weights", [LINEAR, [1, 2, 4, 8, 16], [1, 1, 1, 1, 1], [3, 3, 3, 3, 9]])
def test_every_clip_comes_up_its_weight_a_lap(weights):
    rs = ratings()
    for seed in range(20):
        seq = order.order(rs, weights, seed)
        assert len(seq) == order.lap(rs, weights)
        assert Counter(seq) == {i: weights[r - 1] for i, r in enumerate(rs)}


def test_it_starts_on_a_best_rated_clip():
    rs = ratings()
    firsts = set()
    for seed in range(200):
        seq = order.order(rs, LINEAR, seed)
        assert rs[seq[0]] == 5
        firsts.add(seq[0])
    assert len(firsts) > 30          # and not always the same one


def test_the_best_when_nothing_is_rated_5():
    rs = [1, 2, 3, 3, 2]
    assert rs[order.order(rs, LINEAR, 7)[0]] == 3


def test_a_seed_is_always_the_same_order_and_seeds_differ():
    rs = ratings()
    assert order.order(rs, LINEAR, 42) == order.order(rs, LINEAR, 42)
    assert order.order(rs, LINEAR, 42) != order.order(rs, LINEAR, 43)
    assert order.order(rs, LINEAR, 0) == order.order(rs, LINEAR, order.GOLDEN)


def test_no_clip_comes_round_again_soon():
    """A clip shown k times a lap of L is shown about every L / k flips;
    with the jitter, never closer than a fraction of that, the seam between
    the last flip and the first included."""
    rs = ratings()
    worst = 1.0
    for weights in (LINEAR, [1, 2, 4, 8, 16]):
        for seed in range(50):
            seq = order.order(rs, weights, seed)
            n = len(seq)
            for clip, r in enumerate(rs):
                k = weights[r - 1]
                if k > 1:
                    worst = min(worst, min(gaps(seq, clip)) / (n / k))
    assert worst > 0.3, worst


def test_the_best_dont_come_round_in_the_same_order_every_lap():
    """The jitter: the 5s, read in the order they come up, aren't the same
    sequence five times over."""
    rs = ratings()
    seq = order.order(rs, LINEAR, 3)
    fives = [c for c in seq if rs[c] == 5]
    m = len(fives) // 5
    rounds = [tuple(fives[i * m:(i + 1) * m]) for i in range(5)]
    assert len(set(rounds)) == 5


def test_weights_and_ratings_are_checked():
    with pytest.raises(ValueError):
        order.order([1, 2], [1, 2, 3, 4, 0], 1)        # a 0 weight: a clip never comes up
    with pytest.raises(ValueError):
        order.order([1, 6], LINEAR, 1)
    with pytest.raises(ValueError):
        order.order([], LINEAR, 1)


@pytest.mark.skipif(not shutil.which("node"), reason="no node to run order.js")
def test_javascript_gives_the_same_order():
    cases = [(ratings(266, s), w, seed) for s, w, seed in
             [(1, LINEAR, 0), (2, LINEAR, 1), (3, [1, 2, 4, 8, 16], 0xDEADBEEF), (4, [3, 3, 3, 3, 9], 2**32 - 1),
              (5, [1, 1, 1, 1, 1], 12345)]]
    script = (f"const O = require({json.dumps(str(JS))});"
              f"const cases = {json.dumps(cases)};"
              "console.log(JSON.stringify(cases.map(([r, w, s]) => O.order(r, w, s))));")
    out = json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)
    assert out == [order.order(r, w, s) for r, w, s in cases]
