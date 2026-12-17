#!/usr/bin/env python3
"""Enroll the two private LiteLLM bot identities with separate local Assist users."""
from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
from typing import Callable
from urllib.parse import urlencode

BOTS = {'openbot-agent': 'OpenBot', 'grokbot-mcp': 'Grok'}
GROUP = 'homeassistant-assist'
HA = '192.168.30.30'
CLIENT = 'https://llm.home.arpa/'
DAYS = 365
TOOLS_SHA256 = '1d02ea9634fbdc4594e01d081170adbe0653c1f280d511a4ea06476beacfde92'
CONTAINER = 'homecompute-control-plane-litellm-1'
ADMIN = Path('/var/lib/homecompute-openclaw/config/household-ha-token')
API = Callable[..., dict | list]

# Keep the master key inside the proxy. The temporary credential and API
# responses only travel over private subprocess pipes on home-core.
PROXY = """import http.client,json,sys
from pathlib import Path
path, body, key = json.load(sys.stdin)
key = key or Path('/run/secrets/litellm_master_key').read_text().strip()
c = http.client.HTTPConnection('127.0.0.1', 4000, timeout=20)
c.request('GET' if body is None else 'POST', path, None if body is None else json.dumps(body),
          {'Authorization': 'Bearer '+key, 'Content-Type': 'application/json'})
r = c.getresponse()
if not 200 <= r.status < 300:
    sys.exit(1)
print(json.dumps(json.load(r)))
"""


def api(path: str, body: dict | None = None, key: str | None = None) -> dict | list:
    result = subprocess.run(['docker', 'exec', '-i', CONTAINER, 'python3', '-B', '-c', PROXY],
                            input=json.dumps([path, body, key]), capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError('LiteLLM request failed')
    return json.loads(result.stdout)


def validate_key(row: dict) -> None:
    alias = row['key_alias']
    models, routes = (['automation-moe'], []) if alias == 'openbot-agent' else (['no-default-models'], ['/mcp'])
    permission = row['object_permission']
    if (alias not in BOTS or row.get('user_id') != alias or row.get('blocked')
            or row.get('team_id') or row.get('project_id') or row['models'] != models
            or row.get('allowed_routes') != routes or not row.get('token')
            or 'no-mcp-servers' in (permission.get('mcp_servers') or [])):
        raise ValueError('Unexpected bot identity or scope')


def grant(request: API, row: dict) -> None:
    validate_key(row)
    permission = row['object_permission']
    groups = permission.get('mcp_access_groups') or []
    if GROUP in groups:
        return
    updated = dict(permission, mcp_access_groups=sorted([*groups, GROUP]))
    request('/key/update', {'key': row['token'], 'object_permission': updated})
    after = request('/key/info?' + urlencode({'key': row['token']}))['info']
    actual = after['object_permission']
    fields = ('key_alias', 'user_id', 'models', 'allowed_routes', 'team_id', 'project_id', 'blocked')
    if (any(after.get(k) != row.get(k) for k in fields)
            or any(actual.get(k) != updated.get(k) for k in actual.keys() | updated.keys())):
        raise ValueError('Unexpected grant readback')


def store(request: API, alias: str, server: str, token: str) -> None:
    route = f'/v1/mcp/server/{server}/oauth-user-credential'
    temp = request('/key/generate', {
        'user_id': alias, 'duration': '2m', 'models': ['no-default-models'],
        'allowed_routes': [route], 'object_permission': {'mcp_servers': [server]},
    })['key']
    try:
        result = request(route, {'access_token': token, 'expires_in': DAYS * 86400 - 60}, temp)
        if not result.get('has_credential') or result['server_id'] != server:
            raise ValueError('Missing stored credential')
    finally:
        request('/key/delete', {'keys': [hashlib.sha256(temp.encode()).hexdigest()]})


def identity(alias: str) -> tuple[str, str]:
    return 'LiteLLM ' + BOTS[alias], 'litellm-' + BOTS[alias].lower()


def check_user(user: dict, alias: str) -> None:
    if ((user['name'], user['username']) != identity(alias) or user['group_ids'] != ['system-users']
            or not user['local_only'] or not user['is_active'] or user['is_owner'] or user['system_generated']):
        raise ValueError('Unexpected Home Assistant principal')


def ha_call(token: str, command: dict) -> dict | list | str | None:
    from openclaw_ha_websocket import HomeAssistantSocket

    class ProvisioningSocket(HomeAssistantSocket):
        @staticmethod
        def _validate(c: dict) -> bool:
            if c != command or c['type'] not in {
                'auth/current_user', 'config/auth/list', 'config/auth/create',
                'config/auth_provider/homeassistant/create', 'auth/long_lived_access_token',
            }:
                raise ValueError('Unexpected Home Assistant operation')
            return c['type'] not in ('auth/current_user', 'config/auth/list')

    with ProvisioningSocket(token) as ws:
        return ws.call(command)


def post(path: str, payload: dict, *, form: bool = False) -> dict:
    conn = http.client.HTTPConnection(HA, 80, timeout=15)
    try:
        conn.request('POST', path, urlencode(payload) if form else json.dumps(payload),
                     {'Content-Type': 'application/x-www-form-urlencoded' if form else 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError('Home Assistant login failed')
        return json.loads(response.read() or b'{}')
    finally:
        conn.close()


def issue(admin: str, alias: str) -> str:
    name, username = identity(alias)
    user = ha_call(admin, {'type': 'config/auth/create', 'name': name,
                           'group_ids': ['system-users'], 'local_only': True})['user']
    if user.get('username') is not None or user['name'] != name:
        raise ValueError('Expected a new user')
    check_user(dict(user, username=username), alias)
    password = secrets.token_urlsafe(36)
    ha_call(admin, {'type': 'config/auth_provider/homeassistant/create', 'user_id': user['id'],
                    'username': username, 'password': password})
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    flow = post('/auth/login_flow', {'client_id': CLIENT, 'handler': ['homeassistant', None],
                                     'redirect_uri': CLIENT + 'oauth/callback', 'code_challenge': challenge,
                                     'code_challenge_method': 'S256'})
    if flow['type'] != 'form' or not re.fullmatch('[a-zA-Z0-9_-]+', flow['flow_id']):
        raise RuntimeError('Unexpected login flow')
    login = post('/auth/login_flow/' + flow['flow_id'], {'client_id': CLIENT, 'username': username,
                                                        'password': password})
    if login['type'] != 'create_entry':
        raise RuntimeError('Additional sign-in required')
    session = post('/auth/token', {'grant_type': 'authorization_code', 'client_id': CLIENT,
                                   'code': login['result'], 'code_verifier': verifier}, form=True)
    try:
        who = ha_call(session['access_token'], {'type': 'auth/current_user'})
        if who['id'] != user['id'] or who['is_admin'] or who['is_owner']:
            raise ValueError('Unexpected login identity')
        return ha_call(session['access_token'], {'type': 'auth/long_lived_access_token',
                                                 'client_name': name + ' Assist', 'lifespan': DAYS})
    finally:
        post('/auth/revoke', {'token': session['refresh_token']}, form=True)


def inventory(request: API) -> tuple[str, dict, set[str]]:
    servers = [s for s in request('/v1/mcp/server') if GROUP in (s.get('mcp_access_groups') or [])]
    server, = servers
    if (server['server_name'] != 'homeassistant' or not server['is_config']
            or server['url'] != f'http://{HA}/api/mcp/assist' or server['auth_type'] != 'oauth2'
            or server['allow_all_keys'] or server['available_on_public_internet']
            or server['mcp_access_groups'] != [GROUP] or server['delegate_auth_to_upstream']
            or hashlib.sha256('\n'.join(sorted(server['allowed_tools'])).encode()).hexdigest() != TOOLS_SHA256):
        raise ValueError('Review the Assist registration')
    sid = server['server_id']
    if not re.fullmatch('[a-zA-Z0-9_-]+', sid):
        raise ValueError('Unexpected server ID')
    listing = request('/key/list?size=100&return_full_object=true')
    if listing['total_pages'] != 1:
        raise ValueError('Review the key inventory')
    bots = {}
    for alias in BOTS:
        row, = [r for r in listing['keys'] if alias in (r.get('user_id'), r.get('key_alias'))]
        validate_key(row)
        bots[alias] = row
    saved = request(f'/v1/mcp/server/{sid}/user-credentials')
    if any(c['credential_type'] != 'oauth2' or c['user_id'] not in BOTS for c in saved):
        raise ValueError('Review existing Assist credentials')
    return sid, bots, {c['user_id'] for c in saved}


def reconcile(apply: bool) -> None:
    sid, bots, saved = inventory(api)
    admin = ADMIN.read_text().strip()
    users = ha_call(admin, {'type': 'config/auth/list'})
    for alias in bots:
        name, username = identity(alias)
        matches = [u for u in users if u['name'] == name or u.get('username') == username]
        if matches:
            user, = matches
            check_user(user, alias)
        if bool(matches) != (alias in saved):
            raise ValueError('Review incomplete enrollment')
    for alias, row in bots.items():
        print(alias, 'credential present' if alias in saved else 'needs enrollment',
              'granted' if GROUP in (row['object_permission'].get('mcp_access_groups') or []) else 'needs grant')
        if apply:
            if alias not in saved:
                print(alias, 'provisioning local user')
                credential = issue(admin, alias)
                print(alias, 'saving user credential')
                store(api, alias, sid, credential)
            grant(api, row)
    if apply:
        current, rows, connected = inventory(api)
        if current != sid or connected != set(BOTS) or any(
                GROUP not in r['object_permission']['mcp_access_groups'] for r in rows.values()):
            raise ValueError('Enrollment did not verify')
        print('Both Assist identities enrolled')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if socket.gethostname() != 'home-core' or os.geteuid() != 0:
        sys.exit('Run as root on home-core')
    sys.path.insert(0, '/srv/homecompute/current/scripts')
    with Path('/var/lib/homecompute/deploy.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            reconcile(args.apply)
        except Exception as exc:
            import traceback
            location = traceback.extract_tb(exc.__traceback__)[-1]
            sys.exit(f'Assist setup stopped at {location.name}:{location.lineno} ({type(exc).__name__})')
