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
BROWSER_REVISION = "1a920de8588cb48730db87c27b23c8463a01d560"
CORE = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "home-core"]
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
base = '/' + agent + '/routines'
def matching():
    return [r for r in api(base) if r['name'] == spec['name']]

routine, = matching()
schedule = {'kind':'custom', 'expression':spec['expression']}
def check(r):
    if (r['timezone'] != zone or r['runIn'] != 'chat' or r['trigger']['schedule'] != schedule
            or not r['active'] or r['instruction'] not in (instruction, previous)):
        sys.exit('Review existing Fjord configuration before updating')
check(routine)
if (root / 'fjord.py').read_text() != original:
    sys.exit('Existing browser helper differs')
script = root / 'invoice.py'
if script.is_symlink() or script.exists() and script.read_text() != helper:
    sys.exit('Existing Outlook helper differs')

if mode != 'rollback':
    import tempfile, time
    secret = Path.home() / '.config/fjord/invoice.key'
    if secret.resolve() != secret:
        sys.exit('Linked credential refused')
    if not secret.exists():
        with secret.open('x') as out:
            out.write(credential)
    if secret.read_text() != credential or secret.stat().st_mode & 0o077:
        sys.exit('Unexpected private credential')
    with tempfile.TemporaryDirectory() as test:
        candidate = Path(test) / 'invoice.py'
        candidate.write_text(helper)
        for action, expected in [('verify', 'VERIFIED'), ('duplicate-test', 'ALREADY_IMPORTED'),
                                 ('duplicate-test', 'SKIP')]:
            start = time.monotonic()
            result = subprocess.run(['python3', str(candidate), action], capture_output=True,
                                    text=True, timeout=160)
            if result.returncode or result.stdout.strip() != expected:
                sys.exit('Invoice qualification failed at ' + action)
            print(expected, round(time.monotonic() - start, 3), 'seconds', flush=True)
        if len(list(Path(test).glob('*.done'))) != 1:
            sys.exit('Missing test receipt')
    if mode == 'qualify':
        sys.exit(0)
    if not script.exists():
        with script.open('x') as out:
            out.write(helper)
    if script.read_text() != helper:
        sys.exit('Helper did not verify')
target = previous if mode == 'rollback' else instruction
current, = matching()
check(current)
if current['id'] != routine['id'] or current['instruction'] != routine['instruction']:
    sys.exit('Routine changed during qualification')
if current['instruction'] != target:
    api(base + '/' + current['id'], {'schedule':schedule, 'instruction':target, 'active':True})
r, = matching()
check(r)
if r['instruction'] != target or r['id'] != routine['id']:
    sys.exit('Routine did not verify')
print(json.dumps({'active':r['active'], 'schedule':schedule, 'zone':zone,
                  'next':r['trigger'].get('nextRunAt')}))
"""


def run(args, text=None):
    return subprocess.run(args, input=text, capture_output=True, check=True,
                          text=True, timeout=120).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["qualify", "apply", "rollback"])
    args = parser.parse_args()
    git = ["git", "-C", str(ROOT)]
    if (run(git + ["status", "--porcelain"]) or
            run(git + ["rev-parse", "HEAD"]) != run(git + ["rev-parse", "origin/master"])):
        raise SystemExit("Use the clean published checkout")
    config = json.loads((FILES / "routines.json").read_text())
    spec, = [r for r in config["routines"] if r["instruction"] == "fjord.txt"]
    def prior(name):
        return run(git + ["show", BROWSER_REVISION + ":deploy/openbot/routines/" + name])

    credential = ""
    if args.mode != "rollback":
        credential = run(CORE + ["sudo -n cat /srv/state/outlook-mcp/bankinvoice.key "
                                 "/srv/state/outlook-mcp/relay/invoice-bearer"]) + "\n"
    params = dict(spec=spec, helper=(FILES / "fjord.py").read_text(), zone=config["timezone"],
                  instruction=(FILES / spec["instruction"]).read_text().strip(), mode=args.mode,
                  previous=prior("fjord.txt"), original=prior("fjord.py") + "\n", credential=credential)
    code = "".join(f"{key} = {value!r}\n" for key, value in params.items()) + INSTALL
    result = subprocess.run(GUEST + ["python3", "-"], input=code, text=True, timeout=380, check=False)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
