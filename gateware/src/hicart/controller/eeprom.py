from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out


__all__ = ["CommandSignature", "NullEEPROM"]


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


class NullEEPROM(wiring.Component):
    """For boards with no EEPROM: every command is answered at once, with
    nack, the same answer as a board whose chip is missing."""

    command: In(CommandSignature())

    def elaborate(self, platform):
        m = Module()

        m.d.sync += self.command.done.eq(self.command.start)
        m.d.comb += self.command.nack.eq(1)

        return m
