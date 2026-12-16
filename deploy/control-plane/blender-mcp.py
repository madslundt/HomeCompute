"""Stateless MCP endpoint for rendering bounded scenes with Blender."""

import base64
import json
import os
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_REQUEST_BYTES = 16_384
MAX_OBJECTS = 12
SHAPES = ("box", "sphere", "cylinder", "cone")
ALLOWED_CLIENTS = {"127.0.0.1", os.environ.get("BLENDER_MCP_CLIENT_IP")}


def vector_schema(minimum, maximum):
    return {
        "type": "array", "minItems": 3, "maxItems": 3,
        "items": {"type": "number", "minimum": minimum, "maximum": maximum},
    }


VECTORS = {
    "location": ((-10, 10), [0, 0, 0]),
    "size": ((0.05, 5), [1, 1, 1]),
    "rotation_degrees": ((-360, 360), [0, 0, 0]),
    "color": ((0, 1), [0.2, 0.5, 0.8]),
}
TOOL = {
    "name": "preview_scene",
    "description": "Render a 256px Blender preview of 1–12 primitives. Axes are X/Y horizontal and Z up. "
                   "Size is the full XYZ extent in Blender units. Returns a PNG image.",
    "inputSchema": {
        "type": "object", "required": ["objects"], "additionalProperties": False,
        "properties": {"objects": {
            "type": "array", "minItems": 1, "maxItems": MAX_OBJECTS,
            "items": {
                "type": "object", "required": ["shape"], "additionalProperties": False,
                "properties": {
                    "shape": {"type": "string", "enum": list(SHAPES)},
                    **{name: vector_schema(*bounds) for name, (bounds, _) in VECTORS.items()},
                },
            },
        }},
    },
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}


def validate_scene(arguments):
    if not isinstance(arguments, dict) or arguments.keys() != {"objects"}:
        raise ValueError("Supply only the objects array.")
    objects = arguments["objects"]
    if not isinstance(objects, list) or not 1 <= len(objects) <= MAX_OBJECTS:
        raise ValueError(f"Supply 1–{MAX_OBJECTS} objects.")
    scene = []
    for obj in objects:
        if not isinstance(obj, dict) or obj.keys() - {"shape", *VECTORS} or obj.get("shape") not in SHAPES:
            raise ValueError("Each object must declare a supported shape and optional transform and color vectors.")
        primitive = {"shape": obj["shape"]}
        for name, ((minimum, maximum), default) in VECTORS.items():
            vector = obj.get(name, default)
            if not isinstance(vector, list) or len(vector) != 3 or not all(
                type(value) in (int, float) and minimum <= value <= maximum for value in vector
            ):
                raise ValueError(f"{name} must contain three numbers in [{minimum}, {maximum}].")
            primitive[name] = vector
        scene.append(primitive)
    return scene


def render_scene(scene):
    with tempfile.TemporaryDirectory(prefix="blender-preview-") as scratch:
        directory = Path(scratch)
        (directory / "scene.json").write_text(json.dumps(scene), encoding="utf-8")
        subprocess.run(
            ["blender", "--background", "--factory-startup", "--disable-autoexec", "--offline-mode",
             "--threads", "2", "--python-exit-code", "1", "--python",
             str(Path(__file__).with_name("blender-preview.py")), "--", scratch],
            cwd=scratch, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=25, check=True,
        )
        with (directory / "preview.png").open("rb") as image:
            data = image.read(256 * 1024 + 1)
        if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > 256 * 1024:
            raise ValueError("Blender returned an invalid or oversized preview.")
        return base64.b64encode(data).decode("ascii")


def dispatch(method, params):
    if method == "initialize":
        version = params.get("protocolVersion")
        return {"protocolVersion": version if version in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {}}, "serverInfo": {"name": "homecompute-blender", "version": "1.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method != "tools/call" or params.get("name") != TOOL["name"]:
        raise LookupError
    try:
        scene = validate_scene(params.get("arguments"))
        image = render_scene(scene)
    except ValueError as error:
        return {"isError": True, "content": [{"type": "text", "text": str(error)}]}
    except (OSError, subprocess.SubprocessError):
        return {"isError": True, "content": [{"type": "text", "text": "Blender could not finish the preview."}]}
    return {"content": [
        {"type": "text", "text": f"Rendered {len(scene)} objects at 256 × 256 pixels."},
        {"type": "image", "mimeType": "image/png", "data": image},
    ]}


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *_):
        pass

    def reply(self, status, body=None):
        payload = json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        if status == 405:
            self.send_header("Allow", "POST")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get("Origin") is not None:
            return self.reply(403)
        if self.path == "/health" and self.client_address[0] == "127.0.0.1":
            self.reply(200, {"status": "ok"})
        else:
            self.reply(405 if self.path == "/mcp" else 404)

    def do_POST(self):
        if self.path != "/mcp":
            return self.reply(404)
        if self.client_address[0] not in ALLOWED_CLIENTS or self.headers.get("Origin") is not None:
            return self.reply(403)
        if self.headers.get_content_type() != "application/json":
            return self.reply(415)
        protocol = self.headers.get("MCP-Protocol-Version")
        if protocol is not None and protocol not in PROTOCOL_VERSIONS:
            return self.reply(400)
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            return self.reply(400)
        length = int(lengths[0]) if len(lengths[0]) < 8 else MAX_REQUEST_BYTES + 1
        if length > MAX_REQUEST_BYTES:
            return self.reply(413)
        try:
            request = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            return self.reply(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Invalid JSON"}})
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return self.reply(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}})
        if "id" not in request:
            return self.reply(202)
        if type(request["id"]) not in (int, str):
            return self.reply(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request ID"}})
        response = {"jsonrpc": "2.0", "id": request["id"]}
        params = request.get("params", {})
        if not isinstance(params, dict):
            response["error"] = {"code": -32602, "message": "Invalid parameters"}
        else:
            try:
                response["result"] = dispatch(request["method"], params)
            except LookupError:
                response["error"] = {"code": -32601, "message": "Method or tool not found"}
        self.reply(200, response)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 18096), Handler).serve_forever()
