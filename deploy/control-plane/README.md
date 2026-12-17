# NixOS control-plane workload

This is the deliberately small first stack for `home-core`: Caddy, one
LiteLLM process, and a PostgreSQL instance dedicated to LiteLLM.

## Why this split

| NixOS host | This Compose project | Separate Compose projects, same host | Separate host |
| --- | --- | --- | --- |
| SSH, time sync, updates, disk health, networking, firewall, backup transport, Docker Engine, sops-nix secrets, `/srv/state` | Caddy, one LiteLLM worker, dedicated PostgreSQL | n8n, browser workers, agent/code sandboxes, toolbox builds | Home Assistant, GB10 inference |

Redis is deferred entirely, not relocated; see below.

The third column shares this host's kernel. [ADR-017](../../docs/adr/017-consolidated-application-host.md)
accepts that because no fourth machine exists. Those projects must not join the
`internal` network defined here, must not mount the Docker socket, and must
read their secrets from a different sops group — otherwise the split in this
table is a naming convention rather than a boundary.

PostgreSQL is present because independently revocable LiteLLM virtual keys are
a day-one requirement. LiteLLM's bootstrap database account is separate from
its non-superuser application owner. Redis is not needed for one worker and
would otherwise introduce another credential and prompt/response retention
surface. Add a LiteLLM-dedicated Redis/Valkey only before enabling multiple
workers/replicas or after explicitly approving response caching and retention.

## Model routes

The LiteLLM `model_list` is generated from
[`config/model-catalog.json`](../../config/model-catalog.json) and
[`config/capability-routes.json`](../../config/capability-routes.json):

```bash
python3 scripts/model_registry.py validate
python3 scripts/model_registry.py check
python3 scripts/model_registry.py render
```

The renderer changes only the `model_list` block. Key scopes, authentication,
privacy/logging, database configuration, retries, and transport remain explicit
and reviewed. See the [managed routing runbook](agent-routing.md) for the new
role aliases and opt-in key scopes. `automation-moe` remains a direct local
text alias. Approved consumers can select [`local-first-hetzner`](agent-routing.md#hetzner-fallback)
for gateway-managed failover from Spark to Hetzner. The former
`automation`, `home`, `automation-moe-nvidia`, and `automation-qualification`
aliases selected candidate or qualification listeners; they are omitted from the
gateway model list. The artifact remains marked candidate because its full
quality qualification is incomplete. Disabled aliases backed by stopped models
are omitted. The cold CPU automation standby remains an operator-run
maintenance action.

The Flash-Next deployment declares `supports_reasoning` in the model catalog
so LiteLLM accepts the Responses API thinking effort sent by Paperclip Codex.
The upstream accepts `low`, `medium`, and `xhigh`.

`automation-moe` has a per-deployment request budget of 600 seconds. This value
is the default for callers. The AI automation manager requests 900 seconds for
its model calls. Caddy allows 16 minutes for response headers on the LiteLLM
proxy so the gateway can honor this longer request budget. Verify timeout
behavior against the image pinned in `config/control-plane.env.example` with
synthetic refused, non-responsive, error, and streaming upstreams before
promoting the generated config. Model generation does not create, broaden, or
revoke any virtual key.

The generated model list assigns explicit zero cost to local models unless a
route has a configured rate card. `automation-moe` uses the owner-supplied rates
in `config/capability-routes.json`: $0.15/M input, $0.47/M output, $0.016/M
cache reads, and $0.20/M cache creation (5-minute cache). The cache-read rates
shown for general and 5-minute reads are both $0.016/M; LiteLLM uses its single
cache-read rate field for both. Usage reports this configured attribution; it
is not a measure of electricity, hardware amortization, or actual provider spend.
Use LiteLLM Admin at `/ui/` → Usage for spend by model and virtual key. The
separately hosted token-count dashboard and refresh timer are retired; the
metadata privacy trigger remains in place.

### ChatGPT subscription routes

| HomeCompute alias | ChatGPT provider target |
| --- | --- |
| `chatgpt-sol-latest` | `chatgpt/gpt-6.2-sol` |
| `chatgpt-astra-latest` | `chatgpt/gpt-6.3-astra` |
| `chatgpt-terra-latest` | `chatgpt/gpt-6.1-terra` |
| `chatgpt-luna-latest` | `chatgpt/gpt-6-luna` |

Update upstream targets in the tracked model registry.
LiteLLM's ChatGPT provider needs a gateway-owned subscription login. One OAuth
account is shared by every virtual key allowed to call these aliases; LiteLLM
does not select a different ChatGPT account per key.

Do not use **Models & Endpoints → LLM Credentials → Add Credential** for this
login. That form saves provider credential values; the ChatGPT subscription
login is a device-flow OAuth file. After deploying the Compose mount and
directory, sign in from an interactive shell on `home-core`:

```bash
sudo docker exec -it --user 101:101 homecompute-control-plane-litellm-1 \
  python3 -c 'from litellm.llms.chatgpt.authenticator import Authenticator; Authenticator().get_access_token()'
```

Complete the displayed device-code flow in your browser. Do not paste the code
or tokens into chat, shell history, or Git. LiteLLM writes the refreshable
credential to `/srv/state/control-plane/chatgpt-auth/auth.json`, mounted at
`/run/homecompute/chatgpt` and owned by container UID 101. The file must remain
writable because LiteLLM rotates refresh tokens in place. After sign-in, restart
LiteLLM so the configured deployments initialize with the credential:

```bash
sudo docker compose --env-file /etc/homecompute/control-plane.env \
  -f /srv/homecompute/current/deploy/control-plane/compose.yaml restart litellm
```

Verify only file metadata and a successful synthetic request; never print the
JSON contents. Keep the directory private and include it in the protected
backup/restore plan for `/srv/state/control-plane`.

Give each client a separate virtual key restricted to only the aliases it needs,
with no MCP grants unless separately approved. Clients on the trusted Default
LAN can also choose these aliases through the keyless model API. A request for
one of these aliases uses the shared gateway account and has no per-token API
charge in LiteLLM. Use request/token limits to control subscription quota.

#### Sol and Astra alias-only rollout

Use this lifecycle if the full Home Core release is blocked and the operator
approves updating these two aliases separately. It reads their generated
entries from the selected published `origin/master` commit and combines them
with the deployed release's config. The tool locks deployment, verifies the
running Compose hash and pinned image, recreates only LiteLLM, and checks
container health and the mounted config. On failure it reapplies the previous
mount. Use a model-scoped key for a synthetic Responses request to each alias
afterward.

From the operator workstation, fetch and review the exact commit, then run:

```bash
git fetch origin master
revision=FULL_SHA
git show "${revision}:scripts/deploy-litellm-chatgpt.py" |
  ssh -o BatchMode=yes -o StrictHostKeyChecking=yes home-core \
    "sudo -n python3 - apply $revision"
```

The printed SHA-256 covers the generated file under
`/var/lib/homecompute/litellm-chatgpt`. The full host revision marker continues
to identify the underlying release. A full deployment will supersede this
mount with the release config. To restore the underlying release's LiteLLM
config before then, repeat the command with `rollback` instead of `apply` and
the same source revision.

#### Paperclip reasoning flag rollout

If the operator approves a scoped rollout, use the same reviewed release
procedure with `apply "$revision" --automation-reasoning` as the script
arguments. The tool verifies that the published `automation-moe` entry differs
from the running release's entry only by `supports_reasoning: true`. The
resulting config is stored under `/var/lib/homecompute/litellm-automation-reasoning`.
Only LiteLLM is recreated. Verify a synthetic `xhigh` Responses call from
Paperclip using its [live probe](../paperclip/README.md#local-inference).
If the probe fails, use `rollback "$revision" --automation-reasoning` with
the same revision. A normal Home Core deployment replaces the scoped mount.

## Central MCP gateway

LiteLLM also owns the private MCP gateway on `https://llm.home.arpa/mcp`. Keep
server definitions in `litellm-config.yaml`. The catalog contains the local
read-only Aula and TilbudsTrolden services, public Context7 documentation, the
n8n instance MCP with its reviewed 55-tool catalog, [Goma](#goma-account-connection)
and the hosted Dinero accounting MCP (beta). The private HomeCompute capability relay has aliases for
Hermes owner, Android UI access, and isolated OpenBot maintenance. Clients
send the corresponding bearer credentials as server-specific `x-mcp-<server-alias>-authorization`
headers alongside a separate LiteLLM key. The shared relay accepts LiteLLM
requests at `/mcp` from its fixed source address. LiteLLM trusts the relay using the
read-only Home Core CA certificate. Context7 and n8n share the isolated internal
client network with LiteLLM; the local MCP backends use the separate
`mcp-backends` network. n8n's instance MCP token is mounted from the SOPS-managed
`control-plane/n8n-mcp-token` secret. Existing direct clients stay in place
until their individual grants and workflows are migrated and verified.

The [hosted Outlook MCP](../outlook-mcp/README.md) serves the owner's personal
mailbox. Require both the dedicated LiteLLM grant and the Outlook relay bearer.
Keep it outside `all-harness-mcps` and the public LAN tools. Microsoft sign-in
and tokens stay with the isolated backend. The optional
[create_draft tool](../outlook-mcp/README.md#owner-draft-creation) requires
separate Microsoft consent and the owner draft grant. It cannot send mail.

The separate `bankinvoice` alias exposes only `bankinvoice-sync` to a dedicated
owner routine key with its own relay credential. The owner OpenBot
key also has both gateway grants. Keep the two relay credentials separate
and exclude both aliases from general harness, partner and public grants. Home Core uses a
separate two-tool Fjord import key for this transfer. Follow the
[scoped rollout](../outlook-mcp/README.md#bank-norwegian-transfer).

The `fjord` alias connects to the household finance app on Home Core over
Streamable HTTP. Its four read tools can return merchant names and individual
transactions. Enrolled harnesses receive these tools through `all-harness-mcps`,
including agents using OpenBot's shared connection. Use `fjord-read` for keys
that only need Fjord. Keep it outside the keyless LAN catalog. Verify discovery
and call `find_expenses` for an empty month without logging transaction data.
The finance app has its own lifecycle.

To apply only this addition, use the scoped LiteLLM rollout above with
`apply "$revision" --fjord-mcp`. It checks that the published config differs
from the deployed config only by the Fjord entry. Use
`rollback "$revision" --fjord-mcp` to restore the prior mount. A full Core
release replaces the scoped mount.

To extend a running Fjord-only rollout to the enrolled harnesses in one
restart, pass `--previous-fjord-revision FULL_PRIOR_SHA` alongside
`--fjord-mcp` for both apply and rollback. This requires the previous scoped
file for the same base release and permits only the additional access group.
Rollback restores the private Fjord registration.

For the next step from the shared read registration, pass its SHA as
`--previous-fjord-revision` with `--fjord-mcp`. The guard allows only the
`fjordimport` alias and its two statement tools. Run the published
`scripts/setup-litellm-harness-mcp-access.py --openbot-fjord-only` on Core
as root to add the `openbot-fjord` grant to the owner OpenBot connection.
Verify `fjordimport-preview_statement` and `fjordimport-import_statement`
with that key. Other harnesses and the LAN catalog get no import grant.
For rollback use the same two SHAs and flags with `rollback` to restore
the shared read registration. Revoke the import group from the owner key
and the routine's dedicated key when retiring the integration.

The shared `blender` alias renders small CPU previews with a fixed Blender
script and accepts only primitive scene data. Its read-only container uses
the same Nixpkgs package as Paseo, accepts requests only from the LiteLLM
backend address, and discards temporary renders. Verify discovery and one
PNG render with an enrolled harness key. The keyless LAN catalog should
continue to list only its approved public tools.

To roll back, first redeploy the previous Core release, then remove the
retired `blender-mcp` container using the Blender release's Compose file,
Core env file and `BLENDER_RELEASE` set to the retired SHA.

The [Default LAN public MCP policy](../../docs/adr/045-keyless-lan-public-mcp.md)
permits only public Context7 and TilbudsTrolden lookups. The release provisions
its separate virtual key before starting Caddy. On an approved Default LAN
client, send MCP `initialize` and `tools/list` to `https://llm.home.arpa/mcp`
without a credential and verify the five documented tools. Repeat from outside
that LAN and confirm authentication is required. An authenticated harness
should retain its existing catalog. Compare tool names without retaining
responses or request content in the deployment record.

LiteLLM's Admin UI manages MCP access on this private host. The deployment marks
existing unscoped virtual keys `no-mcp-servers` before Caddy exposes the route;
programmatically generated service keys use the same deny sentinel. Give each
harness a separate virtual key and assign `all-harness-mcps` only to harnesses
intended to access the full catalog. Keep model-only service keys denied.
Servers are configured with
`allow_all_keys: false`; `n8n-owner` grants the reviewed instance catalog,
while `docs-public` grants only Context7. Each HomeCompute relay alias has a
distinct access group, and its client must present that principal's existing
bearer. OpenBot connections are server-wide, so its team server's dedicated key
grants the full catalog to all agents on that server. The
[owner OpenBot policy](../../docs/adr/046-openbot-owner-catalog.md)
extends `openbot-agent` beyond `all-harness-mcps` while keeping the
`automation-moe` model limit. The maintenance key remains scoped to
`homecompute_openbot_maintenance`. The Android alias remains allowlisted to five read tools
and five bounded UI interaction tools; the full catalog group does not change
that tool allowlist. For other keys, select No MCP Servers unless the harness
is intended to receive the full catalog. The UI stores virtual keys and grants
in the LiteLLM database; release config remains the source for the server catalog.
The release idempotently grants the group to the known `hermes-desktop-mcp`,
`hermes-agent`, `openbot-agent`, and `opencode-home-core` keys while preserving
service-key deny sentinels. This includes household and workflow tools.
`AULA_MCP_WRITE=0` and `AULA_MCP_RAW=0` keep Aula writes and arbitrary raw API
calls disabled.
Dinero is deliberately outside `all-harness-mcps`: it can post transactions.
Grant `dinero-owner` only to owner-operated keys. Its upstream uses
interactive OAuth (authorization code with PKCE and dynamic client
registration at the Visma Connect issuer), so LiteLLM stores an
owner-consented token per caller and the first caller for a granted key
completes one browser sign-in before `tools/list` succeeds.
For setup and the client migration plan, see [ADR-033](../../docs/adr/033-litellm-mcp-gateway.md)
and the [gateway evaluation](../../docs/research/mcp-gateway-evaluation-2026-11-10.md).

The private `nod` alias uses a separate path on the native relay. The owner
OpenBot key receives the `openbot-nod` grant and the existing `homecompute`
connection supplies the OpenBot-specific Nod bearer as
`x-mcp-nod-authorization`. The alias stays outside both the general harness
grant and the keyless LAN catalog.
See the [Nod bridge runbook](../nod/README.md#openbot-delegation).

The `llm.home.arpa` private DNS A record must point to `192.168.30.122` in the
home LAN resolver. Caddy also retains `mcp.home.arpa` as a compatibility alias
while existing clients are migrated. Use `/mcp` for MCP clients and `/ui/` for
the LiteLLM Admin UI; `/mcp` is a protocol endpoint, so opening it in a browser
without a client key returns an authentication challenge. The Homepage administration card
opens the Admin UI.

A staged OpenBot upgrade can begin using `llm.home.arpa` while an older
Home Core release still serves only `mcp.home.arpa`. In that case, stage the
exact published release on Home Core and use the scoped rollout:

```sh
revision=FULL_RELEASE_SHA
release="/srv/homecompute/releases/$revision"
sudo git clone --single-branch --branch master https://github.com/madslundt/HomeCompute.git "$release"
sudo git -C "$release" checkout --detach "$revision"
sudo python3 "$release/scripts/deploy-litellm-gateway-hostnames.py" --revision "$revision"
sudo systemctl start homecompute-openbot-tls-monitor.service
```

The helper checks the live Caddy Compose configuration, applies the published
TLS site to both names, and restarts only Caddy. It preserves the active
Paperclip overlay. Both endpoints must challenge unauthenticated clients,
and the installed OpenBot runtime probe must pass. The helper restores the
previous Caddy config if verification fails. It records the previous
Compose arguments and config hashes in
`/var/lib/homecompute/litellm-gateway-hostnames/FULL_RELEASE_SHA/receipt.json`.
The next full Home Core rollout supplies the same route from canonical
Compose wiring.

For a response-timeout-only release on a host with existing Caddy overlays,
use the same staged checkout and append `--response-timeout-only` to the
deployment command. It updates only the timeout in the mounted LiteLLM proxy
snippet while retaining the other sites and overlays. The receipt contains
the previous Compose arguments for a Caddy-only rollback.

Speech clients use the [speech API contract](../../docs/speech-api.md).
`whisper` serves transcription. `tts-danish` and `tts-english` are stable
capability aliases for the selected bilingual OmniVoice service; `omnivoice`
remains available for existing clients. Plapre is retired. The dedicated
[OmniVoice lifecycle](../omnivoice/README.md) owns speech adapters; model and
voice qualification remain separate from successful API checks.

Caddy remains in this project while it fronts only this gateway. The official
image starts as root, but it listens on unprivileged container port 8443, has
only its binary-required `NET_BIND_SERVICE` capability, has a read-only root filesystem, and can write
only its named data/config volumes. A Docker socket, host network, privileged
mode, devices, and broad host bind mounts are absent. LiteLLM uses the signed
upstream non-root image family. PostgreSQL starts directly as Alpine UID/GID 70 with all capabilities removed.
Its state directory must be owned by 70:70; NixOS tmpfiles provisions this.
Starting directly preserves supplementary group 989 for reading SOPS secrets;
the official root entrypoint would discard that group when switching users.

The Caddy edge also serves the separately managed PodWave application at
`https://podwave.home.arpa/`. PodWave does not join the control-plane internal
networks. Its dedicated bridge is shared only with Caddy, and its second bridge
allows outbound provider requests. The site is available without a login on
the private LAN and household tailnet. See the
[PodWave runbook](../podwave/README.md) for setup, DNS, provider configuration,
backup, and recovery.

### Home Assistant device control

The private `homeassistant` alias uses Home Assistant's
[Device control endpoint](https://www.home-assistant.io/integrations/mcp_server/#configuration-options)
at `http://192.168.30.30/api/mcp/assist`. Enable **Model Context Protocol**
under **Settings → System → AI** on Home Assistant and confirm the individual
Device control URL is present. Keep the main URL's settings unchanged. The
individual URL ignores the main URL's read-only setting. Review Assist exposure
and user permissions before granting access, especially for locks, doors and
scenes that can trigger other actions. The gateway allowlist permits live
state lookup and device commands. It excludes general action calls, script
tools, calendars and generic to-do operations.

The same alias allows seven read-only queries from the HA repository's
`hygge_dashboard` integration. These read household shopping, cached offers,
inventory, expiry dates, meals, the battery plan and electricity prices.
They are an explicit grant independent of voice exposure. Results can reach
a bot's selected model provider. The HA integration checks the local login
and request identity at discovery and invocation. Keep both bots on the
individual Assist URL with their separate credentials.

The gateway registration and bot enrollment are separate. Only grant
`homeassistant-assist` to `openbot-agent` and `grokbot-mcp`. OpenBot shares
the connection across its agents. Grok keeps its existing MCP-only route.
Both use their existing LiteLLM authentication at `https://llm.home.arpa/mcp`.
LiteLLM supplies a different stored credential for each user. Keep Home
Assistant credentials out of bot headers and logs. They can carry broader
permissions outside MCP. The gateway-to-appliance hop uses plain HTTP on
the trusted services LAN.

Deploy and restart Home Assistant with the reviewed integration first.
For a LiteLLM-only upgrade of the existing per-user alias, first verify
the mounts in the [Goma rollout](#scoped-rollout-over-outlook-drafts).
Use that command with the reviewed dashboard gateway revision, replacing
`--goma-mcp` with
`--homeassistant-mcp --previous-assist-revision 0c4848fa58a53dcf79dd3666bae24dc76dfa512d --previous-goma-revision ee32eed79aea924f5703a35d6390442ea412043f`.
Keep all four earlier revision arguments. Verify the prior Assist mount
matches the per-user revision before applying. The guard allows only
the seven additional tools. If still using the delegated mount, first
apply the per-user revision with the delegated revision
`98abf357e5e9d7e8a8fb05bd93054605ea2fc6f0` as the previous Assist revision.
Use `rollback` with the same arguments as the upgrade to restore its prior
mount. Runtime grants and accounts remain intact.

After deploying the gateway, inspect enrollment from the reviewed published
checkout. Repeat with `--apply` after the final dash inside the SSH command
to enroll both bots.

```sh
revision=$(git rev-parse HEAD)
git show "${revision}:scripts/setup-homeassistant-mcp.py" | ssh -o BatchMode=yes -o StrictHostKeyChecking=yes home-core 'sudo -n python3 -B -'
```

Setup creates local-only, non-admin users `LiteLLM OpenBot` and `LiteLLM Grok`
through Home Assistant's authentication API. It discards the random passwords,
revokes the login sessions and stores 365-day access tokens using LiteLLM's
per-user credential API. The operator credential stays on Home Core. Review
incomplete enrollments manually. To withdraw access, remove the group from
the affected key, delete its saved server credential and revoke the matching
dedicated Home Assistant account. To renew before expiry, remove the old
credential and dedicated account, then repeat enrollment and verify access.

Verify the aggregate `tools/list` through each bot's own connection. Check
for `homeassistant-homeassistant__GetLiveContext` and the exposed controls.
Expect seven additional names with prefix `homeassistant-hygge_dashboard__`
and suffixes `get_shopping_list`, `get_discounts`, `search_inventory`,
`get_expiring_items`, `get_meal_plan`, `get_energy_plan`, and
`get_electricity_prices`. Refresh the tool lists on both clients. Check
each with an empty argument object and discard the household payloads.
Check the state lookup with `{"domain":"light"}` and discard the results.
Check that keyless LAN clients cannot select the alias. Test writes with a
fixture.

### Goma account connection

[Goma](https://goma.gg/ai-assistenter) can look up Danish grocery prices,
read personal purchases and change shopping lists, meal plans and alerts.
Keep it outside the shared harness and keyless LAN grants.

1. Sign in to [LiteLLM Admin](https://llm.home.arpa/ui/) as the intended
   account owner. Open **MCP Servers → goma → MCP Tools → Authorize**.
2. Sign in with an email-enabled Goma account and approve the connection.
   LiteLLM registers the OAuth client and requests `email` and `offline_access`
   for token refresh. No Goma API key or manual client ID is needed.
3. Try a price lookup for coffee. An external MCP client needs a virtual key
   owned by the same LiteLLM user and granted `goma-account`. Each user must
   authorize separately. To remove the saved connection, select **Disconnect**
   under **MCP Servers → My Connections**.

The gateway's `PROXY_BASE_URL` sets the private HTTPS origin for OAuth callbacks
behind Caddy. For OpenBot, follow the [owner connection
procedure](../openbot/README.md#shared-litellm-mcp-connections).
For the private Grok Bot Home-core connector, keep the existing
`grokbot-mcp` key restricted to `/mcp`, no models and its reviewed tool list.
The key must already have an explicit Goma grant. From a reviewed commit
on the owner workstation with SSH access to Core, run
`python3 scripts/setup-grokbot-goma.py --authorize`. Open the printed
loopback URL in a browser signed into the intended Goma account without
a different LiteLLM session. Approve access only for that account.
The command binds the key to its own `grokbot-mcp` user and uses S256 PKCE.
A separate two-minute key can write just that user's Goma credential.
The command deletes it after exchange. Running without `--authorize`
reconciles only the key identity. Never reuse Admin or OpenBot tokens.

Verify an authenticated `tools/list` through the Grok connector. Expect
the existing tools plus the granted Goma names, then compare **Connect
apps → Manage → Home-core → Tools** after discovery. A successful token
response alone does not establish that LiteLLM stored the grant.
To withdraw access, remove Goma from the Grok key's server and tool
permissions and revoke the corresponding grant. Block the Grok key for
immediate isolation. Reverting the script does not undo a saved grant.

Check the pinned issuer against [Goma's resource metadata](https://mcp.goma.gg/.well-known/oauth-protected-resource/mcp/konto)
if discovery fails.

#### Scoped rollout over Outlook drafts

Use the full release when deploying Home Core normally. To extend the existing
[Outlook draft rollout](../outlook-mcp/README.md#owner-draft-creation) with
only Goma and its callback origin, set `revision` to the reviewed full SHA on
`origin/master`. Verify that the prior revisions below match the active mounts.
From the workstation run

```bash
git show "${revision}:scripts/deploy-litellm-chatgpt.py" |
  ssh -o BatchMode=yes -o StrictHostKeyChecking=yes home-core \
    "sudo -n python3 - apply $revision --goma-mcp \
      --previous-drafts-revision 51699f41c8ed57b294194a0b9a50d76563a11065 \
      --previous-invoice-revision 64097770cec1559882916cbca5c0395b58c80d9e \
      --previous-outlook-revision 1a920de8588cb48730db87c27b23c8463a01d560 \
      --previous-fjord-revision d4a8e1e539deb67caba701987dad588744812d89"
```

The guard verifies the prior configuration chain and recreates only LiteLLM.
Verify the mounted SHA-256 against the published configuration, check the
authenticated MCP server list and confirm the keyless catalog omits Goma.
Repeat with `rollback` and the same revisions to restore the prior mount.
The full host marker stays unchanged.

## Network and transport policy

Only Caddy publishes a host port in the default profile: TCP 443 on the exact
IPv4 addresses in the control-plane environment. The optional speech profile
adds only the two Home Assistant-restricted Wyoming ports described below.
There is no TCP 80 or UDP 443. Wildcard IPv4 and IPv6 publications are
forbidden.

- `edge` contains Caddy and LiteLLM. It is the sole egress-capable application
  bridge; LiteLLM is given its default route there.
- `clients` is an isolated internal bridge shared by Caddy, LiteLLM, and Open
  WebUI. It carries gateway and browser traffic without an outbound route.
  Open WebUI publishes no host ports.
- `state` contains LiteLLM and PostgreSQL, is `internal`, and uses Docker's
  isolated gateway mode. PostgreSQL has no host publication. Caddy cannot join
  this network.
- LiteLLM listens on `0.0.0.0:4000` only inside its container namespace. This
  narrow exception is necessary for Caddy to reach it and is not a host bind.

The canonical model base is `https://llm.home.arpa/v1`. Clients on the trusted
Default LAN (`192.168.10.0/24`) can omit the API key or use the literal
`local` for clients that require a value. `GET /v1/models` lists every loaded
LiteLLM alias, including the explicit ChatGPT subscription models. Caddy uses
the peer address and applies keyless access only to model listing and the
supported inference operations. Same-origin browsers and native clients can use
this access. Explicit credentials keep their own scopes and authentication
errors. Caddy also admits requests from the isolated agents relay, production
n8n, and the fixed Paperclip, PodWave, and Open WebUI private network addresses.
These workloads use the same URL. PodWave and n8n retain their local model
scope. Keyless text generation from the agents bridge uses the existing Spark
intake gate during model swaps. The private Docker listener serves only model
API requests. MCP and the operator UI use LiteLLM authentication.

The release runs `scripts/setup-lan-catalog-key.py` after LiteLLM starts and
before Caddy starts. It reconciles a non-admin, model-API-only virtual key
against the loaded model list, excludes cloud-enabled role aliases, and verifies
the listing with that key. Back up
`/srv/state/control-plane/caddy-data/lan-catalog-key` with the LiteLLM database.
After deploying, compare the keyless listing from the Default LAN against the
release model list with the cloud-enabled role aliases excluded. Check that a scoped key still lists only its models and
that a guest or tailnet peer outside that subnet receives HTTP 401 with no key.

The compatibility inference API on `ai.home.arpa` and the Tailscale
certificate hostname retains its existing local model scope. Caddy supplies a
restricted virtual key when a client sends no credentials or an unrecognized/expired key;
valid explicit client keys retain their scopes. Credential checks use a GET
probe so inference bodies remain untouched. Provision the key with
`sudo python3 scripts/setup-network-inference.py` after LiteLLM is healthy and
before starting the new Caddy entrypoint. Full host deployment does this in that
order. The root-owned 0600 key lives at
`/srv/state/control-plane/caddy-data/network-inference-key`; back it up with the
LiteLLM database. Missing/empty state prevents Caddy from starting. Browser CORS
allows all origins without cookies and handles OPTIONS on the API base and
exposed model-listing/inference paths, including bare checks and trailing
slashes. It includes private-network approval for clients that request it.
Actual request methods remain restricted. Inside the agents VM,
`http://ai.home.arpa:18080/v1` is the host-only compatibility transport
for the pinned OpenShell router. It continues to use the local model scope.

The opt-in Daythread long-recording Whisper path uses the separate
`/recording-stt/v1/audio/transcriptions` route. Caddy accepts it only from the
Daythread backend address, limits the request to 40 MB, and proxies over the
existing Spark 18007 forward with a 30-minute response-header deadline. The
Spark relay requires the existing Whisper role key, validates complete mono
16 kHz PCM16 WAV up to 1,200 seconds, and passes the original multipart body
and native provenance headers through. The ordinary `/v1/audio/transcriptions`
route keeps its existing 32 MB gateway and 60-second relay bounds. The host
firewall permits only the Caddy edge and existing LiteLLM edge to reach the
18007 tunnel listener; the deployed SSH forwarding account must also allow the
existing remote target `127.0.0.1:8007` before this source route can be enabled.

`https://home-core.tail479ad.ts.net:8443/v1` uses a public Let's Encrypt
certificate for phone/browser clients. `ai.home.arpa` retains the private CA.
Before Caddy startup, run `sudo python3 scripts/renew-gateway-certificate.py --no-restart`;
normal host deployment does this automatically. The Nix-owned
`homecompute-gateway-certificate.timer` renews the certificate daily as needed
and restarts Caddy only for a changed certificate or a pending retry. Certificate
files stay in the existing `/data` mount; the host Tailscale socket is not mounted.

These networks are coarse membership controls, not per-port or egress policy.
The installer requires Docker Engine 28+ and Compose 2.33.1+. It also sets the
daemon-wide default bind for future user-defined bridge publications to
`127.0.0.1` as a fail-safe.

Start on `127.0.0.1`. The production Tailscale publication is paired with the
repository-owned `HC-CADDY-INGRESS` policy in
`modules/nixos/automation-network.nix`: Docker's original destination
`100.110.248.102:8443` is accepted only from `tailscale0` and rejected from every
other forwarded ingress path. Rebuild NixOS and verify both allowed and denied
clients whenever the address or interface changes.

LiteLLM-to-compute traffic is plain HTTP only on the dedicated, non-routed
point-to-point link. The versioned `HC-COMPUTE` policy permits the fixed
LiteLLM container address to six OpenAI-compatible compute ports. Two separate,
fixed relay addresses may reach only Plapre Wyoming port 10201 and Hviske
Wyoming port 10301; every other forwarded flow is rejected. Host and container-forwarded traffic
to the compute subnet is rejected unless it leaves the dedicated interface,
preventing bearer credentials from falling back through the LAN default route
while the cable is down. A routed
replacement must use a compute certificate trusted by LiteLLM or a mutually
authenticated tunnel.

### Opt-in SSH fallback while the private NIC is down

The dedicated `enp45s0` link remains the preferred production transport. When
that physical path is unavailable, `modules/nixos/compute-ssh-tunnel.nix`
provides a deliberately opt-in fallback over the trusted management network.
It forwards only these `home-spark` loopback listeners:

| Edge client | Host-side tunnel endpoint | Remote loopback destination |
| --- | --- | --- |
| LiteLLM `172.28.200.3` | `172.28.200.1:18003` | `127.0.0.1:8003` (Hviske HTTP transcription relay) |
| LiteLLM `172.28.200.3` | `172.28.200.1:18005` | `127.0.0.1:18400` (private proxy for `automation-moe`) |
| LiteLLM `172.28.200.3` | `172.28.200.1:18007` | `127.0.0.1:8007` (Whisper Turbo transcription relay) |
| LiteLLM `172.28.200.3` | `172.28.200.1:18006` | `127.0.0.1:8006` (Home Assistant fast model) |
| Plapre relay `172.28.200.4` | `172.28.200.1:18201` | `127.0.0.1:10201` |
| Hviske relay `172.28.200.5` | `172.28.200.1:18301` | `127.0.0.1:10301` |

No primary text, embedding, vision, legacy STT, or legacy TTS port is carried
by this fallback. The host INPUT chain permits each local port only from its
named container address and rejects every other source. SSH uses
`BatchMode`, `ExitOnForwardFailure`, strict pinned-host-key checking, and a
15-second server-alive interval. It restarts persistently but never falls back
to passwords, an agent, or an unpinned host key.

Provision the credentials without copying a private key into Git or the Nix
store:

1. On `home-core`, create `/etc/homecompute/compute-tunnel` as root mode `0700`.
   Generate a dedicated Ed25519 key at
   `/etc/homecompute/compute-tunnel/id_ed25519`; the private key must be
   `root:root` mode `0400`.
2. At the `home-spark` console, create the unprivileged
   `homecompute-tunnel` account. Add only the generated public key to its
   `authorized_keys`, prefixed with:

   ```text
   restrict,port-forwarding,permitopen="127.0.0.1:8005",permitopen="127.0.0.1:8006",permitopen="127.0.0.1:10201",permitopen="127.0.0.1:10301"
   ```

   The `home-spark` host firewall must admit SSH for this account only from
   `192.168.30.122`; no inference listener is moved off loopback.
3. Record the `home-spark` host key for `192.168.30.126` in
   `/etc/homecompute/compute-tunnel/known_hosts`. Verify its fingerprint at the
   physical console before trusting it. Keep the file root-owned and not
   group/world writable.
4. Set `homecompute.computeSshTunnel.enable = true` in the `home-core` host
   configuration, build, inspect the diff, and switch. This single option
   starts the persistent service and rewrites only the automation, Home
   Assistant, Plapre, and Hviske upstreams in
   `/etc/homecompute/control-plane.env` to the host-side ports above. The
   checked-in environment template remains on
   `COMPUTE_TRANSPORT=dedicated-link`.
5. Recreate LiteLLM and, when ready, the optional speech relays using the
   regenerated environment file. Verify positive access from `.3`, `.4`, and
   `.5`, and negative access from every other edge container before promoting
   any route.

To return to the preferred cable, stop the speech relays, set the option back
to `false`, rebuild, and recreate the affected containers. Confirm direct
`10.77.10.10` health before removing the dedicated tunnel account or key. Do
not run both transports under the same semantic route during cutover.

## Live deployment

The K15 deployment is recorded in [control-plane-deployment.md](../../docs/control-plane-deployment.md).
Its gateway uses `home-core.tail479ad.ts.net` on the Tailscale address, and
`/etc/homecompute/control-plane.env` holds the resolved production settings.
Backups remain deferred by the operator. The restricted SSH transport is live
for `automation-moe`, `home-fast`, Plapre, and Hviske. It forwards the
`automation-moe` alias to Qwen3.8 Flash-Next on home-spark loopback port 18300;
the listener is not exposed on the LAN. The selected candidate is now
Qwen4 35B-A3B FP8 when the
[guarded Qwen4 switch](../compute-node/README.md#qwen4-35b-a3b-fp8-trial) has
passed Spark checks and that revision has been applied to the gateway. The Qwen3.8-27B endpoint remains
stopped.

The release catalog includes local backends, explicit Codex ChatGPT subscription
routes, and the scoped managed routes in the [routing runbook](agent-routing.md).
The Hetzner Inference Token is delivered to LiteLLM through SOPS when the
Hetzner fallback release is deployed.

### On-demand automation standby

The optional `automation-backup` profile runs the pinned Unsloth
Qwen3.6-35B-A3B `UD-Q4_K_M` GGUF with CPU-only llama.cpp on `home-core`.
It has no published port and shares only an isolated internal network with
LiteLLM. Both deployments belong to the `automation` model group. The normal
gateway config prefers Spark; `maintenance-start` warms and tests home-core,
then briefly recreates only LiteLLM with an alternate config that explicitly
prefers the CPU standby. This avoids waiting for a dead-but-connected Spark
tunnel during a planned swap.

The model and image stay cached, but the process is stopped during normal
operation so it does not reserve roughly 28 GiB of memory. Before a planned
Spark model swap, run:

```bash
sudo /srv/homecompute/current/scripts/setup-home-core-automation-backup.sh prepare
sudo /srv/homecompute/current/scripts/setup-home-core-automation-backup.sh maintenance-start
```

Confirm no automation request is active before running `maintenance-start`,
because the gateway recreation can interrupt an in-flight model request. Do
not stop the Spark endpoint until the command reports that its direct Danish
content/tool-call smokes and the stable `automation` alias smoke all passed.
Perform the swap, then verify the new Spark endpoint. Restore normal routing
and release the CPU model's RAM afterward:

```bash
sudo /srv/homecompute/current/scripts/setup-home-core-automation-backup.sh maintenance-stop
```

When stopped, this is a cold cached recovery path rather than instant failover.
An unexpected Spark outage can still produce failures until an operator starts
the standby. Never retry an entire n8n workflow after it may have performed a
write; retry only the model step, and keep write steps idempotent.

Live measurements on 2026-09-26: the 22,134,528,992-byte GGUF loaded in about
11–16 seconds, used about 12.7 GiB RSS, passed direct Danish/tool-call smokes
and a LiteLLM maintenance-route smoke, then stopped cleanly. `home-core` had
about 39 GiB available RAM afterward. This standby protects `automation`, not
the currently deployed n8n alias `automation-moe`; that alias mismatch is an
open availability gap.

The `assistant-canary` alias routes to the live 64K `automation-moe` endpoint
for the synthetic Hermes pilot. Give Hermes its own LiteLLM virtual key limited
to `assistant-canary`; never reuse the n8n key or the LiteLLM administrative
key. Promotion to the stable `assistant` alias requires the Hermes streaming,
tool-call, mixed-load, outage, and rollback gates.

## Installation

```bash
sudo nixos-rebuild build --flake .#home-core
sudo nixos-rebuild switch --flake .#home-core
sudo docker compose --env-file config/control-plane.env.example \
  -f deploy/control-plane/compose.yaml config --quiet
sudo docker compose --env-file config/control-plane.env.example \
  -f deploy/control-plane/compose.yaml up -d
```

The optional `speech-proxies` profile stages the two unauthenticated Wyoming
streams on the LAN-facing `home-core` address. It is deliberately absent from
normal deployment. Start it only after the private cable, both compute services,
the `HC-COMPUTE-V2` policy, and the Home Assistant-only ingress rules are
healthy:

```bash
sudo docker compose --profile speech-proxies \
  --env-file /etc/homecompute/control-plane.env \
  -f /srv/homecompute/current/deploy/control-plane/compose.yaml \
  up -d --build --wait plapre-wyoming-proxy plapre-openai-tts hviske-wyoming-proxy
```

The intended Home Assistant endpoints are `192.168.30.122:10201` for Plapre
TTS and `192.168.30.122:10301` for Hviske STT. The relays parse and log no
speech payloads, fail health checks when their upstream is unavailable, and
are restricted at the Docker ingress boundary to the Home Assistant appliance
at `192.168.30.30`. Piper `:10200` and Faster Whisper `:10300` remain the
rollback services.

The runtime environment file contains only deployment settings and paths.
sops-nix creates the root-owned secret files with group `homecompute-secrets`
and mode `0440`; the fixed group ID is passed to the non-root LiteLLM container.

Use fixed semantic-version tags plus reviewed manifest digests. The validator
allow-lists Docker Official Caddy/PostgreSQL repositories and LiteLLM's signed
GHCR non-root repository; moving `latest` or `main-stable` tags are rejected.
LiteLLM 1.110.4 is the latest version published in the approved non-root
repository. LiteLLM 1.111.0 consolidates its distribution into a different
image. Requalify its entrypoint, runtime user, secret access, and authenticated
model and MCP routes before selecting that image.
The deployment manifest records the rendered Compose hash, every mounted
artifact hash, runtime versions, requested image references, and actual
container image IDs.

## TLS, keys, and state

Home Core pins the official Caddy 2.11.9 Alpine image by its OCI index digest.
The normal Home Core release updates the gateway and Paperclip proxies.
Mattermost, the native MCP relay and the OpenClaw communication relay use their
own install or deploy procedures. Verify each running image after applying its
owning lifecycle.

### Token usage reporting retirement

The aggregate token usage dashboard and its refresh timer are no longer hosted.
The `/usage/` Caddy route is removed, and Homepage has no token usage link.
LiteLLM's existing database privacy trigger remains installed: it removes
prompt, response, request-body, and free-form metadata fields from usage rows.
The trigger is independent of the retired dashboard and preserves the
control-plane's content-retention policy.

`ai.home.arpa` uses Caddy's internal CA. The smoke test reads that CA and uses
normal certificate validation; it never uses `curl --insecure`. Install the
root only on approved clients. The online CA private key is in `caddy-data`, so
compromise can mint trusted certificates; encrypt its off-host backup and
limit client trust to devices that need this service.

Caddy exposes approved `/v1/*` inference routes and `/healthz`. It intentionally
returns 404 for the LiteLLM admin UI and key-management API on the AI gateway
host. It also serves the separately named `chat.home.arpa` and
`models.home.arpa` virtual hosts; the latter serves only the Spark model
controls. Open WebUI remains on `clients`. Hermes and its dedicated
dashboard listeners were retired on 2026-10-27. These virtual hosts use
Caddy's internal CA. Install that CA on approved clients
before opening those pages.

Provision and revoke virtual keys from an administrator shell inside LiteLLM's
container namespace; do not distribute the master key to clients or publish the
management route for convenience. Open WebUI receives its own revocable
LiteLLM virtual key. `/srv/state/open-webui/data` contains its database,
conversation history, and uploads; the state directory is provisioned by NixOS
but still needs an encrypted off-host backup and restore procedure. The
deployment script leaves Open WebUI stopped until both runtime key files exist.

The Model Manager application and its dedicated SSH bridge are no longer part
of the home-core release. The Spark model controls at `models.home.arpa/control/`
remain served by their separate lifecycle.
The `embedding` alias now routes to Harrier 0.6B on home-core through the private
clients network. Its OpenAI-compatible `/v1/embeddings` endpoint uses the same
gateway admission, optional credentials, and CORS policy as the other APIs.
The network key scope is expanded explicitly with
`sudo python3 scripts/setup-network-inference.py --enable-embedding`.
Vision, English STT, and TTS candidates are also absent from the production
LiteLLM model list and Caddy route allow-list while staged. Qualify one modality
at a time against its direct private listener; add a gateway alias only through
an explicit promotion change with route, quota, monitoring, and rollback tests.

Back up and restore-test `/srv/state/control-plane` together with the persistent
sops age identity before production use. Never change the LiteLLM salt after
virtual keys exist. The NixOS backup module remains disabled until its real
off-host repository and runtime password path are configured. Image updates
are manual and require backup plus release-note and vulnerability review; no
automatic container updater is installed.

### Spark transcription over the HTTPS gateway

The replacement target is now full Whisper Large-v3 for every STT alias.
Use the [Whisper lifecycle](../whisper-stt/README.md) and
[ADR-027](../../docs/adr/027-unified-whisper-large-v3-stt.md). The older split
deployment instructions below are historical rollback context, not the desired
activation path. The existing core Wyoming service name and tunnels remain
compatible with the new single relay.

The network model `stt-danish` routes `/v1/audio/transcriptions` to the running
Spark Hviske v5.3 GPU service. Run `scripts/setup-compute-hviske-stt.sh http-up` to build/start only the
logging-free `hviske-http` profile; it publishes `127.0.0.1:8003` and needs no
primary model restart. Its isolated Python/FFmpeg image converts phone audio
to PCM WAV, with 10 MB/60 second/4 concurrent request bounds. The dedicated forwarding-only SSH account must allow
`127.0.0.1:8003`. Home-core maps it to `172.28.200.1:18003`, admitting only
LiteLLM at `172.28.200.3`. Set `COMPUTE_STT_DANISH_BASE_URL` to that `/v1` URL.
When migrating an existing reviewed text-only network key, run
`scripts/setup-network-inference.py --enable-stt` on home-core after adding the
model; ordinary provisioning verifies scope without widening existing keys.
The common HTTPS base works without client credentials and permits browser
preflight. The `whisper-turbo` alias serves the separate pinned Spark Whisper Large-v3
Turbo container through `172.28.200.1:18007` to `127.0.0.1:8007`, admitting
only LiteLLM. Use `COMPUTE_STT_MULTILINGUAL_BASE_URL` for that `/v1` URL.
Migrate an existing reviewed Danish+text network key with
`scripts/setup-network-inference.py --enable-whisper`.

The isolated `deploy/whisper-stt/compose.yaml` uses the existing compute runtime
identity and shared upstream key paths from `/etc/gb10-ai/hviske.env`. Run its
`whisper-fetch` and `whisper-accept` services with the `prepare` profile before
starting `whisper-primary` and `whisper-http` with `up -d --build --wait`.
Acceptance verifies the pinned upstream weight SHA-256 and records a private
manifest; startup verifies it offline. Only the relay publishes a loopback port.
The forwarding-only Spark account must permit `127.0.0.1:8007`.

## Fjord

In UniFi Network, open **Settings → Policy Table → Create New Policy → DNS**
and apply the Host (A) record from [fjord-dns.json](../../config/fjord-dns.json).
Use the manual TTL in seconds. The tailnet already forwards `home.arpa` to
the UniFi resolver over the approved subnet route. Keep both Tailscale DNS
and subnet routes enabled on remote clients. No public record or Funnel is
needed. Clients must trust the existing home Caddy root.

Fjord has no login. Restrict its HTTPS site to the trusted Default LAN
and approved tailnet clients. Keep the existing private MCP endpoint
separate. The external Fjord deployment must accept the new Host from its
Docker gateway, require the edge's HTTPS forwarded scheme and pass both to
the application. Check the gateway after recreating its Docker network.
Bank consent must use an exact callback registered with the provider.
Keep bank configuration, identifiers and signing keys outside HomeCompute.

For a separate ingress rollout, stage the published SHA as described under
the gateway hostname rollout above. Check the live Compose paths, hashes
and maintenance markers under the deployment locks. Proceed only when the
Caddyfile diff adds just this site and redirect, the dashboard diff changes
only the Fjord link and both Compose files, Caddy entrypoint and remaining
dashboard config are identical. Keep both original Compose paths for
rollback. Run on Core with `release` set to the clean published checkout.

```sh
sudo docker exec -i homecompute-control-plane-caddy-1 /bin/sh /opt/homecompute/caddy-entrypoint.sh \
  caddy validate --config - --adapter caddyfile < "$release/deploy/control-plane/Caddyfile"
sudo docker compose --env-file /etc/homecompute/control-plane.env -f "$release/deploy/control-plane/compose.yaml" \
  up -d --no-deps --pull never --wait caddy
sudo docker compose --env-file /etc/homecompute/homepage.env -f "$release/deploy/homepage/compose.yaml" \
  up -d --no-deps --pull never --wait homepage
```

Check `curl -fsS https://fjord.home.arpa/api/health` from an allowed client,
HTTP redirection, cross-origin rejection and the Everyday link. On failure
repeat the Compose commands with the previous paths in reverse order.
For retirement remove only the matching UniFi record. A scoped rollout
leaves the host-wide release pointer and unrelated services unchanged.
