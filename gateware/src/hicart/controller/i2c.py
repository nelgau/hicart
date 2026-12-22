from amaranth import *
from amaranth.lib import enum, wiring
from amaranth.lib.wiring import In, Out


__all__ = ["BusSignature", "Op", "EngineSignature", "Engine"]


class BusSignature(wiring.Signature):
    """The two I2C lines, open-drain: ``oe`` pulls a line low, and ``o``
    stays 0."""

    def __init__(self):
        line = wiring.Signature({
            "i":    In(1),
            "o":    Out(1),
            "oe":   Out(1),
        })
        super().__init__({
            "scl":  Out(line),
            "sda":  Out(line),
        })


class Op(enum.Enum, shape=2):
    START = 0   # a START, or a repeated START
    STOP  = 1
    WRITE = 2   # a byte out, then hear its ack
    READ  = 3   # a byte in, then answer it


class EngineSignature(wiring.Signature):
    """One step of a conversation, from the side that asks for it.

    The same contract as the EEPROM's commands: ``go`` is a one-cycle
    pulse, with ``op``, ``w_data`` and ``ack`` valid in that cycle; never
    again until ``done``, a one-cycle pulse, in which ``r_data`` (READ)
    and ``acked`` (WRITE) are valid.
    """

    def __init__(self):
        super().__init__({
            "go":       Out(1),
            "op":       Out(Op),
            "w_data":   Out(8),
            "ack":      Out(1),     # READ: answer with an ack (more to come), or not
            "r_data":   In(8),
            "acked":    In(1),      # WRITE: the target answered
            "done":     In(1),
        })


class Engine(wiring.Component):
    """The I2C steps, timed: START, STOP, and a byte either way. It knows
    nothing of EEPROMs (NOTES, "the I2C controller, designed").

    Every bit, and START and STOP, takes four quarter-steps of the bus's
    period. At the start of each:

    =======  ======================  ==============  ==============
    quarter  a bit (WRITE or READ)   START           STOP
    =======  ======================  ==============  ==============
    0        set SDA (SCL is low)    let SDA go      pull SDA low
    1        let SCL go              let SCL go      let SCL go
    2        sample SDA              pull SDA low    let SDA go
    3        pull SCL low            pull SCL low    (left idle)
    =======  ======================  ==============  ==============

    A byte is nine bits: eight data bits, MSB first, then the ack.
    There's no clock stretching: the EEPROM never holds SCL low.

    It reads ``sda.i`` as given: bringing the pins into this clock is the
    edge's job, the I/O component's, which knows what the pins are.
    """

    steps: In(EngineSignature())
    bus: Out(BusSignature())

    def __init__(self, *, clk_freq, bus_freq):
        self.quarter = int(round(clk_freq / bus_freq / 4))
        assert self.quarter >= 4, "the bus is too fast for this clock"
        super().__init__()

    def elaborate(self, platform):
        m = Module()

        sda = self.bus.sda.i

        scl_low = Signal()
        sda_low = Signal()

        m.d.comb += [
            self.bus.scl.o  .eq( 0          ),
            self.bus.scl.oe .eq( scl_low    ),
            self.bus.sda.o  .eq( 0          ),
            self.bus.sda.oe .eq( sda_low    ),
        ]

        op      = Signal(Op)
        w_shift = Signal(8)
        r_shift = Signal(8)
        ack     = Signal()
        acked   = Signal()

        running = Signal()
        count   = Signal(range(self.quarter))
        quarter = Signal(2)
        bit     = Signal(range(10))     # which of the step's bits
        bits    = Signal(range(10))     # how many it has: 1, or 9 for a byte

        m.d.comb += [
            self.steps.r_data   .eq( r_shift    ),
            self.steps.acked    .eq( acked      ),
        ]

        with m.If(~running):
            with m.If(self.steps.go):
                m.d.sync += [
                    running .eq( 1                  ),
                    op      .eq( self.steps.op      ),
                    w_shift .eq( self.steps.w_data  ),
                    ack     .eq( self.steps.ack     ),
                    count   .eq( 0                  ),
                    quarter .eq( 0                  ),
                    bit     .eq( 0                  ),
                ]
                with m.If((self.steps.op == Op.WRITE) | (self.steps.op == Op.READ)):
                    m.d.sync += bits.eq(9)
                with m.Else():
                    m.d.sync += bits.eq(1)

        with m.Elif(count != 0):
            m.d.sync += count.eq(count - 1)

        with m.Elif((quarter == 0) & (bit == bits)):
            # The last quarter has passed: the step is done.
            m.d.sync += running.eq(0)
            m.d.comb += self.steps.done.eq(1)

        with m.Else():
            m.d.sync += [
                count   .eq( self.quarter - 1   ),
                quarter .eq( quarter + 1        ),
            ]
            with m.If(quarter == 3):
                m.d.sync += bit.eq(bit + 1)

            is_ack_bit = bit == 8

            with m.Switch(quarter):
                with m.Case(0):
                    with m.Switch(op):
                        with m.Case(Op.START):
                            m.d.sync += sda_low.eq(0)
                        with m.Case(Op.STOP):
                            m.d.sync += sda_low.eq(1)
                        with m.Case(Op.WRITE):
                            with m.If(is_ack_bit):
                                m.d.sync += sda_low.eq(0)
                            with m.Else():
                                m.d.sync += sda_low.eq(~w_shift[7])
                        with m.Case(Op.READ):
                            with m.If(is_ack_bit):
                                m.d.sync += sda_low.eq(ack)
                            with m.Else():
                                m.d.sync += sda_low.eq(0)

                with m.Case(1):
                    m.d.sync += scl_low.eq(0)

                with m.Case(2):
                    with m.Switch(op):
                        with m.Case(Op.START):
                            m.d.sync += sda_low.eq(1)
                        with m.Case(Op.STOP):
                            m.d.sync += sda_low.eq(0)
                        with m.Case(Op.WRITE):
                            with m.If(is_ack_bit):
                                m.d.sync += acked.eq(~sda)
                        with m.Case(Op.READ):
                            with m.If(~is_ack_bit):
                                m.d.sync += r_shift.eq(Cat(sda, r_shift[:7]))

                with m.Case(3):
                    with m.If(op != Op.STOP):
                        m.d.sync += scl_low.eq(1)
                    with m.If(op == Op.WRITE):
                        m.d.sync += w_shift.eq(w_shift << 1)

        return m
