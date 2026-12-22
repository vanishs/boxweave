import json
import unittest
from unittest.mock import patch

import install_core


class LANExitTest(unittest.TestCase):
    def resolve(self, v4, v6):
        with patch.object(install_core.subprocess, "check_output",
                          side_effect=[json.dumps(v4), json.dumps(v6)]):
            return install_core.reviewed_default_uplink()

    def test_one_exit(self):
        route = {"dst": "default", "dev": "ens3", "flags": []}
        for families in (([route], []), ([], [route]), ([route], [route])):
            self.assertEqual(self.resolve(*families), "ens3")

    def test_ambiguous_or_unobserved(self):
        a = {"dst": "default", "dev": "ens3"}
        b = dict(a, dev="ens4")
        for families in (([], []), ([a], [b]), ([a, b], []),
                         ([dict(a, nexthops=[b])], []), ([dict(a, flags=["linkdown"])], []),
                         ([dict(a, type="blackhole")], []), ([{}], []), (None, [])):
            with self.subTest(families=families), self.assertRaises(install_core.InstallError):
                self.resolve(*families)
