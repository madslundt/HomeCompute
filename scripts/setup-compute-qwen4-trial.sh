#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck disable=SC1091
source "$script_dir/lib/config.sh"
catalog="$script_dir/../config/model-catalog.json"
state=/var/lib/homecompute-qwen4-trial
previous="$state/previous-container"
operator=madslundt
container=homecompute-qwen4-trial
predecessor=qwen38-flash-ultrafast
predecessor_url=http://127.0.0.1:18300
command="${1:-help}"

die() { printf 'Qwen4 trial: %s\n' "$*" >&2; exit 1; }
log() { printf 'Qwen4 trial: %s\n' "$*"; }
usage() {
  printf '%s\n' 'Usage: setup-compute-qwen4-trial.sh {prepare|activate|smoke|status|restore}' \
    'Prepare runs as the Spark operator. Activate and restore run as root from the active release.'
}

load_trial() {
  local record
  record="$(jq -er '
    .deployments["qwen4-spark-trial"] as $deployment |
    .artifacts[$deployment.artifact] as $model |
    .runtime_profiles[$deployment.runtime_profile] as $runtime |
    [$model.upstream_model_id, $model.revision, $model.drafter.upstream_model_id,
     $model.drafter.revision, $runtime.source_url, $runtime.source_revision,
     $runtime.cuda_build_image, $runtime.cuda_runtime_image, $runtime.zig_archive_sha256,
     $deployment.served_model_name, $deployment.compute_host_port,
     $deployment.context_tokens, $deployment.concurrency,
     $deployment.runtime_config.kv_cache_dtype, $deployment.runtime_config.kv_page_tokens,
     $deployment.runtime_config.max_generation_tokens, $deployment.runtime_config.prompt_cache_gib,
     $deployment.runtime_config.cuda_memory_limit_gib] | @tsv
  ' "$catalog")"
  IFS=$'\t' read -r model_id model_revision draft_id draft_revision source_url source_revision \
    cuda_build cuda_runtime zig_digest served_name port context parallel kv_dtype kv_pages \
    generation_tokens prompt_cache memory_limit <<<"$record"
  [[ "$model_revision" =~ ^[0-9a-f]{40}$ && "$draft_revision" =~ ^[0-9a-f]{40}$ &&
     "$source_revision" =~ ^[0-9a-f]{40}$ && "$memory_limit" =~ ^[1-9][0-9]*$ ]] ||
    die 'Catalog pins are invalid'
  cache="$(getent passwd "$operator" | cut -d: -f6)/.cache/homecompute/qwen4-spark-trial"
  [[ "$cache" == /home/"$operator"/.cache/homecompute/qwen4-spark-trial ]] || die 'Unexpected Spark operator home'
  model_dir="$cache/$model_revision"
  draft_dir="$cache/$draft_revision"
  image_tag="homecompute/qwen4-tensorfold:${source_revision:0:12}"
  image_record="$cache/$source_revision.image"
  url="http://127.0.0.1:$port"
}

build_image() (
  local checkout recipe
  checkout="$(mktemp -d "$cache/build.XXXXXXXX")"
  trap 'rm -rf -- "$checkout"' EXIT
  git -C "$checkout" init -q
  git -C "$checkout" fetch --no-tags --depth=1 "$source_url" "$source_revision"
  git -C "$checkout" archive FETCH_HEAD TensorFold | tar -xf - -C "$checkout"
  [[ "$(git -C "$checkout" rev-parse FETCH_HEAD)" == "$source_revision" ]] || die 'Recipe revision mismatch'
  recipe="$checkout/TensorFold/Dockerfile.source"
  python3 - "$recipe" "$cuda_build" "$cuda_runtime" "$zig_digest" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
dockerfile = path.read_text()
replacements = {
    "FROM nvidia/cuda:13.0.2-devel-ubuntu24.04 AS build": f"FROM {sys.argv[2]} AS build",
    "FROM nvidia/cuda:13.0.2-base-ubuntu24.04": f"FROM {sys.argv[3]}",
    "    mkdir -p /opt/zig && tar": f"    echo '{sys.argv[4]}  /tmp/zig.tar.xz' | sha256sum -c - && \\\n    mkdir -p /opt/zig && tar",
    "RUN /opt/zig/zig build -Dnvcc=": "RUN /opt/zig/zig build -j4 -Dnvcc=",
    '-j"$(nproc)"': "-j4",
    "cmake --build /tmp/vision-src/jpeg-build": "cmake --build /tmp/vision-src/jpeg-build --parallel 4",
    "cmake --build /tmp/vision-src/webp-build": "cmake --build /tmp/vision-src/webp-build --parallel 4",
}
for expected, pinned in replacements.items():
    if dockerfile.count(expected) != 1:
        raise SystemExit(f"Pinned upstream Dockerfile has an unexpected instruction: {expected}")
    dockerfile = dockerfile.replace(expected, pinned)
path.write_text(dockerfile)
PY
  docker build --file "$recipe" --tag "$image_tag" \
    --label "org.opencontainers.image.revision=$source_revision" "$checkout/TensorFold"
  docker image inspect -f '{{.Id}}' "$image_tag" >"$image_record.tmp"
  mv -f -- "$image_record.tmp" "$image_record"
)

download() {
  local id="$1" revision="$2" directory="$3"
  [[ ! -L "$directory" ]] || die 'Unexpected model directory symlink'
  HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_DISABLE_XET=1 \
    uv tool run --isolated --no-config --from huggingface-hub==2.7.0 hf download \
    "$id" --revision "$revision" --local-dir "$directory" --max-workers 4
}

prepare() {
  [[ "$(id -un)" == "$operator" ]] || die 'Run prepare as the Spark operator'
  install -d -m 0700 "$cache"
  exec 8>"$cache/prepare.lock"
  flock -n 8 || die 'Preparation is already running'
  [[ -z "$(docker ps -q --filter "name=^/$container$")" ]] || die 'Restore the previous model before preparing again'
  download "$model_id" "$model_revision" "$model_dir"
  download "$draft_id" "$draft_revision" "$draft_dir"
  local file
  for file in tokenizer.json chat_template.jinja; do
    [[ -s "$model_dir/$file" ]] || cp -- "$model_dir/tokenizer-compat/$file" "$model_dir/$file"
  done
  verify_snapshots
  if ! prepared_image >/dev/null; then
    build_image
  fi
  log "Prepared $served_name with image $(prepared_image)"
}

verify_snapshots() {
  local files file
  [[ -s "$model_dir/config.json" && -s "$model_dir/tokenizer.json" && -s "$model_dir/chat_template.jinja" &&
     -s "$draft_dir/config.json" && -s "$draft_dir/model.safetensors" ]] || die 'The pinned snapshot is incomplete'
  files="$(jq -er '.weight_map | [.[]] | unique | .[]' "$model_dir/model.safetensors.index.json")" ||
    die 'The pinned model index is unavailable'
  while IFS= read -r file; do
    [[ "$file" =~ ^model-[0-9]+-of-[0-9]+\.safetensors$ && -s "$model_dir/$file" ]] ||
      die 'A pinned model shard is missing or invalid'
  done <<<"$files"
}

prepared_image() {
  local expected actual
  [[ -f "$image_record" ]] || return 1
  expected="$(cat -- "$image_record")"
  [[ "$expected" =~ ^sha256:[0-9a-f]{64}$ ]] || return 1
  actual="$(docker image inspect -f '{{.Id}} {{index .Config.Labels "org.opencontainers.image.revision"}}' \
    "$image_tag" 2>/dev/null)" || return 1
  [[ "$actual" == "$expected $source_revision" ]] || return 1
  printf '%s\n' "$expected"
}

require_active_root() {
  [[ "$EUID" == 0 ]] || die 'This action requires interactive sudo on home-spark'
  [[ "$script_dir" == "$(readlink -f /srv/homecompute/current)/scripts" ]] ||
    die 'Run this action from the active HomeCompute release'
  install -d -m 0700 "$state"
  acquire_text_model_runtime_lock /run/homecompute-gb10-text-model/lock 0 false \
    /var/lib/homecompute-qwen27b-qualification/pending.json true
}

smoke() {
  python3 -I - "$url" "$served_name" <<'PY'
import json
import sys
import urllib.request

base, name = sys.argv[1:]
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with client.open(f"{base}/v1/models", timeout=5) as response:
    if name not in {model["id"] for model in json.load(response)["data"]}:
        raise SystemExit("Expected Qwen4 model ID is missing")

body = {
    "model": name,
    "messages": [{"role": "user", "content": "Reply with the single word READY."}],
    "temperature": 0,
    "max_tokens": 32,
    "chat_template_kwargs": {"enable_thinking": False},
}
request = urllib.request.Request(
    f"{base}/v1/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with client.open(request, timeout=90) as response:
    output = json.load(response)
    content = output["choices"][0]["message"].get("content")
    if output.get("model") != name or not isinstance(content, str) or not content.strip():
        raise SystemExit("Qwen4 did not return a usable chat completion")
print(f"{name}: model listing and synthetic chat passed")
PY
}

restore() {
  local old managed
  [[ -f "$previous" ]] || { log 'No cold swap is recorded'; return; }
  old="$(cat -- "$previous")"
  [[ "$old" =~ ^[0-9a-f]{64}$ ]] || die 'The previous container record is invalid'
  [[ "$(docker inspect -f '{{.Id}}' "$predecessor")" == "$old" ]] ||
    die 'The previous Qwen3.8 container identity changed; rollback is still pending'
  managed="$(docker ps -a -q --filter "name=^/$container$" --no-trunc)"
  if [[ -n "$managed" ]]; then
    [[ "$(docker inspect -f '{{index .Config.Labels "homecompute.managed"}}' "$managed")" == qwen4-trial ]] ||
      die 'Conflicting container name; rollback is still pending'
    docker rm -f "$managed" >/dev/null || die 'Could not stop the trial; rollback is still pending'
  fi
  docker start "$old" >/dev/null || die 'Could not restart Qwen3.8; rollback is still pending'
  local deadline=$((SECONDS + 900))
  until curl --noproxy '*' -fsS --max-time 3 "$predecessor_url/health" >/dev/null 2>&1; do
    (( SECONDS < deadline )) || die 'Qwen3.8 has not passed readiness; rollback is still pending'
    sleep 5
  done
  rm -- "$previous"
  log 'The previous Qwen3.8 container passed readiness'
}

rollback_on_failure() {
  local result=$?
  trap - EXIT INT TERM HUP
  if (( result != 0 )); then
    log 'Activation failed. Restoring the previous Qwen3.8 container.'
    restore
  fi
  exit "$result"
}

activate() {
  local image old metrics deadline
  [[ ! -e "$previous" && ! -L "$previous" ]] || die 'Run smoke or restore for the existing trial'
  [[ -z "$(docker ps -a -q --filter "name=^/$container$")" ]] || die 'A container already uses the trial name'
  [[ -f "$cache/prepare.lock" ]] || die 'Run prepare before activating'
  exec 8<"$cache/prepare.lock"
  flock -n 8 || die 'Preparation is still running'
  image="$(prepared_image)" || die 'Prepare the pinned runtime image before activating'
  verify_snapshots
  old="$(docker inspect -f '{{.Id}} {{.State.Running}} {{index .Config.Labels "homecompute.managed"}}' "$predecessor")"
  [[ "$old" =~ ^([0-9a-f]{64})\ true\ flash-next$ ]] || die 'The expected managed Qwen3.8 UltraFast container is not running'
  old="${BASH_REMATCH[1]}"
  metrics="$(curl --noproxy '*' -fsS --max-time 10 "$predecessor_url/metrics")" || die 'Cannot confirm that Qwen3.8 is idle'
  awk '
    /^vllm:num_requests_running[{ ]/ { running++; if ($NF != 0) active++ }
    /^vllm:num_requests_waiting[{ ]/ { waiting++; if ($NF != 0) active++ }
    END { exit !(running && waiting && !active) }
  ' <<<"$metrics" || die 'Qwen3.8 is serving or queued, or its idle metrics are unavailable'

  printf '%s\n' "$old" >"$previous.tmp"
  mv -f -- "$previous.tmp" "$previous"
  trap rollback_on_failure EXIT
  trap 'exit 130' INT TERM HUP
  docker stop "$old" >/dev/null
  docker run --detach --pull never --name "$container" --label homecompute.managed=qwen4-trial \
    --restart unless-stopped --gpus all --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=2g --shm-size=1g --log-driver local \
    --publish "127.0.0.1:$port:8080" --user "$(id -u "$operator"):$(id -g "$operator")" \
    --mount "type=bind,src=$model_dir,dst=/model,readonly" \
    --mount "type=bind,src=$draft_dir,dst=/drafter,readonly" \
    --env HF_HUB_OFFLINE=1 --env "TENSORFOLD_CUDA_MEMORY_LIMIT_GB=$memory_limit" \
    --env "TF_FLASHNEXT_KV_PAGES=$kv_pages" --env TF_FLASHNEXT_DECODE_GRAPH=0 \
    --env TF_FLASHNEXT_TAP=6 --env TF_FLASHNEXT_DENSE_FP8=1 --env TF_FLASHNEXT_HEAD_FP8=1 \
    --env TF_FLASHNEXT_HC_FP8=1 --env TF_FLASHNEXT_POOLED_FP8=1 --env TF_FLASHNEXT_MOE_DECODE_FP8=1 \
    --env TF_FLASHNEXT_CHUNK=4352 "$image" serve /model --name "$served_name" --backend cuda \
    --host 0.0.0.0 --port 8080 --context "$context" --parallel "$parallel" --kv-cache "$kv_dtype" \
    --prompt-cache-gib "$prompt_cache" --max-tokens "$generation_tokens" --no-thinking --drafter /drafter >/dev/null
  deadline=$((SECONDS + 900))
  until curl --noproxy '*' -fsS --max-time 3 "$url/v1/models" >/dev/null 2>&1; do
    [[ "$(docker inspect -f '{{.State.Running}}' "$container")" == true ]] || die 'Qwen4 exited before readiness'
    (( SECONDS < deadline )) || die 'Qwen4 readiness timed out'
    sleep 5
  done
  smoke
  trap - EXIT INT TERM HUP
  log "Running at $url/v1 with image $image"
}

case "$command" in
  help|-h|--help) usage; exit 0 ;;
  prepare|activate|smoke|status|restore) [[ $# == 1 ]] || { usage >&2; exit 2; } ;;
  *) usage >&2; exit 2 ;;
esac
[[ "$(hostname -s)" == home-spark && "$(uname -m)" == aarch64 ]] || die 'Run on the ARM64 home-spark host'
load_trial
case "$command" in
  prepare) prepare ;;
  activate) require_active_root; activate ;;
  smoke) smoke ;;
  status)
    printf 'model: %s@%s\ndrafter: %s@%s\n' "$model_id" "$model_revision" "$draft_id" "$draft_revision"
    printf 'prepared image: %s\n' "$(prepared_image || printf 'pending')"
    docker ps -a --filter "name=^/$container$" --filter "name=^/$predecessor$" \
      --format '{{.Names}} {{.Image}} {{.Status}} {{.Ports}}'
    ;;
  restore) require_active_root; restore ;;
esac
