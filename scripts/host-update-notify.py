#!/usr/bin/env python3
"""Deliver the nightly host update report summary to the operator webhook.

Home Core sends a daily private Inbox receipt. Without a configured
HTTPS webhook URL the summary is only printed to the service journal. Silence
(a fully current report) sends nothing. A refused or failed delivery exits
nonzero so the maintenance unit visibly fails. Report values are trusted only
as bounded public metadata already written by host_maintenance.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import runpy
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ATTENTION = {'approval_required', 'review', 'blocked', 'failed', 'uncertain'}
HOST = re.compile(r'home-(?:core|spark)\Z')
TIMESTAMP = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)\Z')
MAX_REPORT = 1048576
MAX_ITEMS = 80
FIELDS = {'component', 'kind', 'status', 'installed', 'candidate', 'plan_id', 'reason'}

def bounded_text(value):
    return value if isinstance(value, str) and 1 <= len(value) <= 256 else None

def load_report(path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > MAX_REPORT):
        raise ValueError('report must be a bounded regular root-owned file')
    value = json.loads(path.read_bytes())
    if (not isinstance(value, dict) or value.get('schema_version') != 1
            or not isinstance(value.get('host'), str) or not HOST.fullmatch(value['host'])
            or not isinstance(value.get('generated_at'), str)
            or not TIMESTAMP.fullmatch(value['generated_at'])
            or not isinstance(value.get('items'), list) or len(value['items']) > 4096
            or not isinstance(value.get('summary'), dict)):
        raise ValueError('unsupported host update report')
    return value

def attention_items(items):
    rows = []
    for item in items:
        if not isinstance(item, dict) or item.get('status') not in ATTENTION:
            continue
        row = {key: text for key in sorted(FIELDS & set(item))
               if key != 'status' and (text := bounded_text(item[key]))}
        row['status'] = item['status']
        rows.append(row)
    return rows[:MAX_ITEMS]

def summary_counts(summary):
    return {key: value for key, value in sorted(summary.items())
            if isinstance(key, str) and len(key) <= 64 and isinstance(value, int)}

def post(url, body, secret=''):
    headers = {'Content-Type': 'application/json',
               'User-Agent': 'homecompute-host-update-notify/1'}
    if secret:
        timestamp = str(int(time.time()))
        delivery_id = uuid.uuid4().hex
        signed = ('%s.%s.' % (timestamp, delivery_id)).encode() + body
        headers.update({'x-openbot-timestamp': timestamp,
                        'x-openbot-delivery-id': delivery_id,
                        'x-openbot-signature': 'sha256='
                        + hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()})
    with urlopen(Request(url, data=body, method='POST', headers=headers), timeout=15) as response:
        if not 200 <= response.status < 300:
            raise ValueError('webhook refused the report receipt: %d' % response.status)

def inbox_summary(report, mcp):
    summary = summary_counts(report['summary'])
    errors = sum(summary.get(k, 0) for k in ('blocked', 'failed', 'uncertain'))
    headline = (f"{summary.get('succeeded', 0)} updated, {summary.get('current', 0)} current, "
                f"{summary.get('approval_required', 0)} need approval, {errors} failed or blocked, "
                f"{summary.get('review', 0)} need review.")
    lines = [headline]
    for status in ('failed', 'uncertain', 'blocked', 'approval_required', 'succeeded', 'review'):
        items = [i for i in report['items'] if i['status'] == status]
        if not items:
            continue
        lines.extend(['', '## ' + status.replace('_', ' ').capitalize()])
        for item in items[:50]:
            name = item['component'].removeprefix('homecompute-').removesuffix('-1')
            detail = item.get('reason', '').replace('_', ' ')
            if 'candidate' in item and 'installed' in item:
                detail = f"{item['installed']} → {item['candidate']} ({detail})"
            lines.append(f"- {name} — {detail}")
    if mcp:
        lines.extend(['', '## Daily MCP check · ' + mcp['generated_at'][:10]])
        for row in mcp['components']:
            lines.append(f"- {row['component']} — {row['status'].replace('_', ' ')}")
    else:
        lines.append('Daily MCP report stale or unavailable.')
    lines.extend(['', 'Review held changes on home-core. Prepare a fresh plan for approval.'])
    return headline, '\n'.join(lines)[:10000]


def deliver_inbox(report):
    if report['host'] != 'home-core':
        raise ValueError('Inbox limited to Home Core')
    helper = runpy.run_path(str(Path(__file__).with_name('certificate-maintenance.py')))
    try:
        path = Path('/var/lib/homecompute-mcp-maintenance-public/report.json')
        info = path.lstat()
        if info.st_uid or info.st_mode & 0o022 or not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
            raise ValueError('invalid MCP report')
        mcp = json.loads(path.read_bytes())
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(mcp['generated_at'])).total_seconds()
        if mcp['host'] != 'home-core' or not 0 <= age <= 36 * 3600:
            mcp = None
    except (OSError, KeyError, TypeError, ValueError):
        mcp = None
    headline, body = inbox_summary(report, mcp)
    receipt = helper['inbox']({
        'action': 'ingest', 'title': 'Home Core updates · ' + report['generated_at'][:10],
        'category': 'system', 'source': 'homecompute-host-update', 'priority': 'normal',
        'recipients': {'type': 'users', 'user_ids': [helper['recipient']()]},
        'send_push': True, 'push_summary': headline, 'body': body,
        'external_id': 'home-core-' + report['generated_at'][:10],
    })
    if not receipt.get('id'):
        raise RuntimeError('Inbox delivery was not confirmed')
    print('Home Core daily summary confirmed by the owner Inbox')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', choices=('home-core', 'home-spark'), required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--inbox', action='store_true')
    args = parser.parse_args(argv)
    url = os.environ.get('HOMECOMPUTE_HOST_UPDATE_WEBHOOK_URL', '')
    if url and not url.startswith('https://') or url != url.strip() or len(url) > 2048:
        raise ValueError('webhook URL must be a single bounded HTTPS address')
    report = load_report(args.report)
    if report['host'] != args.host:
        raise ValueError('report host does not match the maintenance host')
    if args.inbox:
        deliver_inbox(report)
        if not url:
            return 0
    rows = attention_items(report['items'])
    summary = summary_counts(report['summary'])
    if not rows:
        print('host update current: %s %s' % (args.host, json.dumps(summary, sort_keys=True)))
        return 0
    if not url:
        print('host update attention: %s %s' % (args.host, json.dumps(summary, sort_keys=True)))
        return 0
    payload = {'type': 'homecompute.host-update', 'occurredAt': report['generated_at'],
               'data': {'host': args.host, 'generated_at': report['generated_at'],
                        'summary': summary, 'attention': rows,
                        'delivery_at': datetime.now(timezone.utc)
                        .isoformat(timespec='seconds').replace('+00:00', 'Z')}}
    body = json.dumps(payload, sort_keys=True).encode()
    if len(body) > 60000:
        payload['data']['attention'] = rows[:20]
        payload['data']['truncated'] = True
        body = json.dumps(payload, sort_keys=True).encode()
    try:
        post(url, body, os.environ.get('HOMECOMPUTE_HOST_UPDATE_WEBHOOK_SECRET', ''))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        print('host update notification delivery failed: %r' % (error,), flush=True)
        return 1
    print('host update notification delivered: %s attention=%d' % (args.host, len(rows)))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
