#!/usr/bin/env python3
"""Bind only the existing Grok MCP key and authorize Goma on the owner's Mac."""
import argparse
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import shlex
import subprocess
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

ALIAS = "grokbot-mcp"
BASE = "http://127.0.0.1:4000"


def bind(request):
    rows = request("/key/list?key_alias=" + ALIAS + "&return_full_object=true")
    matches = [r for r in rows["keys"] if r["key_alias"] == ALIAS]
    if len(matches) != 1 or rows["total_pages"] != 1:
        raise ValueError("Expected one Grok key")
    row = matches[0]
    permission = row["object_permission"]
    servers = [s for s in request("/v1/mcp/server") if s["server_name"] == "goma"]
    if len(servers) != 1 or servers[0]["auth_type"] != "oauth2":
        raise ValueError("Expected the private Goma OAuth server")
    server = servers[0]["server_id"]
    if (row.get("user_id") not in (None, ALIAS) or row.get("blocked")
            or row.get("team_id") or row.get("project_id")
            or row["models"] != ["no-default-models"] or row["allowed_routes"] != ["/mcp"]
            or server not in permission["mcp_servers"]
            or not permission["mcp_tool_permissions"].get(server)):
        raise ValueError("Unexpected Grok key scope")
    if row.get("user_id") is None:
        request("/key/update", {"key": row["token"], "user_id": ALIAS})
    actual = request("/key/info?" + urlencode({"key": row["token"]}))["info"]
    # /key/info also includes null relation fields absent from /key/list.
    fields = ("key_alias", "models", "allowed_routes", "team_id", "project_id", "blocked")
    after = actual["object_permission"]
    if (actual.get("user_id") != ALIAS or any(actual.get(k) != row.get(k) for k in fields)
            or any(after.get(k) != permission.get(k) for k in after.keys() | permission.keys())):
        raise ValueError("Grok key verification failed")
    return server


def exchange(request, server, form):
    # The permanent /mcp-only key cannot write OAuth grants. Use a short-lived
    # key for just the Goma credential route, under the same dedicated identity.
    route = f"/v1/mcp/server/{server}/oauth-user-credential"
    key = request("/key/generate", {
        "user_id": ALIAS, "duration": "2m", "models": ["no-default-models"],
        "allowed_routes": [route], "object_permission": {"mcp_servers": [server]},
    })["key"]
    try:
        req = Request(BASE + "/goma/token", data=urlencode(form).encode(),
                      headers={"x-litellm-api-key": key})
        with urlopen(req, timeout=40) as response:
            if not json.load(response).get("access_token"):
                raise ValueError("Token exchange failed")
    finally:
        request("/key/delete", {"keys": [hashlib.sha256(key.encode()).hexdigest()]})


def inside_proxy(form):
    master = Path("/run/secrets/litellm_master_key").read_text().strip()

    def request(path, body=None):
        req = Request(BASE + path, data=json.dumps(body).encode() if body else None,
                      headers={"Authorization": "Bearer " + master, "Content-Type": "application/json"})
        with urlopen(req, timeout=30) as response:
            return json.load(response)

    server = bind(request)
    if form:
        exchange(request, server, form)


def remote(form=None):
    # Stream reviewed code and the single-use PKCE exchange over SSH stdin.
    # No credential values in arguments, logs, or workstation files.
    source = Path(__file__).read_text()
    runner = ('import json,sys; src,form=json.load(sys.stdin); ns={"__name__":"proxy"}; '
              'exec(src,ns); ns["inside_proxy"](form)')
    command = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", "home-core",
               "sudo -n docker exec -i homecompute-control-plane-litellm-1 python3 -c " + shlex.quote(runner)]
    result = subprocess.run(command, input=json.dumps([source, form]),
                            capture_output=True, text=True, timeout=150)
    if result.returncode:
        raise RuntimeError("Proxy operation failed. Check the key and grant before retrying.")


def authorize():
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    code = None
    received = False

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            nonlocal code, received
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            if self.headers.get("Host") != host:
                self.send_error(400)
                return
            if url.path == "/start":
                target = authorize_url
            elif (not code and url.path == "/callback" and params.get("state") == [state]
                  and len(params.get("code", [])) == 1 and "error" not in params):
                code = params["code"][0]
                target = "/received"
            elif url.path == "/received" and code:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b"Goma sign-in returned. Check the setup command for verification.")
                received = True
                return
            else:
                self.send_error(400)
                return
            self.send_response(303)
            self.send_header("Location", target)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", 0), Callback) as listener:
        host = f"127.0.0.1:{listener.server_port}"
        redirect = f"http://{host}/callback"
        authorize_url = "https://llm.home.arpa/goma/authorize?" + urlencode({
            "client_id": "goma", "response_type": "code", "redirect_uri": redirect,
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "scope": "email offline_access",
        })
        print(f"Open http://{host}/start for Goma consent", flush=True)
        deadline = time.monotonic() + 600
        listener.timeout = 1
        while not received:
            if time.monotonic() >= deadline:
                raise TimeoutError("Goma sign-in timed out")
            listener.handle_request()
    remote({"grant_type": "authorization_code", "code": code, "client_id": "goma",
            "redirect_uri": redirect, "code_verifier": verifier})
    print("Goma exchange completed. Verify the Grok connector tool list.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize", action="store_true", help="start a fresh Goma consent flow")
    args = parser.parse_args()
    remote()
    print("Verified the dedicated Grok identity and unchanged permissions.", flush=True)
    if args.authorize:
        authorize()
