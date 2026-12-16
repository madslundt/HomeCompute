"""The scheduler can invoke only a fixed private transfer, never read the mailbox."""
import importlib.util
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / 'deploy/openbot/routines'
spec = importlib.util.spec_from_file_location('fjord', FILES / 'fjord.py')
fjord = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fjord)
DAY = date(2026, 12, 16)


def result(text):
    return {"content": [{"text": text}]}


class TestFjord(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.done = self.root / "2026-12.done"
        with_root = patch.object(fjord, "ROOT", self.root)
        with_root.start()
        self.addCleanup(with_root.stop)

    def test_schedule(self):
        config = json.loads((FILES / 'routines.json').read_text())
        self.assertEqual(config['timezone'], 'Europe/Copenhagen')
        item, = [r for r in config['routines'] if r['instruction'] == 'fjord.txt']
        self.assertEqual((item['agent'], item['expression']), ('Hermes', '0 18 16-20 * *'))
        with patch.object(fjord, "gateway", return_value=result("MISSING")) as client:
            for n in range(15, 22):
                expected = "RETRY" if 16 <= n <= 19 else "MISSING" if n == 20 else "SKIP"
                self.assertEqual(fjord.run("sync", DAY.replace(day=n)), expected)
            self.assertEqual(client.call_count, 5)
            self.assertFalse(self.done.exists())

    def test_duplicate_skip_and_rollover(self):
        with patch.object(fjord, "gateway", side_effect=[result("ALREADY_IMPORTED"), result("IMPORTED")]) as client:
            self.assertEqual(fjord.run("duplicate-test", DAY), "ALREADY_IMPORTED")
            self.assertEqual(fjord.run("sync", DAY.replace(day=17)), "SKIP")
            self.assertEqual(fjord.run("duplicate-test", DAY.replace(day=20)), "SKIP")
            client.assert_called_once_with("tools/call", {"name": "bankinvoice-sync",
                                                          "arguments": {"duplicate_only": True}})
            self.assertEqual(fjord.run("sync", date(2027, 1, 16)), "IMPORTED")
            self.assertEqual(client.call_count, 2)
            self.assertEqual(self.done.stat().st_mode & 0o777, 0o600)
            self.assertTrue((self.root / "2027-01.done").exists())

    def test_failures_never_create_receipts(self):
        for error in [PermissionError, TimeoutError, result("unexpected"), result("IMPORTED")]:
            with patch.object(fjord, "gateway", side_effect=[error]), self.assertRaises((OSError, ValueError)):
                fjord.run("duplicate-test", DAY)
            self.assertFalse(self.done.exists())

    def test_grant_must_have_one_tool_and_require_relay(self):
        tools = {"tools": [{"name": "bankinvoice-sync"}]}
        with patch.object(fjord, "gateway", side_effect=[tools, PermissionError]):
            self.assertEqual(fjord.run("verify", DAY), "VERIFIED")
        for responses in ([tools, result("MISSING")], [{"tools": [{"name": "outlook-search"}]}]):
            with patch.object(fjord, "gateway", side_effect=responses), self.assertRaises(ValueError):
                fjord.run("verify", DAY)


if __name__ == "__main__":
    unittest.main()
