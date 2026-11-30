"""Test maintenance credential transport without connecting to Home Core."""
import hashlib
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import mock_open, patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'provision_maintenance_key', ROOT / 'scripts/provision-openbot-maintenance-key.py',
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
SECRET = 'sk-synthetic-maintenance-key'


class ProvisionOpenBotMaintenanceKeyTests(unittest.TestCase):
    def test_key_lookup_uses_only_a_digest_in_the_url(self):
        responses = [
            {'key': SECRET},
            {'info': {'models': [MODULE.MODEL], 'user_id': MODULE.OWNER, 'expires': None,
                      'object_permission': {'mcp_access_groups': [MODULE.GROUP], 'mcp_servers': [MODULE.SERVER]}}},
        ]
        with patch('builtins.open', mock_open(read_data='synthetic-master')), patch('builtins.print'), \
                patch('urllib.request.urlopen', side_effect=[
                    BytesIO(json.dumps(response).encode()) for response in responses
                ]) as urlopen:
            exec(MODULE.LITELLM_SCRIPT, {})
        request = urlopen.call_args.args[0]
        self.assertEqual(parse_qs(urlsplit(request.full_url).query),
                         {'key': [hashlib.sha256(SECRET.encode()).hexdigest()]})

    def test_delivery_timeout_revokes_and_removes_only_the_generated_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'key'
            path.write_text(SECRET + '\n')
            path.chmod(0o600)

            def guest(command, *, input, check):
                if not command.startswith('python3 -c '):
                    raise subprocess.TimeoutExpired(command, 30)
                args = shlex.split(command)
                self.assertNotIn(SECRET, command)
                return subprocess.run([sys.executable, *args[1:]], input=input,
                                      text=True, capture_output=True, check=False)

            with patch.object(MODULE, 'DESTINATION', str(path)), \
                    patch.object(MODULE, 'guest_command', side_effect=guest), \
                    patch.object(MODULE, 'revoke_key', return_value=True) as revoke:
                with self.assertRaisesRegex(RuntimeError, 'guest path cleared'):
                    MODULE.install_guest_key(SECRET)
                self.assertFalse(path.exists())
                path.write_text('sk-other-synthetic-key\n')
                path.chmod(0o600)
                with self.assertRaisesRegex(RuntimeError, 'inspect the protected guest file'):
                    MODULE.install_guest_key(SECRET)
                self.assertEqual(path.read_text(), 'sk-other-synthetic-key\n')
                self.assertEqual([call.args for call in revoke.call_args_list], [(SECRET,), (SECRET,)])


if __name__ == '__main__':
    unittest.main()
