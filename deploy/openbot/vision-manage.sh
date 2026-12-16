#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

readonly project=homecompute-openbot-vision
readonly client=homecompute-openbot
readonly owner_dir=/home/hermes-operator/.local/share/homecompute-openbot/data
readonly models=/var/lib/homecompute-openbot-vision/models
readonly model_url=https://huggingface.co/SoAIHQ/Qwen3.5-2B-GGUF/resolve/377fa65bb36aa83414de1ab3b40f6f15b0324cdc
compose=(docker compose --project-name "$project" --file compose.vision.yaml)

owner_check() {
  [[ "$(docker inspect -f '{{.State.Running}} {{index .Config.Labels "com.docker.compose.project"}} {{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$client")" == "true $client $owner_dir" ]]
}

fetch_model() (
  local upstream=$2 digest=$3 target="$models/$1" draft
  if [[ -f "$target" && ! -L "$target" ]] &&
    printf '%s  %s\n' "$digest" "$target" | sha256sum --strict --check --status; then
    return
  fi
  draft="$(mktemp "$models/.download.XXXXXXXX")"
  trap 'rm -f -- "$draft"' EXIT
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error \
    --location --retry 2 --max-time 300 --output "$draft" "$model_url/$upstream"
  printf '%s  %s\n' "$digest" "$draft" | sha256sum --strict --check --status
  chmod 0444 "$draft"
  mv -Tf -- "$draft" "$target"
)

probe() {
  docker exec "$client" python3 -c '
import json
import urllib.request
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with client.open("http://homecompute-openbot-vision:8080/v1/models", timeout=3) as response:
    if "openbot-vision" not in {row["id"] for row in json.load(response)["data"]}:
        raise SystemExit("OpenBot vision model unavailable")
'
}

configured() {
  docker exec -i "$client" python3 - "$1" < configure.py
}

network_boundary() {
  local detail
  detail="$(docker network inspect -f '{{.Internal}} {{.EnableIPv6}} {{index .Options "com.docker.network.bridge.gateway_mode_ipv4"}} {{index .Labels "com.docker.compose.project"}}' "$project")"
  [[ "$detail" == "true false isolated $project" ]]
  [[ "$(docker inspect -f '{{len .NetworkSettings.Networks}} {{json .HostConfig.PortBindings}}' "$project")" =~ ^1\ (null|\{\})$ ]]
  local member
  while read -r member; do
    [[ -z "$member" || "$member" == "$project" || "$member" == "$client" ]] || return 1
  done < <(docker network inspect -f '{{range .Containers}}{{println .Name}}{{end}}' "$project")
}

case "${1:-}" in
  prepare)
    install -d -m 0755 "$models"
    fetch_model model.gguf Qwen3.5-2B-Q4_K_M.gguf a8b50de00b780c0f3c16f07cb041a1ecd678b6e22fd8cde91e57fe4b5031523b
    fetch_model mmproj.gguf mmproj-Qwen3.5-2B-f16.gguf 044a0ea136cca70711ae16e23b24d754b44eab6f2462d187aee4d7c7a9503d36
    "${compose[@]}" pull --quiet
    ;;
  start)
    owner_check
    "${compose[@]}" up --detach --pull never
    network_boundary
    if [[ "$(docker inspect -f '{{with index .NetworkSettings.Networks "homecompute-openbot-vision"}}connected{{end}}' "$client")" != connected ]]; then
      docker network connect "$project" "$client"
    fi
    for ((attempt = 0; attempt < 30; attempt++)); do
      if probe >/dev/null 2>&1; then exit 0; fi
      sleep 2
    done
    echo 'OpenBot vision did not become ready' >&2
    exit 1
    ;;
  stop)
    if [[ "$(docker inspect -f '{{with index .NetworkSettings.Networks "homecompute-openbot-vision"}}connected{{end}}' "$client" 2>/dev/null)" == connected ]]; then
      docker network disconnect "$project" "$client"
    fi
    "${compose[@]}" down --timeout 20
    ;;
  apply|rollback) owner_check; configured "$1" ;;
  status)
    owner_check
    network_boundary
    probe
    configured status
    expected_image="$("${compose[@]}" config --images)"
    [[ "$(docker inspect -f '{{.Config.Image}}' "$project")" == "$expected_image" ]]
    [[ "$(docker inspect -f '{{.Image}}' "$project")" == "$(docker image inspect -f '{{.Id}}' "$expected_image")" ]]
    echo 'OpenBot can reach the pinned local vision model on its isolated network.'
    ;;
  *) exit 2 ;;
esac
