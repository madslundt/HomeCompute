#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
destination="$HOME/.local/share/homecompute-hermes-backup"

[[ $(id -un) == hermes-operator ]] || { echo 'Install the Hermes backup helper as hermes-operator.' >&2; exit 1; }
[[ -f $SCRIPT_DIR/export-hermes-state.sh && -f $SCRIPT_DIR/hermes-native-home-snapshot.py ]] || {
  echo 'Both tracked Hermes backup helpers must be present in this release.' >&2
  exit 1
}

install -d -m 0700 "$destination"
for source in export-hermes-state.sh hermes-native-home-snapshot.py; do
  target="$destination/$source"
  if [[ -e $target || -L $target ]]; then
    [[ -f $target && ! -L $target ]] || { echo "Unsafe existing helper: $target" >&2; exit 1; }
    if ! cmp -s -- "$SCRIPT_DIR/$source" "$target"; then
      backup="$target.previous.$(date -u +%Y%m%dT%H%M%SZ)"
      cp --preserve=mode,timestamps -- "$target" "$backup"
      chmod 0600 "$backup"
    fi
  fi
  install -m 0600 -- "$SCRIPT_DIR/$source" "$target"
done

echo 'Hermes selective state backup helpers installed in the private operator state directory.'
