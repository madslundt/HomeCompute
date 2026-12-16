"""Synthetic owner isolation, transport and Microsoft Graph read checks."""
import http.client
from datetime import date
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
invoice = load("invoice", "deploy/outlook-mcp/invoice.py")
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
            httpd.invoice_bearer = "Bearer invoice"
            thread = threading.Thread(target=httpd.serve_forever)
            thread.start()

            def send(method, path="/mcp", **headers):
                data = {"jsonrpc": "2.0", "id": 1, "method": method}
                conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
                try:
                    conn.request("POST", path, json.dumps(data), {"Content-Type": "application/json",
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
                    self.assertEqual(send("tools/list", "/mcp/invoice")[0], 401)
                    self.assertEqual(send("tools/list", Authorization=httpd.invoice_bearer)[0], 401)
                    catalog = send("tools/list", "/mcp/invoice", Authorization=httpd.invoice_bearer)
                    self.assertEqual(catalog[1]["result"]["tools"], [invoice.TOOL])
                    self.assertEqual(send("initialize")[1]["result"]["capabilities"], {"tools": {}})
                    self.assertEqual(send("tools/list")[1]["result"]["tools"], mcp.TOOLS)
                    self.assertEqual(send("resources/list")[1]["error"]["code"], -32601)
            finally:
                httpd.shutdown()
                thread.join()


class InvoiceTests(unittest.TestCase):
    day = date(2026, 12, 16)
    sender = {"emailAddress": {"address": invoice.SENDER}}
    message = {"id": "abc/def=", "sender": sender, "from": sender, "hasAttachments": True,
               "receivedDateTime": "2026-11-30T23:10:00Z"}
    pdf = b"%PDF-1.6\nsynthetic\n%%EOF\n"
    attachment = {"id": "xy/=", "name": "sample.pdf", "size": len(pdf) + 32, "isInline": False,
                  "@odata.type": "#microsoft.graph.fileAttachment", "contentType": "application/pdf"}
    report = {"source": "Bank Norwegian", "start": "2026-11-15", "end": "2026-12-15",
              "added": 0, "duplicates": 2}

    def test_exact_month_and_original_file(self):
        with patch.object(invoice, "graph", side_effect=[[self.message], [self.attachment], self.pdf]) as fetch:
            self.assertEqual(invoice.fetch_pdf(None, self.day), self.pdf)
            query = fetch.call_args_list[0].args[2]
            self.assertIn("received:12/01/2026..12/16/2026", query["$search"])
            self.assertNotIn("subject", query["$search"])
            self.assertEqual(fetch.call_args_list[2].args[1], "/abc%2Fdef%3D/attachments/xy%2F%3D/$value")

    def test_invalid_or_ambiguous_never_reaches_fjord(self):
        other = {"emailAddress": {"address": "other@example.invalid"}}
        cases = [[[self.message] * 2], [[self.message], [self.attachment] * 2], [[self.message], []]]
        for update in ({"sender": other}, {"from": other}, {"hasAttachments": False}, {"id": "../other"},
                       {"receivedDateTime": "2026-11-30T22:59:59Z"}, {"receivedDateTime": "2026-12-16T23:00:00Z"},
                       {"receivedDateTime": "2026-12-01T10:00:00"}):
            cases.append([[{**self.message, **update}]])
        for update in ({"size": 12_000_001}, {"size": 0}, {"isInline": True}, {"name": "other.html"},
                       {"@odata.type": "#microsoft.graph.itemAttachment"}, {"contentType": "text/html"}):
            cases.append([[self.message], [{**self.attachment, **update}]])
        for data in (b"invalid", b"%PDF-truncated", b"%PDF-" + b"0" * 12_000_000 + b"%%EOF"):
            cases.append([[self.message], [self.attachment], data])
        with patch.object(invoice, "submit") as submit:
            for responses in cases:
                with patch.object(invoice, "graph", side_effect=responses), self.assertRaises(ValueError):
                    invoice.transfer(None, self.day, False)
            submit.assert_not_called()

    def test_missing_and_incomplete_search(self):
        with patch.object(invoice, "graph", return_value=[]), patch.object(invoice, "submit") as submit:
            self.assertEqual(invoice.transfer(None, self.day, False), "MISSING")
            submit.assert_not_called()
        with patch.object(invoice, "read", return_value=b'{"value":[],"@odata.nextLink":"private"}'), \
                patch.object(graph.Outlook, "_access", return_value="test"), self.assertRaises(ValueError):
            invoice.graph(object.__new__(graph.Outlook), "", {"$top": "10"})

    def test_preview_before_save_with_no_new_rows_in_qualification(self):
        import base64
        with patch.object(invoice, "fetch_pdf", return_value=self.pdf), \
                patch.object(invoice, "submit", return_value=self.report) as submit:
            self.assertEqual(invoice.transfer(None, self.day, True), "ALREADY_IMPORTED")
            self.assertEqual([x.args[0] for x in submit.call_args_list], ["preview", "import"])
            self.assertTrue(all(base64.b64decode(x.args[1]) == self.pdf for x in submit.call_args_list))
        with patch.object(invoice, "fetch_pdf", return_value=self.pdf), \
                patch.object(invoice, "submit", return_value=dict(self.report, added=1)) as submit:
            with self.assertRaises(ValueError):
                invoice.transfer(None, self.day, True)
            self.assertEqual(submit.call_count, 1)
            self.assertEqual(invoice.transfer(None, self.day, False), "IMPORTED")

    def test_wrong_statement_or_invalid_counts_stop_before_import(self):
        for update in ({"end": "2026-11-10"}, {"end": "2026-12-17"}, {"source": "other"},
                       {"duplicates": 0}, {"added": -1}, {"start": "2026-12-16"}):
            response = {"id": 1, "result": {"structuredContent": {**self.report, **update}}}
            with patch.object(invoice, "fetch_pdf", return_value=self.pdf), \
                    patch.object(Path, "read_text", return_value="test"), \
                    patch.object(invoice, "read", return_value=json.dumps(response).encode()) as read, \
                    self.assertRaises(ValueError):
                invoice.transfer(None, self.day, False)
            self.assertEqual(read.call_count, 1)

    def test_no_parameters_can_select_mail_or_leak_data(self):
        with patch.object(auth, "status") as status:
            for args in ({}, {"duplicate_only": 0}, {"duplicate_only": False, "id": "a"}):
                self.assertTrue(invoice.call("sync", args)["isError"])
            status.assert_not_called()
            with self.assertRaises(LookupError):
                invoice.call("search", {})
            with patch.object(invoice, "datetime") as clock:
                clock.now.return_value.date.return_value = self.day
                status.side_effect = ValueError("private contents")
                self.assertNotIn("private contents", str(invoice.call("sync", {"duplicate_only": False})))


if __name__ == "__main__":
    unittest.main()
