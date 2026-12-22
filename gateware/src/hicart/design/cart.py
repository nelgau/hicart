from amaranth import *
from amaranth.lib import wiring

from hicart import debug
from hicart.host.subsystem import HostSubsystem
from hicart.sys.crossing import Crossing
from hicart.sys.subsystem import SysSubsystem
from hicart.utils.cli import main_runner


class Top(Elaboratable):

    def elaborate(self, platform):
        m = Module()

        # Platform

        cdg  = platform.clock_domain_generator()
        cart_io = platform.cart_io()
        flash_io = platform.flash_io()
        card_io = platform.card_io()

        m.submodules.cdg = cdg
        m.submodules.cart_io = cart_io
        m.submodules.flash_io = flash_io
        m.submodules.card_io = card_io

        has_log = platform.ft245_io is not None

        if has_log:
            ft245_io = platform.ft245_io()
            m.submodules.ft245_io = ft245_io

        has_eeprom = platform.eeprom_io is not None

        if has_eeprom:
            # Its synchronizers run in the controller's clock.
            eeprom_io = DomainRenamer("cic")(platform.eeprom_io())
            m.submodules.eeprom_io = eeprom_io

        # Subsystems

        crossing = Crossing(host_domain="sync", sys_domain="cic")

        host_subsystem = HostSubsystem(crossing=crossing, has_log=has_log)
        sys_subsystem = SysSubsystem(crossing=crossing, has_eeprom=has_eeprom)

        host_subsystem = DomainRenamer("sync")(host_subsystem)
        sys_subsystem = DomainRenamer("cic")(sys_subsystem)

        m.submodules.crossing = crossing
        m.submodules.host_subsystem = host_subsystem
        m.submodules.sys_subsystem = sys_subsystem

        # Connections

        wiring.connect(m, host_subsystem.cart_pi, cart_io.pi)
        wiring.connect(m, host_subsystem.flash, flash_io.bus)

        wiring.connect(m, sys_subsystem.cart_cic, cart_io.cic)
        wiring.connect(m, sys_subsystem.cart_ctl, cart_io.ctl)
        wiring.connect(m, sys_subsystem.sd_bus, card_io.bus)

        if has_log:
            wiring.connect(m, host_subsystem.ft245, ft245_io.bus)

        if has_eeprom:
            wiring.connect(m, sys_subsystem.eeprom_bus, eeprom_io.bus)

        # Debug

        m.submodules.debug_io = platform.debug_io()

        m.d.comb += [
            debug.leds[0].eq( host_subsystem.access      ),

            debug.probes[0].eq( card_io.bus.clk            ),
            debug.probes[1].eq( card_io.bus.cmd.i          ),
            debug.probes[2].eq( card_io.bus.cmd.o          ),
            debug.probes[3].eq( card_io.bus.cmd.oe         ),
            debug.probes[4].eq( card_io.bus.dat.i[0]       ),
            debug.probes[5].eq( card_io.bus.dat.i[1]       ),
            debug.probes[6].eq( card_io.bus.dat.i[2]       ),
            debug.probes[7].eq( card_io.bus.dat.i[3]       ),
        ]

        return m

if __name__ == "__main__":
    main_runner(Top())
