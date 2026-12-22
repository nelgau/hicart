import unittest

from amaranth import Module, Fragment

from hicart.host.subsystem import HostSubsystem
from hicart.sys.crossing import Crossing


class HostSubsystemLogTest(unittest.TestCase):

    def _build(self, has_log):
        crossing = Crossing(host_domain="sync", sys_domain="cic")
        host = HostSubsystem(crossing=crossing, has_log=has_log,
                             clk_freq=80e6)

        m = Module()
        m.submodules.crossing = crossing
        m.submodules.host = host
        Fragment.get(m, None)

        return host.signature.members

    def test_with_log(self):
        self.assertIn("ft245", self._build(has_log=True))

    def test_without_log(self):
        # No way out for the log: it still builds, with nothing to connect.
        self.assertNotIn("ft245", self._build(has_log=False))
