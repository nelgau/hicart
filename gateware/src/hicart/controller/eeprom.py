from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out

from hicart.controller import i2c


__all__ = ["CommandSignature", "NullEeprom", "I2CEeprom"]


class CommandSignature(wiring.Signature):
    """One command to an EEPROM: read or write a byte at an address.

    From the side that sends commands. The contract (NOTES, "the EEPROM,
    in three pieces"):

    1. ``start`` is a one-cycle pulse; ``write``, ``address`` and
       ``w_data`` are valid in that cycle, and the backend keeps its own
       copy.
    2. ``start`` is never pulsed again until ``done``.
    3. ``done`` is a one-cycle pulse, exactly once per ``start``.
    4. ``r_data`` and ``nack`` are valid in the ``done`` cycle.
    """

    def __init__(self):
        super().__init__({
            "start":    Out(1),
            "write":    Out(1),
            "address":  Out(8),
            "w_data":   Out(8),
            "r_data":   In(8),
            "done":     In(1),
            "nack":     In(1),
        })


class NullEeprom(wiring.Component):
    """For boards with no EEPROM: every command is answered at once, with
    nack, the same answer as a board whose chip is missing."""

    command: In(CommandSignature())

    def elaborate(self, platform):
        m = Module()

        m.d.sync += self.command.done.eq(self.command.start)
        m.d.comb += self.command.nack.eq(1)

        return m


class I2CEeprom(wiring.Component):
    """An I2C EEPROM, a 24C02 or alike, one byte per command (NOTES, "the
    I2C controller, designed").

    A read: START, the chip writing, the address, a repeated START, the
    chip reading, the byte (answered with no ack: that's all), STOP. A
    write: START, the chip writing, the address, the byte, STOP. Whatever
    goes unanswered ends it: STOP, then done, with nack.
    """

    command: In(CommandSignature())
    bus: Out(i2c.BusSignature())

    def __init__(self, *, clk_freq, bus_freq=100e3, chip=0x50):
        self.engine = i2c.Engine(clk_freq=clk_freq, bus_freq=bus_freq)
        self.chip = chip
        super().__init__()

    def elaborate(self, platform):
        m = Module()

        m.submodules.engine = engine = self.engine
        wiring.connect(m, wiring.flipped(self.bus), engine.bus)

        write   = Signal()
        address = Signal(8)
        w_data  = Signal(8)
        r_data  = Signal(8)
        nack    = Signal()

        m.d.comb += [
            self.command.r_data .eq( r_data ),
            self.command.nack   .eq( nack   ),
        ]

        # Asks the engine for one step, once, and says when it's done.
        issued = Signal()

        def step(op, data=0, ack=0):
            m.d.comb += [
                engine.steps.go     .eq( ~issued    ),
                engine.steps.op     .eq( op         ),
                engine.steps.w_data .eq( data       ),
                engine.steps.ack    .eq( ack        ),
            ]
            m.d.sync += issued.eq(1)
            with m.If(engine.steps.done):
                m.d.sync += issued.eq(0)
            return engine.steps.done

        chip_writing = C(self.chip << 1 | 0, 8)
        chip_reading = C(self.chip << 1 | 1, 8)

        with m.FSM():
            with m.State("IDLE"):
                with m.If(self.command.start):
                    m.d.sync += [
                        write   .eq( self.command.write     ),
                        address .eq( self.command.address   ),
                        w_data  .eq( self.command.w_data    ),
                        nack    .eq( 0                      ),
                    ]
                    m.next = "START"

            with m.State("START"):
                with m.If(step(i2c.Op.START)):
                    m.next = "CHIP_WRITING"

            with m.State("CHIP_WRITING"):
                with m.If(step(i2c.Op.WRITE, chip_writing)):
                    with m.If(engine.steps.acked):
                        m.next = "ADDRESS"
                    with m.Else():
                        m.next = "UNANSWERED"

            with m.State("ADDRESS"):
                with m.If(step(i2c.Op.WRITE, address)):
                    with m.If(~engine.steps.acked):
                        m.next = "UNANSWERED"
                    with m.Elif(write):
                        m.next = "DATA"
                    with m.Else():
                        m.next = "RESTART"

            with m.State("DATA"):
                with m.If(step(i2c.Op.WRITE, w_data)):
                    with m.If(engine.steps.acked):
                        m.next = "STOP"
                    with m.Else():
                        m.next = "UNANSWERED"

            with m.State("RESTART"):
                with m.If(step(i2c.Op.START)):
                    m.next = "CHIP_READING"

            with m.State("CHIP_READING"):
                with m.If(step(i2c.Op.WRITE, chip_reading)):
                    with m.If(engine.steps.acked):
                        m.next = "READ"
                    with m.Else():
                        m.next = "UNANSWERED"

            with m.State("READ"):
                # One byte, answered with no ack: that's all.
                with m.If(step(i2c.Op.READ, ack=0)):
                    m.d.sync += r_data.eq(engine.steps.r_data)
                    m.next = "STOP"

            with m.State("UNANSWERED"):
                m.d.sync += nack.eq(1)
                m.next = "STOP"

            with m.State("STOP"):
                with m.If(step(i2c.Op.STOP)):
                    m.next = "DONE"

            with m.State("DONE"):
                m.d.comb += self.command.done.eq(1)
                m.next = "IDLE"

        return m
