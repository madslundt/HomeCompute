# HomeCompute system map and optimization review

**17 November 2026 · Target system with a live baseline.** Retire OpenClaw.
Use the private Hermes owner profile for household assistance and OpenBot for
project teams. OpenBot runs its own Hermes CLI for some agents, including
Atlas in the tracked roster. Use n8n for recurring workflows and Home
Assistant for device actions. Rebuild applications from Git and recover
irreplaceable data from encrypted backups, starting with Hermes owner
memories and OpenBot agent setup. [OpenBot roster](../../config/openbot-agent-roster.json)

![HomeCompute system map](../../diagrams/homecompute-system-map-2026-11-17.svg)

The diagram shows the target after retirement. Dashed lines mark the Assist
conversation contract and the explicit cloud model route. Effective Assist
client routing and authenticated completion remain unverified.

## Target service ownership

| When you need to… | Use | Boundary to keep |
| --- | --- | --- |
| Turn on a device, run a routine, or use Assist | **Home Assistant** | HA owns device state, native automations and authorization. Voice goes through Core's Wyoming adapters to Spark. Keep deterministic controls usable without the model. |
| Run something predictably on an event or schedule | **n8n on Core** | n8n owns triggers, retries, deduplication and delivery. The live catalog shows Aula briefings/calendar, household tomorrow prep and the weekly systems review active. Active is workflow metadata, not a delivery receipt. |
| Ask a private question or plan the day | **Household Hermes** | The owner sandbox was running in the agents VM. Core's assistant context service and sync timer were running; the source keeps attention in shadow mode. Hermes working memory and the source-linked context store have separate roles; neither should take ownership of n8n's recurring jobs. |
| Plan household work or deliver a reminder | **Hermes for planning, n8n or Home Assistant for scheduled delivery** | Migrate open tasks and reminders that still have an owner and purpose. Give each migrated schedule one delivery owner. |
| Coordinate project work or edit a repo | **OpenBot for teams, Codex or OpenCode for direct development** | The team container reported OpenBot 0.71.0. Some team agents use its embedded Hermes CLI, with project-scoped state under OpenBot's `/data/.hermes`. The household owner profile has its own memory and credentials. [OpenBot provider setup](../../deploy/openbot/README.md) |
| Do a browser task that needs owner review | **Nod**, when it adds a concrete capability | The KVM guest was running; its private page returned 200 and an unauthenticated workspaces request returned 401. Owner login, app grants, and the published optional Hermes delegation bridge remain unverified in this review. |
| Reach a local model or tool | **Caddy + LiteLLM on Core** | The gateway owns virtual keys, aliases and the MCP catalog; the backend or relay owns authorization for its specific action. Use a per-consumer credential. Keep explicit cloud inference for data eligible for that provider. |
| Recover data after a rebuild | **Encrypted exports on Synology** | Create an allowlisted export per data owner and prove that a fresh instance can import it. Use Git and external secrets to rebuild services. Protect selected data against NAS loss with an independent copy. |

Source: [host declaration](../../hosts/home-core/default.nix), [automation
inventory](../../automations/README.md), [assistant context](../../deploy/assistant-context/README.md),
[OpenBot roles](../../config/openbot-agent-roster.json), and the published
[Nod runbook](https://github.com/madslundt/HomeCompute/blob/001f148946ae22892ed0782d05c90829054834a2/deploy/nod/README.md).
Secondary workloads observed include Mattermost, Open WebUI, Homepage,
Daythread/Omi, Immich, PodWave, Chessmate and the book importer.

## Retire OpenClaw

The OpenClaw sandbox and its dedicated browser containers are stopped in the
agents VM. Their five guest units are disabled. Core still runs the access
service, adapter, dashboard proxy, site services, task feed and location
reminders. Its family task, household task, update feed and machine status
timers are active. The two host task ledgers showed zero open tasks and the
transport ledger showed zero running turns or events being sent. These
counts cover the host ledgers.

1. Inspect open tasks, reminders and standing grants using metadata. Transfer
   items that still have an owner and purpose. Verify due times, recipients and
   deduplication in the replacement. Resolve pending actions before the cutover.
2. Separate shared services from their OpenClaw dependencies. The native MCP
   relay starts after the OpenClaw adapter and uses an OpenClaw-owned token
   store. Assistant context sync runs under the same service account. Give
   the retained Hermes, OpenBot and workflow retrieval paths independent owners
   and verify their authenticated reads. [Native relay installer](../../scripts/setup-native-capabilities.py)
   · [Assistant context module](../../modules/nixos/assistant-context.nix)
3. Remove the OpenClaw units and timers, tool registrations and grants, launcher
   entries and dedicated ingress from reviewed source. Apply the host and guest
   lifecycles. Verify the old routes are gone and exercise the retained Hermes,
   n8n, Home Assistant and OpenBot paths. Keep prior state available for
   rollback until open tasks and delivery have been reconciled.

## Back up selected data

| Data | Recovery contents |
| --- | --- |
| **Hermes owner profile** | Memories and owner-authored skills. Include session state where needed to recover continuity. Use the existing SQLite backup mechanism and verify an allowlist before transferring. [Selected backup implementation](https://github.com/madslundt/HomeCompute/commit/3b941d839f8d5432366995628e7153b1c1df852b) |
| **OpenBot agents** | Live agent identities, instructions, model assignments and non-reproducible project setup. Include approved project state from OpenBot's embedded Hermes where an agent needs it to resume work. Reuse the Git roster for tracked settings and prove that the scoped export imports into a fresh instance. Keep provider credentials in the existing secret lifecycle. [OpenBot roster](../../config/openbot-agent-roster.json) |
| **Other irreplaceable user data** | Keep existing copies of Immich photos and their library metadata. Evaluate n8n records, private context records and other datasets individually by whether the original source or Git can reconstruct them. |

Limit scheduled snapshots to selected data and exports. Exclude VM disks,
Docker images, installed packages, full application directories, caches,
logs and copied credentials. Retire broader backup jobs once the replacement
exports pass an isolated restore and satisfy the retained workloads' restore
requirements. Preserve existing snapshots through the transition.

The deployed selected-data job already narrows its scope to Immich and Hermes.
Its configured helper and Compose paths are both missing from the Nix store.
OpenBot agent setup is outside that job's scope. Published master still defines
a broader application-state backup. Restore the selected-data lifecycle from
reviewed source before using the published release for a routine rollout.

## Priorities

| Priority | Finding | Next step and evidence of success |
| --- | --- | --- |
| **1 · Restore selected-data backups and prepare retirement** | The 14:36 CET probe marked **only NAS backup** unready among individual readiness signals. The last completed backup receipt was **15 Nov at 13:17 CET**. The repository integrity check passed **17 Nov at 13:59 CET**. | Repair the selected-data job and qualify the Hermes and OpenBot restore paths. Prepare the OpenClaw dependency and task migration in parallel. |
| **2 · Reconcile the actual gateway and inference routes** | Home Core's revision diverges from master; Spark's marker is older. Active LiteLLM 1.109.1 maps `automation-moe` to `automation-qualification`; Spark shows an UltraFast container while the catalog's candidate points at the Blazux tuple. A shared served name cannot establish the image/weights tuple. The live gateway config did not list the historical `home` alias. From the workstation, `ai.home.arpa/healthz` returned 200, but `llm.home.arpa/mcp` failed TLS and the old hostname's `/mcp` returned 404. | Record the exact image digest, protected model provenance, effective arguments, alias, and known rollback per runtime. Reconcile the Caddy host name, DNS and client trust against the selected release; then run harmless authenticated text and MCP checks for each intended client. Identify HA's effective conversation alias before changing any routing. Keep stopped rollback workloads and gated candidates off. |
| **3 · Scope tool access and remove duplicate ownership** | The live LiteLLM file lists seven shared MCP registrations plus a separately scoped Dinero entry; effective key grants were not read. The shared catalog includes owner n8n administration and bounded Android UI tools. OpenBot connections are server-wide, and an agent using a cloud model may send tool results to that provider. The Notion AI automation and the replacement's updates workflow are both active in n8n; the replacement service is healthy. This does not show that both are processing the same items. | Keep one endpoint and test distinct client grants on the installed release. Propose a revision to ADR-036 that separates general lookup from owner/admin/action grants; prove a normal project client cannot discover or use restricted tools, and verify permitted benign reads. Before any Notion cutover, compare owners, records, triggers and delivery receipts; shadow one representative work item and select one writer and scheduler per item. |
| **4 · Preserve capacity and degrade cleanly** | Core had about **8.2 GiB available** of **46.6 GiB** with no swap; Spark had about **12.5 GiB available** and **94% GPU utilization** in one spot check. The dedicated link reported no carrier and the restricted SSH tunnel was active. Both Wyoming adapters were ready, but CPU Piper/MOSS/Whisper containers did not appear in the running inventory. Public/synthetic Nod runs and owner workloads share limited Core headroom. | Measure a representative week before adding VMs or an always-resident model. Record p95 voice and workflow latency, n8n queue age/backlog, timeouts and minimum host memory while text and speech overlap. Canary smaller tool schemas and prompt budgets first. Rehearse a deterministic/text-only mode and manual Danish voice fallback; clarify English fallback. Requalify the dedicated link as a transport and failure isolation improvement before switching. |

Relevant guides: [backup, readiness and restore](../homecompute-operations.md),
[Git deployment](../git-deployment.md), [capability routes](../../config/capability-routes.json),
[MCP policy](../adr/036-share-lite-llm-mcp-catalog-across-harnesses.md),
[LiteLLM key and tool permissions](https://docs.litellm.ai/docs/mcp_control),
[automation manager](../../automations/ai-automation-manager/README.md),
[existing n8n readiness queue](../../config/llm-workflow-queue.json),
and [OmniVoice recovery](../../deploy/omnivoice/README.md).

Extend the existing Homepage and platform health checks with backup age and a
comparison of expected and observed services. Group each service by its
lifecycle so deliberately stopped workloads can be distinguished from failures.

## Evidence and limits

| Item | Observation |
| --- | --- |
| Remote master | `001f148946ae22892ed0782d05c90829054834a2`, confirmed against GitHub with `git ls-remote`. The local checkout used for these docs is a different feature branch. |
| Home Core | `bf3431d53538f446fe799cc6b7651a7d25bef462`; 9 commits only on that side and 25 only on master. 36 running of 43 observed host containers, excluding guests. |
| Home Spark | `a4defe3446743c2bdac2662f1d57f184eca15f7d`; 66 commits behind master by Git ancestry. 5 running of 16 observed containers; no failed units. Whisper.cpp CUDA hc4 and OmniVoice containers were running; the image studio and several rollback containers were deliberately stopped or retained. |

Evidence collected with `./scripts/homecompute status`, `services`, `doctor`,
`drift`, and `./scripts/setup-openbot-guest.sh status`; scoped SSH reads of
systemd status, readiness gauges, backup receipt dates, effective LiteLLM
registrations, container state and host resources; private HTTPS status checks;
and n8n MCP workflow search metadata. No live workflow was executed, and no
payloads, private records, or credentials were collected in this report.
Effective per-client credentials and authorization, workflow delivery receipts,
source freshness, workload latency, restore success, and NAS/site-loss recovery
were not established. The release markers alone establish neither configuration
parity nor production qualification. No changes were deployed.
