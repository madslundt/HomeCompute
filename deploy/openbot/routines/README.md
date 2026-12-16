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

The owner server's Hermes routine uses Local scripts and the signed-in Outlook
browser. It checks at 18:00 Copenhagen time on the 16th through 20th. The
workspace helper checks a monthly receipt before any mailbox work. It calls
the two [private gateway tools](../../control-plane/README.md) over HTTPS.
PDF bytes stay out of chat. A successful import or confirmed duplicate creates
a receipt and deletes the working file. Failed uploads retain the staged file
for the next attempt. Check the owner chat on failure, especially for browser
sign-in or a rejected statement. Review and remove a rejected staged PDF before
attempting a replacement. No OS scheduler is required.

After the scoped gateway rollout and owner grant, use a clean published checkout.
Run `python3 scripts/setup-openbot-fjord.py --provision-key --paused` once.
This creates a dedicated virtual key with only the import group and stores it in
the owner container's private persistent configuration. The server shares a Unix
identity, so only trusted agents should run there. Omit `--provision-key` for
subsequent updates. The installer reconciles only the named routine via the
authenticated Local scripts interface, verifies discovery and reads back the
saved instruction and schedule.

On an eligible date run `python3 scripts/setup-openbot-fjord.py --test-at HH:MM`
with an upcoming local time. Verify the browser download, preview and import,
PDF removal and monthly receipt. Schedule another test to confirm the quiet
skip, then run `python3 scripts/setup-openbot-fjord.py` to restore the normal
time. Only then retire any prior timer. To roll back, run with `--paused`,
restore the prior timer if required, and revoke the dedicated
`openbot-fjord-routine` key when no longer used.
