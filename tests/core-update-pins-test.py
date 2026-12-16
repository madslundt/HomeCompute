"""Private maintenance evidence becomes a review branch, never a checkout edit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import core_update_pins as pins


def source(path):
    if path == 'config/control-plane.env.example':
        return 'CADDY_IMAGE=caddy:2.11.9-alpine@sha256:' + 'a' * 64 + '\n'
    return (ROOT / path).read_text()


def receipt():
    return dict(images={}, mcps={})


class ProposalTests(unittest.TestCase):
    def test_digest_variant_and_monotonic_version_required(self):
        data = receipt()
        name = 'homecompute-control-plane-caddy-1'
        for ref in ('caddy:2.11.10', 'caddy:3.0.0', 'caddy:2.11.10-alpine', 'other:2.11.10-alpine'):
            data['images'][name] = ref + '@sha256:' + 'b' * 64
            if ref == 'caddy:2.11.10-alpine':
                change = pins.project(data, source)
                self.assertEqual(list(change), ['config/control-plane.env.example'])
                self.assertIn(data['images'][name], change['config/control-plane.env.example'])
            else:
                with self.assertRaises(ValueError):
                    pins.project(data, source)
        data['images'][name] = 'caddy:2.11.10-alpine'
        with self.assertRaises(ValueError):
            pins.project(data, source)

    def test_lock_graph_and_mcp_source_files_are_bound(self):
        data = receipt()
        data['mcps']['aula-mcp'] = 'c' * 40
        changed = pins.project(data, source)
        self.assertEqual(len(changed), 3)
        for text in changed.values():
            self.assertIn('c' * 40, text)
        data['mcps']['aula-mcp'] = 'invalid'
        with self.assertRaises(ValueError):
            pins.project(data, source)
        lock = json.loads(source('flake.lock'))
        lock['nodes']['nixpkgs']['original']['ref'] = 'unreviewed'
        with self.assertRaises(ValueError):
            pins.project(dict(receipt(), lock=json.dumps(lock)), source)

    def test_git_index_and_branch_are_untouched_and_proposals_are_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(['git', '-C', directory, *args])
            git('init', '-q', '-b', 'master')
            git('config', 'user.name', 'Test')
            git('config', 'user.email', 'test@example.invalid')
            git('config', 'commit.gpgsign', 'false')
            git('remote', 'add', 'origin', directory)
            (root / 'config').mkdir()
            filename = 'config/control-plane.env.example'
            (root / filename).write_text(source(filename))
            git('add', filename)
            git('commit', '-qm', 'base')
            (root / filename).write_text('pending')
            git('add', filename)
            (root / filename).write_text('unstaged')
            before = git('status', '--porcelain'), git('write-tree'), git('rev-parse', 'HEAD')
            data = receipt()
            data['images']['homecompute-control-plane-caddy-1'] = 'caddy:2.11.10-alpine@sha256:' + 'b' * 64
            output = subprocess.check_output
            def command(argv, **kwargs):
                if argv[0] == 'ssh':
                    return json.dumps(data).encode()
                return output(argv, **kwargs)
            with patch.object(pins.subprocess, 'check_output', side_effect=command):
                pins.collect(root)
                pins.collect(root)
            self.assertEqual(before, (git('status', '--porcelain'), git('write-tree'), git('rev-parse', 'HEAD')))
            self.assertEqual((root / filename).read_text(), 'unstaged')
            branch, = git('for-each-ref', '--format=%(refname)', 'refs/heads/codex').decode().splitlines()
            self.assertIn(b'caddy:2.11.10-alpine', git('show', branch + ':' + filename))


if __name__ == '__main__':
    unittest.main()
