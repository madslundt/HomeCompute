#!/usr/bin/env python3
"""Admit the Hermes owner to the existing private bridge; default prints a plan."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STATE = Path('/var/lib/homecompute-hermes-mcp')
ADAPTER = 'homecompute-openclaw-adapter.service'
FILES = {
    'scripts/openclaw-communication.py': (
        Path('/opt/homecompute/openclaw-communication/scripts/openclaw-communication.py'),
        'ec1645627758027ba8dd9ae9673445827bdecc7288ef51250bdd6a2d3cacd194'),
    'scripts/openclaw_capabilities.py': (
        Path('/opt/homecompute/openclaw-communication/scripts/openclaw_capabilities.py'),
        'a9042fd34ce57f8787163921bd8a64048aea1c9dffcb890d5956b82c52d64c24'),
    'scripts/setup-native-capabilities.py': (
        Path('/opt/homecompute/native-capabilities/setup-native-capabilities.py'),
        'ccaf6a57bf6b6839f37fd8eed5d32f58d71c52049450708ee167d5346a8e1998'),
    'deploy/codex-worker/mcp_adapter.py': (
        Path('/opt/homecompute/openclaw-communication/deploy/codex-worker/mcp_adapter.py'),
        '02c1ffbc3a3e835fdc2a81a0e54b2e45d8857abd955c588709eeadbd3e4f27ec'),
}
# Exact previously published Home Core content observed during LiteLLM rollout
# (the source file at revision 040bb71). Accept it as an installer preimage so
# the guarded transaction can replace it with the selected release. The
# scoped operator rollout also accepts the two exact retirement preimages
# from f8841fc1 and the capabilities facade from d2cfff0f.
COMPATIBLE_PREIMAGES = {
    # Installed hashes match both the active receipt and published 58ca0f17.
    'scripts/openclaw-communication.py': {
        'd2a9f6d3e469a4e24359c68d8fe822bd7227bcc9962676e999892fc8f7ec37df',
        'f5e0a337813639fceed107e73e59065559059c7d97fa51245a1f6b828e5a86cf',
    },
    'scripts/setup-native-capabilities.py': {
        'fa652f8676f45dd120d3c532b5d7f6b2b749f69035176ba7ca81f55cf1fbc18e',
        '101269005440ef42de3c8318ea49258e86688bdd36ead6594098871593d526a0',
        'f71e3c34d954fdc686d22bda8bc9b678d4b96d1ea455e3560ca574fd595b4159',
    },
    # Exact adapter sources recorded in the applied receipt for published
    # revision 67ae681be1a3491d115f996e86b6f84a5c431fa1. Accept them only as
    # preimages so the guarded upgrade can replace them with the selected source.
    'scripts/openclaw_capabilities.py': {
        'd3c9bd1c393cf1704e819d74ad39cbaf2db1913dc58dd0cde00935c622e05711',
        '817151a40db0870e0993e4645a1b64d0e19a9cdcb700470842dc6335619f939b',
        'fd60bb7cd50333804dd7d3611387a37a7de939605d2ad1bf2f85f676d47b633a',
        # Exact published proposals-and-restarts facade from 802e3416.
        '0b868cf34411fb0f91a2993f915295b0d882e9206895b1c0e0b133529e285547',
    },
    'deploy/codex-worker/mcp_adapter.py': {
        'a2a3b32883a76aef7f26b90cee98d177377c71b7d6438732b311dddb912b9c79',
        '1f6916ffb67e8bc3994388df41cef6298093126b93490f69aa1cabadccfc4ad0',
    },
}


# The independent Caddy upgrade f5fb1db9 installed this exact native setup
# helper while the Hermes receipt from 3721d075 still recorded its predecessor.
NATIVE_SETUP_RECEIPT_TRANSITION = (
    '101269005440ef42de3c8318ea49258e86688bdd36ead6594098871593d526a0',
    '989f0ecd99d870a8fceb192898528820c8f63a5b54e5da5a4bd27ca818898c67',
)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def call(args: list[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError('fixed Hermes bridge operation failed; inspect private state')
    return result.stdout.strip()


def adapter_state() -> str:
    result = subprocess.run(['systemctl', 'is-active', ADAPTER], capture_output=True,
                            text=True, timeout=30)
    state = result.stdout.strip()
    if state not in {'active', 'inactive', 'failed', 'activating'}:
        raise ValueError('adapter state is not recognized')
    if state == 'active' and result.returncode != 0:
        raise ValueError('adapter state could not be verified')
    return state


def native():
    spec = importlib.util.spec_from_file_location('native_setup', ROOT / 'scripts/setup-native-capabilities.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def published(revision: str) -> None:
    if len(revision) != 40 or any(c not in '0123456789abcdef' for c in revision):
        raise ValueError('full published revision required')
    if call(['git', '-C', str(ROOT), 'rev-parse', 'HEAD']) != revision:
        raise ValueError('selected checkout revision differs')
    call(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', revision, 'origin/master'])
    call(['git', '-C', str(ROOT), 'diff', '--exit-code', 'HEAD', '--', *FILES,
          'scripts/setup-hermes-mcp.py', 'scripts/connect-hermes-mcp.py',
          'scripts/openclaw_capabilities.py',
          'deploy/hermes/skills/homecompute-household/SKILL.md',
          'deploy/hermes/skills/android-gateway/SKILL.md'])


def plan(module, revision: str, *, retire_openclaw: bool = False) -> dict:
    module.regular(module.TOKENS, module.pwd.getpwnam('homecompute-openclaw').pw_uid, 0o600)
    files = {}
    for name, (target, previous) in FILES.items():
        module.regular(target, 0)
        before, after = digest(target.read_bytes()), digest((ROOT / name).read_bytes())
        if before not in {previous, after, *COMPATIBLE_PREIMAGES.get(name, set())}:
            raise ValueError('installed source differs from the reviewed preimage; preserve and reconcile drift')
        files[name] = {'before': before, 'after': after}
    reviewed = {'revision': revision, 'files': files, 'credential_file_sha256': digest(module.TOKENS.read_bytes())}
    if retire_openclaw:
        reviewed['retire_openclaw'] = True
    return reviewed


def tools_for(token: str, *, expect_denied: bool = False) -> list[dict]:
    connection = http.client.HTTPConnection('127.0.0.1', 18793, timeout=15)
    try:
        # A Type=simple unit is active before Python has imported its facades and
        # bound the listener. Wait for the socket, without retrying an RPC verdict.
        for attempt in range(50):
            try:
                connection.connect()
                break
            except ConnectionRefusedError:
                connection.close()
                if attempt == 49:
                    raise
                time.sleep(0.1)
        connection.request('POST', '/mcp', json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
                           {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                            'Accept': 'application/json, text/event-stream'})
        response = connection.getresponse()
        raw = response.read(262145)
        if expect_denied:
            if response.status != 401:
                raise ValueError('retired OpenClaw credential was not denied')
            return []
        if response.status != 200 or len(raw) > 262144:
            raise ValueError('Hermes bridge authentication failed')
        tools = json.loads(raw)['result']['tools']
        if not isinstance(tools, list):
            raise ValueError('MCP tool list is invalid')
        return tools
    finally:
        connection.close()


def probe(module) -> None:
    tokens = json.loads(module.TOKENS.read_bytes())
    tools = tools_for(tokens['hermes-owner'])
    names = {row['name'] for row in tools}
    if not {'homecompute_school_discover', 'homecompute_school_attachment_read',
            'homecompute_school_post_attachment_read',
            'homecompute_shopping_search', 'homecompute_system_read',
            'homecompute_ha_propose'} <= names:
        raise ValueError('required household services unavailable')
    android_read = {'homecompute_android_status', 'homecompute_android_screen', 'homecompute_android_apps',
                    'homecompute_android_visible_text', 'homecompute_android_screenshot'}
    android_actions = {'homecompute_android_launch_app', 'homecompute_android_tap', 'homecompute_android_swipe',
                       'homecompute_android_type_text', 'homecompute_android_navigation_key'}
    if not (android_read | android_actions) <= names:
        raise ValueError('Android MCP tools unavailable')
    if names & {'homecompute_ha_execute', 'homecompute_ha_approve', 'homecompute_maintenance_run'}:
        raise ValueError('unexpected privileged Hermes tool')
    openbot_tools = tools_for(tokens['openbot-android'])
    if {row.get('name') for row in openbot_tools} != android_read | android_actions:
        raise ValueError('OpenBot Android principal tool set differs from the scoped tablet grant')
    if any(not row.get('annotations', {}).get('readOnlyHint') for row in openbot_tools
           if row.get('name') in android_read):
        raise ValueError('OpenBot Android read tools are not marked read-only')
    if any(row.get('annotations', {}).get('readOnlyHint') for row in openbot_tools
           if row.get('name') in android_actions):
        raise ValueError('OpenBot Android interaction tools are not marked as actions')
    if any(row.get('name') in {'homecompute_android_send_sms', 'homecompute_android_send_message'}
           for row in openbot_tools):
        raise ValueError('automatic Android messaging is outside the admitted grant')
    if 'openbot-maintenance' in tokens:
        maintenance_tools = tools_for(tokens['openbot-maintenance'])
        names = {row.get('name') for row in maintenance_tools}
        expected = {'homecompute_maintenance_prepare', 'homecompute_maintenance_preparation',
                    'homecompute_maintenance_list', 'homecompute_maintenance_status',
                    'homecompute_maintenance_run', 'homecompute_maintenance_proposal',
                    'homecompute_systems', 'homecompute_system_read'}
        if names != expected:
            raise ValueError('OpenBot maintenance principal must expose only host reads and bounded maintenance tools')


def apply(module, reviewed: dict, expected: str, *, admit_openbot_maintenance: bool = False,
          revoke_openbot_maintenance: bool = False) -> dict:
    if digest(json.dumps(reviewed, sort_keys=True).encode()) != expected:
        raise ValueError('reviewed plan changed')
    retire_openclaw = reviewed.get('retire_openclaw') is True
    previous_openclaw = json.loads(module.TOKENS.read_bytes()).get('openclaw') if retire_openclaw else None
    module.directory(STATE, 0o700)
    receipt_path = STATE / 'receipt.json'
    receipt = None
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_bytes())
        if receipt['state'] == 'applied':
            if digest(module.TOKENS.read_bytes()) != receipt['tokens_sha256']:
                raise ValueError('later credential changes block installation replacement')
            stale = {name: row for name, row in reviewed['files'].items()
                     if row['before'] != receipt['files'].get(name)}
            native_setup = 'scripts/setup-native-capabilities.py'
            if stale and not (set(stale) == {native_setup}
                              and (receipt['files'].get(native_setup), stale[native_setup]['before'])
                              == NATIVE_SETUP_RECEIPT_TRANSITION
                              and stale[native_setup]['before'] == stale[native_setup]['after']):
                raise ValueError('installed source differs from the active receipt')
            if (not stale and all(row['before'] == row['after'] for row in reviewed['files'].values())
                    and not admit_openbot_maintenance and not revoke_openbot_maintenance
                    and previous_openclaw is None):
                probe(module)
                return receipt
    state = adapter_state()
    if state != 'active' and not (receipt and receipt.get('state') == 'rolled-back'
                                  and state in {'inactive', 'failed', 'activating'}):
        raise ValueError('existing adapter must be active outside guarded rollback recovery')
    backup = STATE / str(time.time_ns())
    module.directory(backup, 0o700)
    paths = {name: target for name, (target, _) in FILES.items()}
    paths['tokens'] = module.TOKENS
    metadata = {}
    for index, (name, target) in enumerate(paths.items()):
        info = target.stat()
        metadata[name] = {'backup': str(index), 'uid': info.st_uid, 'gid': info.st_gid,
                          'mode': info.st_mode & 0o777}
        module.write(backup / str(index), target.read_bytes(), mode=0o600)
    module.write(backup / 'metadata.json', json.dumps(metadata).encode(), mode=0o600)
    call(['systemctl', 'stop', ADAPTER])
    try:
        if plan(module, reviewed['revision'], retire_openclaw=retire_openclaw) != reviewed:
            raise ValueError('installed state changed during preparation')
        for name, (target, _) in FILES.items():
            row = metadata[name]
            module.write(target, (ROOT / name).read_bytes(), row['uid'], row['gid'], row['mode'])
        module.native_tokens(admit_hermes=True, admit_openbot_android=True,
                             admit_openbot_maintenance=admit_openbot_maintenance,
                             revoke_openbot_maintenance=revoke_openbot_maintenance, retire_openclaw=retire_openclaw)
        tokens = json.loads(module.TOKENS.read_bytes())
        if (admit_openbot_maintenance and 'openbot-maintenance' not in tokens
                or revoke_openbot_maintenance and 'openbot-maintenance' in tokens):
            raise ValueError('OpenBot maintenance credential transition did not verify')
        if retire_openclaw and 'openclaw' in tokens:
            raise ValueError('OpenClaw credential was retained')
        call(['systemctl', 'start', ADAPTER])
        probe(module)
        if previous_openclaw is not None:
            tools_for(previous_openclaw, expect_denied=True)
        receipt = {'state': 'applied', 'revision': reviewed['revision'], 'plan_sha256': expected,
                   'backup': str(backup), 'files': {name: row['after'] for name, row in reviewed['files'].items()},
                   'tokens_sha256': digest(module.TOKENS.read_bytes())}
        if retire_openclaw:
            receipt['retired_openclaw'] = True
        module.write(STATE / 'receipt.json', json.dumps(receipt, sort_keys=True).encode(), mode=0o600)
        return receipt
    except BaseException:
        call(['systemctl', 'stop', ADAPTER])
        for name, target in paths.items():
            row = metadata[name]
            module.write(target, (backup / row['backup']).read_bytes(), row['uid'], row['gid'], row['mode'])
        call(['systemctl', 'start', ADAPTER])
        raise


def rollback(module) -> dict:
    module.regular(STATE / 'receipt.json', 0, 0o600)
    receipt = json.loads((STATE / 'receipt.json').read_bytes())
    if receipt['state'] != 'applied':
        raise ValueError('active installation receipt required')
    restore = {}
    preserve = []
    for name, (target, _) in FILES.items():
        module.regular(target, 0)
        current = digest(target.read_bytes())
        desired = digest((ROOT / name).read_bytes())
        if current == receipt['files'][name]:
            restore[name] = True
        elif current == desired:
            # A newer, published revision may already have installed this file.
            # Preserve it while rolling back only the files owned by this receipt.
            restore[name] = False
            preserve.append(name)
        else:
            raise ValueError('later source changes block rollback')
    if digest(module.TOKENS.read_bytes()) != receipt['tokens_sha256']:
        raise ValueError('later credential changes block rollback')
    backup = Path(receipt['backup'])
    if backup.parent != STATE:
        raise ValueError('private rollback directory required')
    metadata = json.loads((backup / 'metadata.json').read_bytes())
    call(['systemctl', 'stop', ADAPTER])
    for name, target in {**{name: target for name, (target, _) in FILES.items()}, 'tokens': module.TOKENS}.items():
        if name in restore and not restore[name]:
            continue
        row = metadata[name]
        module.write(target, (backup / row['backup']).read_bytes(), row['uid'], row['gid'], row['mode'])
    call(['systemctl', 'start', ADAPTER])
    receipt['state'] = 'rolled-back'
    receipt['preserved_source_files'] = preserve
    module.write(STATE / 'receipt.json', json.dumps(receipt, sort_keys=True).encode(), mode=0o600)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--apply', action='store_true')
    actions.add_argument('--rollback', action='store_true')
    actions.add_argument('--export-credential', action='store_true', help='private pipe to the guest connector only')
    actions.add_argument('--export-openbot-android-credential', action='store_true',
                         help='private pipe to OpenBot MCP settings only')
    actions.add_argument('--export-openclaw-credential', action='store_true',
                         help='private pipe to OpenClaw LiteLLM MCP settings only')
    actions.add_argument('--export-openbot-maintenance-credential', action='store_true',
                         help='private pipe to the isolated OpenBot operator server only')
    parser.add_argument('--admit-openbot-maintenance', action='store_true',
                        help='add the maintenance-only principal; configure only on the isolated operator server')
    parser.add_argument('--revoke-openbot-maintenance', action='store_true',
                        help='remove the isolated OpenBot maintenance principal during an applied source update')
    parser.add_argument('--retire-openclaw', action='store_true',
                        help='review or apply removal of the OpenClaw native principal')
    parser.add_argument('--expected-plan-sha256')
    args = parser.parse_args()
    try:
        if args.retire_openclaw and (args.rollback or args.export_credential or
                args.export_openbot_android_credential or args.export_openclaw_credential or
                args.export_openbot_maintenance_credential or args.admit_openbot_maintenance or
                args.revoke_openbot_maintenance):
            raise ValueError('review OpenClaw retirement as a separate operation')
        module = native(); module.guard(); published(args.revision)
        os.umask(0o077)
        descriptor = os.open('/var/lib/homecompute/deploy.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.export_credential:
                module.regular(module.TOKENS, module.pwd.getpwnam('homecompute-openclaw').pw_uid, 0o600)
                sys.stdout.write(json.loads(module.TOKENS.read_bytes())['hermes-owner'])
                return 0
            if args.export_openbot_android_credential:
                module.regular(module.TOKENS, module.pwd.getpwnam('homecompute-openclaw').pw_uid, 0o600)
                sys.stdout.write(json.loads(module.TOKENS.read_bytes())['openbot-android'])
                return 0
            if args.export_openclaw_credential:
                module.regular(module.TOKENS, module.pwd.getpwnam('homecompute-openclaw').pw_uid, 0o600)
                sys.stdout.write(json.loads(module.TOKENS.read_bytes())['openclaw'])
                return 0
            if args.export_openbot_maintenance_credential:
                module.regular(module.TOKENS, module.pwd.getpwnam('homecompute-openclaw').pw_uid, 0o600)
                sys.stdout.write(json.loads(module.TOKENS.read_bytes())['openbot-maintenance'])
                return 0
            if (args.admit_openbot_maintenance or args.revoke_openbot_maintenance) and not args.apply:
                raise ValueError('OpenBot maintenance admission or revocation requires --apply')
            if args.admit_openbot_maintenance and args.revoke_openbot_maintenance:
                raise ValueError('OpenBot maintenance admission and revocation conflict')
            if args.rollback:
                result = rollback(module)
            else:
                reviewed = plan(module, args.revision, retire_openclaw=args.retire_openclaw)
                result = (apply(module, reviewed, args.expected_plan_sha256,
                                admit_openbot_maintenance=args.admit_openbot_maintenance,
                                revoke_openbot_maintenance=args.revoke_openbot_maintenance) if args.apply else
                          {**reviewed, 'plan_sha256': digest(json.dumps(reviewed, sort_keys=True).encode())})
            print(json.dumps(result, sort_keys=True))
            return 0
        finally:
            os.close(descriptor)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print('Hermes MCP setup refused (' + type(error).__name__ +
              '); preserve private state and reconcile the exact plan.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
