#!/usr/bin/env python3
"""Read verified maintenance receipts on Core, collect a local Git proposal on the Mac."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_image_policy import PINS, PATCH_SERVICES, collectable_image
from core_update_build import lock_identity
from docker_image_updates import reference
from infrastructure_maintenance import NIX_GUARD, STAGED_LOCK, identifier, root_json, trusted_path
from infrastructure_update_policy import classify_plan, classify_version

REMOTE = '/opt/homecompute/infrastructure-maintenance/core_update_pins.py'
LABEL = 'dk.homecompute.update-pins'
DOCKER = Path('/var/lib/homecompute-docker-maintenance')
MCP = Path('/var/lib/homecompute-mcp-maintenance')
STATE = Path('/var/lib/homecompute-infrastructure-maintenance')
RECIPES = {'aula-mcp': 'aula.Dockerfile', 'tilbudstrolden-mcp': 'tilbudstrolden.Dockerfile'}


def live_image(name):
    fields = '{{.Image}} {{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}'
    result = subprocess.check_output(['/run/current-system/sw/bin/docker', 'inspect', '--format', fields, name],
                                     timeout=15).decode().split()
    if result[1:] not in (['true', 'healthy'], ['true', 'none']):
        raise ValueError('maintenance result no longer healthy')
    return result[0]


def export():
    if os.geteuid() or socket.gethostname() != 'home-core':
        raise ValueError('root on home-core required')
    result = {'images': {}, 'mcps': {}}
    with sqlite3.connect(f'file:{STATE}/plans.sqlite?mode=ro', uri=True) as db:
        for plan_id, encoded in db.execute("SELECT id,plan FROM plans WHERE status='succeeded' ORDER BY rowid DESC"):
            plan = json.loads(encoded)
            if plan['policy']['target'] != 'home-core' or plan.get('requires_approval'):
                continue
            if classify_plan(plan['policy'])['classification'] != 'routine':
                continue
            if NIX_GUARD.exists():
                guard = root_json(NIX_GUARD, 0)
                if guard['plan_id'] == plan_id:
                    if (not STAGED_LOCK.fullmatch(guard['lock']) or str(Path('/run/current-system').resolve()) != guard['candidate']
                            or plan['steps'][0][-1] != guard['candidate']):
                        raise ValueError('maintained generation mismatch')
                    data = trusted_path(guard['lock'], 0).read_bytes()
                    if hashlib.sha256(data).hexdigest() != guard['sha256']:
                        raise ValueError('maintained lock changed')
                    result['lock'] = data.decode()
            for step in plan['steps']:
                if len(step) != 3 or step[1] != 'apply':
                    continue
                if step[0] == '/usr/local/libexec/homecompute-docker-maintenance':
                    op = identifier(step[2])
                    marker = DOCKER / (op + '.active')
                    if not marker.exists():
                        continue
                    record = root_json(DOCKER / (op + '.json'), 0)
                    name, pin = record['container'], record['candidate']
                    if name in result['images']:
                        continue
                    if (record['status'] != 'complete' or record['id'] != op or record['host'] != 'home-core'
                            or root_json(marker, 0) != dict(container=name, candidate=pin)
                            or not collectable_image(name, reference(pin)) or live_image(name) != record['candidate_image']):
                        raise ValueError('image receipt mismatch')
                    result['images'][name] = pin
                elif step[0] == '/usr/local/libexec/homecompute-mcp-maintenance':
                    directory = MCP / identifier(step[2])
                    value = root_json(directory / 'candidate.json', 0)
                    name = value['component']
                    if name in result['mcps']:
                        continue
                    check = root_json(directory / 'result.json', 0)
                    if (name not in RECIPES or check.get('verified') is not True or check['candidate_id'] != step[2]
                            or check['image'] != value['image'] or live_image('homecompute-automation-' + name + '-1') != value['image']):
                        raise ValueError('MCP receipt mismatch')
                    result['mcps'][name] = value['commit']
    return result


def project(receipt, read):
    """Only known inputs may change. Do not copy runtime files, labels or environments."""
    changes = {}
    if 'lock' in receipt:
        candidate = receipt['lock']
        previous = read('flake.lock')
        if lock_identity(json.loads(candidate)) != lock_identity(json.loads(previous)):
            raise ValueError('lock origins diverged')
        changes['flake.lock'] = candidate
    for name, pin in receipt['images'].items():
        filename, key, repo = PINS[name]
        ref = reference(pin)
        if not ref['digest'] or not collectable_image(name, ref):
            raise ValueError('unqualified image')
        content = changes.get(filename) or read(filename)
        prefix = '^' + key + '=' if key else r'^ +image: +'
        matches = [old for old in re.findall(prefix + r'(\S+)$', content, re.M)
                   if reference(old)['repository'] == repo]
        if len(matches) != 1:
            raise ValueError('ambiguous image source')
        old = matches[0]
        prior = reference(old)
        if prior == ref:
            continue
        def split(tag):
            match = re.fullmatch(r'v?(\d+\.\d+\.\d+)([-_.][a-zA-Z0-9._-]+)?', tag)
            if not match:
                raise ValueError('unversioned image')
            return match.groups()
        a, variant = split(prior['tag'])
        b, new_variant = split(ref['tag'])
        if name in PATCH_SERVICES and a.rsplit('.', 1)[0] != b.rsplit('.', 1)[0]:
            raise ValueError('only verified patches on this service')
        if (prior['registry'] != ref['registry'] or not prior['digest'] or variant != new_variant
                or classify_version(a, b, 'semver')['classification'] != 'routine' or content.count(old) != 1):
            raise ValueError('source version diverged')
        # Preserve the source's short or fully-qualified repository spelling.
        projected = old.split('@')[0].rsplit(':', 1)[0] + ':' + ref['tag'] + '@' + ref['digest']
        changes[filename] = content.replace(old, projected)
        if name in {'homecompute-mattermost-proxy-1', 'homecompute-mattermost-mattermost-1'}:
            setup = changes.get('scripts/setup-mattermost.py') or read('scripts/setup-mattermost.py')
            if setup.count(old) != 1:
                raise ValueError('Mattermost installer pin diverged')
            changes['scripts/setup-mattermost.py'] = setup.replace(old, projected)
    for name, commit in receipt['mcps'].items():
        if not re.fullmatch('[a-f0-9]{40}', commit):
            raise ValueError('invalid MCP commit')
        path = 'deploy/automation/' + RECIPES[name]
        previous, = re.findall(r'git fetch --depth 1 origin ([a-f0-9]{40})', read(path))
        for filename in (path, 'deploy/automation/production.yaml', 'config/docker-image-tracking.json'):
            text = changes.get(filename) or read(filename)
            if text.count(previous) != 1:
                raise ValueError('MCP pins diverged')
            changes[filename] = text.replace(previous, commit)
    return {path: text for path, text in changes.items() if text != read(path)}


def collect(repo):
    raw = subprocess.check_output(['ssh', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes', '-oConnectTimeout=10',
                                   'home-core', 'sudo', '-n', 'python3', '-I', '-B', REMOTE, '--export'], timeout=90)
    if len(raw) > 524288:
        raise ValueError('oversized receipt')
    receipt = json.loads(raw)
    if not any(receipt.values()):
        print('No pending automatic pins')
        return
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / 'index'), GIT_TERMINAL_PROMPT='0')
        def git(*args, data=None):
            return subprocess.check_output(['git', '-C', str(repo), *args], input=data, env=env, timeout=90)
        git('fetch', '--no-write-fetch-head', '--no-tags', 'origin', 'refs/heads/master:refs/remotes/origin/master')
        base = git('rev-parse', 'origin/master').decode().strip()
        changes = project(receipt, lambda p: git('show', base + ':' + p).decode())
        if not changes:
            print('Source already includes the maintained pins')
            return
        git('read-tree', base)
        for filename, text in changes.items():
            mode = git('ls-tree', base, '--', filename).decode().split()[0]
            if mode not in {'100644', '100755'}:
                raise ValueError('regular source files required')
            blob = git('hash-object', '-w', '--stdin', data=text.encode()).decode().strip()
            git('update-index', '--cacheinfo', mode, blob, filename)
        git('diff', '--cached', '--check', base)
        tree = git('write-tree').decode().strip()
        branch = 'refs/heads/codex/home-core-pins-' + tree[:12]
        if not git('for-each-ref', branch):
            commit = git('commit-tree', tree, '-p', base, '-m', 'Reconcile verified home-core maintenance pins').decode().strip()
            git('update-ref', branch, commit, '0' * 40)
        print(branch)


def install(repo):
    root = Path.home() / 'Library/Application Support/HomeCompute/maintenance'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    plist = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
    if plist.is_symlink() or plist.exists():
        raise ValueError('unload and review existing LaunchAgent first')
    for name in ('core_update_pins.py', 'core_image_policy.py', 'core_update_build.py', 'docker_image_updates.py',
                 'infrastructure_maintenance.py', 'infrastructure_update_policy.py'):
        source = Path(__file__).with_name(name)
        data = source.read_bytes()
        if data != subprocess.check_output(['git', '-C', str(source.parent), 'show', 'HEAD:scripts/' + name]):
            raise ValueError('committed collector required')
        (root / name).write_bytes(data)
    plist.write_bytes(plistlib.dumps(dict(Label=LABEL, RunAtLoad=True, StartInterval=3600,
        ProgramArguments=[sys.executable, '-I', '-B', str(root / 'core_update_pins.py'), '--collect', str(repo)],
        StandardOutPath=str(root / 'collector.log'), StandardErrorPath=str(root / 'collector.err'))))
    subprocess.run(['launchctl', 'bootstrap', f'gui/{os.getuid()}', str(plist)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--export', action='store_true')
    group.add_argument('--collect', type=Path)
    group.add_argument('--install', type=Path)
    args = parser.parse_args()
    if args.export:
        print(json.dumps(export()))
    elif args.collect:
        collect(args.collect.resolve())
    else:
        install(args.install.resolve())
