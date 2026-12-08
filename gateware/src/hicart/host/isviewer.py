from amaranth import *
from amaranth.lib import stream, wiring
from amaranth.lib.memory import Memory, MemoryData
from amaranth.lib.wiring import In, Out
from amaranth_soc import csr, wishbone
from amaranth_soc.memory import MemoryMap

from hicart.soc import csr_ext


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
        0x014  LENGTH   write, 32 bits: sends the message
        0x020  BUFFER   write: 512 bytes

    The registers are CSRs, as in the mailbox, so a 32-bit register takes
    effect when its last byte is written: LENGTH sends once, with the whole
    length. They and the buffer are listed in the memory map.
    """

    BUFFER_SIZE = 512
    BUFFER_ADDR = 0x020             # in bytes; below it, the registers

    class Value(csr.Register, access="rw"):
        def __init__(self, shape):
            super().__init__({
                "value": csr.Field(csr.action.RW, shape)
            })

    class Count(csr.Register, access="r"):
        def __init__(self, shape):
            super().__init__({
                "count": csr.Field(csr.action.R, shape),
                "_0":    csr.Field(csr.action.R, unsigned(32 - shape.width))
            })

    class Send(csr.Register, access="w"):
        def __init__(self, shape):
            super().__init__({
                "length": csr.Field(csr.action.W, shape)
            })

    def __init__(self):
        # The registers, at libdragon's offsets.

        regs = csr.Builder(addr_width=5, data_width=8)

        self._magic_reg   = regs.add("magic",   self.Value(unsigned(32)), offset=0x00)
        self._dropped_reg = regs.add("dropped", self.Count(unsigned(16)), offset=0x04)
        self._length_reg  = regs.add("length",  self.Send(unsigned(32)),  offset=0x14)

        self._csr_bridge = csr_ext.Bridge(regs.as_memory_map(), byteorder="big")
        self._wb_csr_bridge = csr_ext.WishboneCSRBridge(self._csr_bridge.bus, data_width=16,
                                                        byteorder="big")

        # The buffer: two banks of BUFFER_SIZE bytes, in 16-bit words. A word
        # holds two bytes as the console wrote them: the earlier in bits 15-8.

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
        self.wb_bus.memory_map.add_window(self._wb_csr_bridge.wb_bus.memory_map, addr=0x000)
        self.wb_bus.memory_map.add_resource(self._mem, name=("buffer",),
                                            size=self.BUFFER_SIZE, addr=self.BUFFER_ADDR)
        self.wb_bus.memory_map.freeze()

    def elaborate(self, platform):
        m = Module()

        m.submodules.csr_bridge    = self._csr_bridge
        m.submodules.wb_csr_bridge = self._wb_csr_bridge
        m.submodules.mem           = self._mem

        bus     = self.wb_bus
        csr_bus = self._wb_csr_bridge.wb_bus

        # Below BUFFER_ADDR, the registers; above, the buffer. (By hand: the
        # buffer's window starts at 0x20, not at a multiple of its size, so
        # it can't be a window on amaranth-soc's decoder, which matches each
        # by one address pattern.)

        to_registers = Signal()
        m.d.comb += to_registers.eq(bus.adr < (self.BUFFER_ADDR >> 1))

        m.d.comb += [
            csr_bus.adr  .eq(bus.adr),
            csr_bus.dat_w.eq(bus.dat_w),
            csr_bus.sel  .eq(bus.sel),
            csr_bus.we   .eq(bus.we),
            csr_bus.cyc  .eq(bus.cyc & to_registers),
            csr_bus.stb  .eq(bus.stb & to_registers),
        ]

        buffer_ack = Signal()

        with m.If(to_registers):
            m.d.comb += [
                bus.dat_r.eq(csr_bus.dat_r),
                bus.ack  .eq(csr_bus.ack),
            ]
        with m.Else():
            m.d.comb += bus.ack.eq(buffer_ack)

        # The buffer's side: one acknowledgement per access. The PI bridge
        # holds stb until it sees ack and drops it before its next access, so
        # `start` is the one cycle where each write takes effect.

        busy  = Signal()
        start = Signal()
        m.d.comb += start.eq(bus.cyc & bus.stb & ~to_registers & ~busy)

        m.d.sync += buffer_ack.eq(0)
        with m.If(start):
            m.d.sync += [buffer_ack.eq(1), busy.eq(1)]
        with m.Elif(~(bus.cyc & bus.stb)):
            m.d.sync += busy.eq(0)

        fill_bank   = Signal()          # the bank the console writes into
        buffer_word = Signal(range(self.BUFFER_SIZE // 2))
        m.d.comb += buffer_word.eq(bus.adr - (self.BUFFER_ADDR >> 1))

        fill_port = self._mem.write_port(granularity=8)
        m.d.comb += [
            fill_port.addr.eq(Cat(buffer_word, fill_bank)),
            fill_port.data.eq(bus.dat_w),
        ]
        with m.If(start & bus.we):
            m.d.comb += fill_port.en.eq(bus.sel)

        # LENGTH: send the bank, unless the other is still going out.

        drain_bank = Signal()           # the bank going out on the stream
        send       = Signal()           # a message is committed: start sending
        sending    = Signal()           # the drain is busy with a message
        length     = Signal(range(self.BUFFER_SIZE + 1))
        dropped    = Signal(16)

        m.d.comb += self._dropped_reg.f.count.r_data.eq(dropped)

        new_length = self._length_reg.f.length.w_data
        with m.If(self._length_reg.f.length.w_stb):
            with m.If(sending | send):
                with m.If(dropped != 0xFFFF):
                    m.d.sync += dropped.eq(dropped + 1)
            with m.Elif(new_length != 0):
                m.d.sync += [
                    drain_bank.eq(fill_bank),
                    fill_bank.eq(~fill_bank),
                    length.eq(Mux(new_length > self.BUFFER_SIZE, self.BUFFER_SIZE, new_length)),
                    send.eq(1),
                ]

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
