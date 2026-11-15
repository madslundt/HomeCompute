#!/usr/bin/env python3
"""Hermes native-home snapshot keeps durable state and excludes credentials."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "hermes_snapshot", ROOT / "scripts/hermes-native-home-snapshot.py"
)
snapshot = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(snapshot)


class HermesNativeHomeSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.source = root / ".hermes"
        self.source.mkdir()
        self.output = root / "hermes.tar.gz"
        snapshot.SOURCE = self.source
        snapshot.OUTPUT = self.output

    def tearDown(self):
        self.temporary.cleanup()

    def test_snapshot_keeps_agent_state_and_excludes_runtime_secrets_and_cache(self):
        (self.source / "MEMORY.md").write_text("synthetic memory\n")
        (self.source / "config.yaml").write_text("synthetic generated config\n")
        (self.source / ".env").write_text("SYNTHETIC_TOKEN=not-a-secret\n")
        (self.source / "logs").mkdir()
        (self.source / "logs" / "runtime.log").write_text("synthetic log\n")
        profile = self.source / "profiles" / "test"
        profile.mkdir(parents=True)
        (profile / ".env").write_text("SYNTHETIC_PROFILE_TOKEN=not-a-secret\n")
        (profile / "SOUL.md").write_text("synthetic profile\n")
        database = sqlite3.connect(self.source / "state.db")
        database.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY)")
        database.execute("INSERT INTO sessions VALUES ('synthetic-session')")
        database.commit()
        database.close()

        result = snapshot.snapshot()

        with tarfile.open(result, "r:gz") as archive:
            names = set(archive.getnames())
            self.assertIn("manifest.json", names)
            self.assertIn("native-home/.hermes/MEMORY.md", names)
            self.assertIn("native-home/.hermes/profiles/test/SOUL.md", names)
            self.assertIn("native-home/.hermes/state.db", names)
            self.assertNotIn("native-home/.hermes/config.yaml", names)
            self.assertFalse(any(name.endswith("/.env") for name in names))
            self.assertFalse(any("/logs/" in name for name in names))
            manifest = json.load(archive.extractfile("manifest.json"))
            self.assertEqual(manifest["sandbox"], "hermes-personal-v2")
            database_file = archive.extractfile("native-home/.hermes/state.db")
            extracted = Path(self.temporary.name) / "restored-state.db"
            extracted.write_bytes(database_file.read())
        with sqlite3.connect(extracted) as database:
            self.assertEqual(database.execute("PRAGMA quick_check").fetchone(), ("ok",))
            self.assertEqual(database.execute("SELECT id FROM sessions").fetchone(), ("synthetic-session",))

    def test_snapshot_refuses_symlinks(self):
        (self.source / "MEMORY.md").symlink_to("/etc/passwd")
        with self.assertRaisesRegex(ValueError, "link"):
            snapshot.snapshot()


if __name__ == "__main__":
    unittest.main()
