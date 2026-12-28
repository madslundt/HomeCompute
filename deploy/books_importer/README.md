# Books importer

Shelfmark at `http://home-core:8084/` uses Universal catalogue search.
Its native scheduler reads the connected Hardcover account's Want to Read
shelf every hour. It checks the Calibre library read-only, creates ebook
requests and queues strict matches, including missing titles on the first
pass. English and Danish are the default languages. Unmatched requests stay
pending. Only use sources and material you have permission to access.

OceanofPDF is the Direct Download provider. Standalone Libgen Search is
second because its catalogue was unavailable in preflight. It can return
zero results on network failure. IRC and Anna's Archive are disabled.
[Upstream source notes](https://github.com/calibrain/shelfmark/blob/v1.9.1/docs/troubleshooting.md)
and [sync behaviour](https://github.com/calibrain/shelfmark/blob/v1.9.1/docs/hardcover-sync.md)
describe the independent search paths and retry rules.

CWA at `http://home-core:8083/` watches the shared intake. Both applications
use UID/GID 911 so CWA can drop privileges and both can access delivered files.
UID 0 loops in CWA 4.0.8's ingest launcher. An HTTP health check misses this.
The bridge has no Shelfmark client or retired Goodreads feed. It retains CWA
read-status and metadata updates from Hardcover. It still checks the wishlist
hourly but cannot submit downloads.

## Dedicated rollout

This lifecycle updates only the migrated books project. Retain all five state
directories under `/srv/state/books_importer` including the library and account
databases. Verify that Shelfmark's saved Hardcover provider token is valid
for the intended account, an admin exists, the intake has been reviewed,
no transfers are active and there is room for a full cold copy. Keep the
[secrets](../../config/README.md) outside Git. Verify existing image pins and
guard markers before applying. Run as root on home-core with the reviewed
published commit on origin/master.

```sh
release=/srv/homecompute/releases/$revision
git clone --branch master --single-branch https://github.com/madslundt/HomeCompute.git "$release"
git -C "$release" checkout --detach "$revision"
bash "$release/scripts/deploy-books-importer.sh" "$revision"
```

For an existing clean release reuse its checkout. The installer uses the
release's environment template, stops writers and copies the five directories
to a private folder under `maintenance/`. A `complete` file marks a finished
copy. It verifies the ingest watcher before starting Shelfmark. On success
`/var/lib/homecompute/books-importer-revision` records this separate rollout.
Do not start old Compose files with a stale runtime environment.

CWA scans existing files at startup. To preserve reviewed top-level EPUBs
outside ingestion, append `--hold-reviewed-intake DIGEST` to the installer.
Compute DIGEST before stopping from the first field of the following command
in the state root. It must still match after the cold copy. The files remain
under `held/` in that backup as well as in the original intake snapshot.

```sh
find import -maxdepth 1 -type f -iname '*.epub' -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum | sha256sum
```

## Verification and rollback

From the selected checkout on the workstation run the authenticated,
read-only catalogue and release checks. Keep release results separate from
actual download and CWA import evidence.

```sh
ssh home-core 'sudo -n python3 -u -' < scripts/shelfmark-search-smoke.py
ssh home-core 'sudo -n python3 -u - --releases' < scripts/shelfmark-search-smoke.py
ssh home-core 'sudo -n python3 -u - --direct --source libgen' < scripts/shelfmark-search-smoke.py
```

Check the first scheduler cycle after its one-minute warmup, enabled sources,
library count, request and download history. Verify a new completed release
against the actual EPUB in the library and CWA's authenticated OPDS search.
Check the intake for leftovers and inspect failed or pending requests without
publishing account details, titles, tokens or raw logs.

If startup fails, inspect stopped services before proceeding. To roll back a
migration, stop all three services, retain the post-change directories in a
separate protected location and restore all five from the same complete cold
copy with ownership preserved. Reconcile any subsequent downloads separately.
Use the prior release's Compose file, its matching environment template and
the runtime secret file. Start CWA and Shelfmark first, verify them, then
start the old bridge only with native sync off. The pre-migration root UID
configuration restores the old ingestion problem. Retain backup evidence
until new imports and the next scheduled cycle have been verified.
