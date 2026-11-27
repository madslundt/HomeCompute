# Hermes, OpenBot and n8n optimization audit

**23 November 2026.** Keep the existing Hermes and OpenBot grants. Verify both
clients can reach the shared Assistant Context service, and use their native
memory and skill learning for personal assistance. The first household delivery
pilot can use one existing n8n workflow and the private Hermes Mattermost DM
after recovery and delivery verification.

## Ownership

| Component | Responsibility |
| --- | --- |
| Standalone Hermes Owner | Personal conversations, durable preferences and private household reasoning. Use the owner Webapp or Mattermost DM. Keep its profile and credentials separate from embedded Hermes instances. |
| Assistant Context | Scoped, source-linked retrieval, freshness, quiet hours and occurrence tracking. Calendars, task stores and source applications continue to own their records. |
| n8n | Collect data, own existing schedules and pass allowlisted occurrences to the existing delivery controller. Home Assistant validates and executes device actions. |
| OpenBot | Mobile collaboration and specialist chats. Retain existing grants under ADR-036 and keep the embedded Hermes profile and OpenBot agent memories in their existing stores. |
| GitHub and the chosen ADE | GitHub issues, PRs and Projects hold engineering scope, decisions and status. T3 Code, Orca or another approved agent development environment can implement and review a particular issue in isolated worktrees. |
| LiteLLM and home-spark | Route local chat and private automations through existing scoped aliases. Use an explicit local effort per task and an explicit provider choice for approved public cloud research. |

The published Hermes release selects `hermes-personal-v2`; the runbook records
`hermes-personal-v23` as a retained failed replacement. OpenBot's embedded ACP
uses `/data/.hermes`, and T3 Code's code reviewer uses `/data/.hermes-code`.
Both owner-facing agents can remember explicit user preferences in their own
stores. Assistant Context supplies source-linked household context and reviewed
learning records to the clients authorized for that service. Preserve both
histories and use the scoped API for common household context.
[Hermes runbook](../../deploy/hermes/README.md#upgrade-cutover-and-rollback),
[OpenBot personal team](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/config/openbot-personal-team.json),
[T3 Code runbook](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/t3code/README.md#coding-team).

## Evidence and current gaps

- The working branch (`aea5b576`) predates the Orca and T3 Code integrations.
  The remote `master` ref resolved to `fdaabd187d0f7b479e3c9da407a0db371a2b5014`.
  The live Home Core release marker reported `1deaca9e8d803d8abf9ea14e4ecdecc5ec432034`
  and Spark reported `a4defe3446743c2bdac2662f1d57f184eca15f7d`. Home Core actually
  ran separate healthy T3 Code and Orca containers tagged `7a6a8887` and
  `1deaca9e`, respectively. OpenBot 0.73.0 was running in the agents VM. n8n
  2.46.0 and LiteLLM 1.109.1 reported healthy containers. Assistant Context
  and its sync timer were active. These observations establish process state.
  [Published source](https://github.com/madslundt/HomeCompute/commit/fdaabd187d0f7b479e3c9da407a0db371a2b5014),
  [status and workload boundaries](../homecompute-operations.md#everyday-operation).
- Core reported failed NAS backup, NAS check, OpenBot TLS monitor and platform
  health units. The last recorded NAS snapshot was 20 November at 03:39 CET,
  outside the 36-hour readiness window. The last successful repository check
  receipt was 17 November at 13:59 CET. The Hermes owner sandbox reported
  `Ready` while its boot unit reported `failed`. The authenticated owner Webapp
  and DM, effective OpenBot grants and recoverability of each affected state
  store require verification before rollout.
  [Hermes verification](../../deploy/hermes/README.md#verification-and-recovery),
  [OpenBot recovery](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/openbot/README.md#operations-and-recovery).
- The n8n connector returned HTTP 429 during metadata lookup. The source
  identifies both workflows and supplies a guarded patch builder. The owner-only
  delivery edge, active graph and delivery receipts remain unverified. The
  tracked template includes shared household recipients. Check the actual graph
  and preserve their existing notification paths when selecting an owner edge.
  [Routine patch contract](../../automations/assistant-context/routine-patch-contract.md).

## Reversible rollout

1. **Verify recovery and the existing owner path.** Capture the live release,
   image, service and scope metadata with the read-only host checks and the
   signed-in clients. Diagnose the failed backup/check, TLS and Hermes units.
   Confirm a recent encrypted backup and isolated restore evidence for affected
   state. OpenBot requires its complete `/data` in an owner archive or full VM
   backup. Hermes needs its own profile recovery, and a restored Assistant
   Context needs current deletion evidence before readmission. Verify a
   synthetic owner reply and a scoped read through the actual client before
   changing routine delivery.
   [Operations](../homecompute-operations.md),
   [context recovery](../../deploy/assistant-context/README.md#recovery-and-rollback),
   [OpenBot backup procedure](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/openbot/README.md#operations-and-recovery).
2. **Verify the owner context connection with the existing grants.** Keep the
   existing server-wide `homecompute` connection and LiteLLM key grants under
   ADR-036. The separate Hermes Owner sandbox uses its direct connection to
   the same capability service. Use the alias-specific connection documented
   below to restore OpenBot's existing owner tool access when the combined
   connection omits those tools.
   [ADR-036](../adr/036-share-lite-llm-mcp-catalog-across-harnesses.md),
   [published OpenBot MCP configuration](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/openbot/README.md#shared-litellm-mcp-connections).
3. **Qualify one existing n8n delivery edge.** Start with `morning-overview`,
   then consider `tomorrow-preparation`. Use a fresh sanitized graph to bind
   the reviewed owner sender and occurrence guard in
   `automations/assistant-context/routine-morning-overview.json` (or the
   corresponding tomorrow file). Generate the single-node patch through
   `scripts/workflow_assistant_context.py`; use the dedicated routine credential
   and the expiring owner-DM grant. Exercise the candidate in shadow or a
   synthetic route before publication. Verify one scheduled occurrence yields
   one visible private DM, with the same occurrence held after a replay,
   ambiguous send or restart. Exercise model failure and deterministic fallback.
   Reconcile uncertain delivery from receipts before switching senders. Restore
   the reviewed pre-change n8n version and disable the new route on rollback,
   retaining the occurrence ledger and checking pending deliveries before
   resuming the original sender. Defer a separate OpenBot iPhone relay until
   a signed, scoped synthetic event yields one completed routine and one
   locked-device notification that opens the correct thread. Check reply and
   approval in the client with a synthetic task.
   [Patch contract](../../automations/assistant-context/routine-patch-contract.md),
   [delivery and fallback](../../deploy/assistant-context/README.md#briefings-native-work-and-improvement),
   [OpenBot iPhone behavior](https://github.com/nightly-labs/openbot/blob/v0.73.0/docs/architecture/channels-and-messaging.md#iphone-notifications),
   [OpenBot webhook receipts](https://github.com/nightly-labs/openbot/blob/v0.73.0/docs/webhooks.md#retries-and-duplicates).
4. **Canary local reasoning effort.** Use `automation-moe` with explicit `none`
   for simple Danish chat and tool selection, `medium` for planning, and manual
   higher effort where it improves a difficult result. Narrow the published
   `config/openbot-personal-team.json` to one retained OpenBot agent for the
   canary and capture its actual pre-change settings for rollback. The current
   `personal-models` lifecycle targets all three entries in the manifest.
   Compare repeated chat, read-only tool and
   planning fixtures on the deployed route while one coding job is active.
   Record time to first response, queue time, completion, correct tool/result,
   and output truncation. The published fast chat results are single samples.
   Preserve the existing alias and private local-only routing. Use the guarded
   `personal-models rollback` for the former per-agent settings if needed.
   [Published model and migration evidence](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/docs/ai-team-migration.md#model-routes).
5. **Pilot ADE portability before retiring OpenBot roles.** Take one bounded
   issue through T3 Code's on-demand Codex and read-only Hermes review, or
   through the selected ADE with equivalent controls. Record issue, source
   revision, worktree, test evidence and independent review in GitHub. Require
   approval for merge and deployment. Keep one dispatcher per issue and one
   owner per scheduled project review. T3 Code's HomeCompute policy disables
   webhook tasks and its runbook qualifies the on-demand team. Orca's published
   manifests provide optional project PO and review scheduling. Neither is a
   required dependency for household automation. Update the published
   `docs/ai-team-migration.md` and `config/openbot-personal-team.json` for the
   agreed ownership. Keep Atlas until its watchdog, signed webhook, active work
   and unique memory are accounted for. Move subscriptions, queue/routine and
   channel references before hiding an agent. Confirm old jobs stop. Roll back
   by resuming the prior owner for each unfinished issue or routine and restoring
   memberships from the captured preimage. Preserve IDs, histories and branches.
   [T3 Code runbook](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/t3code/README.md#coding-team),
   [Orca teams](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/orca/README.md#teams-providers-and-github),
   [OpenBot hidden agents](https://github.com/nightly-labs/openbot/blob/v0.73.0/docs/architecture/agents.md#hidden-agents),
   [OpenBot noncommercial license](https://github.com/nightly-labs/openbot/blob/v0.73.0/LICENSE).

## OpenBot owner context connection

On OpenBot 0.73.0 and LiteLLM 1.109.1, the saved `homecompute` connection
returned 41 tools from Aula, Nod and Tilbudstrolden. A live OpenBot Hermes turn
confirmed that its tool catalog omitted `homecompute_context_improvements`.
The saved OpenBot key already has `all-harness-mcps` and `openbot-nod`. The
saved role credential authenticated directly to the owner backend. When the
same credentials selected the `homecompute_hermes` alias and sent the owner
credential in `Authorization`, LiteLLM listed the 72 owner tools and a
read-only `homecompute_context_improvements` call succeeded. A follow-up
confirmed the same 72 tools and successful memory and improvement reads in
three separate authenticated sessions from the OpenBot container.

The OpenBot runbook records the additional connection, exact header names,
fresh-thread tests and rollback. The existing shared connection and gateway
grants are retained throughout. The new connection still requires application
and a fresh-thread check.
[OpenBot owner context runbook](../../deploy/openbot/README.md#hermes-owner-context-connection).

## Personal learning and improvement

- Standalone Hermes has native user-profile memory enabled. A preference
  explicitly provided by the owner was saved through its native memory tool
  and recalled in a fresh conversation on the local model. Its built-in skill
  curator is enabled. The current curator configuration runs without LLM skill
  consolidation. [Hermes memory](https://hermes-agent.nousresearch.com/docs/user-guide/features/memory),
  [skill curator](https://hermes-agent.nousresearch.com/docs/user-guide/features/curator).
- The OpenBot owner server has memory review every 20 turns and automatic skill
  learning. The Hermes agent had six automatically learned memories. An
  owner-provided preference was added through its Memories UI and persisted as
  searchable. The first recall request failed before starting a turn. A new
  thread in the signed-in owner client recalled both named development apps
  and the preference to keep the choice open.
  [OpenBot memory behavior](https://github.com/nightly-labs/openbot/blob/v0.73.0/docs/architecture/team-api.md).
- Hermes Owner successfully read Assistant Context memory and improvement
  status through its actual registered tools. Explicit feedback can generate
  reviewable candidates. The separate Git policy controller timer is inactive.
  Applying changes to HomeCompute policy requires its existing reviewed
  publication and activation lifecycle.
  [Assistant Context learning](../../deploy/assistant-context/README.md#briefings-native-work-and-improvement).

## Verification

The routine builder, delivery, API, briefing, LiteLLM MCP, Hermes MCP and
household routine suites passed 101 local tests in the working checkout.
The follow-up learning check also ran the improvement and API suites, with
30 passes and one skipped case. Re-run `tests/assistant-context-workflow-test.py`,
`tests/assistant-context-delivery-test.py` and `tests/household-routines.test.mjs`
with the qualified routine preimage and synthetic recipients. Run
`./scripts/validate-repository.sh` from the reviewed release. Review the scoped
workflow diff, test the approved destination end to end, and compare host
`status`, `services`, `doctor` and `drift` with the workload's own postchecks.
Code, application settings and workflow versions have separate rollback paths.
[Repository checks](../../CONTRIBUTING.md#validation),
[release and rollback](../homecompute-operations.md#rollback).
