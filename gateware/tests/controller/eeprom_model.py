class EepromModel:
    """A 24C02 on the wire, for test benches: it decodes START and STOP,
    answers to its chip address, keeps 256 bytes, and reads and writes
    them a byte at a time, as the real chip does.

    It can play absent (never answers) or busy (refuses its address, as
    while storing a byte).
    """

    def __init__(self, *, chip=0x50, present=True, busy=False):
        self.chip = chip
        self.present = present
        self.busy = busy
        self.memory = [0xFF] * 256
        self.pointer = 0

        self.scl = 1
        self.sda = 1
        self.drive_low = False
        self._idle()

    def _idle(self):
        self.state = "idle"     # idle, receive, send
        self.phase = "data"     # data, ack
        self.drive_low = False

    def _start(self):
        self.state = "receive"
        self.phase = "data"
        self.byte = 0
        self.count = 0
        self.index = 0          # which byte of the conversation
        self.reading = False
        self.drive_low = False

    def _received(self):
        """A whole byte came in: answer it, or not."""
        byte, index = self.byte, self.index
        self.index += 1

        if index == 0:
            if not self.present or self.busy or byte >> 1 != self.chip:
                return False
            self.reading = bool(byte & 1)
            return True
        if index == 1:
            self.pointer = byte
            return True
        self.memory[self.pointer] = byte
        self.pointer = (self.pointer + 1) & 0xFF
        return True

    def _send_bit(self):
        bit = (self.memory[self.pointer] >> (7 - self.count)) & 1
        self.drive_low = not bit

    def step(self, scl, sda):
        """Called once a cycle, with the lines as they are (the model's own
        pull included). Returns whether the model pulls SDA low."""
        rose, fell = scl and not self.scl, self.scl and not scl

        if scl and self.scl and self.sda and not sda:
            self._start()
        elif scl and self.scl and not self.sda and sda:
            self._idle()

        elif rose:
            if self.state == "receive" and self.phase == "data":
                self.byte = (self.byte << 1) | sda
                self.count += 1
            elif self.state == "send" and self.phase == "ack":
                self.answered = not sda

        elif fell:
            if self.state == "receive":
                if self.phase == "data" and self.count == 8:
                    if self._received():
                        self.phase = "ack"
                        self.drive_low = True
                    else:
                        self._idle()
                elif self.phase == "ack":
                    self.drive_low = False
                    if self.reading:
                        self.state, self.phase, self.count = "send", "data", 0
                        self._send_bit()
                    else:
                        self.phase, self.byte, self.count = "data", 0, 0

            elif self.state == "send":
                if self.phase == "data":
                    self.count += 1
                    if self.count < 8:
                        self._send_bit()
                    else:
                        self.drive_low = False
                        self.phase = "ack"
                elif self.phase == "ack":
                    self.pointer = (self.pointer + 1) & 0xFF
                    if self.answered:
                        self.phase, self.count = "data", 0
                        self._send_bit()
                    else:
                        self._idle()

        self.scl, self.sda = scl, sda
        return self.drive_low


async def attach(ctx, bus, model):
    """Runs the model on the bus, a step every cycle: the lines are high
    unless someone pulls them low."""
    drive_low = False
    while True:
        scl = 0 if ctx.get(bus.scl.oe) else 1
        sda = 0 if (ctx.get(bus.sda.oe) or drive_low) else 1
        ctx.set(bus.scl.i, scl)
        ctx.set(bus.sda.i, sda)
        drive_low = model.step(scl, sda)
        await ctx.tick()
