from amaranth.build import *

from hicart.platform.dev_a import DevRevAPlatform


__all__ = ["DevRevBPlatform"]


class DevRevBPlatform(DevRevAPlatform):
    """The dev board, rev A, with the serial EEPROM's adapter on its PMOD
    (NOTES, "the platforms, per board, and what a board can lack").

    The adapter takes the PMOD's top two pins for the EEPROM and passes
    the other six through, so the probes have 6 pins here, not 8. The
    EEPROM's pull-ups (10k) are on the adapter, as on the gift board.
    """

    resources = [r for r in DevRevAPlatform.resources if r.name != "probes"] + [
        Resource("probes", 0,
            Subsignal("d",          Pins("C4 C5 C6 C7 D4 D5", dir="io"))
        ),

        Resource("eeprom", 0,
            Subsignal("scl",        Pins("D6", dir="io"), Attrs(PULLMODE="NONE")),
            Subsignal("sda",        Pins("D7", dir="io"), Attrs(PULLMODE="NONE")),
        ),
    ]
