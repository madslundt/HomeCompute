"""One fixed owner invoice transfer. Only a coarse outcome crosses the MCP boundary."""
import base64
from datetime import date, datetime
import json
from pathlib import Path
import threading
import urllib.error
from urllib.parse import quote, urlencode
from urllib.request import build_opener, ProxyHandler, Request
from zoneinfo import ZoneInfo

import authorize
from openclaw_outlook import GRAPH, IDENTITY, MAX_RESPONSE, NoRedirect
from drafts import HostedRead as Outlook

ZONE = ZoneInfo("Europe/Copenhagen")
SENDER = "creditinvoice@banknorwegian.dk"
LIMIT = 12_000_000
LOCK = threading.Lock()
TOOL = {
    "name": "sync",
    "description": "Check the current Bank Norwegian invoice and import it into Fjord. Returns only an outcome.",
    "inputSchema": {"type": "object", "additionalProperties": False,
                    "properties": {"duplicate_only": {"type": "boolean"}}, "required": ["duplicate_only"]},
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
}


def read(request, limit, timeout):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        length = response.getheader("Content-Length")
        if response.status != 200 or (length and int(length) > limit):
            raise ValueError
        data = response.read(limit + 1)
        if len(data) > limit or (length and len(data) != int(length)):
            raise ValueError
        return data


def graph(client, path, query=None):
    url = GRAPH + path
    if query:
        url += "?" + urlencode(query)
    token = client._access()
    for attempt in range(2):
        try:
            request = Request(url, headers={"Authorization": "Bearer " + token})
            data = read(request, MAX_RESPONSE if query else LIMIT, 20)
            break
        except urllib.error.HTTPError as error:
            error.close()
            if error.code != 401 or attempt:
                raise
            token = client._access(rejected=token)
    if not query:
        return data
    result = json.loads(data)
    if ("@odata.nextLink" in result or not isinstance(result["value"], list)
            or not all(isinstance(row, dict) for row in result["value"])):
        raise ValueError
    return result["value"]


def segment(row):
    if not IDENTITY.fullmatch(row["id"]):
        raise ValueError
    return "/" + quote(row["id"], safe="")


def fetch_pdf(client, today):
    search = f'"from:{SENDER} AND hasattachments:yes AND received:{today:%m}/01/{today:%Y}..{today:%m/%d/%Y}"'
    rows = graph(client, "", {"$search": search, "$top": "10",
                              "$select": "id,sender,from,receivedDateTime,hasAttachments"})
    if not rows:
        return None
    message, = rows
    received = datetime.fromisoformat(message["receivedDateTime"].replace("Z", "+00:00"))
    if (received.tzinfo is None or not today.replace(day=1) <= received.astimezone(ZONE).date() <= today
            or message["hasAttachments"] is not True
            or any(message[key]["emailAddress"]["address"].lower() != SENDER for key in ("from", "sender"))):
        raise ValueError
    path = segment(message) + "/attachments"
    attachments = graph(client, path, {"$select": "id,name,isInline,size,contentType", "$top": "10"})
    item, = attachments
    if (item["@odata.type"] != "#microsoft.graph.fileAttachment" or item["isInline"] is not False
            or item["contentType"].lower() != "application/pdf" or not item["name"].lower().endswith(".pdf")
            or type(item["size"]) is not int or not 0 < item["size"] <= LIMIT):
        raise ValueError
    pdf = graph(client, path + segment(item) + "/$value")
    # Graph attachment metadata may include overhead absent from the raw download.
    if (len(pdf) > LIMIT or not pdf.startswith(b"%PDF-")
            or not pdf.rstrip().endswith(b"%%EOF")):
        raise ValueError
    return pdf


def submit(action, content, day):
    key = Path("/run/outlook/fjord.key").read_text().strip()
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "fjordimport-" + action + "_statement",
                       "arguments": {"filename": "invoice.pdf", "content_base64": content}}}
    # Internal MCP bridge to LiteLLM. No redirects, proxies, agent workspace or model.
    request = Request("http://litellm:4000/mcp", data=json.dumps(body).encode(), headers={
        "x-litellm-api-key": "Bearer " + key, "x-mcp-servers": "fjordimport",
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    raw = read(request, 2_000_000, 90)
    reply = json.loads(next((line[5:] for line in raw.splitlines() if line.startswith(b"data:")), raw))
    if reply.get("id") != 1 or "error" in reply or reply["result"].get("isError"):
        raise ValueError
    result = reply["result"]
    report = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    end = date.fromisoformat(report["end"])
    if (report["source"] != "Bank Norwegian" or not day.replace(day=1) <= end <= day
            or date.fromisoformat(report["start"]) > end
            or any(type(report[k]) is not int or report[k] < 0 for k in ("added", "duplicates"))
            or report["added"] + report["duplicates"] < 1):
        raise ValueError
    return report


def transfer(client, day, duplicate_only):
    pdf = fetch_pdf(client, day)
    if pdf is None:
        return "MISSING"
    content = base64.b64encode(pdf).decode("ascii")
    preview = submit("preview", content, day)
    if duplicate_only and preview["added"] != 0:
        raise ValueError
    saved = submit("import", content, day)
    if any(saved[k] != preview[k] for k in ("start", "end", "added", "duplicates")):
        raise ValueError
    return "IMPORTED" if saved["added"] else "ALREADY_IMPORTED"


def call(name, args):
    if name != TOOL["name"]:
        raise LookupError
    try:
        if not isinstance(args, dict) or set(args) != {"duplicate_only"} or type(args["duplicate_only"]) is not bool:
            raise ValueError
        with LOCK:
            day = datetime.now(ZONE).date()
            if not 16 <= day.day <= 20 or authorize.status()["status"] != "connected":
                raise ValueError
            outcome = transfer(Outlook(authorize.CLIENT), day, args["duplicate_only"])
        return {"content": [{"type": "text", "text": outcome}]}
    except Exception:
        # Never pass provider errors, document bytes or the Fjord report to the caller.
        return {"isError": True, "content": [{"type": "text", "text": "Invoice transfer refused or unavailable."}]}
