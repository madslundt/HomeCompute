#!/usr/bin/env python3
"""Create a Hermes-only LiteLLM key and stream it directly into the guest.

Run from the operator workstation. The master key remains inside LiteLLM,
the generated virtual key is held only in process memory, and the guest file
is created without printing the key or placing it in an argument.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HOST_KEY = str(Path.home() / ".ssh/id_ed25519_ai-services-01")
GUEST = "hermes-operator@10.77.20.2"
MODELS = ["automation-moe", "local-only"]
OWNER = "hermes-agent"
DESTINATION = "/home/hermes-operator/.config/homecompute-hermes/secrets/litellm-agent-owner"
CORE_SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "home-core",
            "sudo -n docker exec -i homecompute-control-plane-litellm-1 python3 -"]
GUEST_SSH = ["ssh", "-J", "home-core", "-o", "BatchMode=yes", "-o",
             "StrictHostKeyChecking=yes", "-i", HOST_KEY, GUEST]

LITELLM_SCRIPT = f'models = {MODELS!r}\n' + r'''import hashlib, json, urllib.parse, urllib.request
master = open('/run/secrets/litellm_master_key', encoding='utf-8').read().strip()
catalog = urllib.request.Request('http://127.0.0.1:4000/v1/models',
    headers={'Authorization': 'Bearer ' + master})
with urllib.request.urlopen(catalog, timeout=30) as response:
    available = {row['id'] for row in json.load(response)['data']}
if models[0] not in available:
    raise RuntimeError('LiteLLM bootstrap model is unavailable')
models = [model for model in models if model in available]
body = {'models': models, 'key_alias': 'hermes-agent',
        'user_id': 'hermes-agent', 'duration': None,
        'object_permission': {'mcp_access_groups': ['all-harness-mcps']},
        'metadata': {'purpose': 'Hermes harness; private text aliases and full LiteLLM MCP catalog'}}
request = urllib.request.Request('http://127.0.0.1:4000/key/generate',
    data=json.dumps(body).encode(),
    headers={'Authorization': 'Bearer ' + master, 'Content-Type': 'application/json'})
result = json.load(urllib.request.urlopen(request, timeout=30))
key = result.get('key')
if not isinstance(key, str) or not key.startswith('sk-') or any(c.isspace() for c in key):
    raise RuntimeError('LiteLLM returned an invalid key')
query = urllib.parse.urlencode({'key': hashlib.sha256(key.encode()).hexdigest()})
check = urllib.request.Request('http://127.0.0.1:4000/key/info?' + query,
    headers={'Authorization': 'Bearer ' + master})
info = json.load(urllib.request.urlopen(check, timeout=30)).get('info', {})
permission = info.get('object_permission') or {}
groups = permission.get('mcp_access_groups') if isinstance(permission, dict) else None
if groups != ['all-harness-mcps'] or sorted(info.get('models') or []) != models:
    raise RuntimeError('Hermes LiteLLM key MCP scope did not verify')
print(json.dumps({'key': key, 'models': info.get('models'),
                  'user_id': info.get('user_id'), 'expires': info.get('expires'),
                  'mcp_access_groups': groups}))
'''

RECONCILE_SCRIPT = r'''import json, urllib.parse, urllib.request
master = open('/run/secrets/litellm_master_key', encoding='utf-8').read().strip()

def request(path, body=None):
    req = urllib.request.Request('http://127.0.0.1:4000' + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization': 'Bearer ' + master, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def inspect():
    info = request('/key/info?' + urllib.parse.urlencode({'key': digest}))['info']
    if (info.get('key_alias') != owner or info.get('user_id') != owner
            or any(info.get(k) for k in ('expires', 'team_id', 'blocked', 'aliases', 'router_settings'))
            or (info.get('object_permission') or {}).get('mcp_access_groups') != ['all-harness-mcps']
            or sorted(info.get('models') or []) not in (models[:1], models)):
        raise RuntimeError('unexpected Hermes key identity or scope')
    return info

before = inspect()
observed = before['models']
desired = models[:1] if mode == 'rollback' else models
if mode == 'apply':
    available = {row['id'] for row in request('/v1/models')['data']}
    if not set(desired).issubset(available):
        raise SystemExit(42)
if mode != 'plan' and sorted(observed) != desired:
    request('/key/update', {'key': digest, 'models': desired})
    after = inspect()
    if (sorted(after['models']) != desired
            or any(after.get(field) != before.get(field) for field in
                   ('object_permission', 'allowed_routes', 'metadata', 'rpm_limit', 'tpm_limit'))):
        raise RuntimeError('Hermes key readback differs from the requested model-only update')
    observed = after['models']
print(json.dumps({'owner': owner, 'models': observed, 'desired_models': desired}))
'''


def reconcile_existing(mode: str) -> None:
    fingerprint = subprocess.run(
        [*GUEST_SSH, f'test -f {DESTINATION} && test ! -L {DESTINATION} && '
         f'test "$(stat -c %u:%a:%h {DESTINATION})" = "$(id -u):600:1" && '
         f'python3 -c "import hashlib, pathlib; '
         f'print(hashlib.sha256(pathlib.Path(\'{DESTINATION}\').read_bytes().strip()).hexdigest())"'],
        text=True, capture_output=True, timeout=30, check=False,
    )
    digest = fingerprint.stdout.strip()
    if fingerprint.returncode or not re.fullmatch(r'[a-f0-9]{64}', digest):
        raise RuntimeError('cannot fingerprint the private Hermes credential')
    source = f'digest = {digest!r}\nowner = {OWNER!r}\nmodels = {MODELS!r}\nmode = {mode!r}\n' + RECONCILE_SCRIPT
    result = subprocess.run(CORE_SSH, input=source, text=True, capture_output=True, timeout=110, check=False)
    if result.returncode == 42:
        raise RuntimeError('Deploy a LiteLLM release with local-only before applying the grant')
    if result.returncode:
        raise RuntimeError('LiteLLM rejected the Hermes key scope check or update')
    print(json.dumps(json.loads(result.stdout)))


def run() -> None:
    host = subprocess.run(
        CORE_SSH,
        input=LITELLM_SCRIPT, text=True, capture_output=True, timeout=100, check=False,
    )
    if host.returncode:
        raise RuntimeError("LiteLLM key creation failed; no credential was delivered")
    try:
        value = json.loads(host.stdout)
    except (ValueError, TypeError):
        raise RuntimeError("LiteLLM returned an unreadable key receipt") from None
    key = value.get("key")
    granted = sorted(value.get("models") or [])
    if (not isinstance(key, str) or not key.startswith("sk-") or any(ch.isspace() for ch in key)
            or granted not in (MODELS[:1], MODELS) or value.get("user_id") != OWNER
            or value.get("expires") is not None
            or value.get("mcp_access_groups") != ["all-harness-mcps"]):
        raise RuntimeError("LiteLLM returned a key with an unexpected scope")

    receiver = (
        "set -eu; install -d -m 0700 ~/.config/homecompute-hermes/secrets; "
        f"test ! -e {DESTINATION} && test ! -L {DESTINATION}; "
        f"umask 077; cat > {DESTINATION}; chmod 0600 {DESTINATION}; "
        f"test -f {DESTINATION} && test ! -L {DESTINATION} && "
        f"test \"$(stat -c %a {DESTINATION})\" = 600 && "
        f"test \"$(wc -l < {DESTINATION})\" = 1 && echo key-installed"
    )
    guest = subprocess.run(
        [*GUEST_SSH, receiver],
        input=key + "\n", text=True, capture_output=True, timeout=30, check=False,
    )
    if guest.returncode or guest.stdout.strip() != "key-installed":
        raise RuntimeError("Guest key installation failed; inspect protected guest state")
    print(f"Created and installed the Hermes key for {', '.join(granted)} and the existing MCP catalog.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reconcile-local-only', choices=('plan', 'apply', 'rollback'))
    args = parser.parse_args()
    try:
        if args.reconcile_local_only:
            reconcile_existing(args.reconcile_local_only)
        else:
            run()
    except (OSError, ValueError, subprocess.TimeoutExpired, RuntimeError) as exc:
        print(f"Hermes key provisioning failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
