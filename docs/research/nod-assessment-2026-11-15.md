# Nod on HomeCompute

Verified 2026-11-15. Nod is an Apache-2.0 research preview from n8n Labs. It
runs a single-owner assistant with a private browser and workspace, scheduled
tasks, and app connections. It can also build, test, and publish workflows in a
separately connected n8n instance. HomeCompute already has public web research
through OpenClaw and workflow authoring through n8n MCP. Nod is worth a trial
when its interactive browser and review flow would improve a specific job,
such as preparing a cancellation for owner review. Public comparisons and
unpublished workflows with synthetic data are suitable first tests.
[Nod overview](https://nod.n8n.io/docs/get-started/what-is-nod/), [n8n workflow authoring](https://nod.n8n.io/docs/use/n8n/)

## Placement on home-core

Run any Nod pilot in a dedicated Linux KVM guest on `home-core`, with its own
Docker daemon. Upstream supports AMD64 and ARM64 and suggests two cores, 8 GB RAM
and 50 GB disk to start. It requires Docker Engine 25+, Compose v2, OpenSSL and
a SHA-256 utility. Its Compose runtime proxy mounts the Docker socket, which
conflicts with the shared host's workload contract. A dedicated guest keeps
that socket inside the VM. The model stays behind HomeCompute's existing gateway.
[Server prerequisites](https://nod.n8n.io/docs/deploy/self-host/), [Pinned Compose source](https://github.com/n8n-io/nod/blob/e697ec36504826bb3151907f457e4498fb95cedc/deployment/self-host/compose.yaml), [HomeCompute host boundary](../adr/017-consolidated-application-host.md)

`home-core` has KVM, 14 logical CPUs, about 46 GiB RAM and 501 GiB free on the
state filesystem. With the agents, Codex and toolbox guests running, two spot
checks showed about 11–12 GiB available and no swap. An 8 GiB guest would leave
roughly 3–4 GiB before VM overhead. The existing toolbox startup check requires
4 GiB of host headroom above its guest allocation, a useful comparison for
capacity planning. Measure under representative load before adding an always-on
guest. A time-boxed pilot is the better starting point if a concrete task calls
for it. [Toolbox preflight](../../modules/nixos/toolbox-vm.nix)

## Installation and pilot

In a provisioned guest, the upstream source procedure uses the pinned v0.7.6
commit. The commands below are for that guest.

```bash
git clone https://github.com/n8n-io/nod.git
git -C nod checkout --detach e697ec36504826bb3151907f457e4498fb95cedc
cd nod/deployment/self-host
sh setup.sh
docker compose up -d --build --wait
```

[v0.7.6 release](https://github.com/n8n-io/nod/releases/tag/nod-v0.7.6), [Server source install](https://nod.n8n.io/docs/deploy/self-host/#build-from-source)

1. Leave the server bound to loopback. From the Mac use `ssh -N -L
   4310:127.0.0.1:4310 <user>@<nod-guest>` through the approved guest access
   path, using `-J home-core` if the guest route requires a jump host. Visit
   `http://localhost:4310`. The generated `NOD_AUTH_TOKEN` grants full access
   to the instance. The Mac can use a browser or the desktop app's **Connect to
   a server** mode. Schedules run on the server.
   [Server tunnel](https://nod.n8n.io/docs/deploy/self-host/#open-a-remote-server-without-a-domain), [Desktop client](https://nod.n8n.io/docs/get-started/install-desktop/)
2. In onboarding choose **More providers → Your own server**, or use
   **Settings → Models → Add connection → OpenAI-compatible**. Use
   `https://ai.home.arpa/v1`, a dedicated model-only LiteLLM key, and select
   `automation-moe`. Set up and verify HomeCompute DNS, TLS trust and gateway
   egress from Nod's server container. The generic OpenAI-compatible connection
   gives Nod text, including page structure, without screenshot inputs.
   [Local model setup and limits](https://nod.n8n.io/docs/connect/local-models/), [HomeCompute access policy](../access-policy.md)
3. Start with public data. Turn off usage analytics in **Settings → Privacy &
   data** if enabled, and leave conversation traces off. Managed app requests
   and results can pass through n8n's connection service and Composio. Try a
   public product comparison, inspect the steps in Usage, then test the Trust
   check on a harmless action. Nod can infer permission from a request, and a
   rule to ask first can require confirmation even then.
   [Data flows](https://nod.n8n.io/docs/trust/security-review/), [Approvals](https://nod.n8n.io/docs/trust/approvals/)

The public releases list was desktop-only at verification time. GitHub's
November 15 CI run published AMD64 and ARM64 server bundles for a different
commit, with artifacts retained for 14 days. A permanent HomeCompute install
needs a reviewed guest and workload declaration, restricted egress, external
secrets, and a tested backup of the database, workspace, browser data and Vault
key.
[Server install and tunnel](https://nod.n8n.io/docs/deploy/self-host/#open-a-remote-server-without-a-domain), [CI bundles](https://github.com/n8n-io/nod/actions/runs/43678505387), [Backup and restore](https://nod.n8n.io/docs/deploy/server-operations/)

## Optional n8n connection

Use **Apps → n8n → Connect** and supply a test instance URL. With **Settings →
Instance-level MCP** enabled there, use OAuth and review the offered scopes.
Start with workflow reads, then grant draft creation for a test if needed.
Ask Nod to build a manual-trigger workflow that transforms sample JSON and
leaves it unpublished. HomeCompute's production HTTPS instance is
`https://n8n.home.arpa`. Its owner MCP catalog includes workflow edit, execution,
publication, agent administration and data-table writes. Keep those privileges
out of the pilot. A persistent workflow change follows the repository's
[automation workflow](../../automations/README.md).
[Nod MCP connection](https://nod.n8n.io/docs/connect/mcp-api-cli/#n8n), [n8n MCP permissions](https://docs.n8n.io/connect/connect-to-n8n-mcp-server/#using-oauth2), [HomeCompute MCP inventory](mcp-access-inventory-2026-11-10.md)

## Verification

- From the Mac, `https://ai.home.arpa/v1/models` listed `automation-moe`.
  A synthetic `/v1/chat/completions` request returned the expected structured
  tool name and argument. The tool was never executed. The alternative direct
  Tailscale gateway on port 8443 failed its TLS handshake from this Mac.
- `https://n8n.home.arpa/healthz` returned 200. An unauthenticated request to
  `/mcp-server/http` returned 401. Guest-to-gateway connectivity, Nod onboarding,
  OAuth, browser behavior, approval behavior, the Compose startup and the
  deployed HomeCompute revision remain unverified. This assessment made no
  desktop installation or server deployment.
