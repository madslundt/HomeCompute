"""Small file-to-MCP client for the owner OpenBot routine. No scheduling or email access."""

import base64
import fcntl
import json
import os
import stat
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parent
KEY = Path.home() / ".config/fjord/import.key"
URL = "https://llm.home.arpa/mcp"


def gateway(method, params):
    request = Request(URL, data=json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
    }).encode(), headers={
        "x-litellm-api-key": "Bearer " + KEY.read_text().strip(),
        "x-mcp-servers": "fjordimport",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    })
    with urlopen(request, timeout=100) as response:
        if response.headers.get_content_type() == "text/event-stream":
            for line in response:
                if line.startswith(b"data:"):
                    reply = json.loads(line[5:])
                    if reply.get("id") == 1:
                        break
            else:
                raise ValueError("Missing MCP response")
        else:
            reply = json.load(response)
    if "error" in reply or reply.get("result", {}).get("isError"):
        raise ValueError("Gateway rejected request")
    return reply["result"]


def submit(tool, content, day):
    result = gateway("tools/call", {
        "name": "fjordimport-" + tool + "_statement",
        "arguments": {"filename": "invoice.pdf", "content_base64": content},
    })
    report = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    end = date.fromisoformat(report["end"])
    if (report["source"] != "Bank Norwegian" or end.replace(day=1) != day.replace(day=1)
            or end > day or report["added"] + report["duplicates"] < 1):
        raise ValueError("Unexpected statement")
    return report["added"]


def run(action, day):
    if action == "verify":
        names = {t["name"] for t in gateway("tools/list", {})["tools"]}
        if names != {"fjordimport-preview_statement", "fjordimport-import_statement"}:
            raise ValueError("Unexpected tool list")
        return "VERIFIED"
    month = day.strftime("%Y-%m")
    done = ROOT / (month + ".done")
    if done.exists() or not 16 <= day.day <= 20:
        return "SKIP"
    path = ROOT / (month + ".pdf")
    if action == "status":
        if path.exists():
            return "STAGED " + str(path)
        return f"FETCH {path}\nSender: creditinvoice@banknorwegian.dk"
    if action != "upload":
        raise ValueError("Unknown action")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Invalid attachment path")
        pdf = stream.read(12_000_001)
    if not pdf.startswith(b"%PDF-") or len(pdf) > 12_000_000:
        raise ValueError("Invalid PDF")
    content = base64.b64encode(pdf).decode("ascii")
    submit("preview", content, day)
    added = submit("import", content, day)
    done.touch(mode=0o600)
    path.unlink()
    return "IMPORTED" if added else "ALREADY_IMPORTED"


if __name__ == "__main__":
    os.umask(0o077)
    with (ROOT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            print(run(sys.argv[1], datetime.now(ZoneInfo("Europe/Copenhagen")).date()))
        except (OSError, KeyError, ValueError, IndexError, TypeError) as exc:
            sys.exit("Fjord check failed: " + type(exc).__name__)
