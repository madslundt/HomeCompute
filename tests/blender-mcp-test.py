import http.client
import json
import runpy
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

SERVER = runpy.run_path(str(Path(__file__).resolve().parents[1] / "deploy/control-plane/blender-mcp.py"))


class BlenderMCPTest(unittest.TestCase):
    def test_scene_validation(self):
        validate = SERVER["validate_scene"]
        self.assertEqual(validate({"objects": [{"shape": "box"}]})[0]["size"], [1, 1, 1])
        for arguments in (
            {"objects": []},
            {"objects": [{"shape": "box"}] * 13},
            {"objects": [{"shape": "box", "script": "scene.py"}]},
            {"objects": [{"shape": "box", "location": [True, 0, 0]}]},
            {"objects": [{"shape": "sphere", "size": [float("nan"), 1, 1]}]},
            {"objects": [{"shape": "cone", "color": [0, 1, 2]}]},
            {"objects": [{"shape": "mesh"}]},
            {"objects": [{"shape": "box"}], "output": "./preview.png"},
        ):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                validate(arguments)

    def test_stateless_http_tool_contract(self):
        with SERVER["HTTPServer"](("127.0.0.1", 0), SERVER["Handler"]) as httpd:
            thread = threading.Thread(target=httpd.serve_forever)
            thread.start()
            try:
                with patch.dict(SERVER["dispatch"].__globals__, {"render_scene": lambda scene: "preview-data"}):
                    self.check_transport(httpd.server_port)
            finally:
                httpd.shutdown()
                thread.join()

    def check_transport(self, port):
        def send(method, params=None, request_id=1, **headers):
            request = {"jsonrpc": "2.0", "method": method, "params": params or {}}
            if request_id is not None:
                request["id"] = request_id
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                connection.request("POST", "/mcp", json.dumps(request), {"Content-Type": "application/json", **headers})
                response = connection.getresponse()
                data = response.read()
                return response.status, json.loads(data) if data else None
            finally:
                connection.close()

        status, initial = send("initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(status, 200)
        self.assertEqual(initial["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(send("notifications/initialized", request_id=None), (202, None))
        self.assertEqual(send("tools/list", **{"MCP-Protocol-Version": "2025-06-18"})[1]["result"]["tools"], [SERVER["TOOL"]])
        params = {"name": "preview_scene", "arguments": {"objects": [{"shape": "box"}]}}
        result = send("tools/call", params)[1]["result"]
        self.assertEqual(result["content"][1], {"type": "image", "mimeType": "image/png", "data": "preview-data"})
        self.assertTrue(send("tools/call", {**params, "arguments": {"objects": []}})[1]["result"]["isError"])
        self.assertEqual(send("tools/call", {**params, "name": "run_python"})[1]["error"]["code"], -32601)
        self.assertEqual(send("tools/list", Origin="https://example.com"), (403, None))
        self.assertEqual(send("tools/list", {"extra": "a" * SERVER["MAX_REQUEST_BYTES"]}), (413, None))


if __name__ == "__main__":
    unittest.main()
