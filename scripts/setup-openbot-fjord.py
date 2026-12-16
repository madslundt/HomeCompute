#!/usr/bin/env python3
"""Install the owner OpenBot Fjord routine through its Local scripts interface."""

import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "deploy/openbot/routines"
GUEST = ["ssh", "-J", "home-core", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
         "-o", "StrictHostKeyChecking=yes", "-i", str(Path.home() / ".ssh/id_ed25519_ai-services-01"),
         "hermes-operator@10.77.20.2", "docker", "exec", "-i", "homecompute-openbot"]
ISSUE = """
import json, urllib.request
from pathlib import Path
master = Path('/run/secrets/litellm_master_key').read_text().strip()
body = {'key_alias': 'openbot-fjord-routine', 'user_id': 'openbot-fjord-routine',
        'models': ['no-default-models'], 'duration': None,
        'object_permission': {'mcp_access_groups': ['openbot-fjord']}}
req = urllib.request.Request('http://127.0.0.1:4000/key/generate',
    data=json.dumps(body).encode(), headers={'Authorization': 'Bearer ' + master,
                                           'Content-Type': 'application/json'})
with urllib.request.urlopen(req, timeout=30) as reply:
    print(json.load(reply)['key'], end='')
"""
INSTALL = r"""
import json, os, re, subprocess, sys
from pathlib import Path
from urllib.request import Request, urlopen

os.umask(0o077)
auth = Path.home() / '.config/OpenBot/automation'
def api(path, body=None):
    req = Request((auth / 'url').read_text().strip() + '/v1/agents' + path,
                  data=json.dumps(body).encode() if body else None,
                  headers={'Authorization': 'Bearer ' + (auth / 'token').read_text().strip(),
                           'Content-Type': 'application/json'})
    with urlopen(req, timeout=30) as reply:
        return json.load(reply)

agent, = [a['id'] for a in api('') if a['name'] == spec['agent']]
if not re.fullmatch('agent-[a-f0-9-]+', agent):
    sys.exit('Unexpected agent ID')
root = Path.home() / 'OpenBot/Agents' / agent / 'fjord'
root.mkdir(mode=0o700, exist_ok=True)
if root.resolve() != root:
    sys.exit('Refusing linked workspace')
script = root / 'fjord.py'
temporary = root / 'fjord.py.new'
with temporary.open('x') as out:
    out.write(helper)
temporary.replace(script)
subprocess.run(['python3', str(script), 'verify'], check=True)
base = '/' + agent + '/routines'
def matching():
    return [r for r in api(base) if r['name'] == spec['name']]
found = matching()
if len(found) > 1:
    sys.exit('Duplicate Fjord routine')
schedule = {'kind':'custom', 'expression':spec['expression']}
body = {'schedule':schedule, 'instruction':instruction, 'active':active}
if not found:
    api(base, dict(body, name=spec['name'], timezone=zone))
else:
    routine, = found
    if routine['timezone'] != zone or routine['runIn'] != 'chat':
        sys.exit('Review existing timezone or delivery before updating')
    if (routine['trigger']['schedule'] != schedule or routine['instruction'] != instruction
            or routine['active'] != active):
        api(base + '/' + routine['id'], body)
r, = matching()
if (r['timezone'] != zone or r['trigger']['schedule'] != schedule or r['active'] != active
        or r['instruction'] != instruction or r['runIn'] != 'chat'):
    sys.exit('Routine did not verify')
print(json.dumps({'active':r['active'], 'schedule':schedule, 'zone':zone,
                  'next':r['trigger'].get('nextRunAt')}))
"""


def run(args, text=None):
    return subprocess.run(args, input=text, capture_output=True, check=True,
                          text=True, timeout=120).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provision-key", action="store_true")
    parser.add_argument("--paused", action="store_true")
    parser.add_argument("--test-at", help="Temporary local hour:minute on an eligible day")
    args = parser.parse_args()
    git = ["git", "-C", str(ROOT)]
    if (run(git + ["status", "--porcelain"]) or
            run(git + ["rev-parse", "HEAD"]) != run(git + ["rev-parse", "origin/master"])):
        raise SystemExit("Use the clean published checkout")
    config = json.loads((FILES / "routines.json").read_text())
    spec, = [r for r in config["routines"] if r["instruction"] == "fjord.txt"]
    if args.test_at:
        from datetime import datetime
        when = datetime.strptime(args.test_at, "%H:%M")
        spec["expression"] = f"{when.minute} {when.hour} 16-20 * *"
    if args.provision_key:
        dest = "/data/.config/fjord/import.key"
        run(GUEST + ["test", "!", "-e", dest])
        secret = run(["ssh", "home-core", "sudo -n docker exec -i homecompute-control-plane-litellm-1 python3 -"], ISSUE)
        if not secret.startswith("sk-") or any(c.isspace() for c in secret):
            raise SystemExit("Unexpected credential response")
        run(GUEST + ["sh", "-c", f"'set -Ce; umask 077; mkdir -p /data/.config/fjord; cat > {dest}'"], secret)
    params = dict(spec=spec, helper=(FILES / "fjord.py").read_text(), zone=config["timezone"],
                  instruction=(FILES / spec["instruction"]).read_text().strip(), active=not args.paused)
    code = "".join(f"{key} = {value!r}\n" for key, value in params.items()) + INSTALL
    result = subprocess.run(GUEST + ["python3", "-"], input=code, text=True, timeout=150, check=False)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
