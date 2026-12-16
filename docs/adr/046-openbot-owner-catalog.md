# ADR-046: Share the reviewed MCP catalog on the owner OpenBot server

Status: Accepted by the owner on 2026-12-16.

## Decision

Use one full-catalog key, `openbot-agent`, for every agent on the owner
server. Extend [ADR-036](036-share-lite-llm-mcp-catalog-across-harnesses.md) with explicit owner grants
for Nod, Fjord imports, maintenance, Goma, Dinero, Outlook and invoice
sync. Include the database-managed `ev_denmark` server only while its
tool list is limited to `find_chargers`. Keep these exceptions outside
the general harness group. Review new private servers before adding them.

## Consequences

The owner consents to sharing full Goma account access, including write
tools, across these agents. Connected model providers may see results.
Authorize Goma as the OpenBot identity separately from LiteLLM Admin.
Other OAuth grants, relay credentials, tool restrictions and maintenance
approvals remain independent. Keep separate restricted callers for the
household server, model provider, maintenance and unattended jobs.
Follow the [owner runbook](../../deploy/openbot/README.md#shared-litellm-mcp-connections)
to reconcile the grant and retire superseded keys.
