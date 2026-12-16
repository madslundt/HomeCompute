#!/usr/bin/env python3
"""Install the private Outlook backend or provision its separate LiteLLM owner key."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import re
import runpy
import secrets
import socket
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[1]
STATE = Path("/srv/state/outlook-mcp")
COMPOSE = ROOT / "deploy/outlook-mcp/compose.yaml"
UID = 65532
READ_POLICY = {"mcp_servers": ["outlook"],
               "mcp_tool_permissions": {"outlook": ["status", "inbox", "search", "thread"]}}
POLICY = {"mcp_servers": ["outlook"],
          "mcp_tool_permissions": {"outlook": ["status", "inbox", "search", "thread", "create_draft"]}}


def owner_key(keys, drafts):
    path = STATE / "owner.key"
    key = keys["read_key"](path)
    desired, prior = (POLICY, READ_POLICY) if drafts else (READ_POLICY, POLICY)
    if key:
        digest = hashlib.sha256(key.encode()).hexdigest()
        info = keys["api"]("/key/info", query={"key": digest})["info"]
        if (info.get("object_permission") or {}).get("mcp_tool_permissions") == prior["mcp_tool_permissions"]:
            # Require the exact existing owner key, route and grants before a change.
            keys["provision_mcp_key"](path, "outlook-owner", prior)
            keys["api"]("/key/update", body={"key": digest, "object_permission": desired})
    keys["provision_mcp_key"](path, "outlook-owner", desired)


def directory(path, uid):
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    else:
        os.chown(path, uid, uid)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("Unexpected private Outlook directory")


def prepare():
    directory(STATE, 0)
    directory(STATE / "oauth", UID)
    directory(STATE / "relay", UID)
    for name in ("bearer", "invoice-bearer"):
        prepare_bearer(STATE / "relay" / name)


def prepare_bearer(token):
    if not token.exists():
        with token.open("x") as output:
            output.write(secrets.token_hex(32) + "\n")
            os.fchown(output.fileno(), UID, UID)
    info = token.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != UID or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600 or not re.fullmatch("[a-f0-9]{64}\n", token.read_text())):
        raise ValueError("Unexpected relay credential")


def invoice_keys(keys):
    for server, tools, alias in (
        ("bankinvoice", ["sync"], "openbot-bank-invoice"),
        ("fjordimport", ["preview_statement", "import_statement"], "outlook-fjord-transfer"),
    ):
        keys["provision_mcp_key"](STATE / (server + ".key"), alias, {
            "mcp_servers": [server], "mcp_tool_permissions": {server: tools}})
    # The backend sees only the import key. The OpenBot credential stays outside its mount.
    target = STATE / "relay/fjord.key"
    key = keys["read_key"](STATE / "fjordimport.key")
    if not target.exists():
        with target.open("x") as output:
            output.write(key + "\n")
            os.fchown(output.fileno(), UID, UID)
    info = target.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != UID or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600 or target.read_text().strip() != key):
        raise ValueError("Check private Fjord credential")
    print("Verified isolated invoice and import keys")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "key", "invoice-keys", "draft-key"])
    args = parser.parse_args()
    if os.geteuid() or socket.gethostname() != "home-core":
        parser.error("Run as root on home-core")
    os.umask(0o077)
    with Path("/var/lib/homecompute/deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        git = ["git", "-C", str(ROOT)]
        revision = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
        if (ROOT != Path("/srv/homecompute/releases") / revision
                or subprocess.check_output([*git, "status", "--porcelain", "--untracked-files=all"])):
            raise ValueError("Clean Home Core release required")
        subprocess.run([*git, "merge-base", "--is-ancestor", revision, "origin/master"], check=True)
        if args.action == "install":
            prepare()
            subprocess.run(["docker", "compose", "-f", str(COMPOSE), "up", "-d", "--wait",
                            "--wait-timeout", "120", "outlook-mcp"], check=True)
        else:
            directory(STATE, 0)
            keys = runpy.run_path(str(ROOT / "scripts/setup-lan-catalog-key.py"))
            if args.action == "invoice-keys":
                invoice_keys(keys)
                return
            owner_key(keys, args.action == "draft-key")
            print("Verified dedicated Outlook MCP credential")


if __name__ == "__main__":
    main()
