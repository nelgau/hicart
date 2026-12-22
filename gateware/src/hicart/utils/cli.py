import argparse

from hicart.platform.dev_a import DevRevAPlatform
from hicart.platform.dev_b import DevRevBPlatform
from hicart.platform.gift_a import GiftRevAPlatform


# The boards, by the names make's BOARD takes.
BOARDS = {
    "dev_a":  DevRevAPlatform,
    "dev_b":  DevRevBPlatform,
    "gift_a": GiftRevAPlatform,
}


def main_runner(fragment):
    parser = argparse.ArgumentParser()
    parser.add_argument("--board", choices=BOARDS, default="dev_a",
                        help="the board to build for (default: dev_a)")
    parser.add_argument("--build-dir", default="build",
                        help="where the build's files go (default: build)")
    args = parser.parse_args()

    platform = BOARDS[args.board]()
    platform.build(fragment, build_dir=args.build_dir)
    return fragment
