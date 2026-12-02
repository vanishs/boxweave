import unittest
from unittest.mock import Mock, patch
from pr211_project_repair_discard import rows

class TestReadOnlyFixtureConnection(unittest.TestCase):
    def test_rows_always_closes(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                db = Mock()
                if fail:
                    db.execute.side_effect = RuntimeError("query failed")
                else:
                    db.execute.return_value.fetchall.return_value = [(17,)]
                with patch("pr211_project_repair_discard.sqlite3.connect", return_value=db):
                    if fail:
                        with self.assertRaises(RuntimeError):
                            rows("SELECT example")
                    else:
                        self.assertEqual(rows("SELECT example"), [(17,)])
                    db.close.assert_called_once_with()

if __name__ == "__main__":
    unittest.main()
