# HomeCompute operations

The workstation CLI is `scripts/homecompute` (Python 3 standard library only).
Run it from any directory in this checkout. It uses the normal OpenSSH client
and SSH aliases `home-core` and `home-spark`; configure those hosts and pinned
host keys in `~/.ssh/config` and `~/.ssh/known_hosts` first. It enforces
`StrictHostKeyChecking=yes` and bounds connection timeouts. Read-only status uses
SSH batch mode. Deployment uses non-interactive `sudo -n` when available; when
sudo requires a password, run deployment from a terminal and enter it at the
remote sudo prompt. HomeCompute never passes a sudo password as an argument or
stores it. Status runs as the SSH user, so Docker inventory is reported as
unknown when that account cannot query Docker directly or through passwordless
sudo.

## Everyday operation

The [certificate maintenance runbook](../deploy/certificate-maintenance/README.md)
covers the hourly OpenBot HTTPS check and the nightly encrypted Caddy CA
snapshot on the NAS.

Add this checkout's `scripts` directory to your shell path once if you want the
short command name:

```bash
export PATH="/path/to/HomeCompute/scripts:$PATH"
homecompute status
```

```bash
./scripts/homecompute status
./scripts/homecompute updates
./scripts/homecompute models
./scripts/homecompute services
./scripts/homecompute doctor
./scripts/homecompute drift
```

`status --json` emits schema version 1 with `desired_revision`, observed host
snapshots, and an `unverified` map. The default desired revision is the exact
commit currently at `origin/master`. This is a read-only lookup; it does not
fetch or change the checkout. Deployments always use a full SHA. Use
`--revision SHA` to choose a reviewed historical revision or
`--from origin/master` to make the desired source explicit.

The remote snapshot reports the deployed revision file, release pointer, OS,
failed systemd units, Docker containers that actually exist, tool presence and
access, GPU visibility, the existing model update monitor report, and (on
Spark) vendor package candidates from the host's current apt metadata. A
container row is observed state; it is not inferred from Compose declarations.
Known model records come from `model-catalog.json` plus the hardware planning
roster, but the current inventory labels their live state `unknown`: there is
not yet a safe authenticated runtime query that joins live model processes to
catalog identities. `doctor` also cannot verify private artifact contents or
authenticated cross-host routes from the workstation.

Containers inside the agents VM are separate from Home Core's Docker inventory.
For the OpenBot server, use `./scripts/setup-openbot-guest.sh status` and its
[workload runbook](../deploy/openbot/README.md).

## Scheduled updates

`homecompute-host-update.timer` runs at 05:55 Copenhagen time on each compute
host. The host runner checks packages and inventories Docker containers, then
applies eligible routine updates through the exact-plan maintenance controller.
The report lists held updates, failed attempts and gaps in coverage. Check both
the active schedule and the latest report on each host:

```bash
systemctl list-timers --all homecompute-host-update.timer
python3 -m json.tool /var/lib/homecompute-host-maintenance-public/report.json
```

Use the report's `generated_at` and per-component results to verify each run.
A successful systemd result means the job finished writing its report. The
report may still contain package or image failures. Home Core's NixOS candidate
uses the deployed release's committed files and a private cache under
`/var/lib/homecompute-host-maintenance/nixos/cache`. The system Nix daemon
creates sandboxed build namespaces outside the maintenance unit. For a
preparation failure, inspect the latest private `*.build.log` under
`/var/lib/homecompute-host-maintenance/nixos/`. The updater checks n8n's
`stable` and LiteLLM's `main-stable` registry channels before accepting a
numbered image candidate. Major updates and uncertain attempts stay held for
review. Spark's DGX OS, kernel, firmware, drivers and
NVIDIA runtime use the vendor-supported maintenance procedure. Spark can
prepare up to 256 packages in an exact local transaction. Routine updates
require a fresh signed index and a solver result that matches the selected
versions and has no additional effects. APT may list unused packages in its
simulation. The runner continues to reject transactions that remove packages.
The Spark unit uses the system manager’s default root identity. On Spark’s
systemd 255, an explicit
`User=root` combined with the unit’s seccomp settings drops `CAP_SETUID`.
APT needs that capability to switch to `_apt` when fetching metadata.

Home Core also runs `homecompute-mcp-update.timer` for the Aula and Tilbudstrølden
MCP services. See the [maintenance runbook](openclaw-operations.md#architecture-and-choice)
for coverage and installation. Flake and Docker pin updates continue through
GitHub Actions and Dependabot PRs. The [OpenBot image workflow](../.github/workflows/update-openbot.yml)
checks for a stable release daily and prepares the guest pins for review. Apply
those pins using the [OpenBot guest lifecycle](../deploy/openbot/README.md#operations-and-recovery).
Reconcile applied image overrides into the
reviewed source using the [release reconciliation procedure](operations/release-override-reconciliation.md).
`homecompute updates` shows model-monitor findings and Spark's current APT
candidates. Use the per-host report above for scheduled maintenance outcomes.

### Home Core automatic maintenance

The daily metadata monitor reads the approved Nixpkgs branch from the deployed
`flake.lock` and the installed revision from `nixos-version --json`. A package
refresh can advance the active system before the next application deployment.
A missing revision or a release-channel mismatch yields an unknown result.

At 05:55 Copenhagen time the root timer builds a private lock-only refresh of
the **deployed** checkout. It compares the complete running and proposed Nix
closures. Matching counts of the named generated files in
`scripts/infrastructure_update_policy.py` may accompany real patch/minor
updates. This includes the NixOS help, HTML manual and configuration reference
manpage outputs. Changes to their counts still require review. Kernel modules
must agree with the single kernel version and stay on one major.minor line.
Unknown artifacts, package additions/removals, channel
changes, major upgrades, ambiguous versions, versionless changes outside the
list, and a diverged boot profile need review. The verified activation runs
through the system manager so that Home Manager can update homes. No reboot is
scheduled. A new kernel takes effect on the next attended boot.

The Docker inventory includes stopped containers, which stay stopped. Discovery,
tracking and the shared-mount check allow up to 128 containers, including
rollback copies. Outlook follows the Python 3.12 slim-bookworm registry line
for review. Daythread and the digest-only Grok connector require source review.
`config/docker-image-tracking.json` selects registry and source builds.
`scripts/core_image_policy.py` restricts unattended replacements to named,
source-owned Caddy, Homepage, Valkey and runtime sidecars. Keep the existing
digest, platform, variant, writable-data backup, shared mount and health checks.
For Immich and Open WebUI the publisher's stable release selects a numeric tag
and the registry proves its digest. Immich must also match the release channel.
The two Immich app images require coordinated rollout. For n8n and Mattermost, only stable
patches with a complete forward source comparison and no detected database
or migration changes qualify. The n8n state directory must match and active
executions defer replacement. PostgreSQL, LiteLLM, Paperclip and other
unqualified migration-capable apps stay held,
including within a major version. Use the workload's staged backup and
migration procedure before authorizing a fresh exact plan. Unknown builds,
private profiles, Pi and custom Dockerfiles remain source review items.
Dependabot proposes base changes for repository builds. A pull request does
not authorize a new application build on the host.

For the December 21 refresh, test n8n 3.6.8 and Open WebUI 0.14.3 against
isolated SQLite restores with networking disabled. Keep workflows unpublished
in the test copy. Check readiness, database integrity and retained records.
Open WebUI migrates user archive state and pinned notes. Verify active users
and note pins after migration. Keep the complete pre-upgrade data directory
with the prior image for recovery. A code rollback alone cannot restore the
old schema. Before the Mattermost 12.2.1 patch, verify a PostgreSQL dump and
retain the controller's writable mount backups. Afterward reconcile its
runtime pin through the [override procedure](operations/release-override-reconciliation.md)
and verify authenticated API access. Keep the Immich server and ML images
together on 3.4.2 pending a separate major migration review.

At 08:20 Copenhagen time each day the separate MCP builder checks Aula and
Tilbudstrølden, after the host runner's two-hour window. Both timers are
persistent and can catch up after downtime. The MCP builder retains the
original `weekly.lock` and `weekly-attempts.json` across schedule changes.
If GitHub reports an exhausted hourly quota during release discovery, the job
waits once for the indicated reset (at most one hour plus five seconds) and
checks again before registering a plan. The retry never replays an execution.
It checks both production env inputs, applies pinned patches, tests and audits
the build, then verifies discovery from n8n after replacement. A migration
signal, incomplete upstream comparison or major release requires approval.
A failed or uncertain execution requires operator reconciliation before retry.
See [controller operations](openclaw-operations.md#architecture-and-choice).

Home Core sends one summary per report day to the existing owner-only Home
Assistant Inbox. It resolves the configured owner through the local recipient
directory using the existing SOPS Inbox secret. No new credential is needed.
A missing or ambiguous recipient and a missing delivery receipt fail visibly.
The summary includes the most recent MCP result up to 36 hours old. Read the
actual report when a unit fails, since a delivery failure can follow a
successful update.

Use a clean published release under `/srv/homecompute/releases/FULL_SHA` to
upgrade maintenance independently of application rollout. First compare the
installed bundles and timers, check for active operations and keep their backups.
Run each command as root in that release and review the returned hash before
repeating with the indicated install flag.

```sh
python3 scripts/setup-infrastructure-maintenance.py --source scripts
# repeat with --bundle-sha256 CONTROLLER_HASH
python3 scripts/setup-mcp-maintenance.py --source "$PWD"
# repeat with --bundle-sha256 MCP_HASH
python3 scripts/setup-host-maintenance.py --source "$PWD" --host home-core
# repeat with --bundle-sha256 HOST_HASH
python3 scripts/setup-maintenance-monitor.py --host home-core --source "$PWD" --dry-run
# replace --dry-run with --install --activate --expected-sha256 MONITOR_HASH
python3 -I /opt/homecompute/host-maintenance/setup-host-maintenance.py --preview-images
systemctl list-timers --all 'homecompute-*-update.timer'
```

The OpenClaw update feed also treats MCP results older than 36 hours as stale.
For a separate refresh of just its maintenance reader, compare the installed
`/opt/homecompute/openclaw-communication/scripts/maintenance_observations.py`
against the previous release. Use the reviewed previous file SHA-256 from Git.
From the clean published checkout run as root on home-core.

```sh
python3 scripts/setup-openclaw-core-communication.py --maintenance-reader PREVIOUS_FILE_SHA256 --source "$PWD"
```

This replaces the reader atomically and restarts the adapter only if active.
Keep the prior release. For rollback run the same installer with the current
file hash and the prior release as `--source`.

The preview makes registry queries without pulling or changing containers.
Running either update service can apply eligible releases. Verify both reports,
system/profile paths, client health, and Inbox delivery. For code rollback,
stop the timers, wait for running operations to finish and reinstall the prior
reviewed bundles, keeping operation records and backup data intact. Use the
monitor's `--rollback BACKUP --activate` with its install receipt. Review any
pending automatic pin before rollback. Never remove an active guard by hand.

### Collect verified pins on the operator Mac

Run the following from the clean published checkout, supplying the absolute path
to your main HomeCompute checkout. Only the operator Mac writes Git objects.

```sh
python3 scripts/core_update_pins.py --install /absolute/path/to/HomeCompute
python3 scripts/core_update_pins.py --collect /absolute/path/to/HomeCompute
git branch --list 'codex/home-core-pins-*'
```

The per-user LaunchAgent runs at login and hourly while online. It uses pinned
SSH host keys and the root-only export of successful routine plans. It creates a
local branch from origin/master with a temporary Git index and never touches the
workstation checkout, pushes or merges. Check `collector.log` and `collector.err`
under `~/Library/Application Support/HomeCompute/maintenance`. Review the diff,
validate, publish and merge the selected branch. A change to the maintained
lock, a nonmatching live image or an unverified receipt stops collection.
A full release checks the active Nix guard against the exact published lock and
archives it only after successful rollout. To deliberately supersede that lock,
review the recorded plan and reconcile it through the root controller first.
For Docker follow [guard retirement](operations/release-override-reconciliation.md).
For MCP verify the published Dockerfile commit, production tag and tracking
rule, then reconcile the verified plan through the root controller before
deployment. Reinstall the updated MCP bundle from the new release.

To stop collection use `launchctl bootout gui/$(id -u)/dk.homecompute.update-pins`.
Retain the prior plist and collector files before replacing the LaunchAgent.

## Deploy the latest pushed code

Run deployment from the operator workstation checkout after committing and
pushing the changes you want to release to `origin/master`. The CLI reads the
current full commit SHA from GitHub once, then uses that same immutable
revision for every selected host. It does not deploy uncommitted workstation
files.

```bash
git status --short --branch
git push origin master
./scripts/homecompute status
./scripts/homecompute deploy all
./scripts/homecompute status
./scripts/homecompute doctor
```

`deploy all` checks both hosts before changing either, then deploys
`home-spark` followed by `home-core`. Run it from a terminal: if remote sudo
requires a password, SSH displays the prompt and you enter it there. The CLI
does not accept or store the password. Review the final status output for the
deployed revisions and failed units; `doctor` reports host readiness, but the
CLI does not yet run an authenticated cross-host route smoke test.

To deploy only one node, use `./scripts/homecompute deploy home-core` or
`./scripts/homecompute deploy home-spark`. Each command still selects the
current `origin/master` revision. For a deliberate historical release, pass
its full lowercase 40-character SHA with `--revision`.

Do not use `git pull` on either production machine as the deployment step. The
CLI invokes each host's guarded release script with the selected SHA. Spark's
script also updates `/home/madslundt/HomeCompute` as its source checkout, then
deploys the pinned SHA into an immutable release directory.

## Deployment behavior

`all` stops after the first failed deployment. There is no automatic rollback
of application data or model artifacts, and no automatic cross-host route
smoke test; each host's existing deployment health checks must pass. Run
`doctor` and verify the actual client route after a rollout.

The operator still reviews and merges changes before deployment. GitHub
Actions only validates and proposes dependency updates; it has no SSH access
to the home network.

When an approved maintained image or Homepage configuration blocks a full
release, follow [release override reconciliation](operations/release-override-reconciliation.md).
Capture the running settings in source first, then use its hash-bound archival
lifecycle. Never discard an override marker to bypass a deployment guard.

## Deploy one host

```bash
./scripts/homecompute deploy home-core
./scripts/homecompute deploy home-spark
```

To deploy a historical revision, provide the complete 40-character SHA:

```bash
./scripts/homecompute deploy home-core --revision FULL_SHA
./scripts/homecompute deploy home-spark --revision FULL_SHA
```

PodWave can be deployed independently after its shared Caddy route and network
are provisioned:

```bash
./scripts/homecompute deploy-podwave --revision FULL_SHA
```

The isolated lifecycle records a PodWave-specific release pointer and revision
after an HTTPS check without credentials. Removing legacy login also recreates
the shared Caddy container after validating the scoped configuration change.
Use `status`, `services`, `doctor`, and `drift` to check the host-wide release.
See the [PodWave runbook](../deploy/podwave/README.md) for rollback details.

The tool sends the existing core release script to `home-core`. That script
keeps its immutable release checkout, lock, build-before-switch, Compose
validation, health checks, and deployed revision tracking.
If NixOS reports only `homecompute-nas-recovery-backup.service` as the deferred
exit-75 busy-writer retry, the wrapper continues only after confirming that the
active system generation matches the built release, the unit has no running
process, and systemd reports no failed units. The backup retry remains enabled.
Other NixOS switch failures still stop the deployment.

On Spark, `deploy-home-spark.sh` keeps small Git checkouts in
`/srv/homecompute/releases/<sha>`, with `/srv/homecompute/current` and
`previous` pointers and an atomic revision file. This location is suitable for
the code checkout because Spark already uses `/srv/gb10-ai` for HomeCompute
application storage; model artifacts stay there and are not copied into
releases. Before creating a release, the script requires a clean `master`
checkout at `/home/madslundt/HomeCompute`, fast-forwards that checkout from
GitHub, and makes the selected exact-SHA release from it. A dirty or diverged
source checkout is preserved and stops deployment. The script migrates older
trusted compute configuration schemas before validation, preserving configured
values. It validates the release against the host's configured compute tuple.
It does not call `apt upgrade` or update DGX OS, kernel, drivers, CUDA, firmware,
Docker, or NVIDIA Container Toolkit; those remain vendor-managed.

If `text-primary` is already running, the wrapper runs its install, readiness,
and model smoke path. The current roster intentionally keeps that baseline
stopped, so a normal Spark release will not start it as a side effect. In that
case the wrapper records the repository release after validation; it does not
claim the active automation-MoE, Gemma, speech, or adapter Compose projects have
been reconciled. Those remain on their dedicated guarded lifecycles and
qualification gates.
This preserves cold-swap behavior but means the Spark revision pointer tracks
the application checkout, not a single atomic revision for every independently
managed runtime project. Inspect `homecompute services` after deployment.

`diff` compares a host's deployed SHA with a selected revision using local Git
objects:

```bash
./scripts/homecompute diff home-core --revision FULL_SHA
./scripts/homecompute diff home-spark --revision FULL_SHA
```

## Rollback

Use the previous successful revision shown by status/revision files and run the
same guarded deployment command with that SHA:

```bash
./scripts/homecompute deploy home-core --revision PREVIOUS_FULL_SHA
./scripts/homecompute deploy home-spark --revision PREVIOUS_FULL_SHA
```

This revalidates and redeploys the historical code/configuration; it does not
restore database snapshots, model artifacts, or data migrations. Keep the
existing application-specific backup and migration procedures in force. For
home-core, the release script still retains `/srv/homecompute/previous` and
`/var/lib/homecompute/deployed-revision`. For Spark, it retains the previous
release pointer and exact SHA. Neither host garbage-collects old releases.

## Migrating from manual host-side deployment

1. Keep the checkout and SSH host aliases on the operator workstation.
2. Add and verify both host keys in `known_hosts`; do not disable host-key
   checking.
3. Confirm each account has sudo permission for deployment and Docker access
   for a complete service inventory. `home-core` already disables the wheel
   password requirement in its NixOS configuration. Spark can use an
   interactive terminal sudo prompt; configure its sudo policy through the
   supported host administration procedure if unattended deployments are
   needed.
4. Publish reviewed changes and wait for repository CI, then run
   `./scripts/homecompute status` and `./scripts/homecompute deploy all`.
5. Stop using `git pull` as a production deployment step. Existing host
   checkouts can remain for recovery until verified deployments use the new
   release paths.

`home-spark` needs one-time root-owned `/srv/homecompute` and
`/var/lib/homecompute` paths, created by its first deployment. Without Docker
access, status marks container inventory unknown; it does not block a
deployment. The CLI does not modify sshd, sudoers, Docker group membership, or
host-key policy.

## Current limitations

- Services output lists observed Docker containers when the SSH account has
  access; otherwise the inventory is unknown. It does not yet parse each
  host Compose file into a complete expected-versus-actual service matrix.
- `doctor` checks executable presence and Docker access. It does not yet prove
  package declaration for each tool; NixOS remains authoritative on home-core,
  while the guarded setup scripts validate Spark's vendor/runtime prerequisites
  at deployment time.
  Password-protected sudo is reported as an interactive deployment requirement,
  not a host health failure; deployment still requires sudo authentication.
- Model actual running/installed state stays `unknown` until a safe live model
  inventory can be joined to catalog IDs. The existing guarded setup scripts
  remain authoritative for artifacts and model lifecycle.
- Model update findings reuse the existing monitor report. GitHub Dependabot,
  flake PR state, and CI failures are not fetched by the CLI.
- The Spark release wrapper deploys the guarded text baseline only. Speech
  deployments, opt-in model swaps, and their rollback continue through their
  dedicated commands.
- `deploy all` has no authenticated cross-host API smoke test because secrets
  are deliberately not loaded into the workstation CLI.
- A successful code rollback cannot reverse database migrations, and a failed
  Spark installer can leave runtime changes even though release pointers stay
  on the last recorded success.

## Platform readiness and recovery

`homecompute-platform-health.service` now checks the deployed consumer paths.
Its read-only helper enters the existing LiteLLM container to check the actual
configured text, embedding, transcription and speech upstreams. This preserves
the host firewall's denial of direct SSH-forward access. Core Wyoming Describe
checks use the two existing private adapter addresses. Probes send no inference
requests and emit only finite readiness booleans. Required dependency failure
writes a zero gauge and fails the unit; unit success is no longer independent
of model readiness. A stopped optional vision profile is not a required check.

The approved service inventory is `config/system-monitoring.json`; the trusted
snapshot collector must include the same entries when installing its bundle.
Keep deliberately retired services out of the required inventory. The expanded
core inventory includes Immich, Mattermost, embeddings, speech adapters and CPU
fallbacks, TTLock, the compute tunnel, Codex VM, and local backup status. The
fixed inventory also covers the active Omi, book, Chessmate, homepage, model
manager and proxy containers. Deliberately stopped image studio and historical
rollback containers remain outside the required inventory.

When NAS recovery is installed, readiness also requires authorized, active
backup/check schedules, successful service state, a completed encrypted snapshot
within 36 hours, and a passed repository check within eight days. Missing,
unsafe, malformed or future-dated evidence fails closed. These checks read only
bounded private metadata and publish booleans; they never expose snapshot IDs,
credentials or application content. A backup deferred because writers are busy
is retried automatically after 30 minutes. Freshness remains unready until a
completed encrypted snapshot exists within the required window.
The home-core release wrapper can continue after a NixOS switch reports a
failure only for the exact active NAS-backup deferral: the selected generation
is active, the backup timer remains active, and the backup service is in its
exit-75 automatic retry state with no process. If platform health also failed,
the wrapper additionally requires a fresh, root-owned metrics file showing
NAS backup freshness as the only failed readiness signal. The health unit stays
failed and readiness stays false until a fresh archive exists; the wrapper does
not clear the failed state, cancel the retry, or claim the platform is healthy.
Any other failed unit or readiness signal still stops deployment.
Readiness accepts a scheduled targeted installation or its retired receipt after
canonical NixOS reconciliation. Retirement still requires authorization, active
schedules, successful services and fresh backup/check receipts.

For an authorized repair that must preserve unrelated live application state,
`scripts/setup-platform-observability.py` installs readiness, the finite machine
collector, their approved registry and the bounded conversation evidence
projection from an exact published release. The reader update permits only its
new inventory projection, the matching conversation call and explanatory hint;
every other AST node must match the installed module. Unknown reader drift
aborts before service or registry changes. Its existing owner/mode and exact
before/after hashes are retained with the registry backup. The previously active
adapter is stopped while both files change and resumed after validation;
rollback restores both before reloading it. An inactive adapter stays inactive,
and later unrelated reader changes block rollback instead of being overwritten.
The installer does not reinstall the communication bundle or change household
tools, credentials, providers, channels, containers or inference settings. Its default prints the
reviewable bundle hash without writing anything:

```bash
sudo python3 /srv/homecompute/releases/FULL_SHA/scripts/setup-platform-observability.py
sudo python3 /srv/homecompute/releases/FULL_SHA/scripts/setup-platform-observability.py \
  --revision FULL_SHA --expected-hash REVIEWED_BUNDLE_HASH --apply
sudo python3 /srv/homecompute/releases/FULL_SHA/scripts/setup-platform-observability.py --status
```

The release checkout must match its committed files and be contained in
`origin/master`; a dirty checkout or unpushed commit is refused. Installation
retains an immutable version under `/opt/homecompute/observability/releases`,
backs up the exact previous registry and unit drop-ins, and pauses only the two
metadata collectors while applying. Existing Home Assistant admission is
preserved. The native adapter is restarted to reload the registry, while its
existing code and private state stay in place.

On NixOS, `/etc/systemd/system` resolves into the immutable store. This lifecycle
therefore uses reviewed `90-homecompute-observability.conf` drop-ins below
`/etc/systemd/system.attached/<unit>.service.d/`. Drop-ins are collected even
when a higher-priority Nix base unit is selected; installation verifies the
effective paths, UNIX socket access and timeouts before running fresh probes.
A real degraded dependency is reported, rather than rolling back truthful
monitoring. Installation failures restore the previous files automatically.

The receipt records the exact revision, bundle hash and private backup ID.
An explicit rollback restores that saved pre-installation state:

```bash
sudo python3 /srv/homecompute/releases/FULL_SHA/scripts/setup-platform-observability.py \
  --expected-hash INSTALLED_BUNDLE_HASH --rollback
```

After the normal NixOS and communication lifecycles reconcile the same probe,
collector, workflow-health dependency and inventory, remove the managed
overlays with `--retire --expected-hash INSTALLED_BUNDLE_HASH`. Retirement
refuses while the underlying units still reference older source. This accounts
for the temporary deployment overlay instead of leaving an unexplained host
override.

The first off-host destination is the dedicated Synology SMB3.1.1 share
`//192.168.30.236/homecompute-backups`; Hetzner is deferred. The reproducible
external NAS policy is `config/synology-backup.json`. In DSM, create the Btrfs
share on Volume 1 with data checksums, both hide options enabled and no recycle
bin. Create `homecompute-backup` in the normal `users` group, with SMB as its
only allowed application. Explicitly deny DSM, AFP, FTP, File Station, SFTP,
Universal Search and rsync, and deny the existing `homeassistant`,
`immich-library` and `omi` shares. On the new share, grant read/write to the
backup account and administrator, and explicitly deny `guest`, `homeassistant`
and `immich-svc`. Read back these settings before admitting a credential.

Provision the SMB password only through
`scripts/provision-nas-backup-credentials.py provision` in the operator's
private terminal. Its root-owned mode-0600 file is
`/etc/homecompute/nas-recovery-backup.credentials`; the password remains in the
owner's password manager and never enters source, commands or logs. Restic uses
the existing SOPS-managed `/run/secrets/restic/password`, creating no additional
local-only encryption secret. Neither the Immich account/media share nor Omi's
NFS export is reused. An absent or different mount never falls back to local
storage.
`findmnt` may report the ordered `systemd-1` autofs underlay followed by CIFS
at the same target: only that exact stack or exact CIFS alone qualifies as the
backup destination. Exact autofs alone is accepted only while the installer
stages the mount, never while validating a backup destination.

### Scheduled Immich and Hermes backups

Home Core uses the existing `restic-homecompute-selected` repository on the
dedicated share. The daily job captures the Immich media library and consistent
PostgreSQL dump, plus a SQLite-consistent export of the Hermes owner sandbox.
The export excludes runtime credentials, generated configuration, installed
plugin code and private maintenance preimages, including timestamped
`state.db.retired-wal-*` directories left by SQLite recovery. The Immich recycle bin is
excluded, and retention applies only to snapshots with the selected-state tag.
Weekly verification checks the same repository.

The Hermes guest exporter is installed as `hermes-operator` with
`scripts/setup-hermes-native-backup.sh` from a published checkout. The tracked
public key is restricted to that export command and the Home Core bridge
address. The private key is provisioned on Home Core from SOPS and kept in a
root-only file in the NAS service state directory.

For a scoped repair, stage the published checkout under
`/srv/homecompute/releases/FULL_SHA` and run:

```bash
sudo bash /srv/homecompute/releases/FULL_SHA/scripts/setup-selected-nas-recovery.sh apply FULL_SHA
sudo systemctl start homecompute-nas-recovery-backup.service
sudo systemctl start homecompute-nas-recovery-check.service
```

The installer builds and pins the two exact NixOS service definitions. It
leaves the host generation, mount, schedules and Restic repository in place.
Confirm successful service exits, fresh root-only receipts, and the exact
snapshot in Restic. An active Hermes session defers the job with code 75.
Use the same release and `rollback` to remove the scoped service links, or
`retire` after the canonical generation supplies byte-identical service
definitions. Both keep the backup credential and repository.

The selected schedule covers the named Immich and Hermes paths. VM images and
other application databases need separate coverage. The Immich media and its
backup are on the same Synology volume, so NAS and site loss remain uncovered.

### Legacy cold application archive

The cold archive uses the separate `restic-homecompute-agent-recovery`
repository. To run an attended archive and restore drill alongside the selected
schedule, use the published tool with the existing legacy lifecycle receipt.
Initialize the separate repository explicitly if it is absent. Then run:

```bash
nas_tool=/srv/homecompute/releases/FULL_SHA/scripts/setup-nas-recovery-backup.py
sudo python3 "$nas_tool" initialize --expected-hash INSTALLED_LEGACY_BUNDLE_HASH
sudo python3 "$nas_tool" cold-backup --revision FULL_SHA \
  --expected-hash INSTALLED_LEGACY_BUNDLE_HASH --acknowledge-pause
```

The cold backup uses the published archive preparer and its normal quiescence
checks. It transfers just that completed archive after the writers resume and
records the exact snapshot and archive in `last-cold-application-backup.json`.
The selected schedule and its receipt remain in place. If transfer fails,
rerun the command with `--archive` and the exact prepared archive filename.
Use `restore-verify` and the engine drill below to verify that exact snapshot.
For a cold snapshot written by this command, add `--revision FULL_SHA
--mount-archive` to `restore-verify` to read directly from a private read-only
Restic view and make only one local scratch copy. The usual extraction I/O
limits and archive checks still apply. The temporary view is unmounted after
verification. Without the flag, budget space for both the downloaded archive
and the extracted application tree.

The following scheduled operations use an explicitly configured cold-archive
service. Home Core's selected schedule uses its separate lifecycle above.

The NAS module's `includeApplicationState = true` default prepares an
application-consistent recovery archive before Restic transfer. It stops the
declared writers and VMs, uses PostgreSQL dumps and SQLite's transactional backup
API, archives durable application files and both VM disk sets, and resumes only
previously active resources even if preparation fails.
The optional AI Automation Manager is stopped only when its state database is
present; its exact container identity is separately admitted by the private
resume journal.
Resumption reclaims gateway addresses first, then the WebUI client address,
before remaining dynamic clients and dependent units. This avoids dynamic
clients occupying a stopped gateway's fixed address; resources absent from
the resume journal remain stopped.
The private approval certificate watcher and proxy are captured and paused
before their backend. Stopping that backend implicitly stops its requiring
proxy, so recording the proxy afterward would lose its original active state.
Resumption starts the backend and proxy, waits for the proxy's existing private
Unix admin reload to accept its unchanged TLS configuration, then re-arms the
watcher. An unready proxy leaves the watcher paused and the recovery journal
retained for operator retry. Previously stopped proxy/watcher units stay stopped.
Active private browser sessions and running/claimed/publishing broker work
defer the job. Both idle
checks run again after their owning routes stop, before VM or application
snapshots, so a racing claim or browser launch also defers safely.
Before stopping any source, preparation also requires three quiet one-second
samples of the exact main HTTP tunnel endpoints (`172.28.200.1` ports 18003,
18005, 18006 and 18007). Active, half-closed or idle keep-alive connections
defer conservatively; unavailable, malformed or oversized inspection fails
closed and requires investigation. The
scheduled job installs no firewall maintenance gate. This is an idle preflight;
it does not reserve the window against requests arriving after those samples.
Preparation and deployments share a lock; the local VM
backup and recovery preparation also exclude each other. The NAS schedule starts
at 03:15 local host time, outside the local VM snapshot's midnight window.
Known worker, browser, main HTTP, deployment lock and local VM backup activity exits with
temporary-deferral status 75. Only that preparation status schedules a retry
after 30 minutes; successful completion, inspection errors, transfer failures
and failed resumption do not restart automatically. Preparation runs in the
backup unit's main command so systemd can distinguish its exit status. A
deferred manual `backup-now` is not evidence of a completed fresh backup.
For an attended backup when inference work repeatedly fills the idle windows,
the source-owned operator helper holds new main-HTTP connections and waits for
existing requests to finish before invoking the same guarded cold backup:

```bash
recovery_tool=/srv/homecompute/releases/FULL_SHA/scripts/backup-application-recovery.py
sudo python3 "$recovery_tool" plan
sudo python3 "$recovery_tool" backup --revision FULL_SHA \
  --expected-hash REVIEWED_OPERATOR_BUNDLE_HASH --installed-hash INSTALLED_NAS_BUNDLE_HASH \
  --acknowledge-pause --drain-timeout 120
```

The operator bundle must be a reviewed published release. The installed NAS
hash comes from its existing private deployment receipt, including after
canonical retirement. The helper validates with the active NixOS-owned backup
unit's exact `ExecStartPre`, so retirement does not validate against stale NAS
configuration. This command does not reinstall or replace NAS units.
It cancels only an idle exit-75 retry; an actual running backup/check is refused.
The hold reuses the speech-boundary drain's exact LiteLLM client/main-HTTP
scope, with separate chain `HC-RECOVERY-DRAIN`. It affects only new connections;
existing requests are never killed, and a drain timeout starts no backup.
The scheduled service retains its conservative idle preflight and AF_UNIX-only
security sandbox. No service gains firewall authority. All existing writer,
browser, broker, storage, NAS and resumption guards remain active.

The hold ends once the source LiteLLM container is confirmed stopped, allowing
normal inference when writers resume before the NAS transfer finishes. The
operator continues waiting for a fresh NAS receipt and successful service exit;
releasing the hold alone is not backup success. Exceptions and handled terminal
signals during the hold stop the owning unit and wait for its writer resumption
before removing the hold. SIGKILL/power loss can retain the chain.
An existing chain refuses a new attempt: inspect the exact source-declared
PREROUTING jump and chain, reconcile any backup/resume journal and remove only
that verified hold before another run. Never flush shared firewall policy or
delete backup receipts/markers to force admission. A cleanup failure is an
operator recovery condition, not successful backup evidence.

The main command forwards a service-stop SIGTERM to preparation and waits for
its recovery cleanup; a stop never begins archive transfer or schedules a retry.
The private resume journal and `ExecStopPost` recovery also cover interrupted
preparation. Successful preparation resumes applications before uploading the
uncompressed archive through encrypted Restic.
The backup unit permits one CPU (`CPUQuota=100%`) to shorten the cold archive
window while retaining `Nice=10` and idle I/O priority. The repository check
unit keeps its half-CPU limit. Archive format and VM images are unchanged.

Preparation requires measured space for source files plus 100 GiB headroom and
retains two completed application archives. Archives are root-only on local
storage and encrypted by Restic on the NAS. The fixed archive scope includes
gateway state, n8n SQLite/encryption settings and files, Mattermost data and
database, Immich metadata database, trusted agent/broker state and both VMs.
It also includes both local OpenWebUI instances (chat and image studio), their
generated embedding/instance credentials,
Omi's exact validated local application volume, book importer configuration and
local library files, and Chessmate's PostgreSQL 17 dump, certificates and private
runtime environment from its separately owned Git project.
Declared writers stop before these files are read; PostgreSQL data volumes and
Docker storage as a whole are never copied. The backup sandbox exposes only
Chessmate's certificate directory and runtime environment file read-only through
its otherwise hidden home boundary.
Original Immich media and Omi NAS audio/diary stay outside this archive and
require independent media backups; another copy on the same NAS is not evidence
of protection against NAS loss. The host age identity and
Restic recovery password need separate offline custody. Generated Nix store
symlinks are rebuilt from the release instead of copied into a recovery archive.
The agents VM's exact immutable NoCloud seed is an exception: preparation derives
it from the owning unit's bounded startup script, validates the Nix-store ISO,
and archives it as `state/agents-vm/seed.iso` with its SHA-256 in the manifest.
It never writes a seed into the live VM directory. Restore verification requires
that archived seed and its manifest hash; no external seed fallback is assumed.
The same lifecycle archives the isolated Craft Anything toolbox disk and seed
as `state/toolbox-vm/root.qcow2` and `state/toolbox-vm/seed.iso`.

`scripts/setup-nas-recovery-backup.py` is the targeted lifecycle when a full
NixOS rollout would revert unrelated pending application work. It requires a
published release SHA and reviewed bundle hash, installs only immutable recovery
tools, source-declared mount/automount, gated units/timers, and the local VM
exclusion guard, and verifies exact mount and unit precedence. It backs up its
previous configuration for rollback. It never replaces an existing NAS
repository or modifies credentials, keys, prepared archives or repository data
on configuration rollback.

Stage the reviewed configuration and initialize the new repository explicitly:

```bash
nas_tool=/srv/homecompute/releases/FULL_SHA/scripts/setup-nas-recovery-backup.py
nas_bundle_hash=REVIEWED_BUNDLE_HASH
sudo python3 "$nas_tool" plan
sudo python3 "$nas_tool" apply --revision FULL_SHA --expected-hash "$nas_bundle_hash"
sudo python3 "$nas_tool" initialize --expected-hash "$nas_bundle_hash"
sudo python3 "$nas_tool" proof --expected-hash "$nas_bundle_hash"
```

`proof` verifies only encryption, NAS write/read and a synthetic byte restore.
It does not prove application recovery. Staging does not start a cold backup.
Schedules remain gated until the first backup and isolated application
verification succeed. After coordinating an idle worker and closing private
browser sessions, explicitly run the first cold backup. Use its full snapshot
ID and exact `homecompute-applications-…tar` name for isolated verification:

```bash
sudo python3 "$nas_tool" backup-now --expected-hash "$nas_bundle_hash" --acknowledge-pause
sudo python3 "$nas_tool" restore-verify --expected-hash "$nas_bundle_hash" \
  --snapshot FULL_64_CHARACTER_SNAPSHOT_ID --archive EXACT_APPLICATION_ARCHIVE_NAME \
  --target /srv/restore-tests/nas-archive-YYYYMMDD
sudo python3 "$nas_tool" enable-schedule --expected-hash "$nas_bundle_hash"
```

`restore-verify` extracts the archive into a second new scratch directory beside
the first. Restore and extraction use an automatically collected transient
scope with idle I/O priority, 20 MB/s writes, 40 MB/s reads, 100 write IOPS
and 8000 read IOPS against the scratch filesystem's backing device. The separate
read budget accommodates SQLite/index verification without delaying it behind
bulk-write limits. A 512 MiB
memory high watermark and 2 GiB hard cap bound its file cache and process memory.
Each restore/extraction/verification phase has a four-hour deadline under these
limits. An operator wrapper must allow those deadlines rather than imposing a
shorter combined download-and-verification timeout.
These limits reduce contention with live VM filesystems even when the disk
scheduler ignores idle-priority hints. Observe guest pressure during a drill;
pause only its owned scratch scope if recovery work needs the disk. No
persistent unit or production service property is changed. Scheduling
requires matching snapshot/verification receipts and does
not imply that PostgreSQL import or VM boot has passed. OpenClaw additionally
requires its [native restored-state and gateway proof](operations/openclaw-recovery-verification.md).
If extraction completed but its old controller timed out, preserve that failure
and revalidate the existing tree from a new published release. This command
requires the latest snapshot, private selected archive and completed member
sizes/types, checks its manifest against the archive, and reruns every integrity
check before producing a new receipt. It does not extract or overwrite data:

```bash
sudo python3 "$nas_tool" verify-extracted --revision FULL_SHA \
  --expected-hash INSTALLED_NAS_BUNDLE_HASH \
  --snapshot PRIVATE_SNAPSHOT --archive PRIVATE_ARCHIVE \
  --restored-archive /srv/restore-tests/REVIEWED_DOWNLOAD/PRIVATE_ARCHIVE \
  --target /srv/restore-tests/REVIEWED_APPLICATION_DIRECTORY
```

`resume` retries a
retained fixed-resource journal even if the NAS is offline; `rollback` restores
only the pre-installation configuration. Use `retire` after the normal NixOS
generation supplies matching canonical units, source and mount settings, removing
the managed attached units without deleting backup data.

Verification checks restored SQLite integrity (including `.db` files with a
SQLite header), all four compressed dump checksums and all
three qcow2 disks without touching production paths. It explicitly leaves
PostgreSQL imports and isolated VM boots unverified; complete those drills with
no production network access using the separate
[engine restore verifier](operations/application-engine-restore.md) before
accepting disaster recovery. NAS storage
protects against home-core loss, while NAS/site loss remains uncovered until the
independent second destination and its restore drill are complete.
