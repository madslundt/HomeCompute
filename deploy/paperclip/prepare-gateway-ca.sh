#!/usr/bin/env bash
set -euo pipefail

state=/var/lib/homecompute/paperclip
system_ca=/etc/ssl/certs/ca-bundle.crt
gateway_ca=/etc/homecompute/control-plane/home-core-root.crt
bundle="$state/gateway-ca-bundle.crt"

[[ -s "$system_ca" && -s "$gateway_ca" ]]
if [[ ! -e "$state" && ! -L "$state" ]]; then
  install -d -m 0700 "$state"
fi
[[ -d "$state" && ! -L "$state" && "$(stat -c '%u:%g:%a' "$state")" == 0:0:700 ]]

temporary="$(mktemp "$state/.gateway-ca-bundle.XXXXXX")"
trap 'rm -f -- "$temporary"' EXIT
{
  cat -- "$system_ca"
  printf '\n'
  cat -- "$gateway_ca"
} > "$temporary"
if [[ -f "$bundle" && ! -L "$bundle" && "$(stat -c '%u:%g:%a' "$bundle")" == 0:0:444 ]] \
   && cmp -s "$temporary" "$bundle"; then
  rm -- "$temporary"
else
  chmod 0444 "$temporary"
  mv -fT -- "$temporary" "$bundle"
fi
sha256sum -- "$bundle" | cut -d ' ' -f 1
