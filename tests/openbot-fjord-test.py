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
REPORT = {"source":"Bank Norwegian", "end":"2026-12-15", "added":0, "duplicates":2}


class TestFjord(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pdf = self.root / "2026-12.pdf"
        with_root = patch.object(fjord, "ROOT", self.root)
        with_root.start()
        self.addCleanup(with_root.stop)

    def test_schedule(self):
        config = json.loads((FILES / 'routines.json').read_text())
        self.assertEqual(config['timezone'], 'Europe/Copenhagen')
        item, = [r for r in config['routines'] if r['instruction'] == 'fjord.txt']
        self.assertEqual((item['agent'], item['expression']), ('Hermes', '0 18 16-20 * *'))
        for n in range(15, 22):
            action = fjord.run("status", DAY.replace(day=n))
            self.assertEqual(action.startswith("FETCH "), 16 <= n <= 20)
            if action.startswith("FETCH "):
                self.assertIn("Sender: creditinvoice@banknorwegian.dk", action)

    def test_duplicate_and_rollover(self):
        self.pdf.write_bytes(b"%PDF-example")
        with patch.object(fjord, 'gateway', side_effect=[
            {"structuredContent":REPORT}, {"content":[{"text":json.dumps(REPORT)}]},
        ]) as client:
            self.assertEqual(fjord.run("upload", DAY), "ALREADY_IMPORTED")
            self.assertEqual([c.args[1]["name"] for c in client.call_args_list],
                             ["fjordimport-preview_statement", "fjordimport-import_statement"])
            self.assertFalse(self.pdf.exists())
            self.assertEqual(fjord.run("status", DAY.replace(day=17)), "SKIP")
            self.assertEqual(fjord.run("upload", DAY.replace(day=20)), "SKIP")
            self.assertTrue(fjord.run("status", date(2027, 1, 16)).startswith("FETCH "))

    def test_failed_import_retries_without_search(self):
        self.pdf.write_bytes(b"%PDF-example")
        with patch.object(fjord, "gateway", side_effect=[{"structuredContent":REPORT}, TimeoutError]):
            with self.assertRaises(TimeoutError):
                fjord.run("upload", DAY)
        self.assertTrue(fjord.run("status", DAY.replace(day=17)).startswith("STAGED "))
        with patch.object(fjord, "gateway", return_value={"structuredContent":dict(REPORT, added=1)}):
            self.assertEqual(fjord.run("upload", DAY.replace(day=17)), "IMPORTED")

    def test_rejects_unexpected_period_before_writing(self):
        self.pdf.write_bytes(b"%PDF-example")
        for end in ("2026-11-15", "2026-12-17"):
            with patch.object(fjord, 'gateway', return_value={"structuredContent":dict(REPORT, end=end)}) as client:
                with self.assertRaises(ValueError):
                    fjord.run("upload", DAY)
                self.assertEqual(client.call_count, 1)
        self.assertFalse((self.root / "2026-12.done").exists())


if __name__ == "__main__":
    unittest.main()
