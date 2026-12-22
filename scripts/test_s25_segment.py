"""No root or network required for the A3 topology checks."""
import ipaddress
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import s25_simwan6 as lab
else:
    import s25_simwan6 as lab


class SegmentTests(unittest.TestCase):
    def test_route_scope(self):
        guest = ipaddress.ip_network("10.17.0.0/21")
        commands = lab.ordinary_routes(guest, [{"dst": "default"}, {"dst": "10.0.0.0/8"}])
        self.assertEqual(len(commands), 3)
        self.assertEqual(commands[0][-3:], ["192.168.254.1/30", "dev", lab.HOST_IF])
        self.assertEqual(commands[1][1:4], ["-n", lab.NS, "-4"])
        self.assertEqual(commands[1][-3:], ["192.168.254.2/30", "dev", lab.PEER_IF])
        self.assertEqual(commands[2], ["ip", "-n", lab.NS, "-4", "route", "add",
                                       str(guest), "via", "192.168.254.1"])
        for dst in ["192.168.0.0/16", str(lab.LAN), "192.168.254.2"]:
            with self.assertRaises(RuntimeError):
                lab.ordinary_routes(guest, [{"dst": dst}])
        with self.assertRaises(RuntimeError):
            lab.ordinary_routes(lab.LAN, [])

    def test_collision_cleanup(self):
        for failed in ("namespace", "pair", "move"):
            with self.subTest(failed=failed), tempfile.TemporaryDirectory() as tmp:
                def simulate(*args):
                    if args[:2] == ("incus", "network"):
                        return "fd01::1/64" if args[-1] == "ipv6.address" else "10.17.0.1/21"
                    if args[:2] == ("ip", "-j"):
                        return "[]"
                    if args[0] == "openssl":
                        Path(tmp, "simwan6.key").touch()
                    if args[:3] == {"namespace": ("ip", "netns", "add"),
                                    "pair": ("ip", "link", "add"),
                                    "move": ("ip", "link", "set")}[failed]:
                        raise subprocess.CalledProcessError(1, args)
                    return ""

                with patch.dict(lab.os.environ, BW_S25_SIMWAN_LAB="1"), \
                        patch.object(lab.os, "geteuid", return_value=0), \
                        patch.object(lab, "run", side_effect=simulate), \
                        patch.object(subprocess, "run") as run:
                    run.return_value.returncode = 1
                    with self.assertRaises(subprocess.CalledProcessError):
                        lab.start(Path(tmp), "incusbr-1001", False, True)
                    deleted = [c.args[0][-1] for c in run.call_args_list if "del" in c.args[0]]
                    self.assertEqual(deleted, {"namespace": [], "pair": [lab.NS],
                                               "move": [lab.HOST_IF, lab.NS]}[failed])


if __name__ == "__main__":
    unittest.main()
