#!/usr/bin/env python3
"""Reattach the existing owner credential and its exact pre-upgrade grants."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat


ROOT = Path(__file__).resolve().parents[1]
NAME = 'hermes-personal-v2'
SANDBOX_ID = 'e8d53613-d87b-4b86-b24f-43499015eed6'
PROVIDER = NAME + '-mcp-homecompute'
PROVIDER_ID = '17a27c0e-f934-41d5-a744-785026a7754f'
GATEWAY = ['openshell', '-g', 'nemoclaw']
POLICY_GET = GATEWAY + ['policy', 'get', NAME, '--base', '-o', 'json']
POLICY_SHA256 = '3ad11783b282df6c06ac98fb5ef53ae0e033649cddf9e226112dd610ec29ddfc'
GRANTS = ('mcp_bridge_homecompute', 'homecompute_speech', 'homecompute_transcription')


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def policy_candidate(before, previous, mcp, speech):
    selected = previous['network_policies']
    if mcp.network_candidate(previous, NAME) != previous or speech.policy_candidate(previous, NAME) != previous:
        raise ValueError('Prior runtime grants differ from the source-owned declarations')
    after = {**before, 'network_policies': dict(before['network_policies'])}
    for key in GRANTS:
        if key in before['network_policies'] and before['network_policies'][key] != selected[key]:
            raise ValueError('A current policy grant differs from the exact previous owner grant')
        after['network_policies'][key] = selected[key]
    return after


def retain(path, value):
    content = json.dumps(value, sort_keys=True)
    try:
        with path.open('x') as stream:
            stream.write(content)
    except FileExistsError:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or path.read_text() != content):
            raise ValueError('Retained policy evidence differs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--apply-plan')
    args = parser.parse_args()
    home = Path.home()
    mcp = load('connect-hermes-mcp')
    load('setup-hermes-mcp').published(args.revision)
    if mcp.call(['git', '-C', str(ROOT), 'status', '--porcelain', '--untracked-files=no']).strip():
        raise ValueError('Clean published release required')
    mcp.gates()

    receipt = home / '.local/state/homecompute/hermes-speech' / NAME / 'policy-after.json'
    info = receipt.lstat()
    if (receipt.resolve() != receipt or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError('Protected prior owner policy required')
    raw = receipt.read_bytes()
    if hashlib.sha256(raw).hexdigest() != POLICY_SHA256:
        raise ValueError('Prior owner policy digest differs')
    live = json.loads(mcp.call(GATEWAY + ['sandbox', 'get', NAME, '-o', 'json']))
    if live['id'] != SANDBOX_ID or live['phase'] != 'Ready':
        raise ValueError('Exact Ready replacement sandbox required')
    providers = json.loads(mcp.call(GATEWAY + ['provider', 'list', '--output', 'json']))
    matches = [row for row in providers if row['name'] == PROVIDER]
    if (len(matches) != 1 or matches[0]['id'] != PROVIDER_ID or matches[0]['type'] != 'nemoclaw-mcp-v1'
            or matches[0]['credential_keys'] != [mcp.KEY]):
        raise ValueError('Existing owner MCP credential identity differs')
    attached = mcp.ANSI.sub('', mcp.call(GATEWAY + ['sandbox', 'provider', 'list', NAME]))
    already_attached = any(line.split() and line.split()[0] == PROVIDER for line in attached.splitlines())
    before = json.loads(mcp.call(POLICY_GET))['policy']
    after = policy_candidate(before, json.loads(raw), mcp, load('setup-hermes-speech'))
    plan = {'revision': args.revision, 'sandbox_id': SANDBOX_ID, 'provider_id': PROVIDER_ID,
            'already_attached': already_attached, 'before': before, 'after': after}
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    if args.apply_plan is not None:
        if args.apply_plan != digest:
            raise ValueError('Reviewed policy plan changed')
        work = home / '.local/state/hermes-v1-state-proof.VIRTgK'
        if work.resolve() != work or work.stat().st_uid != os.getuid() or stat.S_IMODE(work.stat().st_mode) != 0o700:
            raise ValueError('Protected recovery directory required')
        os.umask(0o077)
        retain(work / ('mcp-policy-' + digest + '.json'), plan)
        proposed = work / ('mcp-policy-target-' + digest + '.json')
        retain(proposed, after)
        if json.loads(mcp.call(POLICY_GET))['policy'] != before:
            raise ValueError('Native policy changed during preparation')
        if not already_attached:
            mcp.call(GATEWAY + ['sandbox', 'provider', 'attach', NAME, PROVIDER])
        if before != after:
            mcp.call(GATEWAY + ['policy', 'set', NAME, '--policy', str(proposed), '--wait', '--timeout', '45'])
        if json.loads(mcp.call(POLICY_GET))['policy'] != after:
            raise ValueError('Native policy readback differs')
        attached = mcp.ANSI.sub('', mcp.call(GATEWAY + ['sandbox', 'provider', 'list', NAME]))
        if not any(line.split() and line.split()[0] == PROVIDER for line in attached.splitlines()):
            raise ValueError('Existing scoped provider attachment did not verify')
    print(json.dumps({'applied': args.apply_plan is not None, 'plan_sha256': digest,
                      'provider': PROVIDER, 'grants': list(GRANTS)}))


if __name__ == '__main__':
    main()
