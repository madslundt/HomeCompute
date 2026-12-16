# Automations

Repository-owned automation templates and selected live workflow exports live
here. Check each automation's README for whether the exported workflow is
currently active in a production n8n instance.

| Automation | Purpose |
| --- | --- |
| [HomeCompute AI automation manager](ai-automation-manager/README.md) | Parallel, disabled-by-default self-hosted replacement candidate for the Notion AI automation database and workflow; local site, independent data store, Home Assistant delivery and hourly cadence |
| [Battery and HomeCompute systems review](battery-and-system-review/README.md) | Active workflow sends a weekly battery review and Sunday audit of Home Assistant, available host telemetry, automation availability, updates, and current primary-source ideas |
| [Aula local-only qualification](aula-local/README.md) | Replay captured Aula inputs and shadow the read-only Aula workflow against the fixed local `automation-moe` alias before an operator-owned cutover |
| [Weekly HomeCompute software update review](update-check/README.md) | Watch model/runtime/NixOS sources and pinned production MCP commits; pair with GitHub Dependabot pull requests for repository-managed images and packages |
| [Weekly family holiday bargains](travel/n8n-workflow.ts) | Monday 09:00 Copenhagen search for family packages with checked totals, optional all-inclusive prices and sunny 25°C weather; forecasts or labelled five-year seasonal averages qualify offers before delivery to Mattermost Travel |
| [Isolated model benchmark](model-benchmark/README.md) | Replay cases through different OpenRouter models using real read-only Aula MCP and public Tavily search, without schedules, notifications, or production writes |
| [Read-only personal and work mail bridges](../scripts/openclaw_mail_workflow.py) | Separate prepared n8n routes for Mads's Outlook, Kristina's Outlook, and approved work Gmail. OAuth setup and isolated principal runtimes are required before publication; no mailbox has been read by these staged routes. |
| [Synthetic investigation scaffold](agent-investigation/n8n-workflow.json) | Inactive manual-only incident adapter; HTTP event node is disabled and uses a deliberately invalid endpoint until private ingress and dedicated hook authentication are approved |
| [Android notifications](android-notifications/README.md) | Inactive source template for authenticated, package-filtered Mobilerun Portal notifications; the guarded home-core installer publishes it without invoking an LLM or sending messages |

Scheduled embedding integrations are maintained as sanitized patch builders in
`scripts/workflow_{calendar_semantic,school_embeddings,research_embeddings,battery_embeddings}.py`
and `automations/semantic-shopping/nodes.mjs`, with runtime snippets under
`automations/semantic-*`. They cover shopping categories and offer relevance,
confirmed inventory categories, calendar duplicate review, Aula source archiving,
same-page Notion research, HN comment selection and coverage, and battery/system
review history. Existing exact action checks and delivery paths remain in charge;
retrieval failures restore the original context. Category examples remain advisory
until thresholds have been calibrated on real household labels.

On home-core, run `sudo python3 scripts/setup-workflow-retrieval.py --source "$PWD"`
from the repository to install the service, narrow firewall rules and gateway
route. The installer preserves seven independent profile tokens, imports and
checks encrypted n8n credentials, and retains an owner-only credential receipt
under `/var/lib/homecompute-openclaw/config`. Use the actual credential references
when generating atomic patches from fresh workflow details; validate the entire
SDK graph before saving and publishing. No live exports or credentials belong in
the repository. `sudo python3 scripts/verify-workflow-retrieval.py` checks verified
HTTPS, profile isolation and ephemeral synthetic embeddings without executing any
workflow. Existing archives use a bounded 30-day working retention; school feeds
the existing owner school archive. Run the installed `semantic-index.py` as
`homecompute-openclaw` to inspect source IDs or delete a source and block replay;
workflow archive names start with `workflow-`, while school uses `school`.

## Notification presentation

Mattermost notifications lead with a short, factual plain-text summary for the
mobile push preview, followed by readable headings, short paragraphs and labeled
lists. Preserve source links, missing-evidence qualifications and explicit action
or approval requirements. Presentation changes must not alter selection,
recipients, authorization, schedules or delivery receipts.

News and weekly-review presentation is owned by
`automations/semantic-research/news-mattermost.js`,
`automations/battery-and-system-review/mattermost-report.js`, and the local
`scripts/workflow_notification_presentation.py` patch builder. It wraps existing
validated report formatters, preserving their original Telegram fields and live
workflow graph. Travel and tomorrow preparation retain their existing canonical
sources and generated JSON/TypeScript. Sanitized current runtime snapshots are
maintained in the companion HA-automations `n8n/` directory. Live workflow
inspection, updates and publication use n8n MCP; these builders are local source
tools, not an alternate instance transport.

Direct service messages use `scripts/openclaw_access_notifications.py`,
`scripts/openclaw_machine_notifications.py`, `scripts/openclaw_notifications.py`
and `scripts/openclaw-household-task-reminders.py`. Their presentation follows the
same summary-first pattern while retaining private-page-only approval, sign-in,
separate purchase/payment approval and operator-action caveats. These modules
use the [guarded presentation refresh](../docs/notification-presentation-refresh.md)
from a reviewed pushed release. Its default plan and hash-bound apply target only
these four modules, preserving unrelated bundle drift and service/timer states.
An n8n publication or normal release marker alone does not install them.

Public-input workflows can enroll a dedicated `agent-automation` model key
through the [managed routing runbook](../deploy/control-plane/agent-routing.md#enroll-a-consumer).
The Hacker News digest has a separate `hetzner-fallback` credential for its public
stories and comments. Keep that workflow outside the Spark-only readiness queue so
LiteLLM can use the fallback when Spark is unavailable. The companion HA-automations
repository owns the workflow graph. Opted-in household workflows can use the
dedicated n8n Hetzner route as a secondary model after their primary fails. Keep
the approval attached to the workflow and preserve deterministic write checks.
