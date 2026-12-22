from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out, flipped
from amaranth_soc import csr, wishbone
from amaranth_soc.wishbone.sram import WishboneSRAM

from hicart.n64 import cart
from hicart.n64.pi import PISeqBridge
from hicart.controller import flash, ft245
from hicart.host.isviewer import ISViewer
from hicart.soc import csr_ext, seqbus
from hicart.soc.wishbone import WindowMapper


class HostSubsystem(wiring.Component):

    def __init__(self, *, crossing, has_log, clk_freq):
        self.crossing = crossing
        self.has_log = has_log
        self.clk_freq = clk_freq

        # With a way out for the log, libdragon's log goes out through
        # ISViewer and the FT245; without one, neither is built, and
        # there's no ft245 to connect (NOTES, "the platforms, per board,
        # and what a board can lack").
        members = {
            "cart_pi": Out(cart.PISignature()),
            "flash": Out(flash.FlashSignature()),
        }
        if has_log:
            members["ft245"] = Out(ft245.FT245Signature())
        members["access"] = Out(1)

        super().__init__(members)

    def elaborate(self, platform):
        m = Module()

        # MCU Mailbox

        csr_decoder = csr.Decoder(addr_width=8, data_width=8)
        csr_decoder.add(self.crossing.mailbox.host_bus, name="mailbox")

        csr_bridge = csr_ext.WishboneCSRBridge(csr_decoder.bus, data_width=16, byteorder="big")

        m.submodules.csr_decoder = csr_decoder
        m.submodules.csr_bridge = csr_bridge

        # Flash

        flash_ctrl = flash.WishboneFlashController(data_width=16, byteorder="big")
        mapper = WindowMapper(flash_ctrl.wb, addr_width=22, base_addr=0x800000, name="flash")
        fetcher = seqbus.PrefetchingWishboneBridge(mapper.bus)

        m.submodules.flash_ctrl = flash_ctrl
        m.submodules.mapper = mapper
        m.submodules.fetcher = fetcher

        wiring.connect(m, flash_ctrl.bus, flipped(self.flash))

        # Seqbus-Wishbone Bridge and Decoder

        wb_decoder = wishbone.Decoder(addr_width=19, data_width=16, granularity=8)

        wb_decoder.add(csr_bridge.wb_bus, addr=0x00000)
        wb_decoder.add(self.crossing.sd_buffer.wb_bus, addr=0xF0000)

        wb_bridge = seqbus.WishboneBridge(wb_decoder.bus)

        m.submodules.wb_decoder = wb_decoder
        m.submodules.wb_bridge = wb_bridge

        # ISViewer: libdragon's log, out over the FT245 (NOTES, "ISViewer")

        if self.has_log:
            isviewer = ISViewer()
            isviewer_bridge = seqbus.WishboneBridge(isviewer.wb_bus)
            ft245_ctrl = ft245.FT245Controller(clk_freq=self.clk_freq)

            m.submodules.isviewer = isviewer
            m.submodules.isviewer_bridge = isviewer_bridge
            m.submodules.ft245_ctrl = ft245_ctrl

            wiring.connect(m, isviewer.stream, ft245_ctrl.tx)
            wiring.connect(m, ft245_ctrl.bus, flipped(self.ft245))

        # PI-SeqBus Bridge and Decoder

        seq_decoder = seqbus.Decoder(addr_width=31, data_width=16, granularity=8)
        seq_bridge = PISeqBridge(clk_freq=self.clk_freq)

        seq_decoder.add(fetcher.seq, addr=0x10000000)
        seq_decoder.add(wb_bridge.seq, addr=0x1FF00000)
        if self.has_log:
            seq_decoder.add(isviewer_bridge.seq, addr=0x13FF0000)

        m.submodules.seq_decoder = seq_decoder
        m.submodules.seq_bridge = seq_bridge

        wiring.connect(m, seq_bridge.pi, flipped(self.cart_pi))
        wiring.connect(m, seq_bridge.seq, seq_decoder.bus)

        m.d.comb += self.access.eq(seq_bridge.seq.cyc)

        return m
