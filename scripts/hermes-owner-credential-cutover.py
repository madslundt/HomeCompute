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
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OWNER = "hermes-personal-v2"
SECRETS = Path.home() / ".config/homecompute-hermes/secrets"
PROFILES = ("home-planner", "researcher")
API_KEY = "hermes-api-server-default"
MOBILE_KEY = "plugin-data/loopdy/managed-notifications/host-key.pem"
ARTIFACTS = {
    ".local/share/homecompute/speech/webapp/assets/shiki-Ca0O1362.js": "webapp-highlighter",
    ".local/share/omh/venv/lib/python3.14/site-packages/oh_my_hermes-4.0.6.dist-info/RECORD": "omh-record",
}
FILES = (".env", *(f"profiles/{profile}/.env" for profile in PROFILES), MOBILE_KEY)

SANDBOX = r"""
import hashlib, json, os, stat, sys, tempfile
from pathlib import Path
from hermes_cli import __version__

home = Path('/sandbox/.hermes')
names = ('.env', 'profiles/home-planner/.env', 'profiles/researcher/.env',
         'plugin-data/loopdy/managed-notifications/host-key.pem')
cache = Path('/sandbox/.cache/uv')
tests = home / 'plugins/conduit_push/tests'
artifacts = ((cache, Path('/tmp/homecompute-hermes-cutover-uv')),
             (tests, Path('/tmp/homecompute-hermes-cutover-conduit-tests')))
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

modes = (0o640, 0o600, 0o600, 0o600)
actual = {name: read(name, mode) for name, mode in zip(names, modes)}
if operation == 'read':
    print(json.dumps(actual))
    sys.exit(0)

before, clean = payload['before'], payload['clean']
artifacts += tuple((Path('/sandbox') / rel, Path('/tmp/homecompute-hermes-cutover-' + label))
                   for rel, label in payload['artifact_names'].items())
if operation == 'split' or operation == 'rollback':
    for source, quarantine in artifacts:
        rel = str(source.relative_to('/sandbox'))
        if rel in payload['artifact_hashes']:
            observed = quarantine if os.path.lexists(quarantine) else source
            if (not observed.is_file() or observed.is_symlink() or
                    hashlib.sha256(observed.read_bytes()).hexdigest() != payload['artifact_hashes'][rel]):
                raise ValueError('runtime asset differs from the verified rollback archive')
if operation == 'split':
    if actual != before:
        raise ValueError('owner environment changed since capture')
    fixture = tests / 'test_speech_server.py'
    if (fixture.resolve() != fixture or not fixture.is_file()
            or hashlib.sha256(fixture.read_bytes()).hexdigest() !=
            'dcd26a04bfe54838e894ccd24d27310d47da5ef8db003715b50f98263c1d9471'):
        raise ValueError('Conduit test fixture differs from the pinned upstream tree')
    for source, quarantine in artifacts:
        if (source.resolve() != source or not source.exists() or os.path.lexists(quarantine)
                or source.stat().st_uid != os.getuid() or source.stat().st_dev != quarantine.parent.stat().st_dev):
            raise ValueError('expected reviewed package artifacts and empty quarantine paths')
    for source, quarantine in artifacts:
        os.rename(source, quarantine)
    desired = clean
elif operation == 'rollback':
    if any(actual[name] not in (before[name], clean[name]) for name in names):
        raise ValueError('owner environment changed during rollback')
    for source, quarantine in artifacts:
        if os.path.lexists(quarantine) and (quarantine.is_symlink()
                                             or os.path.lexists(source)):
            raise ValueError('package quarantine changed during rollback')
    for source, quarantine in artifacts:
        if os.path.lexists(quarantine):
            os.rename(quarantine, source)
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
    if not re.fullmatch(r"-----BEGIN PRIVATE KEY-----\n[A-Za-z0-9+/=\n]{16,8192}-----END PRIVATE KEY-----\n",
                        env[MOBILE_KEY]):
        raise ValueError("reviewed Bighelp notification private key required")
    clean[MOBILE_KEY] = ""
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


def artifacts_from(archive):
    with tarfile.open(archive, "r") as stream:
        for path in ARTIFACTS:
            member = stream.getmember("sandbox/" + path)
            if not member.isfile() or not 1 <= member.size <= 32 * 1024**2 or (member.uid, member.gid) != (998, 999):
                raise ValueError("unexpected runtime asset in rollback archive")
            yield path, member, stream.extractfile(member).read()


def restore_assets(identity, archive, expected):
    install = r"""
import hashlib, os, stat, sys, tempfile
from pathlib import Path
path = Path(sys.argv[1])
mode = int(sys.argv[2], 8)
data = sys.stdin.buffer.read(32 * 1024**2 + 1)
if (path != path.resolve() or not path.parent.is_dir() or len(data) > 32 * 1024**2
        or hashlib.sha256(data).hexdigest() != sys.argv[3]):
    raise ValueError('runtime asset path or contents failed validation')
if os.path.lexists(path):
    observed = path.lstat()
    if not stat.S_ISREG(observed.st_mode) or observed.st_nlink != 1 or path.read_bytes() != data:
        raise ValueError('replacement runtime asset differs from the verified copy')
    if (observed.st_uid, observed.st_gid, stat.S_IMODE(observed.st_mode)) == (998, 999, mode):
        sys.exit(0)
with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
    try:
        pending.write(data)
        pending.flush()
        os.fchown(pending.fileno(), 998, 999)
        os.fchmod(pending.fileno(), mode)
        os.fsync(pending.fileno())
        os.replace(pending.name, path)
    finally:
        Path(pending.name).unlink(missing_ok=True)
"""
    for path, member, contents in artifacts_from(archive):
        digest = hashlib.sha256(contents).hexdigest()
        if digest != expected[path]:
            raise ValueError("rollback archive changed before runtime asset restoration")
        file_path = "/sandbox/" + path
        command = ["docker", "exec", "-i", "--user", "0:0", identity, "/opt/hermes/.venv/bin/python", "-c",
                   install, file_path, oct(member.mode & 0o777), digest]
        subprocess.run(command, input=contents, capture_output=True, check=True, timeout=90)
        verify = ["docker", "exec", "--user", "998:999", identity, "sha256sum", file_path]
        if subprocess.check_output(verify, timeout=30).split()[0].decode() != digest:
            raise ValueError("restored runtime asset verification failed")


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
    private = work / "credentials-v1.json"
    payload = credential_payload(sandbox(old, "read"))
    payload["artifact_names"] = ARTIFACTS
    payload["artifact_hashes"] = {path: hashlib.sha256(contents).hexdigest()
                                  for path, _, contents in artifacts_from(archive)}
    secure_directory(SECRETS)
    key_path = SECRETS / API_KEY
    if not os.path.lexists(key_path):
        new_file(key_path, payload["api_key"] + "\n")
    if protected(key_path, 0o600).read_text().strip() != payload["api_key"]:
        raise ValueError("external owner API credential conflicts with live configuration")
    mobile_path = SECRETS / "hermes-bighelp-notification-identity"
    if not os.path.lexists(mobile_path):
        new_file(mobile_path, payload["before"][MOBILE_KEY])
    if protected(mobile_path, 0o600).read_text() != payload["before"][MOBILE_KEY]:
        raise ValueError("external Bighelp private key conflicts with live configuration")
    if os.path.lexists(private):
        if json.loads(protected(private, 0o600).read_text()) != payload:
            raise ValueError("previous cutover credential receipt differs from the owner")
    else:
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
    payload = json.loads(protected(args.work / "credentials-v1.json", 0o600).read_text())
    if payload["artifact_names"] != ARTIFACTS or set(payload["artifact_hashes"]) != set(ARTIFACTS):
        raise ValueError("unexpected runtime asset receipt")
    if credential_payload(payload["before"]) != {name: payload[name] for name in ("before", "clean", "api_key")}:
        raise ValueError("credential receipt differs from the external specialist stores")
    if protected(SECRETS / API_KEY, 0o600).read_text().strip() != payload["api_key"]:
        raise ValueError("owner API secret changed outside cutover")
    if protected(SECRETS / "hermes-bighelp-notification-identity", 0o600).read_text() != payload["before"][MOBILE_KEY]:
        raise ValueError("Bighelp notification identity changed outside cutover")
    if args.operation == "join":
        restore_assets(current, protected(args.work / "rollback.tar", 0o600), payload["artifact_hashes"])
    print(json.dumps(sandbox(current, args.operation, payload)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(str(error) if isinstance(error, ValueError) and type(error) is ValueError
              else "Hermes credential cutover refused. Inspect the private transaction state.", file=sys.stderr)
        sys.exit(1)
