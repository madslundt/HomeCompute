# OpenBot agent roster

`config/openbot-agent-roster.json` records the agent roles, model choices,
display name and channel memberships for the OpenBot server hosted on
`home-core`. Reconcile the existing objects by stable agent ID in the OpenBot
client. Use Server settings → General for the display name. Home Core's SSH
alias and deployment target use `home-core`.

## Personalization and channels

Use the existing **Hermes** profile with the stable roster ID `hermes-pilot`.
Apply its role description in Agent settings and keep user-provided context as
agent-scoped memories. Mark stable language, technical and collaboration
preferences as essential. Keep the private source attachment outside Git and
out of server-wide personality, shared files and channels. Use a curated
summary of ordinary preferences on OpenBot. Sensitive family, work and
financial records belong in the approved private runtime.

In Agents, create or reuse the channels by name from the roster unless they are
marked archived. Set the lead,
members and instructions in each channel's settings. Enable isolated channel
memory when available. Check all members and their model fallbacks before
using a channel. Keep cloud specialists available for explicit, cleared briefs
in their own conversations. Existing Product Owners and project channels keep
their project scope. Membership does not enforce filesystem or tool isolation.

Reopen the server and verify the display name, agent memory and each channel's
lead and membership. In a fresh Hermes thread, ask a brief question about a
saved preference with no tools or external action. For rollback, restore the
previous display name and role description in place, remove the added memory
entries and archive any newly created channels.

### Engineering roster

Archive the existing **Engineering** channel on the owner server using its
**Delete channel** menu action, which retains it under **Deleted channels**. Hide
**Engineer**, **Lead Engineer**, **QA**, and **UX Designer** if present.
Keep their existing IDs and histories when hiding them. The standalone
**Designer** handles UI flows, mockups, and graphics. Create it only when a
matching profile is absent. Use OpenBot's ChatGPT (Codex) provider with
`gpt-6.2-sol` at High effort for its image tool. Set access to **Ask first**
with Computer Use and Local scripts disabled. Record its server ID and verify
the image route with a synthetic asset before relying on it.
Keep Atlas available for the HomeCompute and OpenBot update watchdog. Use
Paseo and GitHub Projects for development work.

Verify that **Household Projects** remains visible and Atlas retains its
scheduled watchdog. If the engineering team is needed later, restore the
agents from **Hidden** and restore the channel from **Deleted channels**.

### Owner's everyday roster

In the signed-in owner client, set the titles of Home Planner and Researcher
from the roster. Pin Hermes, Home Planner and Researcher. Preserve their names
and stable IDs, which identify them in channels and other settings. Set embedded
Hermes's title and description from the roster to identify its OpenBot
coordination and routines role. Rename its **Personal assistant** folder to
**Coordination** for the unpinned view. Unpin Atlas. Its routines stay assigned.
The owner uses standalone Hermes for personal planning and private memory.
Leave the partner's server out of this workspace change.

The embedded Hermes agent uses **Custom → HomeCompute ChatGPT subscription →
ChatGPT Sol (latest)** (`chatgpt-sol-latest`) at High effort. Set this on the existing
agent in **Agent settings → Brain**. The agent keeps the same OpenBot identity,
saved OpenBot memories, and routines. Use public inputs or approved extracts
in the Household Projects channel. Model changes affect new turns on the
selected agent. Select **Hermes → automation-moe** at Extra high to roll back.
Verify the selection in a fresh thread after reconnecting. Home Planner's
composer shows `automation-moe` because it uses the local planning route.

Append the corresponding paragraph to each specialist's existing Instructions
once. Keep skill assignments, provider settings and live access permissions
with the existing records.

**Home Planner**

> Help plan purchases, household maintenance and energy improvements. Lead with
> a practical recommendation and the next decision. Verify current prices and
> availability and cite the source. Learn explicit owner preferences about
> household projects, budgets and comparison criteria. Ask when constraints are
> unclear. Use Hermes Owner for private calendar, school records and personal
> follow-through. Keep existing schedules and approvals with their owners.

**Researcher**

> Research public information with current primary sources. Give the conclusion
> first, show the evidence and date where relevant, and distinguish observations
> from inference. Learn explicit preferences about report format and comparison
> criteria. Use the public brief supplied in this conversation and route private
> context questions to Hermes Owner.

Hide the Daythread and PodWave Product Owners from the owner roster. Verify
that each manual Ready-work workflow still references its original agent ID.
Restore them from the Hidden section if needed in the roster again. The Home
Assistant Product Owner was deleted with the owner's approval after a backup
and dependency check. If reconciling a restored instance, confirm the exact
record, verify a fresh backup and inspect workflow, routine, channel, queue and
messaging references before repeating that deletion.

Verify the two titles in the owner sidebar and ask each specialist to recall
an existing role preference in a fresh conversation. Turning off a pin or
restoring a hidden agent reverses that sidebar change.

On **Mads home-core**, use **Hide agent** for **Sol Orchestrator**
(`agent-a6863622-f5ec-46ed-a202-daf58bb3433d`) once its chats are idle and
it has no workflow, routine, or channel assignments. This retires the
standalone ACP profile from the active roster and keeps its chat history
available under **Hidden**. To restore it, show the same profile from that
section. Atlas and Researcher can already use `chatgpt-sol-latest` through
LiteLLM.

## Model policy

- OpenBot runs in a Docker container inside the `home-core` agents VM, so its
  Home AI endpoint is `http://ai.home.arpa:18080/v1`. The guest's DNS maps
  `ai.home.arpa` to the host-only `10.77.20.1` bridge; that bridge verifies TLS
  while forwarding to Caddy. The former `https://ai.home.arpa:8443/v1` URL
  resolved to a LAN address where port 8443 does not listen.
- Omit a provider API key for this LAN endpoint. The Caddy gateway injects its
  restricted network-inference key. Keep TLS verification enabled and ensure
  the OpenBot runtime trusts Home Core's private Caddy CA.
- Local Hermes `automation-moe` selections use the `custom` model with
  **Extra high** effort. The
  Hermes provider exposes Extra high and maps it to the local route's `xhigh`;
  the standard Custom provider only exposes Low, Medium, and High. The local
  endpoint defaults to `xhigh` when effort is omitted and rejects High. The
  Engineer's synthetic route check returned the expected response at Extra
  high. The UI confirms each profile assignment; it does not independently
  prove the request payload received by the inference server.
- **Researcher** is the designated ChatGPT specialist (`GPT-6.1-Sol`, High)
  for complex or broad public research. Keep private household, personal, and
  work material out of its prompts unless the owner explicitly authorizes that
  specific disclosure.
- **Lead Engineer** is the ChatGPT `GPT-6-Luna` / High technical planner and
  reviewer for public or explicitly cleared work. It may critique local plans
  and patches, but receives no private project or household inputs by default.
  The live agent was created in OpenBot on 2026-11-12 and its server ID is
  recorded in `config/openbot-agent-roster.json`.
- The server-level skill learning policy is **Ask first**. Agent backup models
  also ask before switching when a limit is reached before a response starts;
  OpenBot may continue an in-progress turn on the first ordered backup after a
  provider error, so keep the backup order explicit.
- Credentials are held by OpenBot/provider configuration and are not part of
  this manifest.

### LiteLLM fallback ownership

Keep Atlas on the HomeCompute ChatGPT subscription provider with
`chatgpt-sol-latest` at High and one **Home AI (local)** `automation-moe`
backup. Set **Ask before switching** in Atlas's backup settings. Confirm the
primary and the single backup in the signed-in owner client after changes.

The HomeCompute [managed model routing runbook](https://github.com/madslundt/HomeCompute/blob/master/deploy/control-plane/agent-routing.md)
describes the dedicated LiteLLM credentials and automatic fallback for role
aliases. The aliases require a release with managed model routing. Verify they
appear in the deployed catalog before switching any client. The `agent-researcher`
alias uses Sol High followed by Astra High.
Enroll OpenBot Researcher with its own model-only connection and test a fresh
public or synthetic turn before replacing its existing direct alias. Clear
OpenBot's backup list when adopting a managed alias so LiteLLM owns retries.
Check that both clients can complete text and tool turns before moving a
specialist that uses tools. Keep household and messaging routes private. The
`local-only` alias currently has one local deployment.

Designer uses the native ChatGPT provider for image generation and processes
the output in its workspace. Qualify image generation, attachments and
editing on any replacement integration before switching. LiteLLM's managed
`agent-designer` alias is a text route.

## Role selection

The OpenBot roster has nine roles: **Atlas** coordinates work, **Lead
Engineer** handles technical direction and review, **Engineer** implements and
debugs, **Home Planner** handles household projects, maintenance and energy,
**Researcher** handles public research, **UX Designer** shapes usable flows,
information structure, accessibility, and usability checks, **UI / Visual
Designer** develops interface hierarchy, typography, color, component styling,
and responsive visual specifications, **QA** performs independent acceptance
review, and **Hermes** provides local personal assistance from the existing
embedded profile.

Use the existing separate **Hermes owner** agent for private Aula and
Home Assistant questions. The [Hermes runbook](../deploy/hermes/README.md)
selects `hermes-personal-v2`. It uses the `day-plan` and `homecompute-household`
skills, and its own `hermes-owner` HomeCompute MCP credential. Its verified
tool surface includes Aula reads, calendar and task tools, Home Assistant status
and bounded proposals; Home Assistant execution still uses its separate review
path. n8n remains the workflow engine; Hermes has no direct n8n administrator
grant. Those private integrations stay with the owner runtime.

The 2026-11-10 audit found `context7` in the server MCP list. The Marketplace
showed GitHub and Context7 among connected apps. Per-agent grants and the exact
effective scope of these connections were not verified; treat server-level
connections as potentially shared until OpenBot demonstrates otherwise. Adding
the personal HomeCompute MCP there could expose it to Researcher. Keep private
service tools in the separate Hermes owner runtime until OpenBot supports and verifies
per-agent tool grants or a separate isolated server is qualified. The private
Hermes owner assistant and the embedded OpenBot Hermes agent have separate
data, tools and histories.

Route personal history, Aula, Calendar, Daythread follow-through, live Home
Assistant reads and reminders to
the private Hermes owner lane. Use Home Planner only with approved extracts or
public information. Atlas scopes work; Lead Engineer shapes technical plans;
Engineer handles one assigned implementation at a time. This includes
HomeCompute, Daythread and
ChessMate code only after the execution boundary is qualified. Researcher gets
public questions and cleared material only. Keep employer and commercial
project work in an approved alternative while OpenBot's noncommercial license
and access boundary do not fit those projects. Do not create an OpenBot agent
for every repository; use task-specific context and the owning repository's
guidance.

For independent product work, Atlas covers product coordination: intake, scope,
decisions, task routing and acceptance. **UX Designer** handles user needs,
information architecture, flows, interaction design, accessibility, usability
checks, and prototype critique. **UI / Visual Designer** turns an approved UX
direction into polished and implementation-ready interface styling. QA handles
independent acceptance review, edge cases and reproducible bug reports.
Researcher can provide public market and competitor research; keep private user
research in an approved isolated lane. The UX Designer entry retains the
existing Designer server ID. Use the active UI / Visual Designer profile whose
server ID is recorded in the roster. Both roles use the local Home AI route.
Keep their tasks to public or synthetic material until isolation is qualified.

OpenBot's Hermes provider runs its own Hermes CLI inside the
`homecompute-openbot` container. The CLI observed there is v0.22.7. Configure
that CLI with `hermes model` and select the custom OpenAI-compatible endpoint
`http://ai.home.arpa:18080/v1`, model `automation-moe`, and no API key. This
connects Hermes to Home AI without Nous Portal sign-in. The CLI's `/data/.hermes`
state is separate from the other Hermes/OpenShell sandbox; this connection does
not share that sandbox's memory, profiles, or sessions. Keep Home AI as the
default provider for new OpenBot agents; the Hermes provider is available for
future deliberate assignment.

## Access policy

The 2026-11-12 Brave UI readback initially found Builder and Researcher on
**Full access** with Computer Use and Local scripts on. Builder was renamed
**Engineer** with its existing server ID retained; it is now **Ask first**,
with Computer Use and Local scripts off. It now uses the Hermes provider at
Extra high. Researcher remains on GPT-6.1-Sol / High and is now **Ask first**,
with Computer Use and Local scripts off and profile instructions limiting it
to public or explicitly cleared information. Lead Engineer is on GPT-6-Luna /
High with **Workspace only** access, Computer Use and Local scripts off, and
public/cleared-only instructions. OpenBot's Workspace only description still
allows reads and network access, so effective isolation is not established by
that setting. Do not send private material to Researcher or Lead Engineer. A
cloud model receives prompts and files sent to its agent.

Atlas, Home Planner, Designer, and QA were also assigned the OpenBot Hermes
provider with local `automation-moe` / Extra high. The Hermes provider uses the
configured local Home AI endpoint. Researcher and Lead Engineer remain the two
cloud model assignments.

The 2026-11-10 database/UI audit found broad access on the original five
agents. In a subsequent UI reconciliation, all seven agents were set to
**Ask first**, with Computer Use and Local scripts disabled. The profile pages
show no configured routines. `Ask first` requires approval before OpenBot tool
use, but still grants full computer access from the workspace and shared
folder; the profiles also show **All files**. It is an approval mode, not a
filesystem isolation boundary.

If an agent uses the OpenCode provider on the Linux server, OpenBot's documented
Workspace only enforcement is not supported there; its provider-specific
access control fails closed on hosts without confinement support. A role prompt
or separate workspace folder does not enforce isolation. See the [upstream
access-mode limitation](https://github.com/nightly-labs/openbot/issues/715).

## Current live evidence

On 2026-11-20, the signed-in client confirmed the **Mads home-core** display
name, the original Hermes profile with agent-scoped memories, and both channel
leads, memberships and isolated memory settings. A fresh Hermes thread recalled
language, currency and answer preferences using the local `automation-moe`
route. Hermes showed an ask-first backup on Home AI (local) and retained its
existing Full access and All files settings. Use the separate owner runtime for
sensitive records.

On 2026-11-12, Brave showed OpenBot connected to `home-core`. Researcher uses
ChatGPT / `GPT-6.1-Sol` / High, and Lead Engineer uses ChatGPT / `GPT-6-Luna` /
High. Atlas, Engineer, Home Planner, Designer, QA, and Hermes (OpenBot Pilot)
use the Hermes provider with custom `automation-moe` at Extra high. These are
UI assignments, not independent request-log evidence. A synthetic Engineer
prompt returned correctly through the Extra high local route.

The following assignment table is a historical 2026-11-10 snapshot, not the
current target roster:

The live roster includes **UX Designer** on the preserved Designer ID and
**UI / Visual Designer** on its own ID.

On 2026-11-10, the guest status command reported `home-core` online on OpenBot
**0.66.0**. The first database audit found five agents; Designer and QA were
subsequently added in the UI, bringing the roster to seven. A
read-only query of `openbot.db` selected only agent IDs, names, provider/model,
reasoning effort, access, Computer Use and automation flags; it did not read
chat, memory, attachment, prompt, credential or file contents. Stable IDs for all seven existing agents are recorded in
`config/openbot-agent-roster.json`; no duplicate agents were created.

The UI labels are **Atlas (Team Coordinator)** with the title
**Team Coordinator · Start here**, and **Hermes (OpenBot Pilot)** with the title
**OpenBot Hermes Pilot**. The existing chats and histories remain under those
agents. Each roster agent has a distinct Plush avatar shape and color.

| Agent | Primary model | Backup models | Effort | Access | Computer Use / Local scripts |
| --- | --- | --- | --- | --- | --- |
| Atlas | Home AI (local) / `automation-moe` | None | Medium | Ask first | Off / off |
| Builder | Home AI (local) / `automation-moe` | None | Medium | Ask first | Off / off |
| Home Planner | Home AI (local) / `automation-moe` | None | Medium | Ask first | Off / off |
| Researcher | ChatGPT / `GPT-6.1-Sol` | Home AI (local) / `automation-moe`, ask first | High | Ask first | Off / off |
| Hermes (existing pilot) | Home AI (local) / `automation-moe` | None | xhigh | Ask first | Off / off |
| Designer | Home AI (local) / `automation-moe` | None | Medium | Ask first | Off / off |
| QA | Home AI (local) / `automation-moe` | None | Medium | Ask first | Off / off |

The Researcher model was reconciled to the manifest's available
**GPT-6.1-Sol / High** choice. Its only backup is the local `automation-moe`
route. OpenBot asks before switching when the limit is reached before the
response starts, but may continue an in-progress turn on the first backup after
a provider error. Local-first agents have no cross-provider backup, so an
outage cannot silently send their task material to a cloud provider. The Hermes
pilot stays separate from the private Hermes owner assistant.

All seven stable OpenBot IDs are recorded in
`config/openbot-agent-roster.json`. The role-specific instruction skills are written in
`config/openbot-agent-skills/`, but the live profiles still show zero assigned
skills. The OpenBot Skills panel's Create skill action only prefills a chat prompt;
no supported file import or declarative skill installer was verified. Keep the
tracked skill files as the source of truth and reconcile their exact contents and
assignments through a supported OpenBot workflow before calling them installed.
The embedded Hermes pilot has no extra role skill. Do not install unreviewed
Marketplace skills: the 2026-11-10 UI showed no skills in its **Verified** filter.
Server-level skill learning is now set to **Ask first** to prevent silent skill
revisions.

The target shared OpenBot MCP list uses LiteLLM's `all-harness-mcps` group. It
includes the full configured catalog, including n8n workflow administration,
the owner capability relay and bounded Android UI actions. All OpenBot agents
can discover the shared connection. Apply the documented key provisioning,
role-scoped bearer headers and OpenBot settings after deploying the reviewed
source before treating these tools as live. No agent or channel routines were
found.
Server-level connected apps include GitHub and Context7; per-agent access and
effective tool reach remain unverified. All
seven profiles were reconciled to **Ask first**, with Computer Use and Local
scripts off. They still show **All files**: Ask first requires approval before
OpenBot tool use but is not filesystem confinement. The four regular agents
previously showed automation enabled even though no routines were configured;
that flag was not reconciled in this pass. Workspace enforcement, memberships,
provider account scope and runtime isolation remain unverified.

Infrastructure maintenance is deliberately separate from that shared team
server. The source adds a `home-core-operator` OpenBot instance with isolated
data and network policy, a maintenance-only relay principal, and a LiteLLM key
that cannot access the general catalog. Its one operator agent uses
`config/openbot-agent-skills/infrastructure-operator.md`. Do not add the
maintenance MCP connection or either credential to `home-core`; the team
server's shared MCP connections would make them available to every team agent.
This is source-defined desired state until the isolated server, credentials,
and denial checks are applied and verified through their documented lifecycle.

The current source pins the 0.66.0 Linux/amd64 image. The guest remains healthy
and the service status is read-only. The scheduled NAS backup timer was active;
its last completed archive receipt was 2026-11-09 22:26 UTC, within the
platform's 36-hour readiness window. A later attempt at 2026-11-10 09:43 CET
deferred with exit 75. This is current backup evidence, but recheck it before
any provider sign-in, workspace creation or image change. Do not treat a code
revision or image digest as proof that OpenBot histories and credentials are
backed up.

OpenBot runs in the `agents` VM; its container resolves `ai.home.arpa` to
`10.77.20.1`. The original `https://ai.home.arpa:8443/v1` endpoint failed with
`ECONNREFUSED` because that port does not listen at the resolved address. A
local Home AI endpoint at `http://ai.home.arpa:18080/v1` was added without an
API key. From the OpenBot container, this endpoint returned the model list and
a real `automation-moe` completion. The two misconfigured custom endpoints were
removed; **Home AI (local)** is now the only custom endpoint, and the OpenBot
default provider remains **Custom provider**.

The app's Hermes CLI is already installed in that container at version
v0.22.7. Its current configuration was `provider=auto`,
`model=anthropic/claude-opus-4.6`, `base_url=https://openrouter.ai/api/v1`.
Those values describe OpenBot's private Hermes CLI configuration, not the
separate Hermes/OpenShell sandbox. The supported local setup is to choose the
custom endpoint through `hermes model` in the OpenBot container, using the
values in `config/openbot-agent-roster.json`. The CLI reported the endpoint
reachable, found ten model ids, selected `automation-moe`, and detected a
262144-token context window. Reasoning is set to `xhigh` because the backend
rejects `high`.

The OpenBot provider page now reports Hermes **Connected** and exposes
`custom:automation-moe` in the model picker. No current agent uses the Hermes
provider, and the default for new agents remains **Custom provider** / Home AI.
To reconcile it from a released HomeCompute checkout in the agents VM, run
`python3 scripts/configure-openbot-hermes.py`. The script updates only the
OpenBot container's Hermes CLI settings and refuses to rewrite unrelated
custom providers when their configuration contains credentials.

The earlier 2026-11-09 model smoke checks remain evidence for the then-tested
agents and routes, not for the current Researcher binding or isolation. The
OpenBot app's browser client was not authenticated during the initial audit, so
that audit made no UI changes. The signed-in UI reconciliation preserved all seven agent histories and IDs.
The Researcher model, ordered local backup, profile permissions, Atlas/Hermes
labels, distinct avatars and server skill-learning policy were verified in the
UI. Role skill text remains source-only until it can be installed and assigned
through a supported OpenBot workflow.
