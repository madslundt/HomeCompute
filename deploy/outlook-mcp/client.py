"""Install or verify one private owner MCP client on the operator workstation."""
import argparse
import json
import os
from pathlib import Path
import re
import ssl
import stat
import subprocess
import urllib.error
import urllib.request

DIRECTORY = Path.home() / ".config/homecompute"
CONFIG = DIRECTORY / "outlook-mcp.json"
URL = "https://llm.home.arpa/mcp"


def install():
    info = DIRECTORY.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Private HomeCompute directory required")
    base = "/srv/state/outlook-mcp"
    raw = subprocess.check_output(
        ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "home-core",
         f"sudo -n cat {base}/owner.key {base}/relay/bearer"], timeout=20, text=True)
    key, token = raw.splitlines()
    if not re.fullmatch("sk-[A-Za-z0-9_-]+", key) or not re.fullmatch("[a-f0-9]{64}", token):
        raise ValueError("Invalid Outlook credentials")
    headers = {"Authorization": "Bearer " + key, "x-mcp-outlook-authorization": "Bearer " + token,
               "x-mcp-servers": "outlook"}
    client = {"type": "http", "url": URL, "headers": headers}
    os.umask(0o077)
    with CONFIG.open("x") as output:
        json.dump({"mcpServers": {"outlook": client}}, output, indent=2)
        output.write("\n")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def verify(*, test_draft=False):
    info = CONFIG.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Private client file required")
    headers = json.loads(CONFIG.read_text())["mcpServers"]["outlook"]["headers"]
    context = ssl.create_default_context(cafile=str(DIRECTORY / "home-core-root.crt"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                         urllib.request.HTTPSHandler(context=context))

    def rpc(method, params, credentials):
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        request = urllib.request.Request(URL, data=json.dumps(payload).encode(),
            headers={"Accept": "application/json, text/event-stream", "Content-Type": "application/json", **credentials})
        with opener.open(request, timeout=30) as response:
            raw = response.read(524288).decode()
        data = next((line[5:] for line in raw.splitlines() if line.startswith("data:")), raw)
        envelope = json.loads(data)
        if "error" in envelope and "result" not in envelope and credentials != headers:
            return {"isError": True}
        return envelope["result"]

    expected = {"outlook-" + name for name in ("inbox", "status", "search", "thread")}
    rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "owner-check", "version": "1"}}, headers)
    tools = {item["name"] for item in rpc("tools/list", {}, headers)["tools"]}
    if tools not in (expected, expected | {"outlook-create_draft"}):
        raise ValueError("Unexpected tool list")
    params = {"name": "outlook-status", "arguments": {}}
    result = rpc("tools/call", params, headers)
    details = json.loads(result["content"][0]["text"])
    state = details["status"]
    if details["send_enabled"] is not False:
        raise ValueError("Unexpected send capability")
    if state not in {"application-registration-required", "authorization-required", "connected"}:
        raise ValueError("Unknown connection state")
    for credentials in ({}, {"Authorization": headers["Authorization"]}):
        try:
            denied = rpc("tools/call", params, credentials)
        except urllib.error.HTTPError as error:
            if error.code not in (401, 403, 404):
                raise
        else:
            if not denied.get("isError"):
                raise ValueError("Unexpected access to Outlook")
    granted = "outlook-create_draft" in tools
    print("Verified owner tools and denied incomplete credentials. Outlook status:", state,
          "Draft tool listed:", granted, "Draft grant configured:", details["drafts_enabled"])
    if test_draft:
        if not granted or not details["drafts_enabled"] or state != "connected":
            raise ValueError("Missing draft grant")
        result = rpc("tools/call", {"name": "outlook-create_draft", "arguments": {
            "subject": "HomeCompute draft test", "body": "Unsent test draft. Safe to discard."}}, headers)
        draft = json.loads(result["content"][0]["text"])
        if result.get("isError") or draft.get("is_draft") is not True or not draft.get("draft_id"):
            raise ValueError("Draft unconfirmed")
        print("Created one unsent test draft with no recipients.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["install", "verify", "test-draft"])
    try:
        operation = parser.parse_args().operation
        if operation == "install":
            install()
        else:
            verify(test_draft=operation == "test-draft")
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Outlook client operation failed ({type(error).__name__}). Check private setup and Drafts before retrying.") from None
