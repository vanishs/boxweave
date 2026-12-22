import contextlib
import hashlib
import json
from pathlib import Path
import tempfile
import io
import unittest
from unittest.mock import Mock

if __package__:
    from .lan_boot_check import check, check_positive, main, read_observer, verify_receiver
    from .lan_boot_observer import observe, summary
else:
    from lan_boot_check import check, check_positive, main, read_observer, verify_receiver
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

    def test_source_filter_never_hides_forbidden(self):
        token = b"a" * 32
        sock = Mock()
        sock.recvfrom.side_effect = [(token + b"/" + segment, ("192.0.2.1", 8080))
                                     for segment in (b"control/1", b"forbidden/2")]
        from unittest.mock import patch
        with contextlib.redirect_stdout(io.StringIO()) as output:
            with patch(observe.__module__ + ".time.monotonic", side_effect=[0, .1, .2, 1, 1]):
                self.assertEqual(observe(sock, token, 1, .5, control_source="192.0.2.2"), 1)
        self.assertIn('"controls": 0', output.getvalue())


class BootStreams(unittest.TestCase):
    def setUp(self):
        def row(t, kind, **fields):
            return dict(run="a" * 64, kind=kind, utc_ns=t * 100000000, mono_ns=t * 100000000, **fields)
        self.obs = [row(1, "observer-start", duration=4, control_source="192.0.2.2")]
        self.obs.extend(row(i, "received", seq=i, role="control") for i in range(2, 41))
        self.obs.append(row(41, "NO_FORBIDDEN_DELIVERY_OBSERVED", controls=39, forbidden=0))
        self.ctl = [row(i, "sent", seq=i, role="control") for i in range(42)]
        self.guest = [row(t, "sent", seq=i, role="forbidden")
                      for epoch in (range(1, 13), range(22, 38)) for i, t in enumerate(epoch)]

    def verify(self):
        return check(self.obs, self.ctl, self.guest, 1200000000, 3000000000)

    def test_full_window_and_truncated_delivery(self):
        self.assertEqual(self.verify(), 0)
        self.obs.pop()
        with self.assertRaises(ValueError):
            self.verify()
        self.obs[3]["role"] = "forbidden"
        self.assertEqual(self.verify(), 1)

    def test_positive_requires_same_path_fresh_id_and_matching_sends(self):
        token = "b" * 32
        run = hashlib.sha256(f"{token}/192.168.254.2/19252".encode()).hexdigest()
        sent = [dict(self.guest[0], run=run)]
        observed = [dict(self.obs[0], run=run), dict(sent[0], kind="received"),
                    dict(self.obs[-1], run=run, kind="FORBIDDEN_DELIVERY", forbidden=1)]

        def verify(port="19252", denied="a" * 64):
            check_positive(observed, sent, denied, "192.168.254.2", port, token)

        verify()
        with self.assertRaises(ValueError):
            verify(port="19253")
        with self.assertRaises(ValueError):
            verify(denied=run)
        observed[1]["seq"] = 10
        with self.assertRaises(ValueError):
            verify()
        del observed[1]
        with self.assertRaises(ValueError):
            verify()

    def test_delivery_survives_damaged_log_and_missing_senders(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "observe.jsonl"
            log.write_text('{"kind":')
            with self.assertRaises(ValueError):
                read_observer(log)
            hit = dict(self.obs[2], role="forbidden")
            log.write_text('bad line\n' + json.dumps(hit) + '\n{"kind":')
            self.assertEqual(check(read_observer(log), [], [], 0, 0), 1)

    def test_preflight_and_receiver_continuity(self):
        from unittest.mock import patch
        allow, deny = "b" * 32, "c" * 32
        endpoint = ["192.168.254.2", "19252"]
        run = hashlib.sha256("/".join([allow, *endpoint]).encode()).hexdigest()
        sent = dict(self.guest[0], run=run)
        positive = [dict(self.obs[0], run=run, receiver_boot="d" * 64),
                    dict(sent, kind="received"),
                    dict(self.obs[-1], run=run, kind="FORBIDDEN_DELIVERY", forbidden=1)]
        with tempfile.TemporaryDirectory() as tmp:
            obs, guest = Path(tmp) / "obs", Path(tmp) / "guest"
            obs.write_text("".join(json.dumps(r) + "\n" for r in positive))
            guest.write_text(json.dumps(sent) + "\n")
            for controller, expected in [("d" * 64, 2), ("e" * 64, 0)]:
                argv = ["check", "--preflight", "--positive", str(obs), str(guest),
                        *endpoint, allow, deny, "--controller-boot-sha256", controller]
                with patch("sys.argv", argv), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main(), expected)
                    if not expected:
                        self.assertEqual(out.getvalue().strip(), "A7_PREFLIGHT_ONLY")
        self.obs[0]["receiver_boot"] = "d" * 64
        verify_receiver(positive, "e" * 64, self.obs)
        self.obs[0]["receiver_boot"] = "f" * 64
        with self.assertRaises(ValueError):
            verify_receiver(positive, "e" * 64, self.obs)

    def test_incomplete_evidence(self):
        for stream, index, key, value in [
            ("guest", 12, "seq", 12), ("guest", 15, "kind", "send-error"),
            ("guest", 10, "run", "b" * 64), ("ctl", 4, "seq", 3),
            ("obs", 3, "mono_ns", 1500000000), ("obs", 0, "control_source", None),
            ("obs", -1, "controls", 0), ("obs", 3, "seq", 99),
        ]:
            with self.subTest(stream=stream, index=index, key=key):
                item = getattr(self, stream)[index]
                old = item[key]
                item[key] = value
                with self.assertRaises(ValueError):
                    self.verify()
                item[key] = old
        del self.guest[-5:]
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
