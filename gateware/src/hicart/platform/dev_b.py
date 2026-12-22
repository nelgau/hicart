from amaranth.build import *

from hicart.platform.base import HomeInvaderPlatform, EepromPHY, FT245PHY


__all__ = ["DevRevBPlatform"]


class DevRevBPlatform(HomeInvaderPlatform):
    """The dev board, rev A, with the serial EEPROM's adapter on its PMOD:
    a revision of its own (NOTES, "the platforms, per board, and what a
    board can lack"). The adapter takes the PMOD's top two pins for the
    EEPROM and passes the other six through to the probes."""

    device      = "LFE5U-12F"
    package     = "BG256"
    speed       = "6"
    default_clk = "clk12"
    connectors = []

    ft245_phy = FT245PHY
    eeprom_phy = EepromPHY

    resources = [
        Resource("clk12", 0, Pins("J16", dir="i"),
            Clock(12e6), Attrs(IO_TYPE="LVCMOS33")),

        # The cartridge edge, a resource per bus, each for its own PHY.
        Resource("cart_pi", 0,
            Subsignal("ad",         Pins("A2 A3 A4 A5 A8 A9 A10 A11 B12 B11 B10 B9 B6 B5 B4 B3", dir="io"),
                Attrs(PULLMODE="DOWN")),

            Subsignal("ale_h",      PinsN("A7", dir="i"),  Attrs(PULLMODE="UP")),
            Subsignal("ale_l",      PinsN("A6", dir="i"),  Attrs(PULLMODE="UP")),
            Subsignal("read",       PinsN("B8", dir="i"),  Attrs(PULLMODE="UP")),
            Subsignal("write",      PinsN("B7", dir="i"),  Attrs(PULLMODE="UP")),

            Attrs(IO_TYPE="LVCMOS33", SLEWRATE="SLOW")
        ),

        Resource("cart_si", 0,
            Subsignal("dclk",       Pins("A13", dir="i")),
            Subsignal("data",       Pins("B14", dir="io"), Attrs(PULLMODE="NONE")),

            Attrs(IO_TYPE="LVCMOS33", SLEWRATE="SLOW")
        ),

        Resource("cart_cic", 0,
            Subsignal("dclk",       Pins("A12", dir="i")),
            Subsignal("data",       Pins("B13", dir="io"), Attrs(PULLMODE="NONE")),

            Attrs(IO_TYPE="LVCMOS33", SLEWRATE="SLOW")
        ),

        Resource("cart_ctl", 0,
            Subsignal("reset",      PinsN("A14", dir="i"), Attrs(PULLMODE="UP")),
            Subsignal("nmi",        PinsN("C13", dir="i"), Attrs(PULLMODE="UP")),

            Attrs(IO_TYPE="LVCMOS33", SLEWRATE="SLOW")
        ),

        Resource("ram", 0,
            Subsignal("clk",        DiffPairs("J1", "J2", dir="o"), Attrs(IO_TYPE="LVCMOS18D")),
            Subsignal("dq",         Pins("C1 F2 B2 C3 B1 D3 E1 F3", dir="io")),
            Subsignal("rwds",       Pins("D1", dir="io")),
            Subsignal("cs",         PinsN("K1", dir="o")),
            Subsignal("reset",      PinsN("K2", dir="o")),

            Attrs(IO_TYPE="LVCMOS18", SLEWRATE="FAST")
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

        Resource("usb_fifo", 0,
            Subsignal("d",        Pins("L15 M16 M15 N16 N14 P16 P15 R16", dir="io")),
            Subsignal("rxf",      Pins("R15", dir="i"), Attrs(PULLMODE="NONE")),
            Subsignal("txe",      Pins("T15", dir="i"), Attrs(PULLMODE="NONE")),
            Subsignal("rd",       Pins("R14", dir="o")),
            Subsignal("wr",       Pins("T14", dir="o")),
            Subsignal("siwu",     Pins("R13", dir="o")),

            # Only used in synchronous mode.
            Subsignal("clkout",   Pins("L16", dir="i")),
            Subsignal("oe",       Pins("T13", dir="o"))
        ),

        # The probes' pins: the PMOD's six that the EEPROM's adapter passes
        # through, where debug.probes leave for the logic analyzer.
        Resource("probes", 0,
            Subsignal("d",          Pins("C4 C5 C6 C7 D4 D5", dir="io"))
        ),

        # The serial EEPROM, on the adapter's two pins (the PMOD's top
        # two). Its 10k pull-ups are on the adapter, as on the gift board;
        # the weak ones here hold the lines high when it isn't plugged in
        # (NOTES, "the EEPROM, in three pieces").
        Resource("eeprom", 0,
            Subsignal("scl",        Pins("D6", dir="io"), Attrs(PULLMODE="UP")),
            Subsignal("sda",        Pins("D7", dir="io"), Attrs(PULLMODE="UP")),
        ),

        Resource("leds", 0,
            Subsignal("d",          Pins("C16 B16 C15 B15 E15 C14 D14 E14", dir="o")),
        )
    ]
