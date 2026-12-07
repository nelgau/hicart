#!/usr/bin/env python3
"""The card's feed, card:/vines/feed.txt: cards/scripts/card-feed.py test|dev|full.

What the cart reads at boot (src/core/media.c), to know the card's Vines
and how often each comes up (DESIGN, "Ratings, and the order"): the
weights, then each Vine's name and rating, in name order.

    weights 1 2 3 4 5
    2013-06-21.huXPjbKqlra 5
    2014-05-11.MgpLzxVK7WH 5

Made from the card's encoded Vines (cards/build/<card>/vines/pal/ and
ntsc/) and the card's ratings, which mastering writes beside its masters
(mastering/build/masters/<card>/ratings.txt, from ratings.yaml). Run by
encode-media.sh after it encodes, or alone (`make card-<card>-feed`, then
the images) when only the ratings changed: nothing is encoded again.

Strict, as the cart is (Nelson, 11-03: one program writes the feed, one
reads it, both ours; a feed that's wrong is a bug, and says so): every
Vine on the card rated, every rating a Vine on the card, every name with
its .m1v, .wav64 and .seek in both regions, five weights each 1 or more,
three Vines or more, and a lap short enough for the order's 32 bits
(mastering/order.py). Anything else, and no feed is written.

The feed's hash goes in the card's manifest, in its own section, in place
of the last one; the images' section after it is the images' to write
(card-images.sh, which always runs next).

    cards/scripts/card-feed.py --check test|dev|full

checks the ratings against the card's masters instead, writing nothing:
encode-media.sh asks before it encodes, so a Vine not rated stops it then.
"""

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGIONS = ["pal", "ntsc"]
MASTERS = {"test": "test", "dev": "test", "full": "full"}     # the masters each card is made from
U = 1024                    # mastering/order.py: sub-ticks a flip, and the lap's limit
LIMIT = 1 << 30


def fail(message):
    raise SystemExit(f"[feed] {message}")


def read_ratings(path):
    """(weights, {name: rating}) from a card's ratings.txt, checked."""
    if not path.exists():
        fail(f"no {path.relative_to(ROOT)}: make the masters first (make masters; for the test "
             "and dev cards, cd mastering && uv run master build --card test)")
    lines = path.read_text().split("\n")
    if lines[-1] == "":
        lines.pop()
    head = lines[0].split(" ") if lines else []
    if len(head) != 6 or head[0] != "weights" or not all(w.isdigit() and int(w) >= 1 for w in head[1:]):
        fail(f"{path.name}: the first line is 'weights' and five whole numbers, each 1 or more; got {lines[:1]}")
    weights = [int(w) for w in head[1:]]
    rated = {}
    for n, line in enumerate(lines[1:], start=2):
        parts = line.split(" ")
        if len(parts) != 2 or not parts[0] or parts[1] not in ("1", "2", "3", "4", "5"):
            fail(f"{path.name}, line {n}: a name and a rating, 1 to 5; got {line!r}")
        if parts[0] in rated:
            fail(f"{path.name}, line {n}: {parts[0]} twice")
        rated[parts[0]] = int(parts[1])
    return weights, rated


def master_names(masters):
    """The Vines the card's masters are (the regions' are the same: encode-media.sh checks)."""
    return sorted(p.stem for p in (masters / "pal").glob("*.mov"))


def checked(weights, rated, names, card):
    """The lap, once the ratings and the card's Vines agree, and it fits."""
    if len(names) < 3:
        fail(f"the card has {len(names)} Vines; the cart takes three or more")
    unrated = [n for n in names if n not in rated]
    if unrated:
        fail(f"{len(unrated)} of the card's Vines not rated (rate them on the review page, then "
             f"make masters): {', '.join(unrated[:5])}{' ...' if len(unrated) > 5 else ''}")
    gone = sorted(set(rated) - set(names))
    if gone:
        fail(f"rated, but not on the card (the masters are newer than the card: make card-{card}): "
             f"{', '.join(gone[:5])}{' ...' if len(gone) > 5 else ''}")
    lap = sum(weights[rated[n] - 1] for n in names)
    if lap * U >= LIMIT:
        fail(f"a lap of {lap} flips is too long for the order's 32 bits")
    return lap


def card_names(vines):
    """The Vines encoded on the card, the same names in each region, each with all its files."""
    per_region = {r: sorted(p.stem for p in (vines / r).glob("*.m1v")) for r in REGIONS}
    if per_region["pal"] != per_region["ntsc"]:
        fail(f"the regions' Vines differ: only pal {sorted(set(per_region['pal']) - set(per_region['ntsc']))}, "
             f"only ntsc {sorted(set(per_region['ntsc']) - set(per_region['pal']))}")
    for region in REGIONS:
        for name in per_region[region]:
            for ext in ("m1v", "wav64", "seek"):
                f = vines / region / f"{name}.{ext}"
                if not f.is_file() or f.stat().st_size == 0:
                    fail(f"{name}: {region}/{name}.{ext} is missing")
    return per_region["pal"]


def main():
    args = sys.argv[1:]
    check_only = args[:1] == ["--check"]
    card = args[-1] if len(args) == 1 + check_only else ""
    if card not in MASTERS:
        raise SystemExit("usage: cards/scripts/card-feed.py [--check] test|dev|full")
    build = ROOT / "cards" / "build"
    vines = build / card / "vines"
    manifest = build / f"{card}.manifest"
    masters = ROOT / "mastering" / "build" / "masters" / MASTERS[card]
    ratings_txt = masters / "ratings.txt"
    weights, rated = read_ratings(ratings_txt)
    if check_only:
        lap = checked(weights, rated, master_names(masters), card)
        print(f"[feed] every master rated: a lap of {lap} flips")
        return

    if not manifest.exists():
        fail(f"no {card} card to make the feed of: make it first (make card-{card})")
    names = card_names(vines)
    lap = checked(weights, rated, names, card)

    feed = vines / "feed.txt"
    text = "weights " + " ".join(map(str, weights)) + "\n" + "".join(f"{n} {rated[n]}\n" for n in names)
    feed.write_text(text)

    # The manifest's feed section, in place of the last one and what followed
    # it (the images', which card-images.sh writes again). A card made
    # before 11-03 has its old feed's hash among the outputs, and its images'
    # section last: both go.
    kept = manifest.read_text().split("## the feed")[0].split("## fake SD image")[0]
    kept = "\n".join(line for line in kept.split("\n") if not line.endswith("  vines/feed.txt")).rstrip("\n")
    digest = hashlib.sha256(text.encode()).hexdigest()
    with open(f"{manifest}.tmp", "w") as f:
        f.write(f"{kept}\n\n## the feed (cards/scripts/card-feed.py, from "
                f"{ratings_txt.relative_to(ROOT)})\n{digest}  vines/feed.txt\n")
    os.replace(f"{manifest}.tmp", manifest)

    counts = [sum(rated[n] == r for n in names) for r in range(1, 6)]
    print(f"[feed] {len(names)} Vines, rated 1 to 5: {' '.join(map(str, counts))}; "
          f"weights {' '.join(map(str, weights))}: a lap of {lap} flips")


if __name__ == "__main__":
    main()
