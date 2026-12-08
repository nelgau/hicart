from amaranth import *
from amaranth.lib import stream, wiring
from amaranth.lib.memory import Memory, MemoryData
from amaranth.lib.wiring import In, Out
from amaranth_soc import wishbone
from amaranth_soc.memory import MemoryMap


class ISViewer(wiring.Component):
    """libdragon's ISViewer, as emulators implement it: the console's log, out
    as a stream of bytes (to the FT245, on the cart).

    The console finds it by writing a value to MAGIC and reading it back. For
    each message, it writes up to 512 bytes into BUFFER from the start, as
    32-bit big-endian words, then the message's length to LENGTH: that write
    sends it. (libdragon, src/debug.c: isviewer_init and isviewer_write.)

    Two banks: the console fills one while the other goes out on `stream`. The
    PI bus can't make the console wait, so a message sent while the previous
    one is still going out is dropped, and counted in DROPPED. The stream
    drains faster than the console can fill a bank, so a drop means nothing
    is reading on the other end. (NOTES, "ISViewer".)

    The window, in bytes (at 0x13FF0000 on the console's side):

        0x000  MAGIC    read/write, 32 bits
        0x004  DROPPED  read: messages dropped, 16 bits, saturating
        0x014  LENGTH   write: the low half (at 0x016, written last) sends
        0x020  BUFFER   write: 512 bytes
    """

    BUFFER_SIZE = 512

    # In 16-bit words, as the bus addresses them.
    MAGIC_HI    = 0x000 >> 1
    MAGIC_LO    = 0x002 >> 1
    DROPPED_HI  = 0x004 >> 1
    DROPPED_LO  = 0x006 >> 1
    LENGTH_LO   = 0x016 >> 1
    BUFFER      = 0x020 >> 1

    def __init__(self):
        # Two banks of BUFFER_SIZE bytes, in 16-bit words. A word holds two
        # bytes as the console wrote them: the earlier byte in bits 15-8.
        self._mem_data = MemoryData(depth=2 * self.BUFFER_SIZE // 2,
                                    shape=unsigned(16), init=())
        self._mem = Memory(self._mem_data)

        super().__init__({
            # 0x000-0x3FF: 10 address bits in bytes, 9 in 16-bit words.
            "wb_bus": In(wishbone.Signature(addr_width=9, data_width=16, granularity=8)),
            # Each message's bytes, in the order the console wrote them.
            "stream": Out(stream.Signature(8)),
        })
        self.wb_bus.memory_map = MemoryMap(addr_width=10, data_width=8)
        self.wb_bus.memory_map.add_resource(self._mem, name=("buffer",),
                                            size=self.BUFFER_SIZE, addr=self.BUFFER << 1)
        self.wb_bus.memory_map.freeze()

    def elaborate(self, platform):
        m = Module()
        m.submodules.mem = self._mem

        bus = self.wb_bus

        magic   = Signal(32)
        dropped = Signal(16)

        fill_bank  = Signal()           # the bank the console writes into
        drain_bank = Signal()           # the bank going out on the stream
        send       = Signal()           # a message is committed: start sending
        sending    = Signal()           # the drain is busy with a message
        length     = Signal(range(self.BUFFER_SIZE + 1))

        # One acknowledgement per access. The PI bridge holds stb until it
        # sees ack and drops it before its next access, so `start` is the
        # one cycle where each access takes effect.

        busy  = Signal()
        start = Signal()
        m.d.comb += start.eq(bus.cyc & bus.stb & ~busy)

        m.d.sync += bus.ack.eq(0)
        with m.If(start):
            m.d.sync += [bus.ack.eq(1), busy.eq(1)]
        with m.Elif(~(bus.cyc & bus.stb)):
            m.d.sync += busy.eq(0)

        in_buffer   = (bus.adr >= self.BUFFER) & (bus.adr < self.BUFFER + self.BUFFER_SIZE // 2)
        buffer_word = Signal(range(self.BUFFER_SIZE // 2))
        m.d.comb += buffer_word.eq(bus.adr - self.BUFFER)

        # Reads: the registers, as the console wrote them (no lanes to swap:
        # the bus carries the console's 16 bits as they are).

        with m.Switch(bus.adr):
            with m.Case(self.MAGIC_HI):
                m.d.comb += bus.dat_r.eq(magic[16:32])
            with m.Case(self.MAGIC_LO):
                m.d.comb += bus.dat_r.eq(magic[0:16])
            with m.Case(self.DROPPED_LO):
                m.d.comb += bus.dat_r.eq(dropped)

        # Writes: MAGIC, LENGTH, and the buffer.

        with m.If(start & bus.we):
            with m.Switch(bus.adr):
                with m.Case(self.MAGIC_HI):
                    m.d.sync += magic[16:32].eq(bus.dat_w)
                with m.Case(self.MAGIC_LO):
                    m.d.sync += magic[0:16].eq(bus.dat_w)
                with m.Case(self.LENGTH_LO):
                    with m.If(sending | send):
                        with m.If(dropped != 0xFFFF):
                            m.d.sync += dropped.eq(dropped + 1)
                    with m.Elif(bus.dat_w != 0):
                        m.d.sync += [
                            drain_bank.eq(fill_bank),
                            fill_bank.eq(~fill_bank),
                            length.eq(Mux(bus.dat_w > self.BUFFER_SIZE,
                                          self.BUFFER_SIZE, bus.dat_w)),
                            send.eq(1),
                        ]

        fill_port = self._mem.write_port(granularity=8)
        m.d.comb += [
            fill_port.addr.eq(Cat(buffer_word, fill_bank)),
            fill_port.data.eq(bus.dat_w),
        ]
        with m.If(start & bus.we & in_buffer):
            m.d.comb += fill_port.en.eq(bus.sel)

        # The drain: each word out as two bytes, the earlier (bits 15-8)
        # first, until `length` bytes have gone.

        drain_port = self._mem.read_port()
        drain_word = Signal(range(self.BUFFER_SIZE // 2))
        remaining  = Signal(range(self.BUFFER_SIZE + 1))
        m.d.comb += drain_port.addr.eq(Cat(drain_word, drain_bank))

        with m.FSM():
            with m.State("IDLE"):
                with m.If(send):
                    m.d.sync += [
                        send.eq(0),
                        sending.eq(1),
                        drain_word.eq(0),
                        remaining.eq(length),
                    ]
                    m.next = "FETCH"

            with m.State("FETCH"):
                # The word at drain_word is read out on the next cycle.
                m.next = "HIGH"

            with m.State("HIGH"):
                m.d.comb += [
                    self.stream.payload.eq(drain_port.data[8:16]),
                    self.stream.valid.eq(1),
                ]
                with m.If(self.stream.ready):
                    m.d.sync += remaining.eq(remaining - 1)
                    with m.If(remaining == 1):
                        m.d.sync += sending.eq(0)
                        m.next = "IDLE"
                    with m.Else():
                        m.next = "LOW"

            with m.State("LOW"):
                m.d.comb += [
                    self.stream.payload.eq(drain_port.data[0:8]),
                    self.stream.valid.eq(1),
                ]
                with m.If(self.stream.ready):
                    m.d.sync += [
                        remaining.eq(remaining - 1),
                        drain_word.eq(drain_word + 1),
                    ]
                    with m.If(remaining == 1):
                        m.d.sync += sending.eq(0)
                        m.next = "IDLE"
                    with m.Else():
                        m.next = "FETCH"

        return m
