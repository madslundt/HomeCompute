# HomeCompute AI automation manager

This is a parallel, source-owned replacement for the Notion database
and the active `Notion AI automations` workflow. It provides a private site for
creating, editing, archiving, and deleting automations, plus a separate data
store and a dedicated n8n workflow integration. The existing Notion database and
workflow remain unchanged. Do not copy current Notion items into this service;
transitioning data is a separate operator-approved step.

The website source lives in
[`deploy/ai-automation-manager`](../../deploy/ai-automation-manager). The
[initial concept](../../docs/images/ai-automation-manager-concept.png) and
[early desktop preview](../../docs/images/ai-automation-manager-preview.png)
record the original design.

## Using the workspace

On a phone, search the library or use the status picker, then tap an automation
to see its schedule, delivery settings, and run history. The back arrow returns
to the same filtered list. The editor keeps its save and cancel controls visible
while you scroll. On wider screens, the library and details sit side by side.

The weekly schedule counts Ready automations for each selected weekday. An
hourly check counts once on each day it runs.

## Fields

| Site field | Existing Notion field / purpose |
| --- | --- |
| Name | Name |
| Task description | AI prompt |
| Working context | Notion page Markdown body; updated after a successful run |
| Success criteria | Success criteria |
| Status | Draft / Ready / Resolved / Archived |
| Run days | Days to run (one or more weekdays) |
| Schedule | Morning 07:00, Evening 21:00, or hourly at minute 00; Europe/Copenhagen |
| Project / topic | Editable text in place of the Project relation |
| Tag | Editable text in place of the Tag relation |
| Recipients | Active Home Assistant Inbox user IDs with their current names |
| Update style | New field: fresh briefing / changes since last run / current-status check |
| Notify me | New field: every run / when content changes / when action is needed |
| Completion rule | New field: success criteria / manual archive |
| Last run / run history | Shows queued, running, failed, suppressed, pending and delivered runs |
| Run now | Choose Run now from the selected Ready automation’s three-dot menu to queue it using its existing delivery settings |

The data model and definitions are in [`CONTEXT.md`](CONTEXT.md).

## Deployment target

The internal URL is `https://automations.home.arpa`. The
Compose service joins the existing control-plane clients network and the
automation bridge at `172.28.201.5`; the firewall allows that address to reach
only the Home Assistant HTTP Inbox webhook. It has no published container port.
Only n8n at `172.28.201.2` can call its workflow API on port 8080 through the
automation bridge. Bank Norwegian MCP is disabled in production.

If a host still has the scoped `90-ai-automation-firewall.conf` compatibility
drop-in, verify that the selected release declares the same n8n-to-manager
allow rule ahead of the private-network reject. Under the deployment lock,
archive the exact old drop-in and reload systemd before switching to the
canonical release. The live firewall rules stay installed until NixOS applies
the replacement policy. After the switch, verify the firewall and Docker
units are active, check the rule order, and verify a scheduled claim. Retain
the archive for rollback to the old generation.
SQLite state is stored in `/srv/state/automation/ai-automation-manager`.
The Home LAN DNS A record points `automations.home.arpa` to `192.168.30.122`;
its source declaration is `config/ai-automation-manager-dns.json` and it must
be applied in UniFi DNS before clients can resolve the URL.

The source enables the service for Home Core. Authentication and workflow token
files are encrypted in `secrets/ai-automation-manager.sops.yaml` and materialized
only by sops-nix into the restricted `homecompute-secrets` group:

- `/run/secrets/automation/ai-automation-workflow-token` — random bearer token
  for n8n to call the site's private workflow API.
- `/run/secrets/automation/ai-automation-username` and
  `/run/secrets/automation/ai-automation-password` — site sign-in credentials.
- `/run/secrets/automation/inbox-webhook-env` — existing SOPS-managed webhook
  environment file.

Do not expose the site outside the approved private LAN/Tailscale entry points.

## n8n integration and delivery

The site exposes bearer-authenticated, internal endpoints for schedule claims,
run results, pending delivery recovery, delivery receipts, and failure records.
The n8n workflow is separate from `Notion AI automations`. It uses
the HomeCompute local model and the existing Tavily credential, and calls
the Home Assistant Inbox webhook directly. Recipient IDs are revalidated by the
Inbox when each notification is ingested. Use the run UUID as `external_id` for
Inbox idempotency and set `source` to `homecompute-ai-automations`.

The source workflow definition is
[`workflow.ts`](workflow.ts). Compile and validate the graph with the n8n
workflow SDK, then apply its changes to the existing `HomeCompute AI automation
updates` workflow as a single n8n MCP update. Reuse the existing local model,
Tavily, and manager bearer credentials. Record the previous published version
before publishing the reviewed draft. Republish that version to roll back the
workflow. This publication does not require redeploying Home Core.

Each claimed run plans up to five distinct public queries using the local
model. n8n enforces the cap before calling Tavily. A second local model call
writes the structured update from the evidence and has no search tools. When
evidence is insufficient, the update identifies the gap and keeps the automation
Ready. An automation that needs no public research skips Tavily.

Both local calls disable extended reasoning for this workflow and request a
15-minute inference timeout from LiteLLM. The n8n client allows 16 minutes for
the call. The planner gets up to 512 completion tokens, with a short excerpt
of working context. The writer gets up to 4,096 completion tokens and receives
up to three results per search, with each excerpt capped at 600 characters.
The writer still sees the complete working context.

Errors in planning, research, writing, or saving a result are reported to the
manager with the run UUID and a generic error code. Delivery errors remain
eligible for the existing pending-delivery recovery. For a stale running entry,
match its UUID to the claimed item in a terminal n8n execution before calling
the manager's authenticated failure endpoint. Recover only entries whose
execution actually failed before saving a result.

Schedule claiming is idempotent. Time-slot runs deduplicate per local date and
slot; hourly runs deduplicate per Copenhagen local hour **including UTC offset**
so the repeated autumn DST hour remains distinct. Pending notifications can be
retried without re-running the AI step. Daily schedule windows remain 07:00 and
21:00, Europe/Copenhagen, matching the existing workflow.

Manual requests are stored in SQLite until the dedicated
[`manual-poller.ts`](manual-poller.ts) workflow notices them, normally within
a minute. The poller invokes the existing worker through its private
sub-workflow trigger. The worker claims from the bearer-authenticated manager
API and uses the same result and delivery path as scheduled runs. The poller
does not retain successful polling executions. Duplicate button presses share
one queued run. Manual and scheduled runs of the same automation cannot overlap.
A running claim that is still unfinished after two hours is marked failed on a
subsequent claim or Run now request. The timed-out result can no longer update
the automation.

Only Home Assistant changes in the companion HA-automations checkout add the
read-only `action: recipients` webhook action. It returns the minimal user IDs
and names for active non-system users with configured Inbox delivery mappings.
Its default `ingest` behavior stays unchanged.

## Release and rollback

The normal Home Core release builds the manager. To update only this workload
from a reviewed commit on `origin/master`, run from that checkout on the
operator workstation:

```sh
revision=$(git rev-parse HEAD)
ssh home-core "sudo -n bash -s -- $revision" < scripts/deploy-ai-automation-manager.sh
```

This uses the declared Compose files, keeps the state directory, and takes a
private SQLite snapshot before replacing the container. It leaves the host
release marker as-is. Verify HTTPS and signed-in per-automation run history.
When releasing n8n changes, publish the worker first. Install the poller in the
same n8n project, reuse the worker's manager bearer credential, and verify the
poller calls the correct worker ID before publishing it.

For rollback, unpublish the poller, republish the previous worker version, and
run the same manager deployment command with its previous image revision. The
SQLite queue is additive. Restore the snapshot only when recovering data
because restoration discards later runs.

## Checks and rollout state

- Frontend: `npm ci && npm run build` in `deploy/ai-automation-manager`.
- Responsive browser test: after the frontend build, run
  `HOMECOMPUTE_REAL_PLAYWRIGHT=1 python3 tests/ai-automation-manager-mobile-test.py`
  from the repository root with Python Playwright and Chromium installed.
  It serves the built assets and synthetic API responses inside the browser.
- Backend syntax: `python3 -m py_compile deploy/ai-automation-manager/backend/app.py`.
- Backend integration: install the backend requirements and `httpx` in a test
  environment, then run `python3 tests/ai-automation-manager-history.test.py`.
- HA recipient mapping: run `python3 tests/hygge-inbox-recipients.test.py` from the companion HA-automations checkout.
- Workflow: validate the entire graph using the connected n8n SDK. Compile the
  tracked SDK source to JSON, then run
  `node tests/ai-automation-manager-workflow.test.mjs /path/to/compiled.json`.
- Repository validation: `./scripts/validate-repository.sh`.

The companion Home Assistant recipient action and the separate n8n workflow
must also be installed before scheduled automation runs can complete. Use their
documented Git add-on and n8n MCP lifecycles; do not modify the existing Notion
workflow.
