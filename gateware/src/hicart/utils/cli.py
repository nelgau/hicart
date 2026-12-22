import argparse

from hicart.design.cart import Top
from hicart.platform.dev_a import DevRevAPlatform
from hicart.platform.dev_b import DevRevBPlatform
from hicart.platform.gift_a import GiftRevAPlatform


# The boards, by the names make's BOARD takes.
BOARDS = {
    "dev_a":  DevRevAPlatform,
    "dev_b":  DevRevBPlatform,
    "gift_a": GiftRevAPlatform,
}


def build(args):
    platform = BOARDS[args.board]()
    platform.build(Top(), build_dir=args.build_dir)


def main():
    parser = argparse.ArgumentParser(prog="hicart")
    commands = parser.add_subparsers(required=True, metavar="command")

    build_parser = commands.add_parser("build", help="build the bitstream")
    build_parser.add_argument("--board", choices=BOARDS, default="dev_a",
                              help="the board to build for (default: dev_a)")
    build_parser.add_argument("--build-dir", default="build",
                              help="where the build's files go (default: build)")
    build_parser.set_defaults(run=build)

    args = parser.parse_args()
    args.run(args)
