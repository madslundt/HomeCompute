# Reconcile maintained images before a full release

The deployment wrapper refuses active Docker and Homepage overrides. Do not
remove their markers to force a release. First inspect the real containers,
preserve the maintenance records, and select the already approved running
versions in the canonical non-secret environment templates.

The October 28 reconciliation retains n8n 2.46.0 and Homepage 2.7.0 at their
observed immutable digests. A completed maintenance transition later moved
Homepage from 2.7.0 to 2.8.0 at
`sha256:019d8f063a7299e7c1c51ee4a70b692291809af3244894fbec2c2ac7d1f71b18`;
the live container is healthy at that digest, and the source pin now records it.
Piper was updated through the bounded Docker-maintenance lifecycle to 2.5.3 at
`sha256:0f4598a8f8a984275f67c066d7cd96d26ef2601947d0372b8f32c82ae18fb7cd`;
its active marker remains until the immutable `PIPER_IMAGE` source pin is
published and the guarded reconciliation below archives the guard.
Mattermost was then pinned at 11.11.3; its selected source pin is now 11.11.4 at
`sha256:80314a833cfc8113bc0be508113cf7a8d91ad1a394a7a74866ac728b29d84762`.
The private Docker-maintenance receipt `6adcae0da0de4e5889975e0f0bf86c55`
records a completed, verified transition from 11.11.3; the live container is
running healthy with that exact image and no restart. Its `.active` guard remains
in place until this source pin is published and the guarded reconciliation below
archives the guard. Homepage's active services file differs from the published
source only in the Spark-model icon; that choice is now captured in source too.
Spark's running 9 GiB KV-cache setting is already captured in the published
registry, roster, setup validator and tests; keep its local patch as evidence
until its older source checkout is safely updated.

The current source declares the maintained Mattermost 11.11.5 and Immich
Valkey 9.2.1 images observed healthy on Home Core on 2026-11-28.
On 2026-12-10, Home Core ran the maintained n8n 2.49.9 and Homepage 2.9.1
images. The source selects those exact registry digests. Homepage's earlier
2.9.0 maintenance guard remains part of its image history. On 2026-12-11,
Homepage was healthy on 2.10.0 at
`sha256:4bc3722255a9265326a963ec0897fd4281a3431f7506e0b4f72dd51187f2242f`.
The source pin retains that image from completed maintenance record
`46d5a1a5e8f04650b56d3cc7a14b2224`.

`scripts/reconcile-release-overrides.py` is an operator-only lifecycle for
Piper and the named Home Core services in `scripts/core_image_policy.py`. Use
`--component mattermost-proxy` separately to bind its persistent Caddy runtime pin. It requires a clean, root-owned exact release on `origin/master`
at `/srv/homecompute/releases/FULL_SHA` and runs only as root on home-core.
It has no agent or network-facing entry point. The default only reads and plans:

```sh
sudo python3 /srv/homecompute/releases/FULL_SHA/scripts/reconcile-release-overrides.py \
  --revision FULL_SHA
```

The plan checks the canonical images of workloads with active overrides against
the actual healthy containers and installed images. It binds container IDs,
configuration hashes, source files,
maintenance records and marker hashes. Historical markers must have a complete
image-successor chain to the running source-pinned image. Uncertain records,
unreviewed services, changed mounts, symlinks and unmatched Homepage content
are refused. No private environment values or backup contents are printed.

After reviewing the exact plan, archive its guards through the same source:

```sh
sudo python3 /srv/homecompute/releases/FULL_SHA/scripts/reconcile-release-overrides.py \
  --revision FULL_SHA --expected-plan-sha256 REVIEWED_PLAN_SHA256 --apply
```

Apply holds the normal deployment lock and Docker-maintenance operation lock
and rechecks the plan and live identities. Mattermost's separate persistent
`runtime.env` is also fenced: only its single image-pin line is reconciled to
source after checking the retained maintenance baseline. Its exact private
preimage, ownership and mode are retained, and every other byte is preserved.
The service is not restarted by this step. Apply moves only verified markers into
`/var/lib/homecompute/reconciled-overrides/PLAN_SHA256/`. Its private receipt
retains the reviewed inputs; original operation records, rollback containers,
application backups and Homepage override contents stay in place. A failed
rename or changed container restores the moved guards. Interrupted retirement
leaves the receipt and remaining guards for inspection; never clear those
remaining guards manually. An already reconciled zero-marker plan is a no-op.

For a targeted n8n or LiteLLM image update completed by the exact-plan Docker
controller, pass `--component n8n` or `--component litellm` on both the plan and
apply commands. The tool verifies the running image against its published pin,
backs up the relevant `/etc/homecompute` environment file, updates its exact
image line, and archives that service's verified guards. This path leaves the
other workloads' guard files for their own maintenance.

After checking the old Docker rollback record and the current application
state and source pin, use the root controller's `reconcile PLAN_ID` on the
previous uncertain attempt. The daily host updater consults this receipt before
preparing a fresh plan for that exact service. The Docker attempt record
continues to prevent replaying the failed image transaction.

Archiving a guard does not deploy a service or claim synchronization. Run the
normal selected-revision release immediately afterward:

```sh
./scripts/homecompute deploy home-core --revision FULL_SHA
```

Compare the resulting container images and mounted configuration with this
release, verify authenticated application paths, and inspect `status`,
`services`, `doctor` and `drift`. Preserve intentionally stopped workloads and
qualification gates. Keep the reconciliation receipt and all prior release,
container and data backups. If deployment fails, stop and inspect its partial
state before recovery; a code rollback must not downgrade a database or pretend
to reverse a migration. The archived preimages remain available for a reviewed
restoration if the prior maintained deployment must be selected again.

Spark deployment is separate. Preserve its six-file local KV-cache patch before
fast-forwarding its old checkout; do not reset or clean it. The normal release
still requires the operator's interactive sudo authentication and intentionally
does not start the stopped text baseline or reconcile vendor OS/driver packages.
