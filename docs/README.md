# HomeCompute documentation guide

For the 17 November live baseline, target topology and ranked fixes, see the
[system map and optimization review](research/homecompute-system-map-and-optimization-2026-11-17.md).

> **Hermes operations (2026-11-06):** the clean `hermes-personal` runtime has
> verified owner Mattermost messaging, local inference, restricted browsing and
> native restart behavior. See [dated evidence and remaining qualification gaps](hermes-runtime-validation-2026-11-06.md)
> and the [current runbook](../deploy/hermes/README.md). Older deferred-runtime
> statements below describe earlier rollout gates.

> **TensorFold assessment (2026-10-26):** keep the live UltraFast deployment.
> The 512K TensorFold startup memory gate and deployed n8n structured-output
> dependencies block replacement. See the [assessment](benchmarks/tensorfold-migration-assessment-2026-10-26.md).

> **Live discovery 2026-10-09:** `automation-moe` now routes to Qwen3.8
> Flash-Next. `home-core` is the K15, and Hermes is running in the agents VM.
> An approved synthetic [OpenClaw sandbox](openclaw-nemoclaw.md) now exists in
> that VM. See [discovery](openclaw-discovery.md) and the
> [OpenClaw/Codex pilot](openclaw-operations.md) for verified versus staged scope.
> Older dated snapshots below
> describe history and are not today's deployment state.

> **Current model handoff (2026-09-29):** production n8n remains on pinned
> Unsloth Qwen3.6 through `automation-moe`. Blazux/NVIDIA Flash-Next is the
> quality baseline candidate; dime UltraFast is a performance challenger.
> Neither is production-qualified. Start with
> [current state](current-state.md) for model status and benchmark gaps.

This directory describes a local-first AI platform with two stable node roles:
`home-spark` is a rebuildable NVIDIA GB10 or DGX Spark-class inference
appliance.

`home-core` is an x86 NixOS host for the trusted Caddy/LiteLLM gateway and
its durable state. Because the platform has three machines rather than four, it
also carries automations and personal-agent sandboxes as separately isolated
Compose projects ([ADR-017](adr/017-consolidated-application-host.md)).

For everyday two-host administration, start with
[HomeCompute operations](homecompute-operations.md).

Both nodes are now observed live. Historical plans remain useful for rebuilds
and acceptance criteria, but they do not override the dated live snapshot.

Start with the [setup guide](setup-guide.md). It contains the complete ordered
path for both nodes. Use the detailed plans only when you need rationale,
edge-case handling, or full acceptance criteria.

## Current gate and next action

The platform is in **live canary / hardening**. The immediate work is to add a
real n8n fallback for `automation-moe`, replace the SSH transport with the
dedicated private link, observe scheduled workflow runs, complete Home
Assistant STT acceptance, and configure/restore-test off-host backups. Hermes
and other personal-agent services remain deferred.

## Start here

| If you want to… | Read these documents |
| --- | --- |
| Set up both nodes in order | [Setup guide](setup-guide.md) |
| Understand the platform in ten minutes | [Architecture](architecture.md), then [current state](current-state.md) |
| Execute the complete two-node program | [Platform execution plan](platform-execution-plan.md), then both node plans |
| Prepare `home-spark` | [AI compute node plan](ai-compute-node-plan.md), [setup guide](setup-guide.md), then verification |
| Prepare `home-core` | [NixOS control-plane plan](nixos-control-plane-node-plan.md), [ADR-016](adr/016-nixos-control-plane-host.md), then the root flake |
| Install `home-core` from bare metal | [NixOS installation runbook](nixos-install-runbook.md) |
| Get from a fresh install to running workloads | [`home-core` rollout plan](home-core-rollout-plan.md) |
| Apply or extend the NixOS configuration | [NixOS operations guide](nixos-operations.md) |
| Understand what is decided versus still hypothetical | [ADRs](#architecture-decisions), [current state](current-state.md), and the phase gates in the [implementation plan](implementation-plan.md) |
| Review security, privacy, and failure handling | [Access policy](access-policy.md), [personal data and memory](personal-data-and-memory.md), [requirements](requirements.md), and [risk analysis](risk-analysis.md) |
| Choose and benchmark models | [Benchmark harness](../benchmarks/README.md), [installation recommendation](research/llm-installation-recommendation.md), then the role-specific evaluations under [research](#research-and-model-evidence) |
| Run the explicit Codex local trial | [Codex GB10 Local trial](codex-local-trial.md), [Codex compatibility](research/codex-compatibility.md), and verification tests V-CODEX-TRIAL-001/V-CODEX-E2E-001 |
| Integrate other developer harnesses | [Agent harness operations](agent-harness-operations.md), [ADR-018](adr/018-multiple-developer-harnesses.md), and their verification tests |
| Configure role aliases, retries, or model failover | [Managed LiteLLM routing](../deploy/control-plane/agent-routing.md) and [ADR-044](adr/044-managed-agent-routing.md) |
| Use OpenCode remotely on Home Core | [OpenCode operations](../deploy/opencode/README.md) and [ADR-031](adr/031-opencode-home-core-web-service.md) |
| Review OpenClaw and unattended Codex | [Discovery/workflow assessment](openclaw-discovery.md), [operations and architecture](openclaw-operations.md), [runtime evidence](openclaw-runtime-research.md), and [NemoClaw target](openclaw-nemoclaw.md) |
| Use Paseo with LiteLLM and personal GitHub Projects | [Paseo operations](../deploy/paseo/README.md) |
| Retire the Orca pilot | [Orca retirement](operations/orca-retirement.md) |
| Review OpenBot agents, model routes, and private-data boundary | [OpenBot agent setup](openbot-agent-setup.md), [OpenBot operations](../deploy/openbot/README.md), and [ADR-030](adr/030-openbot-team-server.md) |
| Build a proactive assistant across Home Assistant, Daythread, Aula and Calendar | [Implementation plan](proactive-personal-assistant-plan.md), [context service runbook](../deploy/assistant-context/README.md), and [ADR-029](adr/029-proactive-assistant-context.md) |
| Improve Atlas tasks, handoffs, schedules, reminders and follow-ups | [Updated implementation plan](openclaw-grok-bot-plan.md), [live audit (2026-11-03)](operations/openclaw-atlas-audit-2026-11-03.md), and [upgrade compatibility assessment](research/openclaw-upgrade-assessment-2026-11-03.md) |
| Inspect measured OpenClaw optimization opportunities | [Local-model/Rakazo diagnostic baseline](benchmarks/openclaw-rakazo-baseline-2026-10-29.md) |
| Review OpenClaw reasoning and prompt/tool optimization | [Measured canary results and promotion gates](benchmarks/openclaw-performance-2026-10-30.md) |
| Consume local STT and TTS | [Speech API contract](speech-api.md) |
| Integrate Home Assistant voice and tools | [Home Assistant model evaluation](research/home-assistant-model-evaluation.md), [ADR-008](adr/008-home-assistant-model-role.md), and verification tests V-HA-001/V-HA-002 |
| Extend Meeting Assistant or process Plaud recordings | [ADR-012](adr/012-reuse-meeting-assistant.md), the meeting sections in [architecture](architecture.md) and [verification](verification-strategy.md) |
| Add the Hermes personal assistant layer | [NemoClaw placement and Hermes setup](research/nemoclaw-machine-placement.md), [Hermes verification](research/hermes-personal-assistant-verification.md), [ADR-013](adr/013-hermes-personal-agent-layer.md), and Phases I/J in the [implementation plan](implementation-plan.md) |
| Run a self-hosted OpenBot team server | [OpenBot operations](../deploy/openbot/README.md), [assessment](research/openbot-home-core-assessment-2026-11-09.md), and [ADR-030](adr/030-openbot-team-server.md) |
| Review the parallel self-hosted AI automation manager | [Proposal](ai-automation-manager-proposal.md), [fields and operations](../automations/ai-automation-manager/README.md), and [screen concept](images/ai-automation-manager-concept.png) |
| Run Craft Anything in an isolated Home Core guest | [Toolbox runbook](../deploy/toolbox/README.md), [ADR-017](adr/017-consolidated-application-host.md), and the [pinned upstream release](../config/craft-anything-toolbox.json) |
| Run the private PodWave podcast studio | [PodWave runbook](../deploy/podwave/README.md), including its private access, DNS, provider settings, and recovery steps |

The two rendered overview diagrams are also useful entry points:

- [Target platform diagram](../diagrams/gb10-platform.svg)
- [Installation and qualification path](../diagrams/gb10-installation.svg)

## Document authority

The repository separates requirements, decisions, design, plans, evidence, and
generated acceptance results:

1. [Requirements](requirements.md) define what an accepted system must do.
2. Files under [ADR](#architecture-decisions) record architectural decisions
   and their status.
3. [Architecture](architecture.md) and the [design specification](design-specification.md)
   define boundaries, interfaces, security, storage, and deployment behavior.
4. The [implementation plan](implementation-plan.md) orders work behind gates;
   it does not mean later phases already exist.
5. The [verification strategy](verification-strategy.md) defines the evidence
   required to pass those gates.
6. Files under `research/` are dated evidence and candidate evaluations. A
   publisher benchmark or user report can add a candidate, but cannot select a
   production model.
7. Future `docs/benchmarks/` records will contain measured results from the
   actual pinned compute-node tuples and become the authority for promotion.

When two research notes differ, prefer the newer verified note and the staged
[installation recommendation](research/llm-installation-recommendation.md),
then reconcile the older note rather than silently carrying both conclusions.

## Core design set

| Document | Purpose |
| --- | --- |
| [Current state](current-state.md) | What exists today, what can be reused, and what remains unverified |
| [Requirements](requirements.md) | Functional, performance, privacy, operations, and acceptance requirements |
| [Architecture](architecture.md) | System context, deployment, request flows, boundaries, routing, and failure domains |
| [Design specification](design-specification.md) | Concrete artifact, API, scheduling, security, storage, and rollback design |
| [Dependency graph](dependency-graph.md) | Phase, component, consumer, and critical-input dependencies |
| [Risk analysis](risk-analysis.md) | Ranked risks, mitigations, owners, evidence, and review triggers |
| [Implementation plan](implementation-plan.md) | Phase A–J execution order and promotion gates |
| [Verification strategy](verification-strategy.md) | Acceptance suites and requirements traceability |
| [Setup guide](setup-guide.md) | Self-contained, ordered setup path for both physical nodes |
| [Platform execution plan](platform-execution-plan.md) | Controlling order, names, dependencies, gates, and definition of done |
| [AI compute node plan](ai-compute-node-plan.md) | `home-spark` installation, deployment, qualification, and operations |
| [NixOS control-plane plan](nixos-control-plane-node-plan.md) | Active `home-core` installation, Home Manager, Compose deployment, and acceptance path |
| [NixOS installation runbook](nixos-install-runbook.md) | Firmware, partitioning, hardware reconciliation, install, and first-console commands |
| [`home-core` rollout plan](home-core-rollout-plan.md) | Ordered post-install stages, blockers, and exit gates from secrets to the n8n migration |
| [Agent harness operations](agent-harness-operations.md) | Remote Pi/OMP access, tmux lifecycle, privilege boundary, and acceptance checks |
| [Codex GB10 Local trial](codex-local-trial.md) | Explicit Cloud/GB10 Local sessions, repository classification, and the real-task evidence gate |
| [NixOS operations guide](nixos-operations.md) | Commit checks, build/test/switch, rollback, input updates, and extension boundaries |
| [Local and Tailscale access](access-policy.md) | Private DNS/TLS, grants, network flows, administrative access, and acceptance checks |
| [Personal data and memory](personal-data-and-memory.md) | Principal/work domains, memory lifecycle, sharing, deletion, and administrator model |

## Architecture decisions

| ADR | Decision |
| --- | --- |
| [ADR-001](adr/001-gb10-inference-only.md) | `home-spark` is an inference-only appliance |
| [ADR-002](adr/002-inference-runtime.md) | Pinned NVIDIA-compatible vLLM is the first text runtime; llama.cpp is required as a quantized baseline |
| [ADR-003](adr/003-ai-api-boundary.md) | Consumers use a stable authenticated AI API boundary |
| [ADR-004](adr/004-model-aliases.md) | Consumers use logical aliases, never concrete artifact names |
| [ADR-005](adr/005-storage-strategy.md) | Internal storage is rebuildable and retains only active/rollback artifacts |
| [ADR-006](adr/006-codex-remains-primary-harness.md) | Historical Codex-only harness decision, superseded by ADR-018 |
| [ADR-007](adr/007-local-first-implementation.md) | Implementation is local-first with explicit cloud review/fallback |
| [ADR-008](adr/008-home-assistant-model-role.md) | Home Assistant has a distinct logical role and remains tool authority |
| [ADR-009](adr/009-logging-policy.md) | Production logs are metadata-only by default |
| [ADR-010](adr/010-cloud-fallback.md) | Cloud fallback is explicit and owned by orchestration/policy |
| [ADR-011](adr/011-reuse-ai-home-control-plane.md) | Reuse and qualify the existing AI Home Caddy/LiteLLM control plane |
| [ADR-012](adr/012-reuse-meeting-assistant.md) | Extend the existing Meeting Assistant for Plaud processing |
| [ADR-013](adr/013-hermes-personal-agent-layer.md) | Hermes runs outside `home-spark` as a separately gated application layer |
| [ADR-014](adr/014-ai-services-node.md) | Historical, superseded services-node virtualization design |
| [ADR-015](adr/015-personal-data-domains-and-memory.md) | Personal memory and employer data use explicit principals, domains, and lifecycle controls |
| [ADR-016](adr/016-nixos-control-plane-host.md) | NixOS, integrated Home Manager, sops-nix, and Compose define the control-plane host |
| [ADR-017](adr/017-consolidated-application-host.md) | `home-core` also hosts automations and personal agents; container isolation replaces the separate application host |
| [ADR-018](adr/018-multiple-developer-harnesses.md) | Codex, Pi, and OMP are supported behind the same restricted developer account boundary |
| [ADR-019](adr/019-single-gb10-model-roster.md) | Final GX10 roster: Qwen3.8-27B workhorse, exclusive Flash-Next cold swap, and four speech models |
| [ADR-020](adr/020-workflow-first-local-inference.md) | Workflow-first rollout: local routing by default, Aula first, explicit local Codex trials, and deferred features |
| [ADR-021](adr/021-final-speech-stack-and-routing.md) | Final 2+2 speech roster, language routing, isolated runtimes, licenses, and qualification gates |
| [ADR-022](adr/022-optional-home-core-inference.md) | Optional lightweight home-core inference, gated on qualification and routed only through LiteLLM |
| [ADR-023](adr/023-n8n-automation-moe.md) | Opt-in Qwen3.6 MoE lane for Danish n8n tools; single-resident cold swap and no default Flash-Next |
| [ADR-024](adr/024-model-artifact-deployment-capability-separation.md) | Separate artifacts, deployments, stable capability routes, and consumer authorization |
| [ADR-025](adr/025-flash-next-primary-candidate.md) | Proposed Flash-Next primary-model candidate; qualification is pending |
| [ADR-026](adr/026-openclaw-public-browser.md) | Public browser URLs and owner-requested page interaction; private-network and credential boundaries remain enforced |
| [ADR-027](adr/027-unified-whisper-large-v3-stt.md) | Full Whisper Large-v3 for every STT language, with guarded retirement and retained API compatibility |
| [ADR-028](adr/028-omnivoice-danish-english-tts.md) | Owner-selected OmniVoice replacement for Plapre; Danish-first placement measurements and retained CPU fallback |
| [ADR-029](adr/029-proactive-assistant-context.md) | Opt-in scoped context service, Hermes owner conversation and existing action controllers |
| [ADR-030](adr/030-openbot-team-server.md) | Owner-managed OpenBot teams in the agents VM, local LiteLLM boundary, container egress restrictions, explicit cloud providers |
| [ADR-031](adr/031-opencode-home-core-web-service.md) | Private OpenCode web service on Home Core, isolated agent account and project/state paths, tailnet-only access |
| [ADR-032](adr/032-bounded-android-ui-mcp.md) | Bounded Android UI controls through MCP; explicit user intent, no SMS or automatic message sending |
| [ADR-033](adr/033-litellm-mcp-gateway.md) | Initial LiteLLM MCP gateway decision; superseded on harness access scope by ADR-036 |
| [ADR-034](adr/034-craft-anything-toolbox.md) | Dedicated Home Core toolbox guest for Craft Anything, separate from OpenBot and Hermes Owner |
| [ADR-035](adr/035-gateway-owned-chatgpt-subscription.md) | Explicit ChatGPT subscription routes through one gateway-owned OAuth identity with per-key model scopes |
| [ADR-036](adr/036-share-lite-llm-mcp-catalog-across-harnesses.md) | Share the full configured LiteLLM MCP catalog with enrolled harnesses using separate client keys |
| [ADR-037](adr/037-openbot-infrastructure-maintenance.md) | Isolate OpenBot infrastructure maintenance behind a dedicated server and scoped plan tools |
| [ADR-038](adr/038-openbot-git-proposals-and-restarts.md) | Use the isolated OpenBot operator for observations, Git upgrade proposals, and approved service restarts |
| [ADR-039](adr/039-shared-openbot-maintenance.md) | Use the primary OpenBot server for bounded maintenance with independent approval and guest upgrades |
| [ADR-040](adr/040-keyless-lan-model-catalog.md) | Admit the Default LAN and designated workloads to the keyless LiteLLM API |
| [ADR-041](adr/041-openbot-nod-delegation.md) | Delegate tasks from the owner OpenBot server to Nod using an independent principal |
| [ADR-042](adr/042-consolidate-openbot-nod-connection.md) | Use the owner OpenBot server's existing gateway connection for Nod |
| [ADR-043](adr/043-nod-saved-schedule-results.md) | Read saved results from selected Nod schedules through the owner OpenBot connection |
| [ADR-045](adr/045-keyless-lan-public-mcp.md) | Admit Default LAN clients to public documentation and retail lookup tools |
| [ADR-046](adr/046-openbot-owner-catalog.md) | Share the reviewed MCP catalog and Goma account on the owner OpenBot server |

## Research and model evidence

Historical ADR-019 and dated model reviews preserve prior evaluation evidence.
The current production baseline is Qwen3.6-35B-A3B at the pinned Unsloth
revision in `config/gb10-model-roster.json`. Blazux/NVIDIA is the Flash-Next
quality baseline and UltraFast is its separate performance challenger; neither
is approved for cutover. Qwen3.8-27B remains a smaller cold fallback/workhorse
artifact, with no future routing encoded. Gemma is outside the target and
Qwen3-TTS is not part of the target speech stack. The selected STT target is full
Whisper Large-v3 for all languages; it replaces Hviske and Turbo through the
[Whisper lifecycle](../deploy/whisper-stt/README.md) and
[ADR-027](adr/027-unified-whisper-large-v3-stt.md). Deployment and hardware
qualification must be verified separately. TTS is outside this STT migration.

See [ADR-025](adr/025-flash-next-primary-candidate.md) and the
[Qwen3.6 vs Flash-Next benchmark report](benchmarks/qwen36-vs-flash-next-automation.md)
for current qualification gates and missing evidence. Older recommendations
remain historical; they are not erased or treated as the current target.

| Topic | Documents |
| --- | --- |
| Platform and runtime | [GB10 appliance validation](research/gx10-platform-validation.md), [runtime evaluation](research/inference-runtime-evaluation.md), [gateway evaluation](research/gateway-evaluation.md), [control-plane runtime split review](research/control-plane-runtime-split-review.md) |
| Current model shortlist | [ADR-019](adr/019-single-gb10-model-roster.md), [machine-readable roster](../config/gb10-model-roster.json), [Flash-Next single-GB10 review](research/qwen3.8-flash-next-primary-model-evaluation-2026-09-11.md) |
| Text roles | [General](research/general-model-evaluation.md), [coding](research/coding-model-evaluation.md), [Home Assistant](research/home-assistant-model-evaluation.md) |
| Speech | [Danish TTS qualification](tts-qualification.md), [STT](research/stt-model-evaluation.md), [TTS](research/tts-model-evaluation.md), [Danish TTS recommendation](research/danish-tts-recommendation.md) |
| Integrations | [Codex compatibility](research/codex-compatibility.md), [Hermes verification](research/hermes-personal-assistant-verification.md), [MCP gateway evaluation](research/mcp-gateway-evaluation-2026-11-10.md), [current MCP access inventory](research/mcp-access-inventory-2026-11-10.md) |

## Repository artifacts

The documentation is paired with a deliberately small implementation scaffold:

| Path | Purpose |
| --- | --- |
| `../flake.nix` and `../flake.lock` | Pinned NixOS, Home Manager, and sops-nix activation graph |
| `../hosts/home-core/` | Control-plane host entry point and hardware contract |
| `../modules/nixos/` | Machine-level configuration modules |
| `../home/mads/` | User-level Home Manager modules |
| `../config/compute-node.env.example` | Explicit, pinned release inputs for the first candidate |
| `../deploy/compute-node/compose.yaml` | Hardened Phase C vLLM service definition |
| `../scripts/setup-compute-node.sh` | Preflight, initialization, validation, deployment, smoke, status, stop, and rollback commands |
| `../deploy/control-plane/compose.yaml` | Caddy, LiteLLM, and PostgreSQL application workload |
| `../diagrams/*.d2` | Editable D2 sources |
| `../diagrams/*.svg` and `*.png` | Rendered diagrams for docs and quick viewing |

The scaffold is not a claim that the complete platform is deployed. The first
safe mutation is still gated by an immutable image digest, exact revisions,
license/provenance, firewall/VPN evidence, and target-hardware validation.

## Maintaining the documentation

- Update the D2 source and regenerate both SVG and PNG outputs after a diagram
  change.
- Keep model, runtime, parser, MTP, quantization, context, and launch flags
  together as one qualified tuple.
- Add a dated research note when evidence changes, then reconcile the canonical
  shortlist and role pages in the same change.
- Add benchmark summaries only from sanitized fixtures; never commit prompts,
  credentials, meeting content, Home Assistant secrets, or personal data.
- Check relative links, D2 rendering, shell syntax, ShellCheck, and rendered
  Compose configuration before treating documentation as release-ready.
