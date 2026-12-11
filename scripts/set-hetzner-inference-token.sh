#!/usr/bin/env bash
set +x
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
secret_file="$repo_root/secrets/home-core.sops.yaml"

if [[ ! -t 0 || ! -r /dev/tty ]]; then
  printf 'Run this command in an interactive terminal.\n' >&2
  exit 1
fi

for executable in python3 sops; do
  if ! command -v "$executable" >/dev/null 2>&1; then
    printf 'Missing required command %s.\n' "$executable" >&2
    exit 1
  fi
done

if ! IFS= read -r -s -p 'Paste the Hetzner Inference Token and press Enter: ' inference_token </dev/tty; then
  printf '\n' >/dev/tty
  exit 1
fi
printf '\n' >/dev/tty

if [[ -z "$inference_token" || "$inference_token" =~ [[:space:]] ]]; then
  printf 'The token must be nonempty and contain no whitespace.\n' >&2
  exit 1
fi

printf '%s' "$inference_token" |
  python3 -c 'import json, sys; json.dump(sys.stdin.read(), sys.stdout)' |
  sops set --idempotent --value-stdin "$secret_file" '["control-plane"]["hetzner-inference-token"]' >/dev/null
unset inference_token
printf 'Stored the encrypted token in secrets/home-core.sops.yaml.\n'
