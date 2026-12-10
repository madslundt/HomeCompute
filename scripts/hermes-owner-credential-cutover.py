#!/usr/bin/env python3
"""Use the operator's secret store while NemoClaw archives owner data."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OWNER = "hermes-personal-v2"
SECRETS = Path.home() / ".config/homecompute-hermes/secrets"
PROFILES = ("home-planner", "researcher")
API_KEY = "hermes-api-server-default"
FILES = (".env", *(f"profiles/{profile}/.env" for profile in PROFILES))

SANDBOX = r"""
import json, os, stat, sys, tempfile
from pathlib import Path
from hermes_cli import __version__

home = Path('/sandbox/.hermes')
names = ('.env', 'profiles/home-planner/.env', 'profiles/researcher/.env')
cache = Path('/sandbox/.cache/uv')
quarantine = Path('/tmp/homecompute-hermes-cutover-uv')
operation = sys.argv[1]
payload = json.load(sys.stdin)
expected = '1.0.0' if operation == 'join' else '0.23.0'
if __version__ != expected:
    raise ValueError('unexpected owner release')

def read(name, mode):
    path = home / name
    for parent in (path.parent, *(p for p in path.parents if p.is_relative_to(home))):
        if parent.is_symlink() or not parent.is_dir():
            raise ValueError('invalid owner environment directory')
    if not os.path.lexists(path) and operation == 'join' and name != '.env':
        return ''
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or info.st_size > 16384 or stat.S_IMODE(info.st_mode) & ~mode):
        raise ValueError('unexpected owner environment permissions')
    return path.read_bytes().decode('ascii')

def replace(path, text, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        try:
            os.fchmod(pending.fileno(), mode)
            pending.write(text.encode('ascii'))
            pending.flush()
            os.fsync(pending.fileno())
            os.replace(pending.name, path)
        finally:
            Path(pending.name).unlink(missing_ok=True)

modes = (0o640, 0o600, 0o600)
actual = {name: read(name, mode) for name, mode in zip(names, modes)}
if operation == 'read':
    print(json.dumps(actual))
    sys.exit(0)

before, clean = payload['before'], payload['clean']
if operation == 'split':
    if actual != before:
        raise ValueError('owner environment changed since capture')
    if (not cache.is_dir() or cache.is_symlink() or os.path.lexists(quarantine)
            or cache.stat().st_uid != os.getuid() or cache.stat().st_dev != quarantine.parent.stat().st_dev):
        raise ValueError('expected reviewed UV cache and an empty quarantine path')
    os.rename(cache, quarantine)
    desired = clean
elif operation == 'rollback':
    if any(actual[name] not in (before[name], clean[name]) for name in names):
        raise ValueError('owner environment changed during rollback')
    if os.path.lexists(quarantine):
        if quarantine.is_symlink() or not quarantine.is_dir() or os.path.lexists(cache):
            raise ValueError('UV quarantine changed during rollback')
        os.rename(quarantine, cache)
    desired = before
else:
    if any(actual[name] not in ('', before[name]) for name in names[1:]):
        raise ValueError('replacement specialist environment is unexpected')
    from dotenv import dotenv_values
    from io import StringIO
    desired = dict(before)
    old, new = (dotenv_values(stream=StringIO(values['.env']), interpolate=False)
                for values in (before, actual))
    for setting in ('API_SERVER_PORT', 'API_SERVER_HOST'):
        if new.get(setting) != old.get(setting):
            raise ValueError('owner API binding changed during recreation')
    remaining = [line for line in actual['.env'].splitlines() if not line.startswith('API_SERVER_KEY=')]
    desired['.env'] = '\n'.join([*remaining, 'API_SERVER_KEY=' + payload['api_key']]) + '\n'
for name, mode in zip(names, modes):
    if actual[name] != desired[name]:
        replace(home / name, desired[name], mode)
print(json.dumps({'operation': operation, 'files': len(names)}))
"""


def protected(path, mode):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != mode):
        raise ValueError("unprotected cutover input")
    return path


def current_owner():
    command = ["docker", "ps", "--no-trunc", "--filter", f"name=openshell-default--{OWNER}-",
               "--format", "{{.ID}} {{.Names}}"]
    containers = subprocess.check_output(command, text=True, timeout=15).splitlines()
    if len(containers) != 1:
        raise ValueError("exactly one running owner container required")
    identity, name = containers[0].split()
    if not re.fullmatch(rf"openshell-default--{OWNER}-[0-9a-f-]{{36}}", name):
        raise ValueError("unexpected owner container name")
    return identity


def sandbox(identity, operation, payload=None):
    result = subprocess.run(
        ["docker", "exec", "-i", "--user", "998:999", identity, "/opt/hermes/.venv/bin/python",
         "-c", SANDBOX, operation], input=json.dumps(payload), text=True, capture_output=True, timeout=45,
    )
    if result.returncode:
        raise ValueError(f"{operation} refused by owner sandbox")
    return json.loads(result.stdout)


def credential_payload(env):
    envlines = env[FILES[0]].splitlines(keepends=True)
    keys = [line.removesuffix("\n").partition("=")[2] for line in envlines
            if line.startswith("API_SERVER_KEY=")]
    if len(keys) != 1 or not re.fullmatch(r"[a-f0-9]{64}", keys[0]):
        raise ValueError("expected one known owner API credential")
    clean = {FILES[0]: "".join(line for line in envlines if not line.startswith("API_SERVER_KEY="))}
    for index, name in enumerate(PROFILES, start=1):
        key = protected(SECRETS / f"desktop-{name}", 0o600).read_text().strip()
        if not re.fullmatch(r"sk-[A-Za-z0-9_-]+", key) or env[FILES[index]] != f"HOMECOMPUTE_HERMES_BOT_KEY={key}\n":
            raise ValueError("specialist credential differs from its provisioned copy")
        clean[FILES[index]] = ""
    return {"before": env, "clean": clean, "api_key": keys[0]}


def new_file(path, data):
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def secure_directory(path):
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700 or path != path.resolve()):
        raise ValueError("mode-0700 operator directory required")


def split(work, old):
    archive = protected(work / "rollback.tar", 0o600)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if protected(work / "rollback.sha256", 0o600).read_text().split()[0] != digest:
        raise ValueError("verified full owner rollback archive required")
    rehearsed = json.loads(protected(work / "rehearsal.json", 0o600).read_text())
    if (rehearsed["version"] != "1.0.0" or rehearsed["rollback_sha256"] != digest
            or set(rehearsed["profiles"]) != {"owner", *PROFILES}):
        raise ValueError("all owner profile ledgers must pass rehearsal")
    private = work / "credentials.json"
    payload = credential_payload(sandbox(old, "read"))
    secure_directory(SECRETS)
    key_path = SECRETS / API_KEY
    if not os.path.lexists(key_path):
        new_file(key_path, payload["api_key"] + "\n")
    if protected(key_path, 0o600).read_text().strip() != payload["api_key"]:
        raise ValueError("external owner API credential conflicts with live configuration")
    new_file(private, json.dumps(payload) + "\n")
    try:
        return sandbox(old, "split", payload)
    except BaseException:
        sandbox(old, "rollback", payload)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("split", "join", "rollback"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    runpy.run_path(str(ROOT / "scripts/setup-hermes-mcp.py"))["published"](args.revision)
    if subprocess.check_output(
        ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=normal"], timeout=10,
    ).strip():
        raise ValueError("clean published cutover source required")
    secure_directory(args.work)
    old = protected(args.work / "owner.identity", 0o600).read_text().split()[0]
    current = current_owner()
    if (args.operation != "join") != (old == current):
        raise ValueError("owner identity changed outside the selected cutover step")
    if args.operation == "split":
        print(json.dumps(split(args.work, current)))
        return
    payload = json.loads(protected(args.work / "credentials.json", 0o600).read_text())
    if credential_payload(payload["before"]) != payload:
        raise ValueError("credential receipt differs from the external specialist stores")
    if protected(SECRETS / API_KEY, 0o600).read_text().strip() != payload["api_key"]:
        raise ValueError("owner API secret changed outside cutover")
    print(json.dumps(sandbox(current, args.operation, payload)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(str(error) if isinstance(error, ValueError) and type(error) is ValueError
              else "Hermes credential cutover refused. Inspect the private transaction state.", file=sys.stderr)
        sys.exit(1)
