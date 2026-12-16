#!/usr/bin/env python3
"""Grant the full LiteLLM MCP catalog to known harness virtual keys."""
from __future__ import annotations

import argparse
import subprocess
import sys


CONTAINER = "homecompute-control-plane-litellm-1"
LITELLM_CODE = r'''import json, re, sys, urllib.parse, urllib.request
master = open('/run/secrets/litellm_master_key', encoding='utf-8').read().strip()
base = 'http://127.0.0.1:4000'
headers = {'Authorization': 'Bearer ' + master, 'Content-Type': 'application/json'}
openbot_only = bool(sys.argv[1:])
owner_catalog = not openbot_only or sys.argv[1:] == ['--openbot-catalog-only']
targets = {'openbot-agent'} if openbot_only else {
    'hermes-desktop-mcp', 'hermes-agent', 'openbot-agent', 'opencode-home-core'}
def request(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

keys = []
page = 1
while True:
    result = request('/key/list?' + urllib.parse.urlencode({
        'page': page, 'size': 100, 'return_full_object': 'true'}))
    batch, pages = result.get('keys'), result.get('total_pages')
    if not isinstance(batch, list) or not isinstance(pages, int) or pages < page:
        raise RuntimeError('LiteLLM key listing had an unexpected shape')
    keys.extend(batch)
    if page >= pages:
        break
    page += 1

def retire_duplicates():
    def lookup(alias):
        matches = [row for row in keys if row.get('key_alias') == alias]
        if len(matches) > 1:
            raise RuntimeError('Duplicate alias in retirement inventory')
        return matches[0] if matches else {}

    owner, provider = lookup('openbot-agent'), lookup('openbot-chatgpt-models-2')
    if (owner.get('user_id') != 'openbot-agent' or owner.get('blocked')
            or 'openbot-nod' not in (owner.get('object_permission') or {}).get('mcp_access_groups', [])
            or provider.get('user_id') != 'openbot-chatgpt-models' or provider.get('blocked')
            or not provider.get('last_active')
            or (provider.get('object_permission') or {}).get('mcp_servers') != ['no-mcp-servers']):
        raise RuntimeError('Missing active replacement for a retired OpenBot key')
    reviewed = {
        'openbot-chatgpt-models': ('2026-11-12T16:29:37.395000Z', None, ['no-mcp-servers']),
        'openbot-nod': ('2026-11-20T15:56:50.062000Z', '2026-11-20T20:44:02.485000Z', ['nod']),
    }
    remove = {}
    for alias, (created, last, servers) in reviewed.items():
        row = lookup(alias)
        if not row:
            continue
        if (row.get('user_id') != alias or row.get('team_id') or row.get('created_at') != created
                or row.get('last_active') != last or row.get('spend') != 0
                or (row.get('object_permission') or {}).get('mcp_servers') != servers
                or not re.fullmatch('[a-f0-9]{64}', row.get('token') or '')
                or row['token'] in (owner.get('token'), provider.get('token'))
                or (alias == 'openbot-chatgpt-models' and not set(row['models']).issubset(provider['models']))):
            raise RuntimeError('Retirement inventory changed since review')
        remove[alias] = row['token']
    if remove:
        request('/key/delete', {'keys': list(remove.values())})
    print(json.dumps({'retired': sorted(remove)}))

if sys.argv[1:] == ['--retire-openbot-duplicates']:
    retire_duplicates()
    sys.exit(0)

verified = []
for alias in sorted(targets):
    matches = [item for item in keys if isinstance(item, dict) and item.get('key_alias') == alias]
    if len(matches) > 1:
        raise RuntimeError('A harness key alias is not unique')
    if not matches:
        if openbot_only:
            raise RuntimeError('The owner OpenBot key does not exist')
        continue
    item = matches[0]
    key_id = item.get('token')
    permission = item.get('object_permission') or {}
    if not isinstance(key_id, str) or not key_id or not isinstance(permission, dict):
        raise RuntimeError('LiteLLM harness key permission had an unexpected shape')
    groups = permission.get('mcp_access_groups') or []
    servers = permission.get('mcp_servers') or []
    if (not isinstance(groups, list) or any(not isinstance(group, str) for group in groups)
            or not isinstance(servers, list) or any(not isinstance(server, str) for server in servers)):
        raise RuntimeError('LiteLLM harness MCP permissions were malformed')
    changed = dict(permission)
    required_groups = {'all-harness-mcps'}
    required_servers = set()
    if alias == 'openbot-agent':
        if (item.get('user_id') != alias or item.get('team_id') or item.get('blocked')
                or item.get('models') != ['automation-moe']):
            raise RuntimeError('Unexpected owner OpenBot identity')
        if owner_catalog:
            required_groups.update({'goma-account', 'dinero-owner', 'outlook-owner',
                                    'openbot-maintenance', 'bank-invoice-routine'})
            # This database-defined server has no access group. Never grant
            # unknown servers by default or follow an expanded tool policy.
            ev = [s for s in request('/v1/mcp/server') if s.get('server_name') == 'ev_denmark']
            if ev:
                if len(ev) != 1 or ev[0].get('allowed_tools') != ['find_chargers'] or not ev[0].get('server_id'):
                    raise RuntimeError('Review the EV server before changing owner access')
                ev_id = ev[0]['server_id']
                required_servers.add(ev_id)
                tools = dict(permission.get('mcp_tool_permissions') or {})
                if tools.get(ev_id, ['find_chargers']) != ['find_chargers']:
                    raise RuntimeError('Unexpected EV tool policy')
                tools[ev_id] = ['find_chargers']
                changed['mcp_tool_permissions'] = tools
        if sys.argv[1:] != ['--openbot-fjord-only']:
            required_groups.add('openbot-nod')
        if sys.argv[1:] != ['--openbot-nod-only']:
            required_groups.add('openbot-fjord')
    changed['mcp_access_groups'] = sorted(set(groups) | required_groups)
    if 'no-mcp-servers' in servers or required_servers - set(servers):
        remaining = [server for server in servers if server != 'no-mcp-servers']
        remaining.extend(sorted(required_servers - set(remaining)))
        # LiteLLM merges object_permission updates; omission does not clear a
        # stored sentinel. Persist [] explicitly so the access group can grant.
        changed['mcp_servers'] = remaining
    if changed != permission:
        request('/key/update', {'key': key_id, 'object_permission': changed})
    info = request('/key/info?' + urllib.parse.urlencode({'key': key_id})).get('info', {})
    actual = info.get('object_permission') or {}
    actual_groups = actual.get('mcp_access_groups') if isinstance(actual, dict) else None
    actual_servers = actual.get('mcp_servers') if isinstance(actual, dict) else None
    if (not isinstance(actual_groups, list) or not required_groups.issubset(actual_groups)
            or not required_servers.issubset(actual_servers or [])
            or actual.get('mcp_tool_permissions') != changed.get('mcp_tool_permissions')
            or isinstance(actual_servers, list) and 'no-mcp-servers' in actual_servers):
        raise RuntimeError('A LiteLLM full harness MCP grant did not verify')
    verified.append(alias)
print(json.dumps({'all_mcp_access': verified, 'missing_harness_keys': sorted(targets - set(verified))}))
'''


def apply(runner=subprocess.run, *, openbot_nod_only: bool = False, openbot_fjord_only: bool = False,
          openbot_catalog_only: bool = False, retire_openbot_duplicates: bool = False) -> None:
    args = ["docker", "exec", "-i", CONTAINER, "python3", "-"]
    if retire_openbot_duplicates:
        args.append("--retire-openbot-duplicates")
    if openbot_catalog_only:
        args.append("--openbot-catalog-only")
    if openbot_nod_only:
        args.append("--openbot-nod-only")
    if openbot_fjord_only:
        args.append("--openbot-fjord-only")
    result = runner(
        args,
        input=LITELLM_CODE,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("LiteLLM harness MCP access provisioning failed; inspect protected service state")
    print("LiteLLM key operation: " + result.stdout.strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--retire-openbot-duplicates", action="store_true", help="retire the reviewed model and Nod pilot keys")
    scope.add_argument("--openbot-catalog-only", action="store_true", help="grant the reviewed owner catalog to OpenBot")
    scope.add_argument("--openbot-fjord-only", action="store_true", help="grant Fjord import to the owner OpenBot key")
    scope.add_argument("--openbot-nod-only", action="store_true", help="reconcile only the owner OpenBot key")
    args = parser.parse_args()
    try:
        apply(**vars(args))
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        print(f"LiteLLM harness MCP access setup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
