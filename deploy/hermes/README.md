# Hermes household owner agent

## Hermes Conduit

Conduit uses the existing authenticated Owner Webapp. Connect over
`https://agents.home.arpa/hermes/` on the trusted Default LAN with the Home
Core CA trusted on the device, or use `https://home-core.tail479ad.ts.net:18796`
on the tailnet.

The guest installer pins `conduit_push` to the reviewed upstream commit,
downloads its source outside OpenShell and lets the native plugin installer
scan it. The default `plan` is read-only. From the selected published checkout,
run `./scripts/setup-hermes-conduit.sh apply` as the guest operator. It saves a
local preimage and restarts the existing owner service after activation. The
local preimage does not replace the off-host backup and restore procedure. If
the owner explicitly defers the off-host backup for this install, use
`apply --defer-backup` with fresh agents network readiness.
The install makes no changes to device pairing or outbound firewall grants.
Use `./scripts/setup-hermes-conduit.sh rollback` to disable the pinned plugin
and restart the owner service while retaining the plugin's data.

## Bighelp

Bighelp uses the same authenticated Owner Webapp and is registered in Hermes
as `loopdy`. From a published guest checkout, run
`./scripts/setup-hermes-mobile-plugin.sh bighelp plan` before applying the
pinned official release with `./scripts/setup-hermes-mobile-plugin.sh bighelp apply`.
The backup deferral and rollback options match the Conduit procedure. Bighelp
activation uses the native gateway restart while the sandbox stays running.
The installer disables Bighelp host telemetry and verifies the saved setting.
The installer leaves device pairing and network grants to their own lifecycles.

## Desktop specialist bots

On the existing authenticated owner connection, keep Hermes Owner for private
Aula, Calendar, Daythread and Home Assistant work. Add two fresh profiles to
mirror the everyday OpenBot roles. They have independent conversations and
memory. OpenBot retains its own agent histories and routines.

| Bot | Work | Model |
| --- | --- | --- |
| [Home Planner](bots/home-planner.md) | Danish household projects, shopping, maintenance and energy decisions | Local `automation-moe`, medium |
| [Researcher](bots/researcher.md) | Public research, comparisons and primary-source review | `chatgpt-sol-latest`, high |

The [source roster](../../config/hermes-desktop-bots.json) assigns model-only
credentials. The only enabled tool is profile-local memory. Supply public
excerpts for source analysis and keep private research context in the owner
runtime. Live public source discovery requires a qualified public-only route.

Use a clean, reviewed `origin/master` revision in the agents guest as
`hermes-operator`. Inspect the plan first. Apply requires the current household
network and off-host restore readiness records. From a clean published
workstation checkout, provision the two model-only keys:

```sh
python3 scripts/provision-hermes-chatgpt-keys.py --desktop-bots
```

The provisioner verifies each model and MCP scope in LiteLLM. It delivers the
keys directly to owner-only guest files named `desktop-home-planner` and
`desktop-researcher` in `~/.config/homecompute-hermes/secrets/`.

```sh
python3 scripts/setup-hermes-desktop-bots.py --revision FULL_SHA
python3 scripts/setup-hermes-desktop-bots.py --revision FULL_SHA --apply \
  --expected-plan-sha256 REVIEWED_PLAN_SHA256
```

The installer uses native profile import from a fresh source-generated package.
It preserves existing profiles and stops on conflicting or retired names. If
an import is interrupted, inspect a fresh plan before retrying. Reconnect Hermes
Desktop, open each bot under the owner gateway, confirm its model and try a
synthetic brief. Verify a fresh chat sees only that bot's approved preferences
and that private tools are unavailable. To retire a bot, hide it in Desktop and
revoke its dedicated LiteLLM key. Retain the profile and its chat history.

## Owner chat specialists

Use a fresh chat in the existing owner-only Hermes Mattermost DM or authenticated
Webapp. The specialist roles use the owner runtime and its existing scoped tools.

| Role | Example |
| --- | --- |
| [Day Plan](skills/day-plan/SKILL.md) | `/day-plan Hvad skal jeg forberede til i morgen?` |
| [Follow-through](skills/follow-through/SKILL.md) | `/follow-through What did I commit to yesterday?` |
| [Home Ops](skills/home-ops/SKILL.md) | `/home-ops Is anything at home out of the ordinary?` |

If a client handles slash commands locally, ask Hermes by skill name in plain
text. The roles use Copenhagen dates, answer in the owner's language, and keep
first replies short, source-linked and focused on the next action. Availability
and freshness of Aula, Calendar, Daythread and Home Assistant evidence come from
the existing tools. The skills are on demand and confer no additional authority.
The owner chat still uses its existing action controllers and task lifecycle
when asked for a change.

From a clean published agents guest checkout, as the existing guest operator:

```sh
python3 scripts/setup-hermes-specialists.py --revision FULL_SHA
python3 scripts/setup-hermes-specialists.py --revision FULL_SHA --apply
```

The installer verifies the selected Ready owner image and household readiness
gates. It uses NemoClaw's native skill lifecycle for exact source matches or new
canonical entries. It preserves conflicting skills and verifies readback.
Inspect the plan before retrying an interrupted run. A partial install is
resumable when all present entries match source.

Run `nemohermes hermes-personal-v2 skill list`, then test each role in a
fresh authenticated owner session with a read-only request. Check skill
discovery, the reported sources and the handling of unavailable evidence.
Use `--rollback` with the same published revision to remove the three exact
source copies, then verify discovery in a new session. Conflicts hold rollback
for review. This lifecycle requires neither a gateway restart nor a host release.

## Hands-free browser voice

See [the dated browser voice verification](../../docs/hermes-voice-validation-2026-11-06.md)
for applied source, recovery, Danish/English tests and remaining verification scope.

The owner URL `https://agents.home.arpa/hermes/` serves Hermes's native Webapp
with its browser microphone and continuous voice conversation controls. The
older administrative dashboard embeds a terminal and does not have those
browser controls. Its loopback listener remains available for operator recovery.
Both surfaces retain native password authentication; the Webapp uses the same
owner account. No public listener or external speech provider is introduced.

After signing in, open a new conversation, choose **Start voice conversation**
from the microphone menu, and allow microphone access. Hermes listens again
after replying. Say **stop**, **stop samtalen**, or **goodbye hermes** to end the
voice session. Use headphones for the most reliable interruption and echo
handling. Browser microphone permissions, certificate trust and device audio
remain client prerequisites.

`config/hermes-speech.json` owns the Whisper/OmniVoice integration and the
offline dependency/artifact pins. Whisper detects the input language. A seeded,
offline Danish/English classifier selects `tts-danish`/`danish-default` or
`tts-english`/`english-default` from each reply sentence; short ambiguous text
can select the wrong language. The command provider's `voice` setting can pin
either approved voice instead of `auto`. It uses complete WAV sentences, not a
provider-native realtime speech model. The sandbox receives only its existing
opaque managed owner credential, admitted to the two exact audio POST paths.
The retired `hermes` bearer remains denied. The trusted adapter keeps its
existing input limits, speech verification and local fallback behavior.

Build the Webapp from the release-pinned source in a disposable container of
the qualified Hermes image:

```bash
python3 scripts/build-hermes-webapp.py --output /absolute/private/new-build
```

The builder uses the pinned Node/npm and upstream lockfile, normalizes the tar
metadata, and prints the artifact digest. Review that digest in
`config/hermes-speech.json` before publication. Keep the artifact and build log
outside Git; the same source/toolchain can rebuild it. Place that artifact and
the two checksum-pinned language packages in an operator-owned mode-0700 guest
assets directory, with mode-0600 files. Do not install packages into the sealed
Hermes runtime.

Publish and validate the selected release on origin/master. On home-core, run
the guarded `setup-hermes-speech-bridge.py --revision FULL_SHA` plan, then apply
its exact reported `--expected-plan-sha256` with `--apply`. This changes only the owner speech admission in
the installed adapter. In a clean published guest checkout:

```bash
python3 scripts/setup-hermes-speech.py --revision FULL_SHA --assets /absolute/private/assets
python3 scripts/setup-hermes-speech.py --revision FULL_SHA --assets /absolute/private/assets --apply
sudo -n python3 scripts/install-hermes-dashboard-relay.py --revision FULL_SHA --surface webapp
sudo -n python3 scripts/install-hermes-dashboard-relay.py --revision FULL_SHA --surface webapp \
  --apply --expected-sha256 REVIEWED_PLAN_SHA256
./scripts/setup-hermes-guest.sh install-startup --config "$config"
```

The speech installer requires the existing fresh household backup/network gates,
the qualified owner image and the verified MCP target. It backs up config and
policy, preserves all inference, OMH, browser, household and memory settings,
installs the packaged Webapp separately, configures its native authenticated
loopback listener on 18796, and restarts only the selected Hermes sandbox through
NemoClaw. The relay changes from the admin dashboard to that Webapp only after
an unauthenticated config request returns 401 and the basic login exists.

Speech configuration explicitly disables optional Nous shared metrics and records
the current offer version. For an existing install, the published speech
installer's `--apply --reconcile-privacy-only` mode verifies the qualified
runtime, existing speech grants/assets and exact prior config preimage. It can
adopt only the matching dashboard "No thanks" choice or set that same source
choice, retaining private before-files and updating the speech receipt without
restarting the agent. Any unrelated config change is refused. This keeps the
privacy choice reproducible and preserves rollback guards after browser testing.

Native forwards can disappear while the sandbox remains Ready. Startup runs
native recovery after starting the sandbox. The source-owned user service
`homecompute-hermes-dashboard-watch.service` is wanted alongside the Hermes
startup unit, so an intermittent Hermes startup failure cannot cancel the
watcher; it probes the authenticated Webapp forward every 20 seconds and invokes
native recovery if needed. Enabling the watcher also registers it as a dependency
of the owner service so a separate stop and start restores dashboard forwarding.
It never owns the in-sandbox gateway process. Refresh
only the watcher from a clean published guest release with
`python3 scripts/setup-hermes-ha-api.py --revision FULL_SHA --refresh-watcher`,
review the plan, then add `--apply`. This mode changes no Hermes profile or API
settings and does not restart the owner sandbox. Verify the effective user boot
transaction, authenticated Webapp chat, both speech languages, audio
playback/rearming, stop phrases and restart recovery; API-only tests do not prove
microphone use.

Keep the Hermes Caddy upstream bounded to eight simultaneous connections.
OpenShell 0.0.116 permits twenty SSH/service-forward connections per sandbox;
the Webapp's initial parallel asset burst otherwise exhausts that shared limit
and returns 502s. Caddy queues excess requests; long-lived chat/speech sockets
share the eight slots. Keep upstream keepalive disabled so completed requests
release their native slots. This does not increase OpenShell's isolation limits.

For rollback, run the same speech installer with `--apply --rollback`. It closes
the guest relay first, restores the verified private config/environment and
policy preimages, disables its watcher and restarts natively. Restore the former
relay with the published relay installer's `--revision FULL_SHA --rollback`
after verifying its native login. Keep conversations, OMH data, model caches and speech artifacts.
Undo speech before an older OMH config rollback: its full-config guard correctly
refuses a later configuration it does not own.

NemoClaw reserves container port 8646 for its API socat forwarder. Keep the
Webapp on 18796; the watcher runs `openshell forward service` for that separate
listener. Native `recover` alone forwards only NemoClaw's dashboard/API ports.
MCP headers must keep `${HOMECOMPUTE_HERMES_MCP_TOKEN}` as an environment
expression so a restart cannot retain an expired opaque handle.

For the diagnosed 6 November reserved-port incident only,
`recover-hermes-webapp-port.py` validates the complete container ID, exact
qualified image, stopped state, full mode-0600 `/sandbox` archive, config
preimage and speech receipt. It corrects only the port and deferred MCP header,
retains private before-files, and restarts the same Docker identity without
deleting native records or importing data. This exceptional repair must be
followed by native Ready/recovery, MCP, authenticated browser and normal
stop/start verification. Its normal entry point requires published source;
the incident receipt records any urgent source reconciliation.

OpenShell 0.0.116 can retain terminal `Error` after the original container has
recovered ([upstream report](https://github.com/NVIDIA/OpenShell/issues/3440)).
For this incident's exact original identity and `MainProcessExited` condition,
`scripts/recover-hermes-native-state.py --revision FULL_SHA --backup PRIVATE_TAR`
plans an offline repair. Stop the selected gateway user service and original
container, capture a fresh private whole-`/sandbox` archive, then use `--apply`.
The tool requires the qualified CLI/image and exact native/container identities,
backs up the native SQLite database, checks integrity and compares the original
payload before updating only its phase byte from Error to Stopped. It preserves
the failure condition, IDs, policies, credentials and recreate journal; it never
asserts Ready. Restart the gateway, then use native `openshell sandbox start`
and verify Ready, same container, authenticated access and state continuity.
Keep both database and application backups until verification. A changed
identity, condition or version requires fresh diagnosis, not broader matching.
For the 10 December owner capture incident, the same operator procedure accepts
`--owner-paused-cutover-incident`. It admits the recorded ContainerPaused
condition and exact retained Docker exit from the host restart. Use a native
stop to quiesce the owner for a new cold capture.

If startup reports unreadable `config.yaml` or `.env` paths, inspect their
owners and modes in the private whole-sandbox archive. The 6 November UID
transition left one retained runtime with both files owned by `1000:1000`, so
UID `998` cannot read them. The selected image expects sandbox ownership
`998:999`, with `config.yaml` retaining its private mode `0600` and `.env` at
`0640`. The guarded `scripts/recover-hermes-env-ownership.py` plan accepts only
the diagnosed prior ownership or the target, exact file bytes, the same
retained image/container, and a matching private archive. It changes metadata
only and verifies both files remain byte-identical. Stop the selected gateway
and container, take a fresh mode-0600 full-sandbox archive, then run from the
published guest release:

```sh
python3 scripts/recover-hermes-env-ownership.py --revision FULL_SHA --backup PRIVATE_TAR
python3 scripts/recover-hermes-env-ownership.py --revision FULL_SHA --backup PRIVATE_TAR \
  --apply --expected-sha256 REVIEWED_PLAN_SHA256
```

Afterward, use the guarded native Error-to-Stopped recovery if needed, start the
owner through `setup-hermes-guest.sh start`, and verify the dashboard through
its authenticated client path. Keep the sandbox and native database backups
until the dashboard and normal stop/start lifecycle pass.

Hermes is being reintroduced alongside OpenClaw in the isolated Ubuntu agents
VM. The owner uses the dedicated Mattermost bot `hermes-agent`; the existing
n8n `hermes` identity is independent. Three owner-only ChatGPT model profiles
are available in Hermes profile selection; they do not receive separate
messaging gateway instances.

The source roster `config/hermes-chatgpt-profiles.json` pins each profile to one
ChatGPT LiteLLM alias. Publish and validate the selected release, then create
the three model-only LiteLLM keys from a clean published workstation checkout:

```sh
python3 scripts/provision-hermes-chatgpt-keys.py
```

The keys are separate from the Hermes MCP credential and deny MCP access. The
provisioner delivers them only to the operator-owned agents VM secret directory.
From a clean published agents guest checkout, review the profile plan and its
SHA-256, then apply that exact plan:

```sh
python3 scripts/setup-hermes-chatgpt-profiles.py --revision FULL_SHA
python3 scripts/setup-hermes-chatgpt-profiles.py --revision FULL_SHA --apply \
  --expected-plan-sha256 REVIEWED_PLAN_SHA256
```

Each profile clones the owner's tools, MCP configuration, skills and curated
memory snapshot. Sessions and future memory are independent. Prompts and owner
context returned by tools may be sent to OpenAI through the ChatGPT subscription.
Profiles are for the same owner and do not isolate household principals. The
installer uses Hermes's native profile lifecycle and starts no messaging
gateways. Choose a profile in Hermes for each new conversation. To retire a
profile, first stop using it and revoke its individual LiteLLM key; preserve its
profile state for manual review rather than deleting sessions or memory.

For a stateless profile with approved cloud data, use the scoped
`hermes-assistant` key profile and qualify `agent-assistant` with the
[managed routing runbook](../control-plane/agent-routing.md#enroll-a-consumer).

### ChatGPT Sol as the existing Owner profile's default

Apply this binding only after the owner approves that the default profile's
prompts, included memories, and tool results can go to OpenAI through
LiteLLM. The shared subscription gateway receives calls from the existing
profile, including integrations that use its default. This keeps the same
profile, sessions, tools, approvals, and memory. Use the existing scoped
`chatgpt-sol` key through the named `homecompute-sol` provider so the portable
local route on the same compatibility URL retains its own credential.
Restore the local default before revoking the shared Sol credential.

From a clean checkout of the published revision on the agents VM, use the
native sandbox command as the existing operator:

```sh
nemohermes hermes-personal-v2 exec --stdin -- python3 - plan \
  < deploy/hermes/set-owner-default-model.py
nemohermes hermes-personal-v2 exec --stdin -- python3 - apply --expected SHA256 \
  < deploy/hermes/set-owner-default-model.py
```

Use the `before` digest from the plan as `SHA256`. The operation records a
private before-file in the profile for rollback. Verify a new conversation
uses `chatgpt-sol-latest` with a synthetic prompt, check the Owner Webapp,
and confirm the binding survives a supported restart when one is scheduled.
Use the same invocation with `rollback` to restore the original local model
and credential binding. Inspect the native profile settings if another edit
changed either file after application.

In the authenticated Webapp, open **Bots → Hermes Owner** after the backend
connects. Existing conversations can retain their previous model. Open each
of **Day Plan**, **Follow-through**, and **Home Ops** under **Sessions →
Pinned** and select **ChatGPT Sol (latest)** in the composer if needed.
Verify the alias after reopening each conversation.

See [the dated runtime evidence](../../docs/hermes-runtime-validation-2026-11-06.md)
for applied revisions, measured checks and remaining qualification gaps.

## Home Assistant conversation API

The Home Assistant conversation integration uses the API server in the owner
profile. Its only client is the HA host at `192.168.30.30`; the API server keeps
its default loopback bind on port `8642` inside the sandbox. The owner API
forward uses guest loopback port `18642`, and the existing guest/dashboard
relay routes only the integration's model-list and chat paths to it. Caddy
admits those paths only from the HA host at the existing TLS origin
`https://agents.home.arpa`. The HA Gateway URL is that origin root, profile
`default`; do not add `/p/default/v1` to the configured URL.

The API bearer key lives in the selected Hermes sandbox's private `.hermes/.env`
and in the operator's mode-`0600` file
`~/.config/homecompute-hermes/secrets/hermes-api-server-default` for private
entry into HA. Generate 32 random bytes and encode them as lowercase hex; never
put the value in argv, shell history, logs, Git, or chat. The HA integration
stores its copy in its config entry outside Git. The API exposes the default
profile's existing agent toolset, so keep its current sandbox and MCP policy in
force. The relay also rejects API paths outside `/p/default/v1/models`,
`/p/default/v1/chat/completions`, and the integration's nonexistent-profile
probe.

Apply the source-owned lifecycle from the published guest checkout:

```sh
python3 scripts/setup-hermes-ha-api.py --revision FULL_SHA --apply
python3 scripts/install-hermes-dashboard-relay.py --revision FULL_SHA --apply \
  --expected-sha256 REVIEWED_PLAN_SHA256
```

Inspect each plan before applying. The API setup configures the existing owner
profile, restarts only that Hermes sandbox, updates the forwarding watcher, and
verifies the profile through its guest-loopback forward. The dashboard relay
installer refreshes the source-pinned path filter. Apply the core ingress using
`python3 scripts/setup-hermes-dashboard-ingress.py --revision FULL_SHA` from the
published home-core release. Roll back the owner API settings from retained
private before-files, then restore the prior relay and Caddy receipts through
their guarded lifecycles:

```sh
python3 scripts/setup-hermes-ha-api.py --revision FULL_SHA --rollback
```

### Managed startup and the Owner Sol binding

The [private consumer routing migration](../control-plane/private-consumer-routing.md#hermes)
sets the enrolled owner sandbox to `local-only`. A new sandbox starts with the
legacy local alias until the migration installer runs.

The managed startup guard rejects raw Sol credentials in the root profile's
`.env`. Keep the OpenShell-managed local credential for owner inference.
The older raw-key Owner Sol apply procedure is suspended for this sandbox.

For the diagnosed Conduit restart incident, keep the affected container
stopped and plan with `scripts/recover-hermes-owner-sol-startup.py`. Apply its
exact preimage digest to restore the prior local binding while preserving the
other owner settings. The tool retains private copies of the prior files. Take
a local whole-`/sandbox` archive of the stopped owner after the config repair.
If OpenShell retains the exact terminal error, use the offline native-state
procedure with `--owner-sol-startup-incident` on
`scripts/recover-hermes-native-state.py`. Start the owner service through its
usual lifecycle and verify authenticated Webapp chat. If the exact same
recovered start is running and OpenShell retained the stale Docker exit
condition, `--owner-sol-running-reconcile` returns the record to Starting.
The driver and supervisor establish Ready after the gateway restarts.

When the owner credential lacks `local-only`, the scoped provisioner offers
`--reconcile-local-only plan` and `--reconcile-local-only apply`. Apply requires
the gateway to list both managed bootstrap and owner aliases and leaves the
existing MCP permissions in place. Use `--reconcile-local-only rollback` to
restore the prior `automation-moe`-only grant when reverting the model binding.

## Release and policy

`config/hermes-release.json` pins NemoClaw 0.0.141, OpenShell 0.0.116, and
NVIDIA's complete managed Hermes sandbox by digest. This integrates Hermes
0.21.3 as its base. The selected [managed overlay](v1/README.md) upgrades
Hermes itself to 1.0.0 while retaining the startup, credential and recovery contracts. Do not replace
the managed image with the standalone upstream image: it omits these contracts.

Use local `automation-moe` through the private compatibility bridge. Hermes
is capped at 65,536 context tokens, below the observed backend capacity, to
keep its memory and compaction behavior predictable. Hermes
uses the backend-supported `medium` reasoning setting for interactive work;
`high` is rejected by this model's current server. Hermes
has its own LiteLLM virtual key, restricted to that alias. No cloud fallback is
configured. Mattermost access is limited to the owner user ID in the non-secret
config. Tokens remain in private guest secret files and OpenShell's credential
store. Keep personal data out of operational evidence and Git.
Inference settings retain the managed `${COMPATIBLE_API_KEY}` environment
expression. Never persist a resolved `openshell:resolve:env:...` credential
reference: its runtime scope can change across a native restart or VM boot.

## Prerequisites and setup

Read `docs/homecompute-operations.md` and the agents VM runbook before live work.
Use Ubuntu 24.04, Docker, Node 22.19+, npm 10+, Python 3, curl, jq, and OpenSSL.
The operator needs Docker access. Use the Node path selected by the managed
HomeCompute wrapper when running unattended SSH commands.

Copy `config/hermes-agent.env.example` into an operator-owned private directory,
mode 0600. Provision the LiteLLM key with
`scripts/provision-hermes-litellm-key.py` once, and store the dedicated bot token
at the configured secret path, mode 0600. Never put tokens into argv or Git.

Every mutation requires external mode-0600 readiness records for
`off-host-backup` and `agents-network`, each with schema_version 1, status
`ready`, scope `hermes-household`, observed_at in UTC, and an evidence reference.
The backup record must reference a fresh encrypted Synology restore including
archive integrity checks, PostgreSQL imports and isolated agents VM boot proof.
A same-host bootstrap backup does not admit household messages.

From the reviewed, published source checkout inside the guest:

```bash
config=/home/hermes-operator/.config/homecompute-hermes/hermes-personal-v2.env
./scripts/setup-hermes-guest.sh validate --config "$config"
./scripts/setup-hermes-guest.sh preflight --config "$config"
./scripts/setup-hermes-guest.sh onboard-canary --config "$config"
./scripts/setup-hermes-guest.sh health --config "$config"
./scripts/setup-hermes-guest.sh connect-mattermost --config "$config"
```

Onboarding builds a thin overlay on the exact published managed image. The
overlay pins the local model and endpoint in the entrypoint environment, since
the publisher defaults otherwise override native gateway routing after restart.
It uses Restricted policy, no host
mounts, and no search-provider credentials. Browser capability requires its own
live public-page and private-destination-denial checks before readiness is
claimed. The Mattermost policy allows only its restricted private TLS proxy.

The Homepage card opens the dedicated Mattermost DM. Use `scripts/setup-hermes-homepage.py --revision FULL_SHA` on home-core to
inspect the card patch, then apply with the reported `--expected-sha256` and
`--apply`. This guarded lifecycle changes only the card and restarts Homepage.
Dashboard forwarding is
not required for that path; keep the dashboard private until its authentication
and ingress have been separately verified.

## Verification and recovery

Require Ready status, an authenticated local inference request, a Mattermost
owner DM and reply, public browsing, denied private browsing, and supported
stop/start recovery. Inspect memory and disk use under load. Synthetic probes
alone do not prove household readiness. `health` retains private evidence under
the configured evidence directory.
It requires an explicit authenticated synthetic inference response even when
the vendor CLI intentionally suppresses inference probes in ordinary status.

NemoClaw 0.0.141 has no per-sandbox `snapshot` command. Recovery uses the
owner-approved encrypted Synology application archive, including the whole
agents VM, with the repository's isolated restore verification. Retain the
prior release and archive; code rollback does not undo data changes. The old
`HERMES_RESTORE_TARGET` config field remains accepted for compatibility but
exposes no restore action.

Failed custom-image attempts named `agent-owner`, `hermes`, and `hermes-main`
left immutable recovery records. Native destroy currently refuses conflicting
authority. Preserve those records and exact container IDs. Never remove their
tracking or destroy resources by a mutable name to bypass the refusal. Use a
new uniquely named sandbox only after independently qualifying corrected image
inputs. Oh My Hermes is deferred until the core service is stable.

## Household MCP access

For private delegation to an existing Nod instance, use the separate
[Hermes owner bridge](../nod/README.md#hermes-owner-bridge).

See the [dated live verification](../../docs/hermes-mcp-validation-2026-11-06.md)
for applied revisions, actual client checks and remaining platform differences.

The owner has since selected LiteLLM's `all-harness-mcps` group for harness
clients. The existing Hermes agent registration remains on its verified direct
HomeCompute bridge until a gateway client is configured and verified. In a
LiteLLM-capable Hermes Desktop client, use the dedicated `hermes-desktop-mcp`
key on `https://llm.home.arpa/mcp`, plus the `homecompute_hermes` role bearer
under `x-mcp-homecompute_hermes-authorization`. The Home Core release grants
that key the full catalog group. Add other `homecompute_*` role headers only
when that harness is intentionally authorized for those principals. Keep the
current direct owner registration until the gateway lists the expected tools
and passes read-only calls; the group grant alone does not migrate client state.

Hermes uses the existing private HTTPS HomeCompute bridge, rather than direct
credentials for Aula, Tilbudstrolden or Home Assistant. The `hermes-owner` bearer
is distinct from OpenClaw's credential and the retired `hermes` bearer, which
remains denied. OpenShell holds the credential and projects an opaque handle
only to the exact MCP endpoint. The source-owned
[household skill](skills/homecompute-household/SKILL.md) explains the tools.

The finite grant includes read-only Aula discovery, calendar, weekly letters,
posts and threads, plus `school_attachment_read` and `school_post_attachment_read`
for downloading and extracting supported text from selected message or post
attachments; Tilbudstrolden searches/stores/offers; public research;
existing shopping-list, discount-watch, stock, calendar and task tools; bounded
system metadata; and Home Assistant light/climate/cover proposals. Household
writes retain their revision, request-ID and explicit-owner-intent checks.
Home Assistant execution still requires separate human approval. Account/site
administration, mailbox access and infrastructure maintenance execution are
outside this grant. Future service tools require an explicit source grant.
Attachment content is returned only for an explicitly selected message or
post, is treated as untrusted source data, and is not added to the school search
archive. Long text is paged in bounded chunks.

From an exact published Git checkout on home-core, inspect and apply the narrow
bridge installer. For an active prior installation, it verifies the current
source and credential hashes against its receipt. It also recognizes the exact
previously installed native setup helper from the published Caddy upgrade. It
retains a new private before-image as the immediate rollback point. It stops only the adapter during
the file/credential transaction and restores it on installation failure:

```bash
sudo python3 scripts/setup-hermes-mcp.py --revision FULL_SHA
sudo python3 scripts/setup-hermes-mcp.py --revision FULL_SHA \
  --expected-plan-sha256 REVIEWED_PLAN_SHA256 --apply
```

Stage that same published Git checkout in the agents guest. Pipe the export
directly over SSH to `python3 scripts/connect-hermes-mcp.py --revision FULL_SHA
--sandbox OWNER_SANDBOX`; never display or save the exported bearer. The export
command is `sudo python3 scripts/setup-hermes-mcp.py --revision FULL_SHA
--export-credential` on home-core. The selected-owner wrapper also exposes
`connect-mcp --config "$config"`, consuming the same private stdin pipe.
The standalone connector accepts the retained `hermes-personal` owner so this
integration can precede the independent 0.23 cutover. Use only the active owner;
this command does not select, recreate or upgrade a sandbox. The connector
requires fresh private household backup/network gates, uses native `mcp add`,
requires verified credential resolution and matching private target pins, and
installs the exact skill through the native skill lifecycle. Conflicting
registrations and edited skills are preserved for review. An uncertain native
add must be inspected through native status before retrying. It also adds the
`mcp-homecompute` toolset to Hermes's `api_server` platform while preserving
the existing toolsets, so API-backed Hermes sessions can invoke the connected
MCP server by default. Read-only verification should use the actual Hermes
agent; a successful `mcp status` or `mcp test` only proves discovery.

NemoClaw's generated Hermes MCP policy assumes the system Python or the `.venv`
path. OpenShell observes the selected 0.23 image's actual executable as
`/opt/hermes/python-runtime/bin/python3.14`. The connector adds only that exact
release-pinned path to the existing MCP route, after verifying its endpoint,
private IP, provider binding and original executable grants. It preserves every
other policy field, retains private before/after policy backups, checks for
concurrent changes, and requires full native policy readback. It neither adds a
general Python wildcard nor opens another destination. Reapply the connector if
a native MCP registration update regenerates its policy.

Verify `nemohermes OWNER_SANDBOX mcp status homecompute --json --tools`, then
exercise read-only Aula discovery, Tilbudstrolden store lookup and Home Assistant
metadata from Hermes's actual tool client. Keep household payloads private;
record only tool availability and success/failure. The tracked `probe_mcp.py`
can be piped to `nemohermes OWNER_SANDBOX exec --stdin -- python3 -`; it uses
Hermes's actual discovery and tool handlers for seven read-only source checks.
Repeat after native restart
and verify the skill and opaque MCP configuration persist. Authentication or
tool inventory alone does not prove each upstream service works.

Rollback first removes the `homecompute` registration through the native MCP
lifecycle and removes only the installed `homecompute-household` skill. On
home-core run `setup-hermes-mcp.py --revision FULL_SHA --rollback` to restore the
exact previous adapter code and credential file; later source or credential
changes block rollback. This preserves household databases, conversations and
upstream services. Remove a retained OpenShell provider only after confirming
no other sandbox still attaches it.

## Dedicated browser worker

The browser uses a separate profile volume, token, Docker networks
`172.30.190.0/24` and `172.30.191.0/24`, and bridge listener
`172.18.0.1:18810`. OpenClaw retains its existing `.188/.189` worker. The
Chromium container is read-only, unprivileged, and has no household state or
inference credentials. Its proxy denies private, loopback, link-local and
reserved destinations. The gateway holds the browser token; Hermes stores
a credential-free `BROWSER_CDP_URL`. The image-owned client wrapper appends the
opaque reference only when connecting to the exact owned endpoint.

The image-owned loopback adapter handles CDP clients that bypass HTTP proxy
settings. It forwards only the fixed browser WebSocket path through OpenShell,
using the opaque credential in the upgrade request. Hermes 0.23's `browser_exec` and the Python dialog supervisor use that adapter;
it exposes no general proxy route. The old `browser.backend` selector is removed.
The release-pinned browser-harness package supplies the browser tool without an
external browser service or a runtime package download.

`benchmarks/plans/hermes-local-runtime-smoke.json` exercises three 16-call
synthetic sequences with retry recovery and strict final JSON. Supply a private
release manifest with the observed runtime provenance and the endpoint/key
environment variables named in the plan. This operational screen is separate
from ADR 025's artifact promotion, long-context and overnight soak gates.
The older A/B fixture does not prescribe its asserted call order and can return
positional records for a different legal order; retain its results as diagnostic,
not as passing model qualification.

Stage the published `deploy/openclaw/tools` and browser installer in an
operator-owned guest release directory. Use the qualified image ID from
`config/hermes-release.json`, with its existing local artifact or reviewed
recovery archive, rather than pulling an unpinned image:

```bash
python3 scripts/setup-openclaw-browser.py --principal hermes \
  --directory "$release/deploy/openclaw" --image-id "$browser_image_id"
./scripts/setup-hermes-guest.sh connect-browser --config "$config"
```

The installer refuses existing browser containers. Inspect their identity and
retained profile before any replacement. Keep the generated `private` directory
and browser profile volume outside Git and include them in the guest backup.
The worker's stable `/devtools/browser/homecompute` endpoint resolves the local
Chromium ID on each connection, so a browser restart does not stale the URL.

If `browser_exec` asks to install Chromium on the managed owner instance, first
check the worker, the sandbox's attached `hermes-personal-browser` provider, and
the effective `browser_cdp` policy. A native sandbox recreation can leave the
worker running while dropping the sandbox's browser attachment and settings.
With the qualified worker running, retain the pre-change native policy, provider
list, and private owner/profile configuration preimages in guest storage, then
rerun just `connect-browser` from the reviewed published guest release. It
reuses the existing worker and token, updates the default profile and any
existing owner ChatGPT profiles listed in `config/hermes-chatgpt-profiles.json`,
and restarts the owner sandbox. New profiles inherit the owner browser settings
when cloned. If the connection needs to be reverted, restore the captured
configuration and policy, detach the provider if it was newly attached, and
restart the sandbox natively. Preserve the worker and its profile volume.

In a fresh owner session, use `browser_exec` to open a public page, inspect it,
and interact with a harmless control. Confirm a private URL is rejected. The
worker has its own Chromium profile and sign-ins.

During this clean installation, failed synthetic requests produced diagnostic
request dumps rejected by NemoClaw's state-archive credential scan. The owner
explicitly authorized discarding Hermes state. The supported one-time
`NEMOCLAW_RECREATE_WITHOUT_BACKUP=1` recreation option was used; this is not a
standing backup exception. Household state replacement still requires a verified
off-host archive and explicit data-loss intent.

## Boot lifecycle

After authenticated messaging and browser checks pass, run
`setup-hermes-guest.sh install-startup --config "$config"` from the selected
published guest release. It renders the tracked user unit, verifies it with
systemd, enables it, and exercises its stop/start path. The vendor-managed
`nemoclaw-openshell-gateway.service` must already be enabled; user lingering
must be enabled so the user manager starts at VM boot.

The installer uses the guest operator's existing noninteractive sudo to install
a tracked system drop-in ordering `user@1000.service` after Docker. This ensures
Hermes can record a native stop before Docker terminates containers at shutdown.
The user unit also follows `default.target`, matching the vendor gateway's
ordering. Verification includes the complete user boot transaction and rejects
cycle warnings even if systemd returns exit status zero.

This is a boot/shutdown unit calling NemoClaw's native lifecycle. It does not
respawn the in-sandbox gateway or compete with Hermes's process supervision.
If the native start reports that OpenShell started but the Hermes listener
missed its startup window, the wrapper retries the native start up to twice.
The vendor still verifies gateway health and clears the intentional stop
record. Other start failures retain their original exit status.
The sandbox's Docker restart policy remains owned by OpenShell. Keep the
source release referenced by the unit. Update it through the same installer
when selecting a newer qualified release.

The image disables upstream error-path request dumps at the narrow dump hook.
Normal metadata diagnostics remain enabled; full prompts, responses and tool
payloads belong only to Hermes's intentional conversation state, not duplicate
request-debug files. The build rejects an unexpected upstream implementation
instead of silently skipping this privacy policy.

The selected runtime name is `hermes-personal-v2`. The previous
`hermes-personal` instance and its configuration are retained for rollback. The
failed `hermes-personal-v23` replacement remains under NemoClaw's retained
recovery record with its verified native-home archive. After managed deletion
and exact recovery-record retirement, restore only reviewed user data to the
new instance with NemoClaw's validated upload command. Do not transfer
`.hermes/config.yaml`, `.hermes/.env`, credential state, or runtime lock files.
Keep the complete encrypted agents-VM archive as the disaster-recovery boundary.
The temporary no-backup recreation option is not a routine household upgrade
or recovery policy.

## Upgrade cutover and rollback

For the in-place Hermes 1.0.0 upgrade of `hermes-personal-v2`, retain the
previous release, running image and verified off-host backup before invoking
`setup-hermes-guest.sh recreate --config "$config"` from the reviewed
release. Preserve the native recreation archive and confirm that the owner
state was retained, the sandbox reports Ready, and the active clients pass
their authenticated checks before installing boot integration. Verify any
previously disabled messaging listener remains disabled. If recreation
refuses the backup or reports an uncertain result, inspect its journal before
retrying. The previous recipe remains available in the prior release. Use the
prior image and matching pre-upgrade state together if the new version has
migrated the database.

The owner recovery archive and the separately provisioned credentials stay
in the guest operator's protected storage. Record the verified archive SHA-256
and the three profile-ledger results from a network-disabled 1.0.0 restore
rehearsal before splitting the credential files. Use
`hermes-owner-credential-cutover.py split --revision FULL_SHA --work PRIVATE_DIRECTORY`
before the native recreate. The helper verifies the existing specialist keys
against their private copies, saves the unchanged owner API key at the
standard secret path, and preserves the exact credential preimages and
reproducible package artifacts outside the native data archive. These
artifacts include the UV cache, the pinned Conduit test suite, and the two
packaged runtime files flagged by the scan. The Bighelp notification identity
stays in the protected secret store through the upgrade.

Use the same helper with `rollback` if the original sandbox remains after a
failed recreate. After the new owner sandbox reaches Ready, use `join` to
restore the existing credentials and runtime files. Compare all profile session and
message records, restart the native owner service, then verify the existing
authenticated API and inference routes. Keep the pre-upgrade owner capsule
private until the new release and backup are verified.

The 11 December recovery of the verified create uses
`node scripts/recover-hermes-v1-registration.cjs` to review the exact pending
registration. After proving the complete native restore, compare all three
profile ledgers and verify authenticated inference. Supply the reviewed digest
with `--apply`. The command completes NVIDIA's recorded create transaction
through its registry API and retains the private pending registration and the
native recovery archive.

If that replacement drops the existing household bridge and speech routes,
`python3 scripts/recover-hermes-v1-mcp-policy.py --revision FULL_SHA` reviews
the exact retained provider and pre-upgrade grants for this recovery. Apply
with `--apply-plan REVIEWED_SHA256`. It reattaches the existing provider and
adds its three previously approved routes to the current native policy.
Restore the dedicated browser through `connect-browser` with the same
published release. Verify native stop/start and the authenticated clients.

The source-owned `setup-hermes-owner-config.py` installs the canonical non-secret
`config/hermes-agent.env.example` into the private new owner config, exclusively
and idempotently. It refuses an unknown existing file and preserves the previous
config and all durable state. Recover the selected native-home archive's reviewed
user data before connecting household services.

Qualify the new instance with its Mattermost listener disabled. Stop
`homecompute-hermes-personal.service` **before** installing its replacement unit:
the installed old `ExecStop` must still address the previous instance. Require
native `hermes-personal` status `Stopped`; the Mattermost connector enforces this
before enabling the new listener. Existing gateway-held provider IDs remain
`hermes-personal-mattermost` and `hermes-personal-browser`, so no new bot or token
is needed. Install startup for the new config only after its client checks pass.
Qualification commands refuse to reconfigure the selected owner instance.

For rollback, stop the new unit first, natively stop `hermes-personal-v2`, and
install/start the retained previous source's unit with `hermes-personal.env`.
Health-check that release and the owner DM/browser path. Leave the new instance
stopped with its state preserved; switching code does not merge conversation
histories. The retained old application state is the rollback state, while the
encrypted whole-VM Synology archive is the disaster-recovery boundary.
## Pinned OMH and dashboard lifecycle

`config/hermes-omh.json` pins the exact currently qualified sandbox image; after a sandbox rebuild, update that image ID from the built runtime before applying the guarded add-on or speech installers.

`config/hermes-omh.json` selects OMH 4.0.6 at commit
`8e9263c14c34834b203135409b49c89831878501`. Build its pure Python wheel with
`python3 scripts/build-hermes-omh.py --cache /absolute/private/cache` (mode 0700).
The source archive, offline build backend and reproducible wheel are SHA-256
pinned. Extract `install.sh` from that verified archive; its checksum is pinned
separately. Transfer just the wheel and installer to an operator-owned mode-0700
guest assets directory, with mode-0600 regular files.

From a clean published release on the guest, run:

```bash
python3 scripts/setup-hermes-addons.py --revision FULL_SHA --assets /absolute/private/assets
python3 scripts/setup-hermes-addons.py --revision FULL_SHA --assets /absolute/private/assets --apply
sudo -n python3 scripts/install-hermes-dashboard-relay.py --revision FULL_SHA
# Review the plan, then apply its exact hash:
sudo -n python3 scripts/install-hermes-dashboard-relay.py --revision FULL_SHA \
  --apply --expected-sha256 REVIEWED_PLAN_SHA256
```

Speech install and rollback receipts are private and scoped to their sandbox under `~/.local/state/homecompute/hermes-speech/`, so a retained prior sandbox cannot collide with a replacement's rollback preimage.

The guarded add-on installer requires fresh household backup/network gates and
the selected Ready image. It uses native exec stdin and the official offline
installer in an independent `/sandbox/.local/share/omh/venv`; it does not modify
the sealed `/opt/hermes` runtime. Setup uses the minimal core skills, adds the
OMH plugin, maps all 18 categories to local `automation-moe` at medium reasoning,
caps both OMH concurrency and Hermes delegation at one, and disables automatic
updates. OMH external memory and dreaming stay off: Mattermost personal scope is
not recognized by its current memory classifier. Existing Hermes memory,
Mattermost, browser, MCP and deferred model credentials must survive unchanged.
Profiles remain a later change. See the [source audit](../../docs/research/oh-my-hermes-managed-integration-2026-11-06.md).
The [6 November rollout verification](../../docs/hermes-omh-validation-2026-11-06.md)
records the applied revisions, actual client checks and remaining platform gaps.

Dashboard credentials are generated once into the existing protected guest
`~/.config/homecompute-hermes/secrets/dashboard-login.json`; never print this
file. Only the scrypt password hash and independent session signing secret enter
the private Hermes config. Native dashboard authentication, Origin/CSRF checks,
cookies and WebSocket tickets remain authoritative. The guest relay refuses to
install until the protected API returns 401 and the native basic provider exists.

The relay verifies each new OpenShell channel with an anonymous `GET /api/config`
before sending any client bytes. Transient channel-setup resets are retried up
to three times, each with an eight-second deadline. The 401 response must have
bounded, unambiguous framing and leave the same connection reusable. The relay
then forwards bytes unchanged, including WebSocket upgrades. Browser requests
are never replayed after forwarding begins; a failed chat response cannot cause
a duplicate submission. Caddy's Hermes-only `keepalive off` remains necessary
for its separate stale-idle-socket failure mode. The bridge bind and all native
authentication, Origin, CSRF and WebSocket gates remain unchanged.

The installer accepts only the exact previous socat unit or its rendered managed
unit, pins a root-owned relay copy to the published revision, verifies the systemd
unit, retains its private preimage and restores it if activation fails. It
preserves the existing admin dashboard (18794) or Webapp (8646) target during a
relay repair. A new installation defaults to the Webapp. Only an explicit
`--surface webapp` or `--surface admin` plan/apply changes that selection, after
native authentication at the selected port passes. This keeps a relay repair
independent of the speech lifecycle and its Webapp qualification. It
restarts only the guest relay; existing dashboard streams may reconnect. It does
not restart the sandbox, Caddy, Mattermost or the VM. To restore the retained
relay unit without changing application data, run the same published installer
with `--revision FULL_SHA --rollback`. Later unit edits block rollback for review.

On home-core, stage the same published source under
`/srv/homecompute/releases/FULL_SHA`, run
`sudo python3 scripts/setup-hermes-dashboard-ingress.py --revision FULL_SHA`,
review its two config hashes, then add `--apply --expected-caddy-sha256 HASH
--expected-homepage-sha256 HASH`. This guarded lifecycle builds only the two
canonical Nix relay/firewall/Serve units, preserves unrelated routes and maintenance
markers, briefly restarts Caddy (its admin API stays disabled), and changes the
existing Hermes frontpager card to `https://agents.home.arpa/hermes/`. The only admitted
bridge client is Caddy; native auth is required on approved LAN/Tailscale access.
Verify Mattermost reconnects after this restart. No new public listener, model
route or OpenClaw state is introduced.

Hermes Desktop connects over the tailnet-only Tailscale Serve endpoint
`https://home-core.tail479ad.ts.net:18796`. The host unit forwards directly to
the existing authenticated guest relay at `10.77.20.2:18804`; Hermes keeps its
native password, WebSocket and Origin checks. This bypasses the shared Docker
published Caddy socket, which currently returns 403 to the tailnet request
before Hermes authentication despite the source allowlist. The endpoint is
configured with `tailscale serve`, never Funnel, and the installer refuses an
occupied or Funnel-enabled port.

The existing local route remains `https://agents.home.arpa/hermes`. Hermes
accepts that configured public hostname and the additional tailnet hostname
through `_NEMOCLAW_HERMES_DASHBOARD_EXTERNAL_HOST`. Apply the second hostname
from a clean published agents-VM checkout; the guarded installer keeps a
mode-0600 `.env` preimage on the VM, changes only this allowlist entry, and uses
the native sandbox stop/start lifecycle:

```bash
python3 scripts/setup-hermes-dashboard-host.py --revision FULL_SHA
python3 scripts/setup-hermes-dashboard-host.py --revision FULL_SHA --apply \
  --expected-env-sha256 REVIEWED_PLAN_SHA256
```

If the owner sandbox was recreated and the approved hostname is missing, use
the same plan and apply with `--reconcile-recreated`. This verifies that the
current container was created after the prior apply, retains the previous
receipt and rollback preimage, and changes only the current hostname entry.

To restore the captured `.env` preimage after verifying the receipt:

```bash
python3 scripts/setup-hermes-dashboard-host.py --revision FULL_SHA --rollback
```

In Hermes Desktop, add a **Remote gateway** named `Home Core`, use
`https://home-core.tail479ad.ts.net:18796`, then sign in with the existing
Hermes dashboard username and password. The tailnet endpoint also works at home
when the client is connected to Tailscale; LAN-only clients keep using the
existing `agents.home.arpa` route. Test the connection so both HTTP and
`/api/ws` are checked. The guest Webapp relay, dashboard credentials, Hermes
data and existing LAN Caddy route are unchanged. Rollback of the host ingress
uses `sudo python3 scripts/setup-hermes-dashboard-ingress.py --rollback
/var/lib/homecompute-hermes-dashboard/ingress-TIMESTAMP` and clears only
Tailscale Serve port 18796.

The pinned web build preloads lazy sidebar chunks at root-relative `/assets/`
URLs. Caddy redirects only hashed JavaScript/CSS chunk names to the existing
`/hermes/` route. Office's image/JSON assets and root API retain their own
authentication and routing. Without this compatibility redirect, each sidebar
preload reaches Office's Basic-auth challenge and opens another browser login
dialog even though the Hermes cookie is valid. Verify sidebar navigation after
login, including Models, Config and Sessions, plus the Office asset/API boundary;
the login page and initial dashboard alone do not exercise lazy preloading.

Verify native plugin discovery (OMH enabled, no error, tools and hooks registered),
local routing/concurrency readback, authenticated dashboard login and chat,
Mattermost DM response, browser public navigation and private-address denial,
MCP status, sealed package-manager verification, and a native stop/start. Keep
private logs, config backups and the source-linked receipt in the sandbox assets
directory; these are evidence, not Git desired state.

The published read-only probes can be run with the operator's native CLI:

```bash
export OPENSHELL_GATEWAY=nemoclaw NEMOCLAW_GATEWAY_PORT=8080 NEMOCLAW_NO_AUTO_AUDIT_LOGS=1
nemohermes hermes-personal-v2 exec --stdin -- /opt/hermes/.venv/bin/python - < deploy/hermes/omh/verify.py
nemohermes hermes-personal-v2 exec --stdin -- /opt/hermes/.venv/bin/python - < deploy/hermes/omh/probe_runtime.py
```

The runtime probe calls `omh_status`, verifies the sealed packages, opens only
the public example page in a named browser session, and requires a private-address
navigation to be rejected. It emits booleans and a public page title only.

Rollback closes the guest ingress before restoring only the verified private
config preimage and restarting natively:
`python3 scripts/setup-hermes-addons.py --revision FULL_SHA --assets
/absolute/private/assets --apply --rollback`. It retains all OMH and Hermes data.
The HTTPS/card source can then be reverted through the core ingress lifecycle;
retain its private before-files and receipt. Never expose the restored loopback
dashboard through an active relay without its native public authentication.
