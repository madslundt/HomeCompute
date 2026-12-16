# Personal interest and learning routines

The [routine declarations](routines.json) record the owner server's intended
schedule and agent bindings. The instruction files are the exact text to apply.
Apply through the signed-in OpenBot client from a reviewed published revision.
The routines use OpenBot's existing scheduler, model connections and agent
chats. Family labels help the owner choose whom to invite on an outing. All
results go to the owner.

1. Select the owner's OpenBot server. Confirm the named agents, existing
   bindings and expected local time zone. The interest watch uses local
   inference. Daily Learning uses Researcher's existing subscription model
   with public material.
2. On each agent, open **Agent settings → Routines**. If the named routine
   exists, edit it in place. Otherwise create it once. Apply the daily time,
   instruction file, and skip policies from the declaration. Leave **Run in
   a separate thread** off and external result destinations empty. Save and
   reopen the routine to compare the saved fields. Confirm its next occurrence
   in **Schedule**.
3. Use **Test run** for a sample. Check that the output lands in the intended
   agent chat, includes direct primary-source links, and respects the routine's
   structure. A test run shows a response even if the watch found no match.
   Verify suppression of no-match notifications on a normal scheduled run.
   Check for one expected phone notification and that tapping it opens the
   correct conversation when the owner's phone is available.
4. Pause the named routine to stop future runs. When editing an existing
   routine, preserve its prior settings privately so the change can be reverted.

Use ordinary, owner-approved interests in agent-scoped memory as
**Interest watch preferences**. Include the audience, broad public search area,
optional age bands, interests, and exclusions. Update these preferences in
conversation as interests change. Keep private household data and precise
locations within their existing owner-approved systems. The defaults use
public search categories and require no private calendar, school, or partner
account access.

Reply to any Daily Learning note to ask for its deeper explanation, examples,
counterarguments, or a different topic. For a sustained preference, ask
Researcher to remember that topic preference in the agent's own memory.

See [OpenBot recovery](../README.md#operations-and-recovery) for the application
data lifecycle and [quiet routine runs](https://github.com/nightly-labs/openbot/blob/v0.82.0/docs/architecture/agents.md#quiet-routine-runs)
for the notification behavior.

## Monthly Bank Norwegian invoice

The owner server's native Hermes routine runs at 18:00 Europe/Copenhagen on
days 16–20. It runs the tracked `fjord.py` helper as `./fjord/invoice.py sync`.
A locked monthly receipt skips all remote work after success. Missing mail
retries quietly until the 20th, when Hermes reports failure. A rejected
statement or failed request leaves no receipt and requires review. Only an
import or confirmed duplicate creates the receipt. No OS scheduler is used.

Deploy the [private invoice service](../../outlook-mcp/README.md#bank-norwegian-transfer)
first. From a clean published checkout with Git history, run these commands
during the scheduled date window for a month already imported.

```bash
python3 scripts/setup-openbot-fjord.py qualify
python3 scripts/setup-openbot-fjord.py apply
```

The installer checks the existing browser routine, reads the dedicated
credentials over SSH and installs them privately in the owner container at
`~/.config/fjord/invoice.key`. Keep that container restricted to trusted agents
because they share a Unix identity. Qualification checks tool discovery and
denial without the relay credential. It uses a temporary receipt directory,
requires a duplicate-only preview before import and verifies a repeat skips.
Apply repeats qualification before updating the existing Local scripts
instruction in place. The original browser helper, its key, the live receipts
and the native schedule remain in place. Never remove a live receipt to test.

Run `python3 scripts/setup-openbot-fjord.py rollback` to restore the browser
instruction from `1a920de8588cb48730db87c27b23c8463a01d560`. That revision
also contains the original installer for rebuilding the browser prerequisite.
Review browser sign-in before relying on the fallback.
