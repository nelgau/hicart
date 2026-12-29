from amaranth import *
from amaranth.lib import cdc, wiring

from hicart import debug
from hicart.host.subsystem import HostSubsystem
from hicart.sys.crossing import Crossing
from hicart.sys.subsystem import SysSubsystem


class Top(Elaboratable):

    def elaborate(self, platform):
        m = Module()

        # Platform

        cdg  = platform.clock_domain_generator()
        # Its synchronizers run in the PI controller's clock.
        cart_pi_phy = DomainRenamer("host")(platform.cart_pi_phy())
        cart_si_phy = platform.cart_si_phy()
        # Its synchronizers run in the CIC's clock.
        cart_cic_phy = DomainRenamer("sys")(platform.cart_cic_phy())
        cart_ctl_phy = platform.cart_ctl_phy()
        # Its clock is the host's, inverted.
        flash_phy = DomainRenamer({"sync": "host", "sync_neg": "host_neg"})(
            platform.flash_phy())
        # Its card-detect synchronizer runs in the controller's clock.
        sd_phy = DomainRenamer("sys")(platform.sd_phy())

        m.submodules.cdg = cdg
        m.submodules.cart_pi_phy = cart_pi_phy
        m.submodules.cart_si_phy = cart_si_phy
        m.submodules.cart_cic_phy = cart_cic_phy
        m.submodules.cart_ctl_phy = cart_ctl_phy
        m.submodules.flash_phy = flash_phy
        m.submodules.sd_phy = sd_phy

        has_log = platform.ft245_phy is not None

        if has_log:
            # Its synchronizers run in the controller's clock.
            ft245_phy = DomainRenamer("host")(platform.ft245_phy())
            m.submodules.ft245_phy = ft245_phy

        has_eeprom = platform.eeprom_phy is not None

        if has_eeprom:
            # Its synchronizers run in the controller's clock.
            eeprom_phy = DomainRenamer("sys")(platform.eeprom_phy())
            m.submodules.eeprom_phy = eeprom_phy

        # Subsystems

        crossing = Crossing(host_domain="host", sys_domain="sys")

        host_subsystem = HostSubsystem(crossing=crossing, has_log=has_log,
                                       clk_freq=cdg.HOST_FREQ)
        sys_subsystem = SysSubsystem(crossing=crossing, has_eeprom=has_eeprom,
                                     clk_freq=cdg.SYS_FREQ)

        host_subsystem = DomainRenamer("host")(host_subsystem)
        # Only sync is renamed: the sys subsystem's entropy also runs in
        # osc, the domain generator's, which keeps its name.
        sys_subsystem = DomainRenamer("sys")(sys_subsystem)

        m.submodules.crossing = crossing
        m.submodules.host_subsystem = host_subsystem
        m.submodules.sys_subsystem = sys_subsystem

        # Connections

        wiring.connect(m, host_subsystem.cart_pi, cart_pi_phy.bus)
        wiring.connect(m, host_subsystem.flash, flash_phy.bus)

        wiring.connect(m, sys_subsystem.cart_cic, cart_cic_phy.bus)
        wiring.connect(m, sys_subsystem.sd_bus, sd_phy.bus)

        # The console's /RESET, raw from its PHY, synchronized here for the
        # one clock that uses it (NOTES, "the edge, PHYs and controllers").
        m.submodules.console_reset = cdc.FFSynchronizer(
            cart_ctl_phy.bus.reset, sys_subsystem.console_reset, o_domain="sys")

        if has_log:
            wiring.connect(m, host_subsystem.ft245, ft245_phy.bus)

        if has_eeprom:
            wiring.connect(m, sys_subsystem.eeprom_bus, eeprom_phy.bus)

        # Debug

        m.submodules.debug_io = platform.debug_io()

        m.d.comb += [
            debug.leds[0].eq( host_subsystem.access      ),

            debug.probes[0].eq( sd_phy.bus.clk            ),
            debug.probes[1].eq( sd_phy.bus.cmd.i          ),
            debug.probes[2].eq( sd_phy.bus.cmd.o          ),
            debug.probes[3].eq( sd_phy.bus.cmd.oe         ),
            debug.probes[4].eq( sd_phy.bus.dat.i[0]       ),
            debug.probes[5].eq( sd_phy.bus.dat.i[1]       ),
            debug.probes[6].eq( sd_phy.bus.dat.i[2]       ),
            debug.probes[7].eq( sd_phy.bus.dat.i[3]       ),
        ]

        return m
