import ipaddress
import unittest

if __package__:
    from .lan_route_check import check
else:
    from lan_route_check import check


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.record = {"Boundary": {"Project": "lab", "Owner": {"Name": "incusbr-1001"},
                                   "Uplinks": [{"Name": "s25s6host"}],
                                   "Gateway4": "10.180.130.1/21", "Gateway6": "fd42::1/64",
                                   "Protected": ["10.249.1.0/24", "2606:4700:4700::/64"]}}

    def probe(self, guest="10.180.132.102", target="172.66.147.243", dev="eth0", **changes):
        def lookup(argv):
            self.assertEqual(argv[-5:], [target, "from", guest, "iif", "incusbr-1001"])
            return [{"dst": target, "from": guest, "dev": dev, "iif": "incusbr-1001", **changes}]
        return check(self.record, "lab", ipaddress.ip_address(guest),
                     ipaddress.ip_address(target), lookup)

    def test_dedicated_exit(self):
        self.assertEqual(self.probe(), ("s25s6host", "eth0"))
        self.record["Boundary"]["Uplinks"][0]["Name"] = "eth0"
        self.assertEqual(self.probe(), ("eth0", "eth0"))
        self.assertEqual(self.probe("fd42::2", "2001:4860:4860::8888"), ("eth0", "eth0"))

    def test_unverified_routes(self):
        for kwargs in [{"guest": "10.180.130.1"}, {"guest": "10.249.1.3"},
                       {"guest": "fd42::2", "target": "2606:4700:4700::1111"},
                       {"iif": "other"}, {"type": "local"}, {"dev": ""},
                       {"target": "10.249.1.3"}, {"from": "10.180.130.1"}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.probe(**kwargs)


if __name__ == "__main__":
    unittest.main()
