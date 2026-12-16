#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck disable=SC1091
source "$script_dir/lib/config.sh"
catalog="$script_dir/../config/model-catalog.json"
state=/var/lib/homecompute-qwen4-trial
previous="$state/previous-container"
context_previous="$state/context.previous-container"
context_pending="$state/context.pending-container"
controller=homecompute-comfyui-control.service
controller_config=/etc/homecompute/image-mode.json
controller_backup="$state/image-mode.previous.json"
controller_status=http://127.0.0.1:8189/control/api
controller_proxy=http://127.0.0.1:18400
operator=madslundt
container=homecompute-qwen4-trial
predecessor=qwen38-flash-ultrafast
predecessor_url=http://127.0.0.1:18300
command="${1:-help}"
interrupt=false

die() { printf 'Qwen4 trial: %s\n' "$*" >&2; exit 1; }
log() { printf 'Qwen4 trial: %s\n' "$*"; }
usage() {
  printf '%s\n' 'Usage: setup-compute-qwen4-trial.sh {prepare|activate [--interrupt]|reconfigure|test-four-streams|restore-context|smoke|status|restore}' \
    'Prepare runs as the Spark operator. Lifecycle changes run as root from the active release.'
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
def chat(payload):
    request = urllib.request.Request(
        f"{base}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with client.open(request, timeout=90) as response:
        result = json.load(response)
    if result.get("model") != name:
        raise SystemExit("Qwen4 responded with an unexpected model ID")
    return result["choices"][0]["message"]


content = chat(body).get("content")
if not isinstance(content, str) or not content.strip():
    raise SystemExit("Qwen4 did not return a usable chat completion")
body.update(
    max_tokens=192,
    messages=[{"role": "user", "content": "Call report_status with status set to ready."}],
    tool_choice="required",
    tools=[{"type": "function", "function": {
        "name": "report_status",
        "description": "Report a status.",
        "parameters": {
            "type": "object",
            "properties": {"status": {"type": "string", "enum": ["ready"]}},
            "required": ["status"],
            "additionalProperties": False,
        },
    }}],
)
calls = chat(body).get("tool_calls", [])
if (len(calls) != 1 or calls[0]["function"]["name"] != "report_status"
        or json.loads(calls[0]["function"]["arguments"]) != {"status": "ready"}):
    raise SystemExit("Qwen4 did not return the required synthetic tool call")
print(f"{name}: model listing, synthetic chat and required tool call passed")
PY
}

install_controller_config() {
  local source="$1" temporary
  temporary="$(mktemp "$controller_config.qwen4.XXXXXXXX")"
  install -m 0600 "$source" "$temporary"
  mv -Tf -- "$temporary" "$controller_config"
}

controller_ready() {
  curl --noproxy '*' -fsS --max-time 5 "$controller_status/llm-status" |
    jq -e '.available and .state == "ready"' >/dev/null
}

restore() {
  local old managed
  [[ -f "$previous" ]] || { log 'No cold swap is recorded'; return; }
  old="$(cat -- "$previous")"
  [[ "$old" =~ ^[0-9a-f]{64}$ ]] || die 'The previous container record is invalid'
  [[ "$(docker inspect -f '{{.Id}}' "$predecessor")" == "$old" ]] ||
    die 'The previous Qwen3.8 container identity changed; rollback is still pending'
  [[ -f "$controller_backup" ]] || die 'The previous controller configuration is missing'
  systemctl stop "$controller" || die 'Could not stop the controller; rollback is still pending'
  managed="$(docker ps -a -q --filter "name=^/$container$" --no-trunc)"
  if [[ -n "$managed" ]]; then
    [[ "$(docker inspect -f '{{index .Config.Labels "homecompute.managed"}}' "$managed")" == qwen4-trial ]] ||
      die 'Conflicting container name; rollback is still pending'
    docker rm -f "$managed" >/dev/null || die 'Could not stop the trial; rollback is still pending'
  fi
  install_controller_config "$controller_backup"
  docker start "$old" >/dev/null || die 'Could not restart Qwen3.8; rollback is still pending'
  local deadline=$((SECONDS + 900))
  until curl --noproxy '*' -fsS --max-time 3 "$predecessor_url/health" >/dev/null 2>&1; do
    (( SECONDS < deadline )) || die 'Qwen3.8 has not passed readiness; rollback is still pending'
    sleep 5
  done
  systemctl start "$controller" || die 'Could not restore the controller; rollback is still pending'
  deadline=$((SECONDS + 30))
  until controller_ready 2>/dev/null; do
    (( SECONDS < deadline )) || die 'The restored controller has not passed readiness'
    sleep 2
  done
  rm -- "$previous"
  rm -f -- "$controller_backup" "$state/image-mode.qwen4.json"
  log 'The previous Qwen3.8 container and private proxy passed readiness'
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

start_trial() {
  local image="$1" streams="${2:-$parallel}"
  docker run --detach --pull never --name "$container" --label homecompute.managed=qwen4-trial \
    --restart no --gpus all --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=2g --shm-size=1g --log-driver local \
    --publish "127.0.0.1:$port:8080" --user "$(id -u "$operator"):$(id -g "$operator")" \
    --mount "type=bind,src=$model_dir,dst=/model,readonly" \
    --mount "type=bind,src=$draft_dir,dst=/drafter,readonly" \
    --env HF_HUB_OFFLINE=1 --env "TENSORFOLD_CUDA_MEMORY_LIMIT_GB=$memory_limit" \
    --env "TF_FLASHNEXT_KV_PAGES=$kv_pages" --env TF_FLASHNEXT_DECODE_GRAPH=0 \
    --env TF_FLASHNEXT_TAP=6 --env TF_FLASHNEXT_DENSE_FP8=1 --env TF_FLASHNEXT_HEAD_FP8=1 \
    --env TF_FLASHNEXT_HC_FP8=1 --env TF_FLASHNEXT_POOLED_FP8=1 --env TF_FLASHNEXT_MOE_DECODE_FP8=1 \
    --env TF_FLASHNEXT_CHUNK=4352 "$image" serve /model --name "$served_name" --backend cuda \
    --host 0.0.0.0 --port 8080 --context "$context" --parallel "$streams" --kv-cache "$kv_dtype" \
    --prompt-cache-gib "$prompt_cache" --max-tokens "$generation_tokens" --no-thinking \
    --no-update-check --snapshot-dir none --max-snapshots 0 --drafter /drafter >/dev/null
}

wait_trial() {
  local deadline=$((SECONDS + 900))
  until curl --noproxy '*' -fsS --max-time 3 "$url/v1/models" >/dev/null 2>&1; do
    [[ "$(docker inspect -f '{{.State.Running}}' "$container")" == true ]] || die 'Qwen4 exited before readiness'
    (( SECONDS < deadline )) || die 'Qwen4 readiness timed out'
    sleep 5
  done
}

check_trial_context() {
  wait_trial
  curl --noproxy '*' -fsS --max-time 5 "$url/v1/models" |
    jq -e --arg model "$served_name" --argjson context "$context" \
      'any(.data[]; .id == $model and .context_length == $context)' >/dev/null ||
    die 'Qwen4 did not advertise the configured context window'
}

qualify_trial() {
  check_trial_context
  smoke
  if (( context >= 524288 )); then
    log 'Checking a synthetic prompt near the configured context limit'
    long_context_smoke
  fi
}

start_proxy() {
  systemctl start "$controller"
  local deadline=$((SECONDS + 30))
  until controller_ready 2>/dev/null; do
    (( SECONDS < deadline )) || die 'Qwen4 proxy readiness timed out'
    sleep 2
  done
  curl --noproxy '*' -fsS --max-time 5 "$controller_proxy/v1/models" |
    jq -e --arg model "$served_name" 'any(.data[]; .id == $model)' >/dev/null ||
    die 'The private proxy did not advertise Qwen4'
}

long_context_smoke() {
  python3 -I - "$url" "$served_name" "$context" <<'PY'
import json
import sys
import urllib.request

base, name, context = sys.argv[1:]
context = int(context)
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
needle = "LIME-7329"
# The pinned Qwen tokenizer encodes each occurrence as two tokens.
padding = " pebble" * (context * 47 // 200)
body = {
    "model": name,
    "messages": [{
        "role": "user",
        "content": (
            f"Remember the test code {needle}. The following repeated words are padding.\n"
            f"{padding}\n{padding}\nWhat was the test code? Reply with only the exact code."
        ),
    }],
    "temperature": 0,
    "max_tokens": 32,
    "chat_template_kwargs": {"enable_thinking": False},
}
request = urllib.request.Request(
    f"{base}/v1/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with client.open(request, timeout=600) as response:
    result = json.load(response)
prompt_tokens = result.get("usage", {}).get("prompt_tokens", 0)
if result.get("model") != name or not context * 9 // 10 <= prompt_tokens < context:
    raise SystemExit(f"Unexpected model or long-context prompt size: {prompt_tokens}")
answer = result["choices"][0]["message"].get("content") or ""
if answer.strip().strip(chr(96)) != needle:
    raise SystemExit("Qwen4 did not recall the synthetic long-context test code")
print(f"{name}: recalled the test code from a {prompt_tokens:,}-token prompt")
PY
}

require_qwen4_controller() {
  [[ -f "$previous" && -f "$controller_config" && ! -L "$controller_config" &&
     "$(stat -c '%u:%a' "$controller_config")" == 0:600 ]] ||
    die 'The existing Qwen4 trial or trusted controller configuration is missing'
  jq -e --arg container "$container" --arg url "$url" \
    '.default_text.container == $container and .default_text.base_url == $url' "$controller_config" >/dev/null ||
    die 'The text controller does not point to this Qwen4 trial'
}

wait_idle_qwen4() {
  local deadline=$((SECONDS + 300)) idle=0
  log 'Waiting for an idle Qwen4 backend and private proxy'
  while (( SECONDS < deadline )); do
    if curl --noproxy '*' -fsS --max-time 5 "$controller_status/status" |
        jq -e '.mode == "text" and .text_running and .text_ready and (.comfy_running | not)' >/dev/null &&
       curl --noproxy '*' -fsS --max-time 5 "$controller_status/llm-status" |
        jq -e '.available and .active_requests == 0' >/dev/null &&
       curl --noproxy '*' -fsS --max-time 5 "$url/metrics" |
        awk '
          $1 == "tensorfold:requests_running" { running = 1; requests += $2 }
          $1 == "tensorfold:requests_waiting" { waiting = 1; requests += $2 }
          END { exit !(running && waiting && requests == 0) }
        '; then
      idle=$((idle + 1))
      (( idle < 2 )) || return 0
    else
      idle=0
    fi
    sleep 2
  done
  die 'Could not verify an idle Qwen4 backend within five minutes; the current container was left running'
}

context_backup_name() {
  local old="$1"
  printf '%s-before-%s\n' "$container" "${old:0:16}"
}

restore_context() {
  local record="$1" old backup name installed
  old="$(cat -- "$record")"
  [[ "$old" =~ ^[0-9a-f]{64}$ ]] || die 'Invalid previous Qwen4 container identity'
  backup="$(context_backup_name "$old")"
  name="$(docker inspect -f '{{.Name}} {{index .Config.Labels "homecompute.managed"}}' "$old")"
  [[ "$name" == "/$backup qwen4-trial" || "$name" == "/$container qwen4-trial" ]] ||
    die 'The retained Qwen4 container identity changed; recovery is pending'
  systemctl stop "$controller"
  installed="$(docker ps -a -q --filter "name=^/$container$" --no-trunc)"
  if [[ -n "$installed" && "$installed" != "$old" ]]; then
    [[ "$(docker inspect -f '{{index .Config.Labels "homecompute.managed"}}' "$installed")" == qwen4-trial ]] ||
      die 'Conflicting container name; context recovery is pending'
    docker rm -f "$installed" >/dev/null
  fi
  if [[ "$name" == "/$backup qwen4-trial" ]]; then
    docker rename "$old" "$container"
  fi
  docker start "$old" >/dev/null
  wait_trial
  start_proxy
  rm -- "$record"
  log 'Restored the previous Qwen4 container and verified the private proxy'
}

rollback_context_on_failure() {
  local result=$?
  trap - EXIT INT TERM HUP
  if (( result != 0 )); then
    log 'Context change failed. Restoring the previous Qwen4 container.'
    restore_context "$context_pending"
  fi
  exit "$result"
}

require_context_change() {
  [[ ! -e "$context_pending" ]] || die 'Run restore-context for the interrupted context change'
  require_qwen4_controller
  verify_snapshots
}

running_trial_id() {
  local image="$1" old
  old="$(docker inspect -f '{{.Id}} {{.State.Running}} {{.Image}} {{index .Config.Labels "homecompute.managed"}}' "$container")"
  [[ "$old" =~ ^([0-9a-f]{64})\ true\ "$image"\ qwen4-trial$ ]] ||
    die 'The expected managed Qwen4 image is not running'
  printf '%s\n' "${BASH_REMATCH[1]}"
}

start_context_change() {
  local image="$1" old="$2" streams="$3"
  wait_idle_qwen4
  printf '%s\n' "$old" >"$context_pending.tmp"
  mv -f -- "$context_pending.tmp" "$context_pending"
  trap rollback_context_on_failure EXIT
  trap 'exit 130' INT TERM HUP
  systemctl stop "$controller"
  docker stop "$old" >/dev/null
  docker rename "$old" "$(context_backup_name "$old")"
  start_trial "$image" "$streams"
}

reconfigure() {
  local image old advertised deployed_streams
  require_context_change
  image="$(prepared_image)" || die 'The pinned Qwen4 image is missing'
  old="$(running_trial_id "$image")"
  advertised="$(curl --noproxy '*' -fsS --max-time 5 "$url/v1/models" |
    jq -er --arg model "$served_name" '.data[] | select(.id == $model) | .context_length')"
  deployed_streams="$(running_trial_streams "$old")"
  if [[ "$advertised" == "$context" && "$deployed_streams" == "$parallel" ]]; then
    log "Already serving $context tokens with $parallel streams"
    return
  fi
  start_context_change "$image" "$old" "$parallel"
  qualify_trial
  start_proxy
  mv -f -- "$context_pending" "$context_previous"
  trap - EXIT INT TERM HUP
  log "Serving $context tokens with $parallel streams. The previous Qwen4 container is retained."
}

running_trial_streams() {
  docker inspect -f '{{json .Config.Cmd}}' "$1" |
    jq -er 'index("--parallel") as $flag | select($flag != null) | .[$flag + 1]'
}

test_four_streams() {
  local image old
  [[ "$context" == 524288 && "$parallel" == 2 ]] ||
    die 'The four-stream test requires a 512K two-stream catalog baseline'
  require_context_change
  image="$(prepared_image)" || die 'The pinned Qwen4 image is missing'
  old="$(running_trial_id "$image")"
  [[ "$(running_trial_streams "$old")" == 2 ]] || die 'The live baseline does not use two streams'
  check_trial_context
  start_context_change "$image" "$old" 4
  check_trial_context
  smoke
  python3 -I "$script_dir/qwen4-four-stream-check.py" "$url" "$served_name"
  trap - EXIT INT TERM HUP
  restore_context "$context_pending"
}

activate() {
  local image old metrics counts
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
  systemctl is-active --quiet "$controller" || die 'The text controller is not active'
  curl --noproxy '*' -fsS --max-time 5 "$controller_status/status" |
    jq -e '.mode == "text" and .text_running and .text_ready and (.comfy_running | not)' >/dev/null ||
    die 'The text controller is not in its healthy text mode'
  [[ -f "$controller_config" && ! -L "$controller_config" &&
     "$(stat -c '%u:%a' "$controller_config")" == 0:600 ]] || die 'Untrusted text controller configuration'
  jq -e --arg old "$predecessor" --arg url "$predecessor_url" \
    '.default_text.container == $old and .default_text.base_url == $url' "$controller_config" >/dev/null ||
    die 'The text controller does not own the expected Qwen3.8 endpoint'

  metrics="$(curl --noproxy '*' -fsS --max-time 10 "$predecessor_url/metrics")" || die 'Cannot read Qwen3.8 request metrics'
  counts="$(awk '
    /^vllm:num_requests_running[{ ]/ { running++; active += $NF }
    /^vllm:num_requests_waiting[{ ]/ { waiting++; queued += $NF }
    END { if (!running || !waiting) exit 1; printf "%d %d", active, queued }
  ' <<<"$metrics")" || die 'Qwen3.8 request metrics are unavailable'
  if [[ "$counts" != '0 0' ]]; then
    [[ "$interrupt" == true ]] || die 'Qwen3.8 is busy; wait for its queue or explicitly authorize --interrupt'
    log "Authorized interruption with request counts (running queued) $counts"
  fi

  install -m 0600 "$controller_config" "$controller_backup"
  jq -e --arg container "$container" --arg url "$url" --arg name "$served_name" \
    '.default_text = {container:$container, base_url:$url, display_name:$name, health_path:"/v1/models"}'     "$controller_backup" >"$state/image-mode.qwen4.json"
  printf '%s\n' "$old" >"$previous.tmp"
  mv -f -- "$previous.tmp" "$previous"
  trap rollback_on_failure EXIT
  trap 'exit 130' INT TERM HUP
  systemctl stop "$controller"
  docker stop "$old" >/dev/null
  start_trial "$image"
  qualify_trial
  install_controller_config "$state/image-mode.qwen4.json"
  start_proxy
  trap - EXIT INT TERM HUP
  log "Running at $url/v1 through the private text controller with image $image"
}

case "$command" in
  help|-h|--help) usage; exit 0 ;;
  activate)
    if [[ $# == 2 && "$2" == --interrupt ]]; then
      interrupt=true
    elif [[ $# != 1 ]]; then
      usage >&2; exit 2
    fi
    ;;
  prepare|reconfigure|test-four-streams|restore-context|smoke|status|restore) [[ $# == 1 ]] || { usage >&2; exit 2; } ;;
  *) usage >&2; exit 2 ;;
esac
[[ "$(hostname -s)" == home-spark && "$(uname -m)" == aarch64 ]] || die 'Run on the ARM64 home-spark host'
load_trial
case "$command" in
  prepare) prepare ;;
  activate) require_active_root; activate ;;
  reconfigure) require_active_root; reconfigure ;;
  test-four-streams) require_active_root; test_four_streams ;;
  restore-context)
    require_active_root
    require_qwen4_controller
    if [[ -f "$context_pending" ]]; then
      restore_context "$context_pending"
    elif [[ -f "$context_previous" ]]; then
      wait_idle_qwen4
      mv -f -- "$context_previous" "$context_pending"
      restore_context "$context_pending"
    else
      log 'No previous Qwen4 context is recorded'
    fi
    ;;
  smoke) smoke ;;
  status)
    printf 'model: %s@%s\ndrafter: %s@%s\n' "$model_id" "$model_revision" "$draft_id" "$draft_revision"
    printf 'prepared image: %s\n' "$(prepared_image || printf 'pending')"
    printf 'catalog context: %s tokens, %s streams\n' "$context" "$parallel"
    effective_context="$(curl --noproxy '*' -fsS --max-time 5 "$url/v1/models" 2>/dev/null |
      jq -er --arg model "$served_name" '.data[] | select(.id == $model) | .context_length' || printf 'unavailable')"
    printf 'served context: %s\n' "$effective_context"
    docker ps -a --filter "name=^/$container$" --filter "name=^/$predecessor$" \
      --format '{{.Names}} {{.Image}} {{.Status}} {{.Ports}}'
    ;;
  restore)
    require_active_root
    [[ ! -e "$context_pending" ]] || die 'Run restore-context before restoring Qwen3.8'
    restore
    ;;
esac
