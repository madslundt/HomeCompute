# Personal assistant and OpenBot roster

Keep personal voice, preferences and follow-through in the existing Hermes Owner
profile. Keep two day-to-day OpenBot specialists. Put project records in GitHub
so they can move between T3 Code, Orca and other development environments.

## Everyday roles

| Surface | Role | Use |
| --- | --- | --- |
| Hermes Owner Webapp or private Mattermost DM | Personal assistant | Calendar and Aula planning, Daythread follow-through, private reminders, and Home Assistant status. The Webapp uses Day Plan, Follow-through and Home Ops chats on the same profile. |
| OpenBot on the owner server | Home Planner | Local planning for purchases, maintenance, energy improvements and household projects. Learn confirmed project preferences and constraints. |
| OpenBot on the owner server | Researcher | Public research, comparisons and source verification. Learn how to present evidence and comparisons from explicit feedback. |
| Chosen development environment | Implementation and review | A GitHub issue, branch or worktree, independent review and pull request. |

Keep the existing Hermes Owner profile and both OpenBot agent records. Pin Home
Planner and Researcher on the owner server. Unpin the embedded OpenBot Hermes
and Atlas from everyday chat. Their agents, routines, histories and existing
permissions are retained. Keep existing project and integration folders
collapsed for ordinary use. The partner server is managed independently.
Append the role instructions to each retained agent's existing Instructions in
the signed-in OpenBot client. Roll back the presentation by restoring the former
pins and folder state. Remove only the appended paragraph to revert a role edit.
Use the visible titles `Household projects and shopping` for Home Planner and
`Public research and comparisons` for Researcher. Preserve their agent names
and IDs for the existing reconciler and channel references.

### Home Planner instructions

> Help plan purchases, household maintenance and energy improvements. Lead with
> a practical recommendation and the next decision. Verify current prices and
> availability and cite the source. Learn explicit owner preferences about
> household projects, budgets and comparison criteria. Ask when constraints are
> unclear. Use Hermes Owner for private calendar, school records and personal
> follow-through. Keep existing schedules and approvals with their owners.

### Researcher instructions

> Research public information with current primary sources. Give the conclusion
> first, show the evidence and date where relevant, and distinguish observations
> from inference. Learn explicit preferences about report format and comparison
> criteria. Use the public brief supplied in this conversation and route private
> context questions to Hermes Owner.

## Existing dependencies

The 15-agent owner server had two active deal-watch routines on the embedded
Hermes and two active update routines on Atlas. The routines keep their owners.
The Daythread and PodWave Ready-work workflows still reference their project
product owners. Engineering specialists remain referenced by existing channels,
including a Daythread channel with five task records. Telegram and WhatsApp
integration agents remain in place. Transfer any future retirement candidate's
work and verify its replacement before hiding or stopping that agent.

Keep product owners out of the ordinary roster. Hide Daythread and PodWave's
product owner agents on the owner server and test that each manual workflow
still targets the original agent ID. Remove the unused Home Assistant Product
Owner following the owner's explicit deletion approval and a fresh backup
check. It had zero saved memories, open additional threads, routines, and
channel, flow, workflow or messaging references. Hidden agents can be restored
from the Hidden section. The deleted record requires whole-instance recovery
from the encrypted pre-change archive.

Pin three named chats, `Day Plan`, `Follow-through`, and `Home Ops`, in the
existing Hermes Owner profile while installation of the corresponding managed
skills is gated. Use each chat's existing owner context and approvals. Unpin
these chat entries to reverse the shortcut change. They use one profile and
native memory store.

Hiding an agent in OpenBot 0.73 is reversible and retains its history. It also
allows existing jobs and messages to continue. Treat an unpin or folder move as
a workspace change. For actual retirement, verify channel, queue, workflow,
routine and integration references and use a fresh encrypted owner backup.
[OpenBot hidden agents](https://github.com/nightly-labs/openbot/blob/v0.73.0/docs/architecture/agents.md#hidden-agents),
[published migration inventory](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/docs/ai-team-migration.md#inventory-and-preservation).

## Learning and recovery

Use Hermes Owner for durable personal preferences and explicit corrections. Its
native profile memory is loaded when a new conversation starts. Test changes in
a fresh authenticated session. Keep role-specific OpenBot memories about
shopping criteria or research presentation with the relevant specialist. Use
the existing automatic skill learning for repeatable patterns and source review
for policy changes. Store only user-approved personal memory as private runtime
data. [Hermes persistent memory](https://hermes-agent.nousresearch.com/docs/user-guide/features/memory),
[OpenBot memory](https://github.com/nightly-labs/openbot/blob/v0.73.0/docs/architecture/team-api.md),
[HomeCompute memory contract](../personal-data-and-memory.md).

On 23 November, the signed-in owner client showed only the newly titled Home
Planner and Researcher pinned. Both saved specialist preferences were read
back as essential. OpenBot confirmed deletion of Home Assistant Product Owner.
Daythread and PodWave Product Owners were hidden, and the original IDs still
own the two manual workflows. Four active agent routines remained. A fresh
standalone Hermes conversation recalled which profile owns personal memory
after its native preference update. After the VM restarted, both OpenBot
agents answered a short preference check, Hermes Owner repeated its recall
check, and seven authenticated household reads passed. The existing Owner
runtime listed Day Plan, Follow-through and Home Ops as pinned after each
chat answered its setup message.

Install the three owner skills through the existing published specialist
installer. It verifies the owner sandbox, image, backup and network readiness
and refuses conflicts. The existing HomeCompute MCP registration serves
authenticated household reads. Keep agent settings, memory, schedules and
permissions in their existing lifecycles. [Hermes specialists](../../deploy/hermes/README.md#owner-chat-specialists),
[T3 Code on-demand team](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/t3code/README.md#coding-team).

The attended backup captured and verified a new encrypted agents-VM snapshot
and seed on 23 November. The VM and the Assistant Context sync timer returned
to active state. The three specialist skill files are absent from the owner
sandbox. The full application restore evidence remains dated 5 November and
its configured NAS repository is missing. The focused VM backup does not
include the PostgreSQL import and isolated guest-boot proof required by the
installation gate. [OpenBot backup lifecycle](https://github.com/madslundt/HomeCompute/blob/fdaabd187d0f7b479e3c9da407a0db371a2b5014/deploy/openbot/README.md#operations-and-recovery),
[application recovery drill](../operations/application-engine-restore.md).
