"""Synthetic MCP protocol and role tests; no OpenShell mutation or paid APIs."""
from __future__ import annotations

import http.client
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy/codex-worker"))
from broker import Ledger, serve
from mcp_adapter import MAX_BODY_BYTES, MAX_RESPONSE_BYTES, TOOLS, bounded_result, call_tool, tool_inventory

PROJECT = {"repository": "example/synthetic", "base_sha": "a" * 40,
           "base_branch": "main", "classification": "cloud_allowed",
           "tests": ["python3", "-m", "unittest"], "write_prefixes": ["src/", "tests/"]}
SUBMIT = {"project": "demo", "issue_key": "synthetic:mcp:1", "summary": "Synthetic arithmetic issue", "context": "No household information"}
TOKENS = {role: "synthetic-test-token-" + role + "-" * 32 for role in ("assistant", "worker", "operator")}


class NoPublisher:
    def publish(self, *_):
        raise AssertionError("MCP must never call publisher")


class McpTests(unittest.TestCase):
    def test_openbot_has_read_only_proposals_and_exact_approved_restarts(self):
        from types import SimpleNamespace

        sys.path.insert(0, str(ROOT / 'scripts'))
        from openclaw_capabilities import Maintenance, OpenBotMaintenance
        from maintenance_plan_preparation import DOCKER, GIT_IMAGE_PINS

        operator = OpenBotMaintenance()
        ledger = SimpleNamespace(maintenance=operator, read_only_only=True)
        inventory = {row['name']: row for row in tool_inventory(ledger)}
        proposal = inventory['homecompute_maintenance_proposal']
        self.assertTrue(proposal['annotations']['readOnlyHint'])
        self.assertEqual({'nixos', *GIT_IMAGE_PINS}, set(operator.proposal_components))
        self.assertEqual({key: DOCKER[key.removeprefix('restart-')][0] for key in operator.RESTARTS},
                         operator.RESTARTS)
        prepare = inventory['homecompute_maintenance_prepare']['inputSchema']['properties']
        self.assertEqual(['home-core'], prepare['target']['enum'])
        self.assertEqual(set(operator.RESTARTS), set(prepare['component']['enum']))
        legacy = tool_inventory(SimpleNamespace(maintenance=Maintenance()))
        self.assertNotIn('homecompute_maintenance_proposal', {row['name'] for row in legacy})

        git_proposal = {'proposal': {'source_path': 'flake.lock'}}
        with patch.object(operator, '_request', return_value=git_proposal) as request:
            result = call_tool({'name': proposal['name'], 'arguments': {'component': 'nixos'}}, ledger)
            self.assertEqual(git_proposal, json.loads(result['content'][0]['text']))
            request.assert_called_once_with('proposal', {'component': 'nixos'})
        for target, component in (('home-core', 'nixos'), ('home-core', 'release'), ('home-core', 'image-stt'),
                                  ('home-core', 'restart-postgres'), ('home-spark', 'restart-homepage')):
            with self.subTest(target=target, component=component), patch.object(operator, '_request') as request:
                with self.assertRaises(ValueError):
                    operator.request('prepare', {'target': target, 'component': component})
                request.assert_not_called()

        selection = {'target': 'home-core', 'component': 'restart-homepage'}
        for unrelated in ({'target': 'home-assistant', 'component': 'core'},
                          {'target': 'home-core', 'component': 'restart-stt'}):
            receipt = {'preparation': {'status': 'preparing', **unrelated}}
            with patch.object(operator, '_request', return_value=receipt):
                self.assertEqual({'preparation': {'status': 'busy'}},
                                 operator.request('prepare', selection))

        restart = {'policy': {'target': 'home-core', 'operation': 'fix'}, 'status': 'registered',
                   'restart_container': operator.RESTARTS['restart-homepage'],
                   'classification': {'approval_required': True}, 'approved': False}
        proposals = [
            {'policy': {'target': 'home-core', 'operation': 'update'}, 'approved': True},
            {'policy': {'target': 'home-core', 'operation': 'deploy'}, 'approved': True},
            dict(restart, restart_container='homecompute-control-plane-postgres-1', approved=True),
            dict(restart, policy={'target': 'home-spark', 'operation': 'fix'}, approved=True),
        ]
        args = {'plan_id': 'a' * 32}
        for other in proposals:
            with patch.object(operator, '_request', return_value={'plan': other}) as request:
                with self.assertRaises(ValueError):
                    operator.request('run', args)
                request.assert_called_once_with('status', args)
        with patch.object(operator, '_request', return_value={'plan': restart}) as request:
            self.assertEqual('exact_root_approval_required', operator.request('run', args)['plan']['reason'])
            request.assert_called_once_with('status', args)
        approved = dict(restart, approved=True)
        receipt = {'plan': dict(approved, status='executing')}
        with patch.object(operator, '_request', side_effect=[{'plan': approved}, receipt]) as request:
            self.assertEqual(receipt, operator.request('run', args))
            self.assertEqual(['status', 'run'], [item.args[0] for item in request.call_args_list])
        with patch.object(operator, '_request', return_value={'plans': [restart, *proposals]}):
            self.assertEqual([restart], operator.request('list', {})['plans'])

    def test_android_screenshot_uses_bounded_image_content_instead_of_json_text(self):
        from types import SimpleNamespace
        import base64

        png = b"\x89PNG\r\n\x1a\n" + (b"synthetic-pixel-data" * 20000)
        encoded = base64.b64encode(png).decode("ascii")
        tool = {"name": "homecompute_android_screenshot",
                "inputSchema": {"type": "object", "properties": {}, "required": []}}
        service = SimpleNamespace(tools=[tool], validate=lambda _name, args: args,
            request=lambda _name, _args: {"device_id": "android-tablet", "available": True,
                "data": {"status": "success", "result": encoded}})
        ledger = SimpleNamespace(services=service, read_only_only=True)

        result = call_tool({"name": tool["name"], "arguments": {}}, ledger)

        self.assertFalse(result["isError"])
        self.assertEqual(result["content"], [{"type": "image", "data": encoded, "mimeType": "image/png"}])
        self.assertGreater(len(json.dumps(result).encode()), MAX_RESPONSE_BYTES)

    def test_android_screenshot_rejects_oversized_and_non_png_payloads(self):
        from types import SimpleNamespace
        import base64
        from mcp_adapter import MAX_ANDROID_SCREENSHOT_BYTES

        tool = {"name": "homecompute_android_screenshot",
                "inputSchema": {"type": "object", "properties": {}, "required": []}}
        for payload in (b"\x89PNG\r\n\x1a\n" + (b"x" * MAX_ANDROID_SCREENSHOT_BYTES),
                        b"not a png"):
            with self.subTest(payload_size=len(payload)):
                encoded = base64.b64encode(payload).decode("ascii")
                service = SimpleNamespace(tools=[tool], validate=lambda _name, args: args,
                    request=lambda _name, _args: {"device_id": "android-tablet", "available": True,
                        "data": {"status": "success", "result": encoded}})
                ledger = SimpleNamespace(services=service, read_only_only=True)

                result = call_tool({"name": tool["name"], "arguments": {}}, ledger)

                self.assertTrue(result["isError"])
                self.assertEqual(result["content"][0]["text"],
                    "Service read unavailable; retry later or ask the operator to check the integration.")

    def test_bounded_tool_result_keeps_large_unicode_attachment_text_without_ascii_expansion(self):
        text = 'ø' * 50000
        result = bounded_result({'text': text})
        self.assertEqual(json.loads(result['content'][0]['text'])['text'], text)
        self.assertLessEqual(len(json.dumps(result, ensure_ascii=False).encode()), MAX_RESPONSE_BYTES - 1024)

    def test_action_metadata_lists_are_bounded_and_never_contain_approval_or_evidence(self):
        from types import SimpleNamespace
        private = {'id': '0aa529dc-8933-4116-852e-7871f01cbe07', 'state': 'pending',
                   'error': '\\' * 4000, 'target': '\\' * 4000, 'evidence': 'PRIVATE',
                   'snapshot': 'PRIVATE', 'approval_sha256': 'PRIVATE', 'policy_json': 'PRIVATE'}
        self.ledger.actions = SimpleNamespace(list_actions=lambda: [private] * 101)
        result = call_tool({'name': 'homecompute_action_status'}, self.ledger)
        self.assertLessEqual(len(json.dumps(result).encode()), MAX_RESPONSE_BYTES)
        value = json.loads(result['content'][0]['text'])
        self.assertTrue(value['truncated'])
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertLessEqual(len(value['actions']), 100)
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.temp.name) / "tasks.sqlite3", {"demo": PROJECT})
        self.server = serve(self.ledger, TOKENS, NoPublisher(), ("127.0.0.1", 0))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.ledger.db.close()
        self.temp.cleanup()

    def request(self, payload=None, role="assistant", headers=None, method="POST", path="/mcp", raw=None):
        defaults = {"Authorization": "Bearer " + TOKENS[role], "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
        defaults.update(headers or {})
        body = raw if raw is not None else (json.dumps(payload) if payload is not None else None)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=defaults)
            response = connection.getresponse()
            encoded = response.read()
            return response.status, (json.loads(encoded) if encoded else None), dict(response.getheaders())
        finally:
            connection.close()

    def rpc(self, method, params=None, **kwargs):
        return self.request({"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}}, **kwargs)

    def tool(self, name, arguments, **kwargs):
        return self.rpc("tools/call", {"name": name, "arguments": arguments}, **kwargs)

    def test_initialize_negotiates_json_only_stateless_transport(self):
        for desired, expected in (("2025-03-26", "2025-03-26"), ("2025-06-18", "2025-06-18"), ("2025-11-25", "2025-06-18")):
            status, result, headers = self.rpc("initialize", {"protocolVersion": desired, "capabilities": {}, "clientInfo": {"name": "synthetic", "version": "1"}})
            self.assertEqual(status, 200)
            self.assertEqual(result["result"]["protocolVersion"], expected)
            self.assertEqual(result["result"]["capabilities"], {"tools": {"listChanged": False}})
            self.assertEqual(headers["Content-Type"], "application/json")
            self.assertNotIn("Mcp-Session-Id", headers)
        status, body, _ = self.request({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual((status, body), (202, None))
        self.assertEqual(self.rpc("ping")[1]["result"], {})
        self.assertEqual(self.request(method="GET")[0], 405)
        self.assertEqual(self.request(method="DELETE")[0], 405)

    def test_authentication_does_not_accept_resolver_placeholder_or_other_roles(self):
        for credential in ("", "Bearer openshell:resolve:env:HOMECOMPUTE_TASK_MCP_TOKEN", "Bearer " + TOKENS["assistant"] + "bad"):
            self.assertEqual(self.rpc("tools/list", headers={"Authorization": credential})[0], 401)
        for role in ("operator", "worker"):
            self.assertEqual(self.rpc("tools/list", role=role)[0], 403)

    def test_newer_sdk_initial_header_negotiates_then_requires_supported_version(self):
        offer = {"protocolVersion": "2025-11-25", "capabilities": {},
                 "clientInfo": {"name": "sdk2", "version": "2"}}
        header = {"MCP-Protocol-Version": "2025-11-25"}
        status, response, _ = self.rpc("initialize", offer, headers=header)
        self.assertEqual(status, 200)
        self.assertEqual(response["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(self.rpc("tools/list", headers=header)[0], 400)
        self.assertEqual(self.request({"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=header)[0], 400)
        for invalid in ("arbitrary", "2026-07-28;unsafe"):
            self.assertEqual(self.rpc("initialize", {**offer, "protocolVersion": invalid},
                                     headers={"MCP-Protocol-Version": invalid})[0], 400)
        self.assertEqual(self.rpc("initialize", offer, headers={**header, "MCP-Session-Id": "unknown"})[0], 400)
        self.assertEqual(self.rpc("initialize", offer, role="operator", headers=header)[0], 403)
        self.assertEqual(self.rpc("initialize", offer, headers={**header, "Origin": "null"})[0], 403)
        self.assertEqual(self.rpc("initialize", {**offer, "protocolVersion": "2025-06-18"}, headers=header)[0], 400)
        self.assertEqual(self.rpc("tools/list")[0], 200)

    def test_tool_inventory_has_exactly_three_finite_schemas(self):
        status, response, _ = self.rpc("tools/list")
        self.assertEqual(status, 200)
        self.assertEqual([tool["name"] for tool in response["result"]["tools"]],
                         ["homecompute_task_submit", "homecompute_task_status", "homecompute_task_cancel"])
        self.assertTrue(all(tool["inputSchema"]["additionalProperties"] is False for tool in TOOLS))
        self.assertNotIn("nextCursor", response["result"])

    def test_submission_is_pending_deduplicated_and_cannot_be_approved_from_mcp(self):
        task = json.loads(self.tool("homecompute_task_submit", SUBMIT)[1]["result"]["content"][0]["text"])["task"]
        self.assertEqual(task["state"], "pending")
        repeated = json.loads(self.tool("homecompute_task_submit", SUBMIT)[1]["result"]["content"][0]["text"])["task"]
        self.assertEqual(task["id"], repeated["id"])
        self.assertIsNone(self.ledger.claim())
        for method in ("tasks/update", "tasks/result", "tasks/cancel", "resources/read", "prompts/get", "server/discover"):
            self.assertEqual(self.rpc(method, {"id": task["id"], "state": "queued"})[1]["error"]["code"], -32601)
        for name in ("approve", "publish", "github_publish", "homecompute_task_approve", "homecompute_task_publish"):
            self.assertEqual(self.tool(name, {"task_id": task["id"]})[1]["error"]["code"], -32602)
        self.assertEqual(self.ledger.get(task["id"])["state"], "pending")

    def test_status_filters_private_fields_and_cancellation_is_explicit(self):
        task = self.ledger.submit(SUBMIT)
        result = self.tool("homecompute_task_status", {"task_id": task["id"]})[1]["result"]
        public = json.loads(result["content"][0]["text"])["task"]
        for forbidden in ("body", "context", "summary", "policy", "files"):
            self.assertNotIn(forbidden, public)
        self.assertEqual(public["result"], {})
        self.request({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": task["id"]}})
        self.assertEqual(self.ledger.get(task["id"])["state"], "pending")
        self.assertFalse(self.tool("homecompute_task_cancel", {"task_id": task["id"]})[1]["result"]["isError"])
        self.assertEqual(self.ledger.get(task["id"])["state"], "cancelled")

    def test_optional_status_lists_bounded_metadata_without_fourth_tool(self):
        task = self.ledger.submit(SUBMIT)
        result = self.tool("homecompute_task_status", {})[1]["result"]
        listing = json.loads(result["content"][0]["text"])
        self.assertEqual(listing["tasks"][0]["id"], task["id"])
        self.assertFalse(listing["truncated"])
        self.assertNotIn("body", listing["tasks"][0])
        self.assertEqual(self.tool("homecompute_task_cancel", {})[1]["error"]["code"], -32602)
        self.ledger.list_tasks = lambda: [{**task, "pr_url": "\\" * 4000, "error": "\\" * 4000,
                                           "private": "SECRET"} for _ in range(101)]
        result = self.tool("homecompute_task_status", {})[1]["result"]
        self.assertLessEqual(len(json.dumps(result).encode()), MAX_RESPONSE_BYTES)
        listing = json.loads(result["content"][0]["text"])
        self.assertTrue(listing["truncated"])
        self.assertLessEqual(len(listing["tasks"]), 100)
        self.assertNotIn("SECRET", json.dumps(result))

    def test_tool_arguments_cannot_select_urls_headers_roles_commands_or_paths(self):
        for extra in ("url", "headers", "operator_token", "command", "path", "action"):
            result = self.tool("homecompute_task_submit", {**SUBMIT, extra: "arbitrary"})[1]
            self.assertEqual(result["error"]["code"], -32602)
        for changed in ({"issue_key": "slash/not-supported"}, {"issue_key": "x" * 129}, {"project": "demo_underscore"}, {"context": "x" * 16001}):
            self.assertEqual(self.tool("homecompute_task_submit", {**SUBMIT, **changed})[1]["error"]["code"], -32602)
        self.assertEqual(self.tool("homecompute_task_status", {"task_id": "../../operator"})[1]["error"]["code"], -32602)
        self.assertEqual(self.ledger.list_tasks(), [])

    def test_transport_rejects_browser_origins_bad_protocol_media_and_large_body(self):
        for origin in ("null", "https://evil.example", "https://broker.home.arpa"):
            self.assertEqual(self.rpc("tools/list", headers={"Origin": origin})[0], 403)
        self.assertEqual(self.rpc("tools/list", headers={"MCP-Protocol-Version": "2024-11-05"})[0], 400)
        self.assertEqual(self.rpc("tools/list", headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.rpc("tools/list", headers={"Accept": "application/json"})[0], 406)
        self.assertEqual(self.request(raw="x" * (MAX_BODY_BYTES + 1))[0], 413)
        self.assertEqual(self.request(raw="{invalid")[1]["error"]["code"], -32700)
        status, nested, _ = self.request(raw="[" * 1500 + "0" + "]" * 1500)
        self.assertEqual(status, 400)
        self.assertIn(nested["error"]["code"], {-32600, -32700})
        self.assertEqual(self.request(raw=json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}).encode("utf-16"))[1]["error"]["code"], -32700)
        self.assertEqual(self.request([])[1]["error"]["code"], -32600)
        self.assertEqual(self.request({"jsonrpc": "2.0", "id": True, "method": "ping"})[1]["error"]["code"], -32600)
        self.assertEqual(self.rpc("tools/list", path="/mcp?target=operator")[0], 404)

    def test_ledger_error_details_and_private_data_never_reach_tool_result(self):
        self.ledger.submit = lambda _: (_ for _ in ()).throw(ValueError("private token or SQL diagnostic"))
        result = self.tool("homecompute_task_submit", SUBMIT)[1]["result"]
        self.assertTrue(result["isError"])
        self.assertNotIn("private token", json.dumps(result))

    def test_official_sdk_compatibility_when_reviewed_runtime_is_available(self):
        sdk_root = os.environ.get("MCP_SDK_ROOT")
        if not sdk_root:
            self.skipTest("MCP_SDK_ROOT not set; dependency-free HTTP tests still run")
        sdk = Path(sdk_root).resolve() / "dist/esm/client"
        script = "\n".join([
            "import { Client } from " + json.dumps((sdk / "index.js").as_uri()) + ";",
            "import { StreamableHTTPClientTransport } from " + json.dumps((sdk / "streamableHttp.js").as_uri()) + ";",
            "const client = new Client({name: 'synthetic-homecompute-test', version: '1'}, {capabilities: {}});",
            "const transport = new StreamableHTTPClientTransport(new URL(process.env.MCP_TEST_URL), {requestInit: {headers: {Authorization: 'Bearer ' + process.env.MCP_TEST_TOKEN}}});",
            "try {",
            "  await client.connect(transport);",
            "  const inventory = await client.listTools();",
            "  if (inventory.tools.length !== 3) throw Error('finite tool inventory required');",
            "  const result = await client.callTool({name: 'homecompute_task_submit', arguments: " + json.dumps(SUBMIT) + "});",
            "  const task = JSON.parse(result.content[0].text).task;",
            "  if (task.state !== 'pending') throw Error('submission escalated task state');",
            "  const status = await client.callTool({name: 'homecompute_task_status', arguments: {task_id: task.id}});",
            "  if (JSON.parse(status.content[0].text).task.state !== 'pending') throw Error('status mismatch');",
            "  const cancelled = await client.callTool({name: 'homecompute_task_cancel', arguments: {task_id: task.id}});",
            "  if (JSON.parse(cancelled.content[0].text).task.state !== 'cancelled') throw Error('cancellation mismatch');",
            "  console.log('Official SDK initialize/list/submit/status/cancel succeeded');",
            "} finally { await client.close(); }",
        ])
        result = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                                timeout=15, env={**os.environ, "MCP_TEST_URL": f"http://127.0.0.1:{self.port}/mcp",
                                                 "MCP_TEST_TOKEN": TOKENS["assistant"]})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Official SDK", result.stdout)

    def test_native_python_sdk2_negotiates_new_offer_with_seeded_http_header(self):
        if os.environ.get("MCP_PYTHON_SDK2") != "1":
            self.skipTest("MCP_PYTHON_SDK2 not set; run in the reviewed native SDK2 runtime")
        import httpx2
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        async def exercise():
            headers = {"Authorization": "Bearer " + TOKENS["assistant"],
                       "MCP-Protocol-Version": "2025-11-25"}
            async with httpx2.AsyncClient(headers=headers, timeout=5, trust_env=False) as client:
                async with streamable_http_client(f"http://127.0.0.1:{self.port}/mcp", http_client=client) as streams:
                    async with ClientSession(*streams) as session:
                        result = await session.initialize()
                        self.assertEqual(result.protocol_version, "2025-06-18")
                        inventory = await session.list_tools()
                        self.assertEqual([tool.name for tool in inventory.tools], [tool["name"] for tool in TOOLS])
                        result = await session.call_tool("homecompute_task_submit", SUBMIT)
                        task = json.loads(result.content[0].text)["task"]
                        self.assertEqual(task["state"], "pending")
                        result = await session.call_tool("homecompute_task_status", {"task_id": task["id"]})
                        self.assertEqual(json.loads(result.content[0].text)["task"]["state"], "pending")
                        result = await session.call_tool("homecompute_task_cancel", {"task_id": task["id"]})
                        self.assertEqual(json.loads(result.content[0].text)["task"]["state"], "cancelled")
        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
