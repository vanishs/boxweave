import contextlib
import io
import unittest
from unittest.mock import Mock

if __package__:
    from .lan_boot_observer import observe, summary
else:
    from lan_boot_observer import observe, summary


class BootWitness(unittest.TestCase):
    def test_window_edges_and_gaps(self):
        for controls in ([], [2, 3], [1, 3], [1, 2]):
            self.assertEqual(summary(0, 4, controls, 0, 1)[1], 2)
        self.assertEqual(summary(0, 4, [1, 2, 3], 0, 1)[1], 0)
        self.assertEqual(summary(0, 4, [], 1, 1)[1], 1)

    def test_filter_duplicate_stale_and_forbidden(self):
        token = b"b" * 32
        sock = Mock()
        data = [b"a" * 32 + b"/forbidden/0", token + b"/control/1",
                token + b"/control/1", token + b"/forbidden/0"]
        sock.recvfrom.side_effect = [(d, None) for d in data] + [TimeoutError()] * 2
        with contextlib.redirect_stdout(io.StringIO()) as output:
            from unittest.mock import patch
            with patch(observe.__module__ + ".time.monotonic",
                       side_effect=[0, .1, .2, .21, .3, .4, 1, 1]):
                self.assertEqual(observe(sock, token, 1, .5), 1)
        self.assertEqual(output.getvalue().count('"kind": "received"'), 2)
        self.assertIn("FORBIDDEN_DELIVERY", output.getvalue())


if __name__ == "__main__":
    unittest.main()
