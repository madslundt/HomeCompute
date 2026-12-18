#!/usr/bin/env python3
"""Core placement, least privilege and retained receiver admission boundaries."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('core_setup', ROOT / 'scripts/setup-openclaw-core-communication.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class CoreCommunicationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.home = self.root / 'home'
        self.config = self.home / 'config'
        self.state = self.home / 'communication'
        self.uid = os.getuid()
        self.patches = [patch.object(setup, name, value) for name, value in {
            'HOME': self.home, 'CONFIG': self.config, 'STATE': self.state,
            'DEST': self.root / 'opt/homecompute/communication',
            'UNIT_DIR': self.root / 'units', 'REPORTS': self.root / 'reports',
            'TMPFILES': self.root / 'tmpfiles/openclaw.conf',
        }.items()]
        for p in self.patches:
            p.start()
        for path in (self.home, self.config, self.state, self.state / 'adapter',
                     self.state / 'telegram', self.state / 'update-feed', self.home / '.ssh'):
            path.mkdir(mode=0o700)
        for name in ('communication.json', 'transport-tokens.json', 'telegram.json',
                     'telegram-tokens.json', 'role-tokens.json', 'projects.json'):
            self.private(self.config / name, {})
        self.private(self.config / 'codex-task-transport.json', {
            'tokens_file': str(self.config / 'role-tokens.json'),
            'project_policy': str(self.config / 'projects.json')})
        self.private(self.state / 'telegram/telegram-cursor.json', {'paused': False, 'offset': 37})
        for name in ('id_ed25519', 'known_hosts'):
            self.private(self.home / '.ssh' / name, {})

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.temporary.cleanup()

    def private(self, path, value):
        path.write_text(json.dumps(value))
        path.chmod(0o600)

    def test_maintenance_reader_refresh_requires_exact_preimage_and_is_idempotent(self):
        target = setup.DEST / 'scripts/maintenance_observations.py'
        target.parent.mkdir(parents=True)
        target.write_bytes(b'old')
        old = hashlib.sha256(b'old').hexdigest()
        with patch.object(setup, 'protected_directory'), patch.object(setup, 'call') as call, \
             patch.object(setup, 'source_bundle', return_value=({'scripts/maintenance_observations.py': b'new'}, '')), \
             patch.object(Path, 'lstat', return_value=SimpleNamespace(
                 st_uid=0, st_mode=0o100644, st_nlink=1, st_size=3)), \
             patch.object(setup, 'write', side_effect=lambda path, content: path.write_bytes(content)):
            with self.assertRaisesRegex(ValueError, 'preimage'):
                setup.update_maintenance_reader(ROOT, '0' * 64)
            self.assertEqual(target.read_bytes(), b'old')
            call.side_effect = OSError()
            with self.assertRaises(OSError):
                setup.update_maintenance_reader(ROOT, old)
            self.assertEqual(target.read_bytes(), b'old')
            call.reset_mock(side_effect=True)
            self.assertTrue(setup.update_maintenance_reader(ROOT, old)['changed'])
            self.assertFalse(setup.update_maintenance_reader(ROOT, old)['changed'])
            call.assert_called_once_with('systemctl', 'try-restart', 'homecompute-openclaw-adapter.service')
            self.assertEqual(target.read_bytes(), b'new')

    def test_fixed_core_commands_and_restart_semantics(self):
        units = {name: setup.service(name) for name in setup.NAMES}
        self.assertIn('Restart=on-failure\n', units['telegram'])
        for name in ('adapter', 'task-feed'):
            self.assertIn('Restart=always\n', units[name])
        for name, unit in units.items():
            if name == 'machine-status':
                continue
            for field in ('User=homecompute-openclaw', 'Group=homecompute-openclaw',
                          'NoNewPrivileges=yes', 'CapabilityBoundingSet=\n',
                          'ProtectSystem=strict', 'PrivateDevices=yes', 'MemoryMax=256M',
                          'TasksMax=64', 'StartLimitIntervalSec=0',
                          'Environment=HOMECOMPUTE_OPENCLAW_TRANSPORT=home-core'):
                self.assertIn(field, unit)
            self.assertNotIn('sudo ', unit)
            self.assertNotIn('/Users/', unit)
        self.assertIn('--infrastructure-registry ' + str(setup.DEST / 'config/system-monitoring.json'), units['adapter'])
        self.assertIn('--registry ' + str(setup.DEST / 'config/system-monitoring.json'), units['adapter'])
        self.assertIn('--core-host-mode', units['adapter'])
        self.assertIn('Wants=network-online.target homecompute-openclaw-machine-status.service', units['adapter'])
        self.assertIn('After=network-online.target homecompute-agents-vm.service homecompute-openclaw-machine-status.service', units['adapter'])
        update = units['update-feed']
        self.assertIn('Type=oneshot\n', update)
        self.assertNotIn('--follow', update)
        self.assertIn('--core-host-mode', update)
        self.assertIn('ExecStartPre=+/run/current-system/sw/bin/python3 ', update)
        self.assertIn('--project-core-model\n', update)
        self.assertIn(str(setup.REPORTS), update)
        self.assertIn('OnBootSec=30s', setup.timer())
        self.assertIn('OnUnitActiveSec=300s', setup.timer())
        self.assertIn('Persistent=true', setup.timer())

    def test_provisioned_ha_uses_one_private_registry_for_chat_and_admission(self):
        self.private(self.config / 'home-assistant.json', {'schema_version': 1,
                     'token_file': str(self.config / 'ha-metadata-reader-token')})
        self.private(self.config / 'ha-metadata-reader-token', {})
        self.private(self.config / 'system-monitoring.json', {})
        adapter = setup.commands()['adapter']
        registry = str(self.config / 'system-monitoring.json')
        self.assertEqual(adapter[adapter.index('--registry') + 1], registry)
        self.assertEqual(adapter[adapter.index('--infrastructure-registry') + 1], registry)
        self.assertEqual(setup.commands()['update-feed'][setup.commands()['update-feed'].index('--registry') + 1], registry)
        for name in ('adapter', 'update-feed'):
            self.assertEqual(setup.commands()[name][setup.commands()[name].index('--ha-transport') + 1],
                             str(self.config / 'home-assistant.json'))
        setup.validate_ready(self.uid)
        (self.config / 'ha-metadata-reader-token').chmod(0o644)
        with self.assertRaises(ValueError):
            setup.validate_ready(self.uid)

    def test_site_bridge_requires_fixed_private_configs_separate_token_path_and_mcp(self):
        self.private(self.config / 'site-operations.json', {'schema_version': 1, 'principal': 'openclaw',
                     'endpoint': 'http://127.0.0.1:18816', 'token_file': str(self.config / 'site-operation-token')})
        self.private(self.config / 'site-operation-token', {})
        self.assertNotIn('--site-config', setup.commands()['adapter'])
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        self.private(self.config / 'native-mcp-tokens.json', {})
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        access = {'schema_version': 1, 'principal': 'openclaw', 'endpoint': 'http://127.0.0.1:18812',
                  'token_file': str(self.config / 'access-request-token')}
        self.private(self.config / 'access-requests.json', access)
        self.private(self.config / 'access-request-token', {})
        setup.validate_ready(self.uid)
        self.assertIn('--site-config', setup.commands()['adapter'])
        site = json.loads((self.config / 'site-operations.json').read_bytes())
        for change in ({'endpoint': 'http://127.0.0.1:18813'}, {'endpoint': 'https://elsewhere.example'},
                       {'token_file': access['token_file']}, {'principal': 'operator'}, {'schema_version': True}, {'extra': True}):
            self.private(self.config / 'site-operations.json', dict(site, **change))
            with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        self.private(self.config / 'site-operations.json', site)
        (self.config / 'site-operation-token').chmod(0o644)
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)

    def test_optional_services_require_fixed_private_configuration_and_native_mcp(self):
        self.assertNotIn('--services', setup.commands()['adapter'])
        self.private(self.config / 'services.json', {'schema_version': 1,
                     'tavily_token_file': str(self.config / 'tavily-search-token')})
        self.private(self.config / 'tavily-search-token', {})
        self.assertNotIn('--services', setup.commands()['adapter'])
        self.private(self.config / 'native-mcp-tokens.json', {})
        adapter = setup.commands()['adapter']
        self.assertEqual(adapter[adapter.index('--services') + 1], str(self.config / 'services.json'))
        setup.validate_ready(self.uid)
        self.assertIn('scripts/openclaw_services.py', setup.FILES)
        (self.config / 'tavily-search-token').chmod(0o644)
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        (self.config / 'tavily-search-token').chmod(0o600)
        self.private(self.config / 'services.json', {'schema_version': 1, 'tavily_token_file': '/tmp/token'})
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)

    def test_household_is_optional_fixed_private_and_requires_services(self):
        self.private(self.config / 'household.json', {'schema_version': 1,
                     'ha_token_file': str(self.config / 'household-ha-token')})
        self.private(self.config / 'household-ha-token', {})
        self.assertNotIn('--household', setup.commands()['adapter'])
        self.private(self.config / 'native-mcp-tokens.json', {})
        self.private(self.config / 'services.json', {'schema_version': 1,
                     'tavily_token_file': str(self.config / 'tavily-search-token')})
        self.private(self.config / 'tavily-search-token', {})
        adapter = setup.commands()['adapter']
        self.assertEqual(adapter[adapter.index('--household') + 1], str(self.config / 'household.json'))
        setup.validate_ready(self.uid)
        self.assertIn('scripts/openclaw_ha_websocket.py', setup.FILES)
        (self.config / 'household-ha-token').chmod(0o644)
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        (self.config / 'household-ha-token').chmod(0o600)
        self.private(self.config / 'household.json', {'schema_version': 1, 'ha_token_file': '/tmp/key'})
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)

    def test_calendar_requires_authenticated_services_and_fixed_private_token(self):
        self.private(self.config / 'calendar.json', {'schema_version': 1,
                     'bridge_token_file': str(self.config / 'calendar-route-token')})
        self.private(self.config / 'calendar-route-token', {})
        self.assertNotIn('--calendar', setup.commands()['adapter'])
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        self.private(self.config / 'native-mcp-tokens.json', {})
        self.private(self.config / 'services.json', {'schema_version': 1,
                     'tavily_token_file': str(self.config / 'tavily-search-token')})
        self.private(self.config / 'tavily-search-token', {})
        adapter = setup.commands()['adapter']
        self.assertEqual(adapter[adapter.index('--calendar') + 1], str(self.config / 'calendar.json'))
        setup.validate_ready(self.uid)
        for name in ('openclaw_calendar.py', 'openclaw_calendar_events.py'):
            self.assertIn('scripts/' + name, setup.FILES)
        (self.config / 'calendar-route-token').chmod(0o644)
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        (self.config / 'calendar-route-token').chmod(0o600)
        self.private(self.config / 'calendar.json', {'schema_version': 1, 'bridge_token_file': '/tmp/key'})
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)

    def test_direct_outlook_configuration_needs_only_its_private_tokens(self):
        self.private(self.config / 'native-mcp-tokens.json', {})
        self.private(self.config / 'services.json', {'schema_version': 1,
                     'tavily_token_file': str(self.config / 'tavily-search-token')})
        self.private(self.config / 'tavily-search-token', {})
        mail = {'schema_version': 2, 'provider': 'outlook-direct',
                'outlook_config_file': str(self.config / 'outlook-owner/client.json'),
                'principal_scope': 'owner', 'data_domain': 'personal', 'accounts': []}
        self.private(self.config / 'mail.json', mail)
        setup.validate_ready(self.uid)
        self.assertNotIn('--mail', setup.commands()['adapter'])
        self.assertFalse((self.config / 'mail-owner-route-token').exists())
        self.private(self.config / 'mail.json', {**mail, 'accounts': ['outlook_mads']})
        with self.assertRaises(OSError): setup.validate_ready(self.uid)
        (self.config / 'outlook-owner').mkdir(mode=0o700)
        self.private(self.config / 'outlook-owner/client.json', {})
        self.private(self.config / 'outlook-owner/token.json', {})
        setup.validate_ready(self.uid)
        (self.config / 'outlook-owner/token.json').chmod(0o644)
        with self.assertRaises(ValueError): setup.validate_ready(self.uid)
        self.assertIn('scripts/openclaw_outlook.py', setup.FILES)
        self.assertIn('scripts/setup-openclaw-outlook.py', setup.FILES)

    def test_root_snapshot_is_finite_and_has_only_public_report_write_access(self):
        unit = setup.service('machine-status')
        self.assertNotIn('CAP_DAC_OVERRIDE', unit)
        for name in setup.NAMES:
            if name != 'machine-status':
                self.assertNotIn('CAP_DAC_READ_SEARCH', setup.service(name))
        for field in ('Type=oneshot', 'User=root', 'Group=root', 'TimeoutStartSec=12s',
                      'NoNewPrivileges=yes', 'CapabilityBoundingSet=CAP_DAC_READ_SEARCH\n', 'AmbientCapabilities=\n',
                      'ProtectSystem=strict', 'ProtectHome=yes', 'PrivateDevices=yes',
                      'RestrictAddressFamilies=AF_UNIX', 'MemoryMax=128M', 'TasksMax=32',
                      'ReadWritePaths=' + str(setup.REPORTS)):
            self.assertIn(field, unit)
        self.assertIn('openclaw-machine-snapshot.py --publish-core\n', unit)
        self.assertNotIn('--tokens', unit)
        self.assertNotIn('--task-transport', unit)
        self.assertNotIn('Restart=always', unit)
        self.assertNotIn(str(self.home), unit)
        timer = setup.timer('machine-status')
        self.assertIn('OnBootSec=5s', timer)
        self.assertIn('OnUnitActiveSec=30s', timer)
        self.assertIn('Unit=homecompute-openclaw-machine-status.service', timer)
        self.assertIn('WantedBy=timers.target', timer)
        self.assertIn('scripts/openclaw-machine-snapshot.py', setup.FILES)

    def test_receiver_activation_requires_unpaused_retained_cursor_and_no_guard(self):
        setup.validate_ready(self.uid, telegram=True)
        cursor = self.state / 'telegram/telegram-cursor.json'
        self.private(cursor, {'paused': True, 'offset': 37})
        with self.assertRaises(ValueError):
            setup.validate_ready(self.uid, telegram=True)
        self.assertEqual(json.loads(cursor.read_text())['offset'], 37)
        self.private(cursor, {'paused': False, 'offset': 37})
        guard = self.state / 'telegram/telegram-admission.json'
        self.private(guard, {'update_id': 37})
        with self.assertRaises(ValueError):
            setup.validate_ready(self.uid, telegram=True)
        self.assertTrue(guard.is_file())
        guard.unlink()
        guard.symlink_to(self.root / 'missing')
        with self.assertRaises(ValueError):
            setup.validate_ready(self.uid, telegram=True)

    def test_unsafe_credentials_and_nested_paths_are_refused(self):
        token = self.config / 'transport-tokens.json'
        token.chmod(0o640)
        with self.assertRaises(ValueError):
            setup.validate_ready(self.uid)
        token.chmod(0o600)
        with self.assertRaises(ValueError):
            setup.private_file(token, self.uid + 1)
        token.unlink()
        token.symlink_to(self.config / 'role-tokens.json')
        with self.assertRaises(OSError):
            setup.validate_ready(self.uid)
        token.unlink()
        self.private(token, {})
        self.private(self.config / 'codex-task-transport.json', {
            'tokens_file': str(self.root / 'outside.json'),
            'project_policy': str(self.config / 'projects.json')})
        with self.assertRaises(ValueError):
            setup.validate_ready(self.uid)

    def test_default_preview_has_no_side_effects(self):
        with patch.object(setup, 'call') as call, patch.object(setup, 'install') as install, \
             patch.object(setup, 'activate') as activate, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup.main([]), 0)
        call.assert_not_called()
        install.assert_not_called()
        activate.assert_not_called()

    def test_retired_telegram_receiver_cannot_be_activated(self):
        with patch.object(setup, 'call') as call, patch.object(setup, 'validate_ready') as ready:
            with self.assertRaisesRegex(ValueError, 'outbound-only'):
                setup.activate(telegram=True)
        call.assert_not_called()
        ready.assert_not_called()

    def test_install_enables_only_safe_boot_units_and_starts_nothing(self):
        def directory(path, uid, private, create=False, gid=None):
            if create:
                path.mkdir(parents=True, exist_ok=True)
        setup.TMPFILES.parent.mkdir()
        setup.UNIT_DIR.mkdir(parents=True)
        retired = setup.UNIT_DIR / 'homecompute-openclaw-telegram.service'
        retired.symlink_to('/dev/null')
        with patch.object(setup, 'protected_directory', side_effect=directory), \
             patch.object(setup, 'account', return_value=SimpleNamespace(pw_uid=self.uid, pw_gid=os.getgid())), \
             patch.object(setup, 'call', return_value=SimpleNamespace(stdout='inactive')) as call:
            files = {name: b'# Reviewed runbook\nRead current state before repair.\n' if name.endswith('.md')
                     else b'{}' if name.endswith('.json') else b'VALUE = 1\n' for name in setup.FILES}
            setup.install(files)
        self.assertFalse(any(c.args[:2] == ('systemctl', 'start') for c in call.call_args_list))
        verified = next(c.args[2:] for c in call.call_args_list if c.args[:2] == ('systemd-analyze', 'verify'))
        self.assertNotIn(str(setup.UNIT_DIR / 'homecompute-openclaw-telegram.service'), verified)
        for name in set(setup.NAMES) - {'telegram'}:
            self.assertIn(str(setup.UNIT_DIR / (setup.PREFIX + name + '.service')), verified)
        wants = setup.UNIT_DIR / 'multi-user.target.wants'
        self.assertTrue((wants / 'homecompute-openclaw-adapter.service').is_symlink())
        self.assertTrue((wants / 'homecompute-openclaw-task-feed.service').is_symlink())
        self.assertFalse((wants / 'homecompute-openclaw-telegram.service').exists())
        self.assertTrue(retired.is_symlink())
        self.assertEqual(str(retired.readlink()), '/dev/null')
        self.assertFalse((wants / 'homecompute-openclaw-update-feed.service').exists())
        self.assertFalse((wants / 'homecompute-openclaw-machine-status.service').exists())
        self.assertTrue((setup.UNIT_DIR / 'timers.target.wants/homecompute-openclaw-update-feed.timer').is_symlink())
        self.assertTrue((setup.UNIT_DIR / 'timers.target.wants/homecompute-openclaw-machine-status.timer').is_symlink())
        self.assertEqual(setup.TMPFILES.read_text(), f'd {setup.REPORTS} 0755 root root -\n')
        self.assertEqual(json.loads((self.state / 'telegram/telegram-cursor.json').read_text())['offset'], 37)
        for name in setup.FILES:
            if name.endswith('.md'):
                self.assertEqual((setup.DEST / name).read_bytes(), files[name])

    def test_machine_snapshot_precedes_adapter_activation_and_receiver_is_untouched(self):
        with patch.object(setup, 'account', return_value=SimpleNamespace(pw_uid=self.uid)), \
             patch.object(setup, 'validate_units') as validate, \
             patch.object(setup, 'enable') as enable, patch.object(setup, 'call') as call:
            setup.activate()
        starts = [c.args[2] for c in call.call_args_list if c.args[:2] == ('systemctl', 'start')]
        self.assertEqual(starts, [
            'homecompute-openclaw-machine-status.service', 'homecompute-openclaw-adapter.service',
            'homecompute-openclaw-task-feed.service', 'homecompute-openclaw-update-feed.service',
            'homecompute-openclaw-machine-status.timer', 'homecompute-openclaw-update-feed.timer'])
        self.assertNotIn('homecompute-openclaw-telegram.service', starts)
        self.assertFalse(any(c.args[0] == 'telegram' for c in enable.call_args_list))
        self.assertIn('machine-status.timer', validate.call_args.args[0])
        self.assertEqual(json.loads((self.state / 'telegram/telegram-cursor.json').read_text())['offset'], 37)

    def test_active_timer_prevents_code_replacement(self):
        def active(*args, **kwargs):
            return SimpleNamespace(stdout='active' if args[-1].endswith('machine-status.timer') else 'inactive')
        with patch.object(setup, 'call', side_effect=active), patch.object(setup, 'write') as write:
            with self.assertRaises(ValueError):
                setup.install({})
        write.assert_not_called()

    def test_bad_receiver_guard_cannot_enable_or_start_unit(self):
        self.private(self.state / 'telegram/telegram-admission.json', {'update_id': 37})
        with patch.object(setup, 'account', return_value=SimpleNamespace(pw_uid=self.uid)), \
             patch.object(setup, 'enable') as enable, patch.object(setup, 'call') as call:
            with self.assertRaises(ValueError):
                setup.activate(telegram=True)
        enable.assert_not_called()
        call.assert_not_called()

    def test_source_digest_and_symlink_boundary(self):
        source = self.root / 'source'
        source.mkdir(mode=0o700)
        for name in setup.FILES:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}' if name.endswith('.json') else '# Reviewed runbook\nRead current state.\n'
                            if name.endswith('.md') else 'VALUE = 1\n')
            path.chmod(0o644)
        _, before = setup.source_bundle(source)
        path = source / setup.FILES[0]
        path.write_text('VALUE = 2\n')
        _, after = setup.source_bundle(source)
        self.assertNotEqual(before, after)
        path.unlink()
        path.symlink_to(source / setup.FILES[1])
        with self.assertRaises(ValueError):
            setup.source_bundle(source)

    def test_reviewed_runbooks_are_bundled_as_utf8_text_with_distinct_digest(self):
        source = self.root / 'source'; source.mkdir(mode=0o700)
        for name in setup.FILES:
            path = source / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}' if name.endswith('.json') else '# Reviewed runbook\nLæs frisk tilstand.\n'
                            if name.endswith('.md') else 'VALUE = 1\n')
            path.chmod(0o644)
        files, before = setup.source_bundle(source)
        runbook = next(name for name in setup.FILES if name.endswith('.md'))
        self.assertEqual(files[runbook].decode(), '# Reviewed runbook\nLæs frisk tilstand.\n')
        (source / runbook).write_text('# Reviewed runbook\nChanged reviewed instruction.\n')
        self.assertNotEqual(setup.source_bundle(source)[1], before)
        (source / runbook).write_bytes(b'\xff')
        with self.assertRaises(ValueError): setup.source_bundle(source)


if __name__ == '__main__':
    unittest.main()
