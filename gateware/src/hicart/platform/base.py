"""What every Home Invader board's platform shares: the toolchain, the
clock domains, the PHYs, and how the bitstream is built. A board's own
platform (dev_a.py, ...) adds its FPGA, its clock and its pins.
"""

import os

from amaranth import *
from amaranth.build import *
from amaranth.lib import cdc, wiring
from amaranth.lib.wiring import In, Out
from amaranth.vendor import LatticeECP5Platform

from hicart import debug
from hicart.controller import flash, ft245, i2c, sd
from hicart.n64.cart import *

from hicart.vendor.ecp5pll import ECP5PLL, ECP5PLLConfig


__all__ = ["HomeInvaderPlatform"]


# The FPGA toolchain is yowasp's (WebAssembly builds of yosys and nextpnr,
# installed by uv from pyproject.toml), not one on the system. Amaranth
# finds each tool by these variables; set here so it does however the
# design is run (make, `uv run hicart build`, a test). One
# set before still wins. (pdm used to set them, for `pdm run` only.)
os.environ.setdefault("YOSYS", "yowasp-yosys")
os.environ.setdefault("NEXTPNR_ECP5", "yowasp-nextpnr-ecp5")
os.environ.setdefault("ECPPACK", "yowasp-ecppack")


class HomeInvaderDomainGenerator(Elaboratable):
    """The design's clocks: from the PLL, and `osc`, the ECP5's own
    oscillator. Their frequencies are set here and nowhere else: the top
    reads them and hands each to what runs in that clock."""

    HOST_FREQ = 80_000_000
    SYS_FREQ = 40_000_000

    # OSCG, the ECP5's free-running oscillator: about 310 MHz, divided by
    # OSC_DIV. Not locked to the crystal, and only roughly that fast (it
    # varies from chip to chip, and with temperature and voltage; one
    # dev board's ran at 155.5 MHz): OSC_FREQ is nominal, for timing
    # analysis, and nothing may count on it as a time. It wanders, which
    # is what the seed is drawn from (sys/entropy.py; gateware/experiments/
    # trng/README.md). It runs whenever the FPGA does: OSCG can't be
    # stopped.
    OSC_DIV = 2
    OSC_FREQ = 310_000_000 // OSC_DIV

    def elaborate(self, platform):
        m = Module()

        configs = [
            ECP5PLLConfig("host",       freq=self.HOST_FREQ // 1_000_000),
            ECP5PLLConfig("host_neg",   freq=self.HOST_FREQ // 1_000_000, phase=180),
            ECP5PLLConfig("sys",        freq=self.SYS_FREQ // 1_000_000),
        ]

        m.submodules.pll = ECP5PLL(configs)

        # No reset: what runs in it starts from wherever it is.
        m.domains.osc = ClockDomain("osc", reset_less=True)
        m.submodules.oscg = Instance("OSCG",
            p_DIV=self.OSC_DIV,
            o_OSC=ClockSignal("osc"))

        return m


class CartPIPHY(wiring.Component):
    """The cartridge's parallel bus: the address and data lines, and the
    console's strobes, read back through synchronizers. They run in
    whatever clock the component is put in: the PI controller's."""

    bus: In(PISignature())

    def elaborate(self, platform):
        m = Module()

        cart_pi = platform.request("cart_pi")

        m.submodules += [
            cdc.FFSynchronizer(cart_pi.ad.i, self.bus.ad.i),
            cdc.FFSynchronizer(cart_pi.ale_h.i, self.bus.ale_h),
            cdc.FFSynchronizer(cart_pi.ale_l.i, self.bus.ale_l),
            cdc.FFSynchronizer(cart_pi.read.i, self.bus.read),
            cdc.FFSynchronizer(cart_pi.write.i, self.bus.write),
        ]

        m.d.comb += [
            cart_pi.ad.o    .eq(self.bus.ad.o),
            cart_pi.ad.oe   .eq(self.bus.ad.oe),
        ]

        return m


class CartSIPHY(wiring.Component):
    """The cartridge's serial bus, to the save chips. Nothing speaks it
    yet; the PHY holds its line let go."""

    bus: In(SISignature())

    def elaborate(self, platform):
        m = Module()

        cart_si = platform.request("cart_si")

        m.d.comb += [
            self.bus.data.i     .eq(cart_si.data.i),
            cart_si.data.o      .eq(self.bus.data.o),
            cart_si.data.oe     .eq(self.bus.data.oe),
            self.bus.dclk       .eq(cart_si.dclk.i),
        ]

        return m


class CartCICPHY(wiring.Component):
    """The CIC's clock and data lines, read back through synchronizers.
    They run in whatever clock the component is put in: the CIC's."""

    bus: In(CICSignature())

    def elaborate(self, platform):
        m = Module()

        cart_cic = platform.request("cart_cic")

        m.submodules += [
            cdc.FFSynchronizer(cart_cic.dclk.i, self.bus.dclk),
            cdc.FFSynchronizer(cart_cic.data.i, self.bus.data.i),
        ]

        m.d.comb += [
            cart_cic.data.o     .eq(self.bus.data.o),
            cart_cic.data.oe    .eq(self.bus.data.oe),
        ]

        return m


class CartCtlPHY(wiring.Component):
    """The console's /RESET and /NMI, raw: more than one part listens, each
    in its own clock, so the top synchronizes them for each (NOTES, "the
    edge, PHYs and controllers")."""

    bus: In(CtlSignature())

    def elaborate(self, platform):
        m = Module()

        cart_ctl = platform.request("cart_ctl")

        m.d.comb += [
            self.bus.reset      .eq(cart_ctl.reset.i),
            self.bus.nmi        .eq(cart_ctl.nmi.i),
        ]

        return m


class FlashPHY(wiring.Component):
    bus: In(flash.FlashSignature())
    sck: Out(1)

    def elaborate(self, platform):
        m = Module()

        neg_clk = ClockSignal("sync_neg")
        spi_sck = Signal()

        # Dynamically enable or disable primary clock network.
        # Disable function will not create glitch and increase the clock latency.
        m.submodules.dcca = Instance("DCCA",
            i_CE=self.bus.sck_en,
            i_CLKI=neg_clk,
            o_CLKO=spi_sck,
        )

        # Provides access to configuration flash clock (MCLK)
        m.submodules.usrmclk = Instance("USRMCLK",
            i_USRMCLKI=spi_sck,
            i_USRMCLKTS=Const(0),   # Active-low output enable
        )

        qspi_flash = platform.request("qspi_flash")

        m.d.comb += [
            qspi_flash.cs_n.o   .eq(self.bus.cs_n),
            self.sck            .eq(spi_sck)
        ]

        for i in range(4):
            dq_pin = getattr(qspi_flash, f"dq{i}")
            m.d.comb += [
                self.bus.d.i[i] .eq(dq_pin.i),
                dq_pin.o        .eq(self.bus.d.o[i]),
                dq_pin.oe       .eq(self.bus.d.oe[i]),
            ]

        return m


class SDCardPHY(wiring.Component):
    bus: In(sd.BusSignature())

    def elaborate(self, platform):
        m = Module()

        sd_card = platform.request("sd_card")

        card_present = Signal()
        m.submodules += cdc.FFSynchronizer(~sd_card.cd_n.i, card_present)

        m.d.comb += [
            sd_card.clk.o           .eq(self.bus.clk),

            self.bus.cmd.i          .eq(sd_card.cmd.i),
            sd_card.cmd.o           .eq(self.bus.cmd.o),
            sd_card.cmd.oe          .eq(self.bus.cmd.oe),

            self.bus.card_present   .eq(card_present),
        ]

        for i in range(4):
            dat_pin = getattr(sd_card, f"dat{i}")
            m.d.comb += [
                self.bus.dat.i[i]   .eq(dat_pin.i),
                dat_pin.o           .eq(self.bus.dat.o[i]),
                dat_pin.oe          .eq(self.bus.dat.oe[i]),
            ]

        return m


class FT245PHY(wiring.Component):
    bus: In(ft245.FT245Signature())

    def elaborate(self, platform):
        m = Module()

        usb_ft245 = platform.request("usb_fifo")

        m.submodules += [
            cdc.FFSynchronizer(usb_ft245.d.i, self.bus.d.i, init=0),
            cdc.FFSynchronizer(usb_ft245.rxf.i, self.bus.rxf, init=1),
            cdc.FFSynchronizer(usb_ft245.txe.i, self.bus.txe, init=1),
        ]

        m.d.comb += [
            self.bus.clkout     .eq(usb_ft245.clkout.i),

            usb_ft245.d.o       .eq(self.bus.d.o),
            usb_ft245.d.oe      .eq(self.bus.d.oe),
            usb_ft245.rd.o      .eq(self.bus.rd),
            usb_ft245.wr.o      .eq(self.bus.wr),
            usb_ft245.siwu.o    .eq(self.bus.siwu),
            usb_ft245.oe.o      .eq(self.bus.oe),
        ]

        return m


class EepromPHY(wiring.Component):
    """The serial EEPROM's two lines, open-drain: pulled low or let go,
    and read back through synchronizers. They run in whatever clock the
    component is put in: the top renames it to the controller's."""

    bus: In(i2c.BusSignature())

    def elaborate(self, platform):
        m = Module()

        eeprom = platform.request("eeprom")

        m.submodules += [
            cdc.FFSynchronizer(eeprom.scl.i, self.bus.scl.i, init=1),
            cdc.FFSynchronizer(eeprom.sda.i, self.bus.sda.i, init=1),
        ]

        m.d.comb += [
            eeprom.scl.o    .eq(self.bus.scl.o),
            eeprom.scl.oe   .eq(self.bus.scl.oe),
            eeprom.sda.o    .eq(self.bus.sda.o),
            eeprom.sda.oe   .eq(self.bus.sda.oe),
        ]

        return m


class DebugIO(Elaboratable):
    """debug.probes out on the board's probe pins, and debug.leds on its
    LEDs, if it has any."""

    def elaborate(self, platform):
        m = Module()

        if ("leds", 0) in platform.resources:
            leds = platform.request("leds")
            m.d.comb += leds.d.o.eq(debug.leds)

        # A board can have fewer probe pins than debug.probes has bits: the
        # top bits just aren't seen (NOTES, "the platforms, per board, and
        # what a board can lack").
        probes = platform.request("probes")
        m.d.comb += probes.d.o.eq(debug.probes[:len(probes.d.o)])
        m.d.comb += probes.d.oe.eq(1)

        return m


class HomeInvaderPlatform(LatticeECP5Platform):
    # The PLL runs from the board's default_clk, whatever its frequency.
    clock_domain_generator = HomeInvaderDomainGenerator

    cart_pi_phy = CartPIPHY
    cart_si_phy = CartSIPHY
    cart_cic_phy = CartCICPHY
    cart_ctl_phy = CartCtlPHY
    flash_phy = FlashPHY
    sd_phy = SDCardPHY
    debug_io = DebugIO

    # Only on boards that have them: a board binds what it has
    # (ft245_phy = FT245PHY, eeprom_phy = EepromPHY), and the top builds
    # what it needs.
    ft245_phy = None
    eeprom_phy = None

    def toolchain_prepare(self, fragment, name, **kwargs):
        overrides = {
            "synth_opts": "-abc9",
            "nextpnr_opts": "--seed 0",
            "ecppack_opts": "--compress --freq 38.8",
        }
        return super().toolchain_prepare(fragment, name, **overrides, **kwargs)
