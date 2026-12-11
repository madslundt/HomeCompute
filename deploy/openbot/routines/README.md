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
