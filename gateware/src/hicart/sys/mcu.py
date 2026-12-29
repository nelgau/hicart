from amaranth import *

from hicart.soc.cpu_block import CpuBlock, CpuBlockConfig


__all__ = ["MCU"]


class MCU(Elaboratable):
    """The sys subsystem's processor, and the one place its address map
    is decided: every peripheral is handed in by name, and the MCU says
    where it sits."""

    # The CSR windows, by name.
    CSR_MAP = {
        "mailbox":   0xC000_0000,
        "sd":        0xC000_0100,
        "sd_writer": 0xC000_0200,
        "console":   0xC000_0300,
        "cic":       0xC000_0400,
        "eeprom":    0xC000_0500,
        "entropy":   0xC000_0600,
    }

    def __init__(self, *, csr_buses):
        config = CpuBlockConfig(rom_size=0x1000, ram_size=0x1000)
        for name, addr in self.CSR_MAP.items():
            config.add_csr(csr_buses[name], name=name, addr=addr)

        self.cpu = CpuBlock(config)

    def elaborate(self, platform):
        with open("../firmware/mcu/build/mcu.bin", "rb") as f:
            self.cpu.firmware = f.read()

        return self.cpu
