# Paseo on Home Core

Paseo hosts the private development workspace. Open **Paseo** in Homepage or
visit [paseo.home.arpa](https://paseo.home.arpa/) on the approved LAN or over
Tailscale split DNS. Trust the [HomeCompute Caddy CA](../homepage/README.md).
Native clients can add the same HTTPS address. The private
[Tailscale Serve address](https://home-core.tail479ad.ts.net:18797/) also works
for clients without the HomeCompute CA.
The daemon also requires a password. Retrieve it through an authenticated
private SSH session from the root-owned
`/var/lib/homecompute/paseo/runtime.env` file.

The daemon uses an unprivileged container with its own state and checkouts,
a read-only root filesystem, no Docker socket or host checkout, and no
production credentials. Its published port is on loopback. Caddy reaches the
daemon over a dedicated internal bridge and admits only the approved LANs and
tailnet sources. Tailscale Serve uses the loopback port and the Paseo relay is
disabled. The two sidecars hold separate
LiteLLM and GitHub credentials. The routing and privacy policy for each model
is described in [managed agent routing](../control-plane/agent-routing.md).

## Private DNS

Apply [paseo-dns.json](../../config/paseo-dns.json) in UniFi Network's DNS
policy table. If the retired T3 record still points to the Home Core LAN
address, replace it with the declared Paseo record. Tailscale forwards
`home.arpa` queries to the same UniFi resolver over the existing subnet
route. Verify the new A record and the old hostname's absence through both
the UniFi resolver and Tailscale DNS. Then check HTTPS and sign-in through
`https://paseo.home.arpa/`.

### Trusted Wi-Fi route

The [UniFi DHCP declaration](../../config/paseo-unifi-dhcp.json) gives clients
on the trusted Default network a host route to the Paseo gateway. macOS can
retain the broader Tailscale subnet route when a client key expires. The
DHCP host route gives home Wi-Fi clients a more specific route through the
local gateway. Clients away from home continue to use Tailscale split DNS
and the advertised subnet route.

In UniFi Network, open **Settings → Networks → Default** and verify VLAN 1,
`192.168.10.0/24`, DHCP server mode, and gateway `192.168.10.1`. Record the
advanced mode and any existing custom DHCP options. Select **Manual** to
edit the custom options, keeping the existing DHCP settings. Add the declared
option as **Hex Array**, enable **Value**, and enter the declared payload.
Preserve any existing
option 121 routes and confirm their compatibility before editing that option.
Include the existing default route in the payload because RFC 3442 clients use
option 121 in place of the separate Router option. [RFC 3442](https://www.rfc-editor.org/rfc/rfc3442)
· [UniFi DHCP documentation](https://help.ui.com/hc/en-us/articles/360012097513-UniFi-DHCP-Server)

Renew the lease on a trusted macOS client. Verify `ipconfig getpacket en0`
contains the classless routes, `route -n get 192.168.30.122` uses the Wi-Fi
interface and gateway, and `route -n get default` still uses the local gateway
with Tailscale disconnected. Verify HTTPS and Paseo sign-in at the same
hostname. From a signed-in Tailscale client outside the trusted Wi-Fi VLAN,
verify DNS, the subnet route, and HTTPS and sign-in on the same hostname.
To roll back, remove this custom option from Default, restore the previous
advanced mode, and renew the test client's DHCP lease. If an existing option
was edited, restore its prior value instead.

## Models and voice

Codex lists the live LiteLLM text aliases over Responses. OpenCode uses
Chat Completions for the compatible aliases. The embeddings and video routes
remain available to tools through the private inference relay. Paseo's model
picker lists text generation models. Use the cloud-backed aliases only for
projects and task data approved for the corresponding provider. Select
`local-only` to keep inference on HomeCompute.

Dictation and voice mode use LiteLLM `stt-danish` for multilingual
transcription. Voice playback uses `omnivoice` with `danish-default`.
`english-default` is available for an English voice. Paseo receives mono 24 kHz
PCM from the inference relay, which requests WAV from LiteLLM and converts it
for playback. Change voice selections in [settings.json](settings.json) and
apply the workload release to persist those choices.

## Team and projects

The project list provisions HomeCompute, House-battery, ChessMate, and
Daythread from their public GitHub remotes. Each project's Product Owner,
Developer, Hermes Code Review, Designer, and QA are saved under
**Settings → Host → Agents → Agent profiles**. The defaults use local models.
Use the [HomeCompute team skill](skills/homecompute-team/SKILL.md) to coordinate
an implementation and independent review. Agents are created on demand.

Run `paseo-github-backlog` from a registered repository to see its open GitHub
Projects items, statuses, and priorities. Existing board membership stays
on GitHub. The sidecar refreshes snapshots every 15 minutes. If explicitly
requested, an agent can use `paseo-github-backlog add BOARD NUMBER` and
`paseo-github-backlog set BOARD NUMBER Status|Priority "Option name"`.
The scope is the owner's open boards, the declared public repositories, and
existing field options.

The first deployment can migrate the existing dedicated Projects token. To
rotate it, use this command on Home Core from a private terminal and enter a
classic token with only the `project` scope. Use `read:project` and omit
`--write` for read-only access.

```sh
sudo python3 /srv/homecompute/releases/FULL_SHA/deploy/paseo/github-projects.py provision --write
```

## Browser and Better Paseo

The managed image provides Vercel Agent Browser with Debian Chromium. In a
Paseo workspace terminal, or from a shell-capable agent with its usual
permissions, run:

```sh
agent-browser --session workspace-test open https://example.com
agent-browser --session workspace-test get title
agent-browser --session workspace-test snapshot
agent-browser --session workspace-test close
```

Chromium runs headless with its sandbox. Use a distinct session for each
concurrent task and close it when finished. To update the browser, review the
Agent Browser artifact checksum and Debian snapshot and Chromium version in
[Dockerfile](Dockerfile), then run the release smoke test. Paseo's generated
seccomp profile adds the namespace operations Chromium uses to the existing
Codex profile. The release probes both sandboxes before replacing the container.

Better Paseo is loaded from the image checkout of the reviewed marketplace
revision. Its Tasks board and timeline are available to connected clients.
[The title settings](better-paseo-title-settings.json) disable automatic title
generation on the first turn and are managed through the release.

## Headless Blender

Blender is on the command path in Paseo's workspace image. Open a workspace
and choose OpenCode with `local-only` for private inference. Ask the agent
to write a `bpy` script in the workspace, run Blender, and keep the `.blend`,
exports and preview images there. Use two threads and a small CPU render
when iterating on the shared host.

```sh
blender --background --factory-startup --disable-autoexec --offline-mode \
  --threads 2 --python-exit-code 1 --python ./scene.py
```

To verify a release, run the disposable
[Blender smoke script](../../tests/blender-headless-smoke.py) in a test
workspace. Replace `./scene.py` with that script and append `-- "$PWD"`
to save the scene, GLB and 64×64 preview into the test workspace.

## Deploy or upgrade

Use the clean release checkout at `/srv/homecompute/releases/FULL_SHA` from a
reviewed commit published on `origin/master`. Back up `/srv/state/paseo` before
upgrading. It contains repositories, sessions, and provider state. Store its
backup in a private encrypted location. The private runtime files at
`/var/lib/homecompute/paseo` contain the password, gateway key, and Projects
credential. Restore them from a protected backup or reprovision credentials.

```sh
sudo bash /srv/homecompute/releases/FULL_SHA/scripts/deploy-paseo.sh FULL_SHA
```

The installer verifies the LiteLLM scope, builds the pinned application image,
reconciles the Caddy route and Homepage card, starts the daemon, registers
projects, and applies private Tailscale Serve. If unrelated gateway or Homepage
source has changed since the runtime's active release, use the
[normal Home Core release](../../docs/homecompute-operations.md#deploy-one-host)
before applying Paseo. Rerun the installer when the LiteLLM catalog changes.

Use the `apply-runtime` action for Paseo image or settings changes when the
private route is already configured. It applies the Paseo Compose project
without reconciling Caddy, Homepage, or Tailscale Serve. Verify the signed-in
client through the existing private route after the rollout.

```sh
sudo bash /srv/homecompute/releases/FULL_SHA/scripts/deploy-paseo.sh FULL_SHA apply-runtime
```

Before retiring T3 Code, verify the password-gated browser session, the models
and agent profiles, and one synthetic text and speech round trip. Confirm a
fresh Projects snapshot from each checkout. Then run:

```sh
sudo bash /srv/homecompute/releases/FULL_SHA/scripts/deploy-paseo.sh FULL_SHA retire
```

Retirement removes the T3 Compose containers, networks, and tagged images.
The previous workspaces and session data move to the root-only
`/srv/state/.retired/t3code` archive. Remove the old `t3code.home.arpa` A record
in UniFi after confirming it still points to Home Core. The archive remains
available for recovery and contains sensitive history.

## Rollback

Disable only Paseo's Serve port with
`sudo tailscale serve --https=18797 off`. Stop the Paseo Compose project using
the selected release's `deploy/paseo/compose.yaml`, with `PASEO_RELEASE` set to
its full SHA. Preserve the current state before restoring a prior backup.
Use the normal Home Core lifecycle for the previous Caddy and Homepage release.
To restore the retired service, restore its private state and Projects token
from the migration archive and Paseo credential store, then follow the previous
release's workload runbook. A GitHub board change persists independently of
either application.
