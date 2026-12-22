from amaranth import *
from amaranth.lib import wiring, stream
from amaranth.lib.cdc import FFSynchronizer
from amaranth.lib.fifo import SyncFIFO
from amaranth.lib.wiring import In, Out

from hicart.utils.misc import cycles


class FT245Signature(wiring.Signature):
    def __init__(self):
        super().__init__({
            "d":        Out(wiring.Signature({
                "i":    In(8),
                "o":    Out(8),
                "oe":   Out(1),
            })),
            "rxf":      In(1),
            "txe":      In(1),
            "rd":       Out(1),
            "wr":       Out(1),
            "siwu":     Out(1),
            # Only used in synchronous mode.
            "clkout":   In(1),
            "oe":       Out(1),
        })


class SimFT245PHY(wiring.Component):
    """FT245PHY for simulation: the same synchronizers on the data and the
    two flags, with the chip's side as plain signals instead of pins."""

    bus: In(FT245Signature())
    port: Out(FT245Signature())

    def elaborate(self, platform):
        m = Module()

        m.submodules += [
            FFSynchronizer(self.port.d.i, self.bus.d.i, init=0),
            FFSynchronizer(self.port.rxf, self.bus.rxf, init=1),
            FFSynchronizer(self.port.txe, self.bus.txe, init=1),
        ]

        m.d.comb += [
            self.port.d.o   .eq(self.bus.d.o),
            self.port.d.oe  .eq(self.bus.d.oe),
            self.port.rd    .eq(self.bus.rd),
            self.port.wr    .eq(self.bus.wr),
        ]

        return m


class FT245Controller(wiring.Component):
    """The FT2232H's channel A as an FT245 asynchronous FIFO: bytes in from
    the host on rx, out to it from tx.

    Its timings are worked out from the datasheet's (FT2232H datasheet,
    version 2.6, section 4.5, table 4.2, "Asynchronous FIFO Timings"),
    named below by their numbers there, and from its PHY's delay: what
    the chip does reaches us SYNC_STAGES cycles later.
    """

    bus: Out(FT245Signature())
    tx: In(stream.Signature(8))
    rx: Out(stream.Signature(8))

    # FT245PHY's synchronizers, on the data and the two flags.
    SYNC_STAGES = 2

    T1_RD_INACTIVE_TO_RXF_MAX   = 14e-9     # t1, RD# inactive to RXF#
    T3_RD_TO_DATA_MAX           = 14e-9     # t3, RD# to DATA
    T4_RD_PULSE_MIN             = 30e-9     # t4, RD# active pulse width
    T6_WR_TO_TXE_MAX            = 14e-9     # t6, WR# active to TXE# inactive
    T8_DATA_SETUP_MIN           = 5e-9      # t8, DATA to WR# active setup time
    T9_DATA_HOLD_MIN            = 5e-9      # t9, DATA hold time after WR# inactive
    T10_WR_PULSE_MIN            = 30e-9     # t10, WR# active pulse width

    def __init__(self, *, clk_freq):
        super().__init__()

        sync = self.SYNC_STAGES

        # RD# low long enough for the chip (t4), and for its data (t3) to
        # come through the synchronizers before we take it.
        self.rd_pulse = max(cycles(self.T4_RD_PULSE_MIN, clk_freq),
                            cycles(self.T3_RD_TO_DATA_MAX, clk_freq) + sync)
        # After RD# rises, RXF# isn't to be trusted until its rise (t1) has
        # come through the synchronizers.
        self.rd_wait = cycles(self.T1_RD_INACTIVE_TO_RXF_MAX, clk_freq) + sync
        # The data on the bus before WR# falls (t8).
        self.wr_setup = cycles(self.T8_DATA_SETUP_MIN, clk_freq)
        # WR# low long enough for the chip (t10), and for TXE#'s rise (t6)
        # to come through the synchronizers before we look at it again.
        self.wr_pulse = max(cycles(self.T10_WR_PULSE_MIN, clk_freq),
                            cycles(self.T6_WR_TO_TXE_MAX, clk_freq) + sync)
        # The data still on the bus after WR# rises (t9).
        self.wr_hold = cycles(self.T9_DATA_HOLD_MIN, clk_freq)

        self._rx_fifo = SyncFIFO(width=8, depth=1)
        self._tx_fifo = SyncFIFO(width=8, depth=1)

    def elaborate(self, platform):
        m = Module()

        m.submodules.rx_fifo = self._rx_fifo
        m.submodules.tx_fifo = self._tx_fifo

        longest = max(self.rd_pulse, self.rd_wait, self.wr_setup,
                      self.wr_pulse, self.wr_hold)
        count = Signal(range(longest))
        rd = Signal(init=1)
        wr = Signal(init=1)

        m.d.sync += [
            self._rx_fifo.w_en.eq(0),
            self._tx_fifo.r_en.eq(0)
        ]

        with m.If(count > 0):
            m.d.sync += count.eq(count - 1)
        with m.Else():

            with m.FSM():

                with m.State("IDLE"):

                    m.d.sync += [
                        self.bus.d.oe           .eq(0),
                        rd                      .eq(1),
                        wr                      .eq(1),
                    ]

                    with m.If(self._rx_fifo.w_rdy & ~self.bus.rxf):

                        m.next = "READ"
                        m.d.sync += [
                            count               .eq(self.rd_pulse - 1),
                            rd                  .eq(0),
                        ]

                    with m.Elif(self._tx_fifo.r_rdy & ~self.bus.txe):

                        m.next = "WRITE"
                        m.d.sync += [
                            count               .eq(self.wr_setup - 1),
                            self._tx_fifo.r_en  .eq(1),
                            self.bus.d.o        .eq(self._tx_fifo.r_data),
                            self.bus.d.oe       .eq(1)
                        ]

                with m.State("READ"):

                    m.next = "IDLE"
                    m.d.sync += [
                        count                   .eq(self.rd_wait - 1),
                        self._rx_fifo.w_data    .eq(self.bus.d.i),
                        self._rx_fifo.w_en      .eq(1),
                        rd                      .eq(1),
                    ]

                with m.State("WRITE"):

                    m.next = "WRITE_HOLD"
                    m.d.sync += [
                        count                   .eq(self.wr_pulse - 1),
                        wr                      .eq(0),
                    ]

                with m.State("WRITE_HOLD"):

                    # WR# rises; the data stays until IDLE lets it go.
                    m.next = "IDLE"
                    m.d.sync += [
                        count                   .eq(self.wr_hold - 1),
                        wr                      .eq(1),
                    ]

        m.d.comb += [
            self.bus.rd             .eq(rd),
            self.bus.wr             .eq(wr),
        ]

        m.d.comb += [
            self.rx.payload         .eq(self._rx_fifo.r_data),
            self.rx.valid           .eq(self._rx_fifo.r_rdy),
            self._rx_fifo.r_en      .eq(self.rx.ready),
            self._tx_fifo.w_data    .eq(self.tx.payload),
            self._tx_fifo.w_en      .eq(self.tx.valid),
            self.tx.ready           .eq(self._tx_fifo.w_rdy),
        ]

        return m
