"""Owner routine client. No mailbox, PDF, browser or direct statement credentials."""
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
KEY = Path.home() / ".config/fjord/invoice.key"
URL = "https://llm.home.arpa/mcp"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def gateway(method, params, *, omit_relay=False):
    key, token = KEY.read_text().splitlines()
    if not re.fullmatch("sk-[A-Za-z0-9_-]+", key) or not re.fullmatch("[a-f0-9]{64}", token):
        raise ValueError
    headers = {"x-litellm-api-key": "Bearer " + key,
               "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if method != "tools/list":
        headers["x-mcp-servers"] = "bankinvoice"
    if not omit_relay:
        headers["x-mcp-bankinvoice-authorization"] = "Bearer " + token
    request = urllib.request.Request(URL, data=json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
    }).encode(), headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=150) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError
    reply = json.loads(next((line[5:] for line in raw.splitlines() if line.startswith(b"data:")), raw))
    if reply.get("id") != 1 or "error" in reply or reply.get("result", {}).get("isError"):
        raise PermissionError
    return reply["result"]


def run(action, day):
    if action == "verify":
        names = [t["name"] for t in gateway("tools/list", {})["tools"]]
        if names != ["bankinvoice-sync"]:
            raise ValueError
        # Exercise the actual tool boundary without a relay token. Duplicate-only
        # prevents new rows even if the gateway is accidentally misconfigured.
        try:
            gateway("tools/call", {"name": "bankinvoice-sync", "arguments": {"duplicate_only": True}},
                    omit_relay=True)
        except PermissionError:
            pass
        except urllib.error.HTTPError as error:
            if error.code not in (401, 403, 404):
                raise
        else:
            raise ValueError
        return "VERIFIED"
    if action not in ("sync", "duplicate-test"):
        raise ValueError
    done = ROOT / (day.strftime("%Y-%m") + ".done")
    if done.exists() or not 16 <= day.day <= 20:
        return "SKIP"
    check = action == "duplicate-test"
    params = {"name": "bankinvoice-sync", "arguments": {"duplicate_only": check}}
    result = gateway("tools/call", params)
    outcome = result["content"][0]["text"]
    if outcome == "MISSING" and not check:
        return "RETRY" if day.day < 20 else "MISSING"
    if outcome not in ("IMPORTED", "ALREADY_IMPORTED") or (check and outcome != "ALREADY_IMPORTED"):
        raise ValueError
    done.touch(mode=0o600, exist_ok=False)
    return outcome


if __name__ == "__main__":
    os.umask(0o077)
    try:
        with (ROOT / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            print(run(sys.argv[1], datetime.now(ZoneInfo("Europe/Copenhagen")).date()))
    except Exception:
        sys.exit("Fjord invoice check failed. Review the private transfer service.")
