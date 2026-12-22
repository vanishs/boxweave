"""Offline checks for the A3 single-connection transfer witness."""
import contextlib
import io
import unittest
from unittest.mock import Mock, patch

if __package__:
    from .lan_installed_https import read_stream, write_stream
else:
    from lan_installed_https import read_stream, write_stream


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.label = "a" * 32
        self.log = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.log))

    def test_single_response(self):
        handler = Mock()
        handler.wfile = io.BytesIO()
        with patch(write_stream.__module__ + ".time.sleep"):
            write_stream(handler, self.label, 1)
        handler.send_response.assert_called_once_with(200)
        body = handler.wfile
        body.seek(0)
        body.status = 200
        self.assertTrue(read_stream(body, self.label, 1))
        self.assertEqual(self.log.getvalue().count("STREAM_READ"), 4)
        self.assertEqual(self.log.getvalue().count("STREAM_WRITE"), 4)

    def test_short_wrong_or_interrupted_is_never_success(self):
        for line in [b"", b"BW-LAN", b"b" * 32 + b" 1 42\n", b"a" * 32 + b" 0 42\n",
                     b"a" * 32 + b" 1 42", TimeoutError(), ConnectionResetError()]:
            with self.subTest(line=line):
                response = Mock(status=200)
                response.readline.side_effect = [b"a" * 32 + b" 0 40\n", line]
                self.assertFalse(read_stream(response, self.label, 1))
        self.assertNotIn("STREAM_COMPLETE", self.log.getvalue())
