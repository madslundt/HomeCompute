#!/usr/bin/env python3
"""Reconcile the named Paperclip agents through the authenticated board API."""
import argparse
import json
import os
import ssl
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener


CONFIG = Path(__file__).resolve().parents[1] / "deploy/paperclip/chatgpt-models.json"
ORIGIN = "https://paperclip.home.arpa"


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def reconcile(api, desired, *, apply):
    companies = [row for row in api("GET", "/companies")
                 if row["issuePrefix"] == desired["company_prefix"]]
    if len(companies) != 1:
        raise ValueError("Expected one company with the configured issue prefix")
    company_path = f"/companies/{companies[0]['id']}"
    agents = api("GET", company_path + "/agents")
    roster = {}
    for name in desired["agents"]:
        matches = [row for row in agents if row["name"] == name]
        if len(matches) != 1 or matches[0]["adapterType"] != "paperclip_runner":
            raise ValueError(f"Expected one Paperclip Runner agent named {name}")
        agent = api("GET", f"/agents/{matches[0]['id']}/configuration")
        if agent["adapterConfig"].get("provider") != "codex":
            raise ValueError(f"Expected the Codex harness for {name}")
        roster[name] = agent

    connection_path = company_path + "/ai-connections"

    def find_connection():
        matches = [row for row in api("GET", connection_path)["connections"]
                   if row["name"] == desired["name"]]
        if not matches:
            return None
        if len(matches) != 1:
            raise ValueError("Found multiple connections with the configured name")
        match = matches[0]
        if (match.get("routing") != desired["routing"] or match["ownership"] != "shared"
                or match["status"] != "connected"
                or (match["provider"], match["method"]) != ("openai", "api_key")):
            raise ValueError("Existing connection differs from the configured route or is unavailable")
        return match

    connection = find_connection()
    if connection is None and apply:
        api("POST", connection_path, {
            "provider": "openai", "method": "api_key", "ownership": "shared",
            "name": desired["name"], "routing": desired["routing"],
            "agentIds": [agent["id"] for agent in roster.values()], "allAgents": False,
        })
        connection = find_connection()
        if connection is None:
            raise ValueError("New shared connection was not returned by Paperclip")

    binding = None
    if connection is not None:
        binding = {
            "provider": "openai", "method": "api_key", "mode": "shared",
            "connectionId": connection["id"], "grantId": connection["grantId"],
        }

    for name, model in desired["agents"].items():
        agent = roster[name]
        path = f"/agents/{agent['id']}"
        runtime = agent["runtimeConfig"]
        needs_change = (binding is None or runtime.get("aiConnection") != binding
                        or agent["adapterConfig"].get("model") != model)
        if needs_change and apply:
            api("PATCH", path, {
                "expectedConfigurationRevision": agent["configurationRevision"],
                "adapterConfig": {"model": model},
                "runtimeConfig": {**runtime, "aiConnection": binding},
            })
            saved = api("GET", path + "/configuration")
            if (saved["adapterConfig"].get("model") != model
                    or saved["runtimeConfig"].get("aiConnection") != binding):
                raise ValueError(f"Paperclip did not save the selected route for {name}")
        state = "updated" if needs_change and apply else "pending" if needs_change else "configured"
        print(f"{name} | {model} | {state}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="apply and verify the scoped changes")
    parser.add_argument("--ca-file", help="HomeCompute root CA when it is outside the system trust store")
    args = parser.parse_args()
    try:
        token = os.environ.get("PAPERCLIP_BOARD_API_TOKEN")
        if not token:
            raise ValueError("Set PAPERCLIP_BOARD_API_TOKEN to an authorized board CLI token")
        context = ssl.create_default_context()
        if args.ca_file:
            context.load_verify_locations(cafile=args.ca_file)
        opener = build_opener(HTTPSHandler(context=context), NoRedirects())

        def api(method, path, payload=None):
            req = Request(ORIGIN + "/api" + path, method=method, headers={
                "Authorization": f"Bearer {token}", "Content-Type": "application/json",
            }, data=json.dumps(payload).encode() if payload is not None else None)
            try:
                with opener.open(req, timeout=60) as response:
                    return json.load(response)
            except HTTPError as error:
                raise ValueError(f"Paperclip {method} {path} returned HTTP {error.code}") from None

        reconcile(api, json.loads(CONFIG.read_text()), apply=args.apply)
    except (KeyError, OSError, URLError, ValueError) as error:
        print(f"Paperclip configuration stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
