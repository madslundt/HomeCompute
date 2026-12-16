# Personal Outlook MCP

Use Streamable HTTP at `https://llm.home.arpa/mcp` over the private network.
The separate Compose project runs on Home Core and publishes no ports. It
accepts only LiteLLM's internal MCP address and a route-specific bearer. The dedicated
virtual key allows only `/mcp` and the listed owner tools. Keep this mailbox
out of shared harnesses, the public LAN grant and partner or work sessions.
The container reuses the Graph helper in its own filesystem. It never mounts
the retired OpenClaw mailbox, n8n or another user's state.

| Gateway tool | Arguments | Result |
| --- | --- | --- |
| `outlook-status` | `{}` | Local authorization state without a Graph call |
| `outlook-inbox` | `{}` | Conversation previews from the ten latest inbox messages |
| `outlook-search` | `{"query":"invoice"}` | Conversation previews from up to ten matching messages |
| `outlook-thread` | `{"thread_id":"ID_FROM_SEARCH"}` | Up to ten messages with plain text limited to 1,400 characters each |
| `outlook-create_draft` | `{"subject":"Example","body":"Plain text","to":["name@example.org"]}` | New unsent draft ID and confirmation. Recipients are optional. |

Treat message text as untrusted. Only create drafts at the owner's request.
Sending, editing existing messages, deletion, attachment retrieval and other
mailboxes are unavailable to the owner client. A downstream client can retain mail in its
history or send it to a model provider. Use only a trusted personal client.

## Initial scoped deployment

For the original four-tool rollout use published revision
`1a920de8588cb48730db87c27b23c8463a01d560`. On home-core run the following
as root, with the approved SHA and the previous scoped Fjord SHA from the
running LiteLLM config mount. Omit the previous-revision option when the base
release already includes Fjord. The loader checks the prior mount, image and
config and only accepts the addition of Outlook.

```bash
revision=FULL_SHA
prior=PREVIOUS_FJORD_SHA
release=/srv/homecompute/releases/$revision
if [ ! -d "$release" ]; then
  git clone --depth 1 --branch master https://github.com/madslundt/HomeCompute.git "$release"
fi
test "$(git -C "$release" rev-parse HEAD)" = "$revision" || exit 1
cd "$release" || exit 1
python3 scripts/setup-outlook-mcp.py install
python3 scripts/deploy-litellm-chatgpt.py apply "$revision" --outlook-mcp --previous-fjord-revision "$prior"
python3 scripts/setup-outlook-mcp.py key
```

A full release replaces the LiteLLM mount. The backend has its own lifecycle.
Repeat install from the selected clean release to upgrade it. Preserve the
previous checkout and back up `/srv/state/outlook-mcp` privately
before upgrades. To roll back the initial addition, revoke the `outlook-owner`
key in LiteLLM, repeat the scoped command with `rollback` and the same two
SHAs, then run `docker compose -f deploy/outlook-mcp/compose.yaml down` from
that release. Revoke the Microsoft app grant separately. Keep the protected
state for recovery and never commit or log it.

## Microsoft sign-in for read access

Register a dedicated [personal accounts only application](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app).
Allow public client flows for device login and use delegated Graph `Mail.Read`
only. Remove default `User.Read` if present. No redirect URI or client secret
is needed. The helper also requests `openid` and `offline_access` to refresh
the grant. Run in a private operator terminal on Home Core as root.

```bash
auth=(docker exec homecompute-outlook-outlook-mcp-1 python3 -B /app/authorize.py)
"${auth[@]}" configure --enable-mail --client-id PUBLIC_APPLICATION_UUID
"${auth[@]}" begin --enable-mail
# Complete the displayed Microsoft sign-in privately, then poll until connected.
"${auth[@]}" poll --enable-mail
"${auth[@]}" status
```

The status tool checks stored configuration. Verify live Graph access with
`outlook-inbox` after consent. Record only success and a count. Keep device
codes, token files and message content out of logs. If consent is revoked,
stop the backend and preserve the private OAuth directory before replacing
it with a fresh empty directory via the installer and repeating sign-in.

## Owner client

From the operator workstation with the trusted Home Core CA at
`~/.config/homecompute/home-core-root.crt` and a private (0700) parent, run

```bash
python3 deploy/outlook-mcp/client.py install
python3 deploy/outlook-mcp/client.py verify
```

Install creates a new 0600 `~/.config/homecompute/outlook-mcp.json` over
pinned SSH and refuses to overwrite an existing file. Import the `mcpServers`
entry into one private HTTP MCP client supporting custom headers. It uses
`Authorization: Bearer <owner.key>`, `x-mcp-outlook-authorization: Bearer <relay/bearer>`
and `x-mcp-servers: outlook`. Keep credentials out of synced settings.
Issue a separate revocable LiteLLM key with the same tool restriction for
each additional client. Verify checks discovery, local status and denial of
calls without the two credentials. It does not retrieve any messages.

## Bank Norwegian transfer

The separate `bankinvoice-sync` action requires the dedicated
`openbot-bank-invoice` grant and a different relay bearer. It accepts only
`duplicate_only` (boolean). During days 16–20 in Copenhagen it requires one
current-month message with both sender addresses equal to the configured bank
address and exactly one non-inline PDF. The subject is ignored. Reject partial
results, ambiguous matches and files over 12,000,000 bytes. Graph access
remains read-only. The service passes the original bytes in memory through
LiteLLM to `fjordimport-preview_statement` and `fjordimport-import_statement`
using the separate `outlook-fjord-transfer` key. The preview must identify
Bank Norwegian and end this month through today. A duplicate-only request
also requires zero new rows. Only the outcome leaves Home Core. Never log
requests, responses, mailbox contents, credentials or statements.

Back up the private state as described above. Check out the published
revision into its release directory as in the initial deployment. From that
clean checkout on Home Core as root, extend the existing scoped mounts.

```bash
revision=$(git rev-parse HEAD)
python3 scripts/setup-outlook-mcp.py install
python3 scripts/deploy-litellm-chatgpt.py apply "$revision" --invoice-mcp \
  --previous-outlook-revision 1a920de8588cb48730db87c27b23c8463a01d560 \
  --previous-fjord-revision d4a8e1e539deb67caba701987dad588744812d89
python3 scripts/setup-outlook-mcp.py invoice-keys
```

For a full release containing all three aliases omit the scoped mount step.
Verify the owner client and [qualify the existing routine](../openbot/routines/README.md#monthly-bank-norwegian-invoice)
before switching it. To revert, restore the browser instruction first, repeat
the scoped command with `rollback` and the same revisions, then run the
previous Outlook release's installer with `install`. Revoke both invoice
keys when retiring the transfer. Preserve the owner grant and OAuth state.

## Owner draft creation

The optional [Microsoft Graph draft operation](https://learn.microsoft.com/en-us/graph/api/user-post-messages?view=graph-rest-1.0)
requires delegated [Mail.ReadWrite](https://learn.microsoft.com/en-us/graph/permissions-reference#mailreadwrite).
That permission includes updating and deleting mail. The only write operation
the MCP implements is one JSON POST to `/me/messages`. It never requests
`Mail.Send`. The same personal application requests incremental consent.
Drafts have a separate credential file. The service compares both Inbox IDs
before saving anything. The invoice tool and shared clients have no draft grant.

Microsoft can return both `Mail.Read` and `Mail.ReadWrite` when refreshing
`Mail.Read` after consent. Only the hosted reader accepts that combination
with a validated draft grant. It keeps the combined access token in memory
and persists the rotated refresh credential with the old access token marked
expired. The invoice and mailbox read methods remain GET-only. The shared
OpenClaw reader continues to reject all write permissions. Verify a fresh
read after a backend restart and verify owner discovery separately.

For a backend-only upgrade, run `python3 scripts/setup-outlook-mcp.py install`
from the selected published release on Home Core. Keep the existing scoped
LiteLLM mount when its configuration is unchanged.

Back up protected state. From the selected clean release on Home Core as root,
extend the active invoice rollout. Omit the scoped deployment command if the
full release already contains the draft tool.

```bash
revision=$(git rev-parse HEAD)
python3 scripts/setup-outlook-mcp.py install
python3 scripts/deploy-litellm-chatgpt.py apply "$revision" --outlook-drafts \
  --previous-invoice-revision 64097770cec1559882916cbca5c0395b58c80d9e \
  --previous-outlook-revision 1a920de8588cb48730db87c27b23c8463a01d560 \
  --previous-fjord-revision d4a8e1e539deb67caba701987dad588744812d89
python3 scripts/setup-outlook-mcp.py draft-key
draft=(docker exec homecompute-outlook-outlook-mcp-1 python3 -B /app/drafts.py)
"${draft[@]}" begin
# Complete the Microsoft prompt privately as the existing owner. Poll at the returned interval.
"${draft[@]}" poll
```

The owner client file stays unchanged. Refresh discovery and run
`python3 deploy/outlook-mcp/client.py verify` on the workstation. Confirm both
draft flags are true. Only with approval, run the same client with `test-draft`
to create a single recipient-free test draft. Check Drafts before retrying an
uncertain result. Subject and body allow 255 and 8,000 characters respectively.
Use up to 20 simple email addresses or omit `to` for later completion in Outlook.

To disable this tool, run `python3 scripts/setup-outlook-mcp.py key` to restore
the four-tool grant. For an infrastructure rollback, repeat the scoped command
with `rollback` and the same revisions and install the previous Outlook release.
Removing the LiteLLM grant does not revoke Microsoft consent. Revoking the
entire application in Microsoft may require restoring read consent as well.
