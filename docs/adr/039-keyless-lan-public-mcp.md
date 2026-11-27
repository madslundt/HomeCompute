# ADR-039: Keyless public MCP lookups on the Default LAN

Status: Accepted, pending deployment and live verification.

Date: 2026-11-20

Default LAN clients (`192.168.10.0/24`) may use `https://llm.home.arpa/mcp`
without sending a credential. Caddy uses the socket peer address and permits
native clients and same-origin browser requests. It replaces MCP routing
headers and supplies a dedicated LiteLLM virtual key. Requests carrying
explicit credentials retain the caller's grants.

LiteLLM restricts the key to `/mcp` and an explicit tool allowlist. Context7
provides `resolve-library-id` and `query-docs`. TilbudsTrolden provides
`search_deals`, `get_store_offers`, and `list_stores`. These calls query
public documentation and retail offer sources. Household settings, recipes,
pantry, school data, workflow administration, accounting, device control, and
host maintenance still require their authenticated paths.

Selected tools for approved devices require a separate policy with reviewed
device identities, tool names, and scope. Each such policy uses a dedicated
grant and keeps any upstream identity or owner consent required for that tool.

This extends the LAN access model from [ADR-038](038-keyless-lan-model-catalog.md).
The [gateway runbook](../../deploy/control-plane/README.md#central-mcp-gateway)
describes the credential lifecycle and rollout checks.
