"""Exercise the actual S2.5 stage shell functions without network privileges."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class StageCleanup(unittest.TestCase):
    def test_paths(self):
        source = Path(__file__).with_name("s25_bridgehead_lab.sh").read_text()
        start = source.index("  stage_forward()")
        end = source.index("  # Exercise failure", start)
        fixture = """
set -eu
label=bw-s25-test
net=incusbr-1001
guest=10.1.0.2
gateway=172.31.254.250
port=18465
proxy_port=18466
sudo() {
 test "$1" = iptables || exit 90
 rule=reply
 case "$*" in *--dports*) rule=forward ;; esac
 case "$4" in
  -S)
   echo '-P FORWARD DROP'
   if test -f reply || test -f forward; then echo "$label"; fi ;;
  -A)
   if test "$fault" = partial && test "$rule" = forward; then return 2; fi
   touch "$rule" ;;
  -C) test -f "$rule" ;;
  -D)
   if test "$fault" = leak && test "$rule" = forward; then return 0; fi
   rm "$rule" ;;
  *) exit 91 ;;
 esac
}
fault=$1
if test "$fault" = collision; then touch reply; fi
""" + source[start:end] + """
rc=0
with_stage_path sh -c 'test -f reply && test -f forward || exit 92; touch ran; exit "$1"' test "$2" || rc=$?
exit "$rc"
"""
        for fault, status, files in [
                ("ok", 0, ["ran"]), ("child", 73, ["ran"]), ("partial", 1, []),
                ("leak", 1, ["forward", "ran"]), ("collision", 1, ["reply"])]:
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                result = subprocess.run(["sh", "-c", fixture, "test", fault,
                                         "73" if fault == "child" else "0"],
                                        cwd=tmp, capture_output=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), files)


if __name__ == "__main__":
    unittest.main()
