"""The ratings file, ratings.yaml: how much each clip is like Alex, 1 to 5
(Nelson), and the weights that make a rating a number of showings a lap
(order.py). Not a mastering decision: what the cart does with the clips.

    weights: [1, 2, 3, 4, 5]
    ratings:
      "2013-03-30.bIzQallXW67": 4

A clip not rated yet counts as DEFAULT. The review page changes one line at
a time; the rest of the file stays as it is.
"""

import json
import os
import re

import yaml

DEFAULT = 3
WEIGHTS = [1, 2, 3, 4, 5]       # linear, to start (Nelson, 11-02)

HEAD = """\
# How much each clip is like Alex, 1 to 5 (Nelson, on the review page's
# Ratings mode), and how many times a lap of the cart's order a clip of each
# rating comes up (mastering/order.py). A clip not here counts as 3.

weights: {weights}
ratings:
"""

LINE = re.compile(r'^  ("[^"]+"): ([1-5])\s*(#.*)?$')
WEIGHTS_LINE = re.compile(r"^weights: .*$")


def load(path):
    """{"weights": [...], "ratings": {clip: rating}}; no file, none rated."""
    try:
        with open(path) as f:
            return load_text(f.read(), path)
    except FileNotFoundError:
        return {"weights": list(WEIGHTS), "ratings": {}}


def load_text(text, path):
    doc = yaml.safe_load(text) or {}
    weights = doc.get("weights", WEIGHTS)
    rated = doc.get("ratings") or {}
    if not (isinstance(weights, list) and len(weights) == 5 and
            all(isinstance(w, int) and not isinstance(w, bool) and w >= 1 for w in weights)):
        raise SystemExit(f"{path}: weights: five whole numbers, each 1 or more")
    if not (isinstance(rated, dict) and all(isinstance(c, str) and isinstance(r, int) and 1 <= r <= 5
                                            for c, r in rated.items())):
        raise SystemExit(f"{path}: ratings: for each clip (its name quoted), 1 to 5")
    return {"weights": weights, "ratings": rated}


def _write(path, lines):
    text = "\n".join(lines)
    load_text(text, path)       # it reads back, before it's written
    with open(f"{path}.tmp", "w") as f:
        f.write(text)
    os.replace(f"{path}.tmp", path)


def _lines(path):
    try:
        with open(path) as f:
            return f.read().split("\n")
    except FileNotFoundError:
        return HEAD.format(weights=json.dumps(WEIGHTS)).split("\n")


def rate(path, clip, rating):
    """A clip's rating (None: not rated), its line only; clips in name order."""
    if rating is not None and not (isinstance(rating, int) and 1 <= rating <= 5):
        raise ValueError(f"{clip}: a rating is 1 to 5")
    lines = _lines(path)
    head = json.dumps(clip)
    try:
        start = lines.index("ratings:") + 1
    except ValueError:
        raise SystemExit(f"{path}: no ratings: line")
    end = start
    while end < len(lines) and lines[end].startswith("  "):
        end += 1
    here = next((n for n in range(start, end) if (m := LINE.match(lines[n])) and m[1] == head), None)
    if here is not None:
        if rating is None:
            del lines[here]
        else:
            comment = LINE.match(lines[here])[3]
            lines[here] = f"  {head}: {rating}" + (f"  {comment}" if comment else "")
    elif rating is not None:
        at = next((n for n in range(start, end) if (m := LINE.match(lines[n])) and json.loads(m[1]) > clip), end)
        lines.insert(at, f"  {head}: {rating}")
    _write(path, lines)


def write_card(path, doc, clips):
    """A card's ratings, for the cards step (cards/scripts/card-feed.py, which
    makes the card's feed from them): the weights, then each of the card's
    clips that's rated, its name and rating, in name order. A clip not
    rated isn't here, not counted as DEFAULT: the cards step refuses a
    card with one (what goes on the card is what Nelson said).

        weights 1 2 3 4 5
        2013-06-21.huXPjbKqlra 5
    """
    lines = ["weights " + " ".join(str(w) for w in doc["weights"])]
    lines += [f"{c} {doc['ratings'][c]}" for c in sorted(clips) if c in doc["ratings"]]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(f"{path}.tmp", "w") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(f"{path}.tmp", path)


def set_weights(path, weights):
    lines = _lines(path)
    n = next((n for n, line in enumerate(lines) if WEIGHTS_LINE.match(line)), None)
    line = "weights: " + json.dumps(list(weights))
    if n is None:
        raise SystemExit(f"{path}: no weights: line")
    lines[n] = line
    _write(path, lines)
