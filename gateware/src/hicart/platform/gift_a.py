from amaranth.build import *

from hicart.platform.base import HomeInvaderPlatform


__all__ = ["GiftRevAPlatform"]


class GiftRevAPlatform(HomeInvaderPlatform):
    """The gift board, rev A: Alex's (docs/GIFT-BOARD.md).

    It keeps the dev board's balls for everything the two share (the N64
    bus, the SD card, the config flash, the probes, the clock on J16), and
    has no LEDs, HyperRAM or FT2232H. The FPGA is the 25F JLC stocks, the
    LFE5U-25F-7BG256I: speed grade 7. Checked ball by ball against
    hicart-gift.kicad_pcb (NOTES, "the gift board's platform").
    """

    device      = "LFE5U-25F"
    package     = "BG256"
    speed       = "7"
    default_clk = "clk25"
    connectors = []

    resources = [
        # The SiT8008, 25 MHz.
        Resource("clk25", 0, Pins("J16", dir="i"),
            Clock(25e6), Attrs(IO_TYPE="LVCMOS33")),

        Resource("n64_cart", 0,
            Subsignal("pi",
                Subsignal("ad",     Pins("A2 A3 A4 A5 A8 A9 A10 A11 B12 B11 B10 B9 B6 B5 B4 B3", dir="io"),
                    Attrs(PULLMODE="DOWN")),

                Subsignal("ale_h",  PinsN("A7", dir="i"),  Attrs(PULLMODE="UP")),
                Subsignal("ale_l",  PinsN("A6", dir="i"),  Attrs(PULLMODE="UP")),
                Subsignal("read",   PinsN("B8", dir="i"),  Attrs(PULLMODE="UP")),
                Subsignal("write",  PinsN("B7", dir="i"),  Attrs(PULLMODE="UP")),
            ),
            Subsignal("si",
                Subsignal("dclk",   Pins("A13", dir="i")),
                Subsignal("data",   Pins("B14", dir="io"), Attrs(PULLMODE="NONE")),
            ),
            Subsignal("cic",
                Subsignal("dclk",   Pins("A12", dir="i")),
                Subsignal("data",   Pins("B13", dir="io"), Attrs(PULLMODE="NONE")),
            ),
            Subsignal("reset",      PinsN("A14", dir="i"), Attrs(PULLMODE="UP")),
            Subsignal("nmi",        PinsN("C13", dir="i"), Attrs(PULLMODE="UP")),

            Attrs(IO_TYPE="LVCMOS33", SLEWRATE="SLOW")
        ),

        Resource("qspi_flash", 0,
            # SCK is accessed by instancing the USRMCLK block.
            Subsignal("cs_n",       Pins("N8", dir="o"), Attrs(PULLMODE="UP")),
            Subsignal("dq0",        Pins("T8", dir="io")),
            Subsignal("dq1",        Pins("T7", dir="io")),
            Subsignal("dq2",        Pins("M7", dir="io")),
            Subsignal("dq3",        Pins("N7", dir="io")),
        ),

        Resource("sd_card", 0,
            Subsignal("clk",        Pins("N1", dir="o")),
            Subsignal("cmd",        Pins("N3", dir="io")),
            Subsignal("dat0",       Pins("M2", dir="io")),
            Subsignal("dat1",       Pins("M1", dir="io")),
            Subsignal("dat2",       Pins("P2", dir="io")),
            Subsignal("dat3",       Pins("P1", dir="io")),
            Subsignal("cd_n",       Pins("R1", dir="i")),

            Attrs(IO_TYPE="LVCMOS33", SLEWRATE="SLOW"),
        ),

        # The probes' pins (a PMOD footprint, not populated), where
        # debug.probes leave for the logic analyzer.
        Resource("probes", 0,
            Subsignal("d",          Pins("C4 C5 C6 C7 D4 D5 D6 D7", dir="io"))
        ),

        # The serial EEPROM (an AT24C02D), for the last-known-good region.
        # Its 10k pull-ups are on the board.
        Resource("eeprom", 0,
            Subsignal("scl",        Pins("B1", dir="io"), Attrs(PULLMODE="NONE")),
            Subsignal("sda",        Pins("B2", dir="io"), Attrs(PULLMODE="NONE")),
        ),
    ]
