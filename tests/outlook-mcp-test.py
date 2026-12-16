"""Synthetic owner isolation, transport and Microsoft Graph read checks."""
import http.client
import importlib.util
import json
from pathlib import Path
import runpy
import sys
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import openclaw_outlook as graph


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


auth = load("authorize", "scripts/setup-openclaw-outlook.py")
mcp = load("outlook", "deploy/outlook-mcp/server.py")
setup = runpy.run_path(str(ROOT / "scripts/setup-outlook-mcp.py"))


class OutlookMCPTests(unittest.TestCase):
    def test_owner_policy_and_closed_catalog(self):
        names = [tool["name"] for tool in mcp.TOOLS]
        self.assertEqual(names, ["status", "inbox", "search", "thread"])
        self.assertEqual(setup["POLICY"], {"mcp_servers": ["outlook"], "mcp_tool_permissions": {"outlook": names}})
        with patch.object(auth, "status") as status:
            for name in ("send", "delete", "begin", "poll", "move", "mark_read"):
                with self.assertRaises(LookupError):
                    mcp.call(name, {})
            for args in ({"account": "other"}, {"url": "https://example.invalid"}, []):
                self.assertTrue(mcp.call("inbox", args)["isError"])
            status.assert_not_called()

    def test_disconnected_and_sanitized_errors(self):
        with patch.object(auth, "status", return_value={"status": "authorization-required"}), \
                patch.object(mcp, "Outlook") as client:
            self.assertTrue(mcp.call("inbox", {})["isError"])
            self.assertIn("authorization-required", json.dumps(mcp.call("status", {})))
            client.assert_not_called()
        with patch.object(auth, "status", side_effect=ValueError("private data")):
            result = mcp.call("status", {})
            self.assertTrue(result["isError"])
            self.assertNotIn("private data", json.dumps(result))

    def test_inbox_is_a_bounded_get_with_no_account_or_url_override(self):
        with patch.object(auth, "status", return_value={"status": "connected"}), \
                patch.object(auth, "check_client"), patch.object(graph.Outlook, "__init__", return_value=None), \
                patch.object(graph.Outlook, "_access", return_value="synthetic"), \
                patch.object(graph, "_fetch", return_value={"value": [{"conversationId": "abc", "extra": "omit"}]}) as fetch:
            result = mcp.call("inbox", {})
            data = json.loads(result["content"][0]["text"])
            self.assertEqual(data["threads"][0]["thread_id"], "abc")
            self.assertNotIn("omit", str(result))
            request = fetch.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            url = urlsplit(request.full_url)
            self.assertEqual(url.netloc, "graph.microsoft.com")
            self.assertEqual(url.path, "/v1.0/me/mailFolders/inbox/messages")
            self.assertEqual(parse_qs(url.query)["$top"], ["10"])
            for arguments in ({"account": "other"}, {"account": graph.ACCOUNT, "url": "other"}):
                with self.assertRaises(ValueError):
                    graph.Outlook(auth.CLIENT).request("inbox", arguments)
            fetch.assert_called_once()

    def test_streamable_http_requires_gateway_and_exact_bearer(self):
        with mcp.ThreadingHTTPServer(("127.0.0.1", 0), mcp.Handler) as httpd:
            httpd.bearer = "Bearer synthetic"
            thread = threading.Thread(target=httpd.serve_forever)
            thread.start()

            def send(method, **headers):
                data = {"jsonrpc": "2.0", "id": 1, "method": method}
                conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
                try:
                    conn.request("POST", "/mcp", json.dumps(data), {"Content-Type": "application/json",
                                 "Host": "outlook-mcp:18097", "Authorization": httpd.bearer, **headers})
                    res = conn.getresponse()
                    return res.status, json.loads(res.read() or b"{}")
                finally:
                    conn.close()

            try:
                self.assertEqual(send("tools/list")[0], 403)
                with patch.object(mcp, "GATEWAY", "127.0.0.1"):
                    self.assertEqual(send("tools/list", Authorization="Bearer other")[0], 401)
                    self.assertEqual(send("tools/list", Origin="https://example.invalid")[0], 403)
                    self.assertEqual(send("initialize")[1]["result"]["capabilities"], {"tools": {}})
                    self.assertEqual(send("tools/list")[1]["result"]["tools"], mcp.TOOLS)
                    self.assertEqual(send("resources/list")[1]["error"]["code"], -32601)
            finally:
                httpd.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
