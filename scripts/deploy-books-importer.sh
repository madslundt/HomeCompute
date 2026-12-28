#!/usr/bin/env bash
# Apply only the migrated book stack from a published, immutable release.
set -Eeuo pipefail
umask 077
revision=${1:-}
[[ $EUID == 0 && $(hostname) == home-core && $revision =~ ^[0-9a-f]{40}$ ]] || exit 2
[[ $# == 1 || ( $# == 3 && $2 == --hold-reviewed-intake && $3 =~ ^[0-9a-f]{64}$ ) ]] || exit 2
cd "/srv/homecompute/releases/$revision"
changes=$(git status --porcelain)
[[ $(git rev-parse HEAD) == "$revision" && -z $changes ]]
git merge-base --is-ancestor "$revision" origin/master
exec 9>/var/lib/homecompute/deploy.lock
flock -n 9
exec 8>/var/lib/homecompute-docker-maintenance/operation.lock
flock -n 8
for marker in /var/lib/homecompute-docker-maintenance/*.active; do
  [[ -f $marker ]] || continue
  if grep -Fq 'books_importer' "$marker"; then
    echo 'Reconcile the books image override first.' >&2
    exit 1
  fi
done

state=/srv/state/books_importer
for db in cwa_config/app.db library/metadata.db shelfmark_config/users.db sa_data/state.db; do
  [[ -s "$state/$db" ]]
done
[[ -d $state/import && -s $state/shelfmark_config/plugins/hardcover.json ]]
compose=(docker compose --env-file config/books_importer.env.example
  --env-file /run/secrets/books_importer/environment -f deploy/books_importer/compose.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" pull --policy missing
# Stop every writer. Do not copy previous backups into the next snapshot.
mkdir -p "$state/maintenance"
backup=$(mktemp -d "$state/maintenance/release-$revision.XXXXXX")
echo "Cold backup: $backup"
"${compose[@]}" stop -t 90 shelfmark-automated shelfmark cwa
running=$("${compose[@]}" ps --status running -q)
[[ -z $running ]]
trap 'echo "Rollout interrupted. Check stopped services and backup before recovery." >&2' ERR
for dir in library import shelfmark_config sa_data cwa_config; do
  cp -a --reflink=auto "$state/$dir" "$backup/"
done
touch "$backup/complete"
# Opt-in only for an operator-reviewed intake. Preserve the originals separately.
if [[ ${2:-} == --hold-reviewed-intake ]]; then
  manifest=$(cd "$state" && find import -maxdepth 1 -type f -iname '*.epub' -print0 |
    LC_ALL=C sort -z | xargs -0 -r sha256sum | sha256sum)
  [[ ${manifest%% *} == "$3" ]]
  mkdir "$backup/held"
  find "$state/import" -maxdepth 1 -type f -iname '*.epub' -exec mv -t "$backup/held" -- {} +
fi
"${compose[@]}" up -d --wait --wait-timeout 240 cwa
docker exec homecompute-books_importer-cwa-1 sh -ec '
  test "$(id -u abc)" != 0
  s6-setuidgid abc test -w /cwa-book-ingest
  for i in $(seq 1 60); do
    if ps -C inotifywait -o args= | grep -q /cwa-book-ingest; then exit 0; fi
    sleep 1
  done
  exit 1'
"${compose[@]}" up -d --wait --wait-timeout 180 shelfmark
"${compose[@]}" up -d --wait shelfmark-automated
printf '%s\n' "$revision" > /var/lib/homecompute/books-importer-revision
