#!/usr/bin/env python3
"""Fail-closed destination and custody tests; no NAS writes."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("nas_backup", ROOT / "scripts/nas-recovery-backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)
CONFIG = {"address": "192.168.30.236", "share": "homecompute-backups",
          "credentialsFile": "/run/secrets/nas-backup/credentials"}


class NASBackupTest(unittest.TestCase):
    def test_runner_accepts_the_targeted_setup_configuration_and_command(self):
        installer = ROOT / 'scripts/setup-nas-recovery-backup.py'
        setup_spec = importlib.util.spec_from_file_location('nas_setup', installer)
        setup = importlib.util.module_from_spec(setup_spec)
        setup_spec.loader.exec_module(setup)
        policy = setup.policy((ROOT / 'config/synology-backup.json').read_bytes())
        units = setup.definitions(policy, '/nix/store/synthetic/bin')
        unit = units[setup.ATTACHED / (setup.PREFIX + 'backup.service')].decode()
        exec_start = next(line for line in unit.splitlines() if line.startswith('ExecStart='))
        args = exec_start.split()[2:]
        with patch.object(sys, 'argv', args), patch.object(backup.os, 'geteuid', return_value=0), \
                patch.object(backup.os, 'umask'), patch.object(backup, 'require_mount'), \
                patch.object(backup, 'load_configuration', side_effect=lambda _: backup.configuration(CONFIG)), \
                patch.object(backup, 'scheduled') as scheduled:
            backup.main()
        scheduled.assert_called_once_with(Path(args[args.index('--prepare-script') + 1]))

    def test_stopping_scheduled_backup_allows_preparer_to_resume_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); preparer = root / 'application-recovery.py'
            ready = root / 'ready'; resumed = root / 'resumed'
            preparer.write_text(
                'import os, signal, time\nfrom pathlib import Path\n'
                'def stop(*_):\n'
                f' Path({str(resumed)!r}).write_text("sources resumed")\n'
                ' raise SystemExit(1)\n'
                'signal.signal(signal.SIGTERM, stop)\n'
                f'Path({str(ready)!r}).write_text(str(os.getpid()))\n'
                'time.sleep(30)\nraise SystemExit(1)\n')
            preparer.chmod(0o644)
            code = ('import importlib.util, sys; from pathlib import Path; '
                    's=importlib.util.spec_from_file_location("nas",sys.argv[1]); '
                    'm=importlib.util.module_from_spec(s); s.loader.exec_module(m); '
                    'm.backup=lambda: sys.exit(99); '
                    'm.scheduled(Path(sys.argv[2]))')
            parent = subprocess.Popen([sys.executable, '-I', '-c', code,
                                       str(ROOT / 'scripts/nas-recovery-backup.py'), str(preparer)])
            try:
                deadline = time.monotonic() + 5
                while not ready.exists() and time.monotonic() < deadline: time.sleep(0.02)
                self.assertTrue(ready.exists(), 'preparer did not start')
                parent.send_signal(signal.SIGTERM)
                self.assertEqual(parent.wait(timeout=5), 1)
                self.assertEqual(resumed.read_text(), 'sources resumed')
            finally:
                if parent.poll() is None: parent.kill(); parent.wait()
                if ready.exists() and not resumed.exists():
                    try: os.kill(int(ready.read_text()), signal.SIGKILL)
                    except ProcessLookupError: pass

    def test_scheduled_backup_only_transfers_after_successful_preparation(self):
        with tempfile.TemporaryDirectory() as temporary:
            preparer = Path(temporary) / 'application-recovery.py'
            preparer.write_text('synthetic protected preparer')
            preparer.chmod(0o644)
            for status in (0, 1, 75, -15):
                with self.subTest(status=status), patch.object(backup.os, 'geteuid', return_value=preparer.stat().st_uid), \
                        patch.object(backup.subprocess, 'Popen') as run, \
                        patch.object(backup, 'backup') as transfer:
                    run.return_value.wait.return_value = status
                    if status:
                        with self.assertRaises(SystemExit) as result: backup.scheduled(preparer)
                        self.assertEqual(result.exception.code, status if status > 0 else 1)
                        transfer.assert_not_called()
                    else:
                        backup.scheduled(preparer)
                        transfer.assert_called_once_with()
                    self.assertEqual(run.call_args.args[0][-2:], [str(preparer), 'prepare'])
                    self.assertEqual(run.call_args.args[0][1], '-I')

    def test_untrusted_scheduled_preparer_is_refused_before_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            preparer = Path(temporary) / 'application-recovery.py'
            preparer.write_text('untrusted')
            preparer.chmod(0o666)
            with patch.object(backup.subprocess, 'Popen') as run, self.assertRaises(ValueError):
                backup.scheduled(preparer)
            run.assert_not_called()

    def test_explicit_application_archive_receipt_does_not_replace_selected_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            name = 'homecompute-applications-20261124T230000.123456Z.tar'
            archive = source / name
            archive.write_bytes(b'synthetic')
            archive.chmod(0o600)
            snapshot = 'a' * 64
            output = json.dumps({'message_type': 'summary', 'snapshot_id': snapshot})
            with patch.object(backup, 'SOURCE', source), patch.object(backup, 'root_directory'), \
                    patch.object(backup, 'private_file'), patch.object(backup, 'restic', return_value=output) as restic, \
                    patch.object(backup, 'record') as record:
                backup.backup_application(name)
                restic.assert_called_once_with(['backup', '--json', '--tag',
                                               'cold-application-restore-drill', str(archive)])
                record.assert_called_once_with('last-cold-application-backup.json',
                                               {'snapshot': snapshot, 'archive': name})
                with self.assertRaisesRegex(ValueError, 'exact application'):
                    backup.backup_application('../' + name)

    def test_dedicated_share_validates(self):
        self.assertEqual(backup.configuration(CONFIG), CONFIG)

    def test_mount_only_accepts_the_selected_state_backup_configuration(self):
        path = Mock()
        path.stat.return_value.st_mode = stat.S_IFREG | 0o644
        path.stat.return_value.st_uid = 0
        path.read_text.return_value = json.dumps({**CONFIG, "hermesSshKeyFile": "/runtime/ssh-key"})
        with self.assertRaises(ValueError):
            backup.load_configuration(path)
        self.assertEqual(backup.load_configuration(path, mount_only=True), CONFIG)

    def test_ca_snapshot_can_select_dedicated_encrypted_repository(self):
        selected = backup.MOUNT / "restic-homecompute-selected"
        with patch.object(backup, "private_file"), patch.object(backup, "root_directory") as directory, \
                patch.object(backup.subprocess, "check_output") as run:
            backup.restic(["snapshots"], repository=selected)
        directory.assert_called_with(selected)
        self.assertEqual(run.call_args.kwargs["env"]["RESTIC_REPOSITORY"], str(selected))

    def test_media_traversal_and_injected_targets_refused(self):
        for share in ["immich-library", "photos", "uploads", "video", "../backup", "x/y", "x\nfoo", "x;foo"]:
            with self.subTest(share=share), self.assertRaises(ValueError):
                backup.configuration({**CONFIG, "share": share})
        for address in ["nas.local", "192.168.30.236;echo", "::1"]:
            with self.subTest(address=address), self.assertRaises(ValueError):
                backup.configuration({**CONFIG, "address": address})

    def test_credential_paths_and_unknown_fields_refused(self):
        for path in ["relative", "/run/../secret", "/run/foo\nbar", "/run/x;bad"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                backup.configuration({**CONFIG, "credentialsFile": path})
        with self.assertRaises(ValueError):
            backup.configuration({**CONFIG, "password": "forbidden"})

    def test_local_fallback_wrong_mount_or_wrong_share_refused(self):
        for entry in [
            {"target": "/", "source": "/dev/nvme0", "fstype": "ext4"},
            {"target": str(backup.MOUNT), "source": "//192.168.30.236/immich-library", "fstype": "cifs"},
            {"target": str(backup.MOUNT), "source": "//192.168.30.236/homecompute-backups", "fstype": "nfs"},
        ]:
            with patch.object(backup.subprocess, "check_output", return_value=json.dumps({"filesystems": [entry]})):
                with self.assertRaises(ValueError):
                    backup.require_mount(CONFIG)

    def test_valid_mount_checks_private_credentials(self):
        entry = {"target": str(backup.MOUNT), "source": "//192.168.30.236/homecompute-backups", "fstype": "cifs"}
        with patch.object(backup.subprocess, "check_output", return_value=json.dumps({"filesystems": [entry]})), \
                patch.object(backup, "private_file") as custody:
            backup.require_mount(CONFIG)
            custody.assert_called_once_with(Path(CONFIG["credentialsFile"]))

    def test_exact_ordered_systemd_automount_and_cifs_stack_is_admitted(self):
        target=str(backup.MOUNT)
        entries=[{'target':target,'source':'systemd-1','fstype':'autofs'},
                 {'target':target,'source':'//192.168.30.236/homecompute-backups','fstype':'cifs'}]
        with patch.object(backup.subprocess,'check_output',return_value=json.dumps({'filesystems':entries})), \
                patch.object(backup,'private_file') as custody:
            backup.require_mount(CONFIG)
            custody.assert_called_once()

    def test_foreign_reverse_duplicate_and_incomplete_mount_stacks_are_refused(self):
        target=str(backup.MOUNT)
        underlay={'target':target,'source':'systemd-1','fstype':'autofs'}
        cifs={'target':target,'source':'//192.168.30.236/homecompute-backups','fstype':'cifs'}
        for entries in [[],[underlay],[cifs,underlay],[cifs,cifs],[underlay,underlay,cifs],
                        [{**underlay,'source':'foreign'},cifs],
                        [underlay,{**cifs,'source':'//192.168.30.236/immich-library'}],
                        [underlay,{**cifs,'target':'/'}],[{**cifs,'fstype':'ext4'}]]:
            with self.subTest(entries=entries), \
                    patch.object(backup.subprocess,'check_output',return_value=json.dumps({'filesystems':entries})), \
                    patch.object(backup,'private_file') as custody:
                with self.assertRaises(ValueError):backup.require_mount(CONFIG)
                custody.assert_not_called()

    def test_existing_repo_is_never_initialized(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(backup, "REPOSITORY", Path(temporary)), \
                patch.object(backup, "restic") as restic:
            with self.assertRaises(ValueError):
                backup.initialize()
            restic.assert_not_called()

    def test_initialization_never_generates_or_replaces_a_password(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(backup, 'REPOSITORY', root / 'new-repository'), \
                    patch.object(backup, 'PASSWORD', root / 'missing-password'), \
                    patch.object(backup, 'root_directory'), \
                    patch.object(backup, 'private_file', side_effect=ValueError('password absent')) as custody, \
                    patch.object(backup, 'restic') as restic:
                with self.assertRaisesRegex(ValueError, 'password absent'): backup.initialize()
                custody.assert_called_once_with(root / 'missing-password')
                self.assertFalse((root / 'missing-password').exists())
                self.assertFalse((root / 'new-repository').exists())
                restic.assert_not_called()

    def test_symlinked_repo_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            link = Path(temporary) / "repo"
            link.symlink_to(Path(temporary) / "missing")
            with patch.object(backup, "REPOSITORY", link), patch.object(backup, "restic") as restic:
                with self.assertRaises(ValueError):
                    backup.initialize()
                restic.assert_not_called()

    def test_nonroot_never_reaches_configuration_or_mount(self):
        with patch.object(backup.os, "geteuid", return_value=1000), \
                patch("sys.argv", ["backup", "init"]), patch.object(backup, "load_configuration") as loader:
            with self.assertRaises(PermissionError):
                backup.main()
            loader.assert_not_called()

    def test_restore_requires_exact_snapshot_name_and_new_scratch_target(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(backup, "root_directory"), \
                patch.object(backup, "RESTORE_ROOT", Path(temporary)), patch.object(backup, "restic") as restic:
            for snapshot, archive, target in [
                ('latest', 'homecompute-applications-20261028T120000.000000Z.tar', Path(temporary) / 'new'),
                ('a' * 64, '../other.tar', Path(temporary) / 'new'),
                ('a' * 64, 'homecompute-applications-20261028T120000.000000Z.tar', Path('/srv/state/immich')),
                ('a' * 64, 'homecompute-applications-20261028T120000.000000Z.tar', Path(temporary)),
            ]:
                with self.subTest(snapshot=snapshot, archive=archive), self.assertRaises(ValueError):
                    backup.restore_application(snapshot, archive, target)
            restic.assert_not_called()

    @unittest.skipUnless(os.geteuid() == 0 and shutil.which("restic"), "real root/Restic integration")
    def test_real_encrypted_init_snapshot_and_restore_without_nas_or_production(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            state = directory / "private"
            repository = directory / "repo"
            state.mkdir(mode=0o700)
            password = state / "restic-password"
            password.write_text("synthetic-test-password\n")
            password.chmod(0o600)
            with patch.object(backup, "STATE", state), patch.object(backup, "PASSWORD", state / "restic-password"), \
                    patch.object(backup, "REPOSITORY", repository):
                backup.initialize()
                backup.proof()
                result = json.loads((state / "last-restore-proof.json").read_text())
                self.assertEqual(result["bytes"], 128)
                self.assertTrue(result["matched"])
                self.assertEqual((state / "restic-password").stat().st_mode & 0o777, 0o600)
                with self.assertRaises(ValueError):
                    backup.initialize()


if __name__ == "__main__":
    unittest.main()
