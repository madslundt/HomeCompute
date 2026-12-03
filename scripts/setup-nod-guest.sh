#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

action="${1:-}"
if [[ $# != 1 || ! "$action" =~ ^(install|upgrade|reconfigure|status|verify|stop|(enable|disable)-(hermes|openbot))$ ]]; then
  printf 'Usage: sudo bash scripts/setup-nod-guest.sh install|upgrade|reconfigure|status|verify|stop|enable-hermes|disable-hermes|enable-openbot|disable-openbot\n' >&2
  exit 2
fi
if [[ $EUID != 0 || $(hostname) != homecompute-nod ]]; then
  printf 'Run as root in the dedicated homecompute-nod guest.\n' >&2
  exit 1
fi

release="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
version=0.10.5
upstream="/opt/homecompute-nod-v$version"
project_name=homecompute-nod-v0105
legacy=/opt/homecompute-nod
state=/var/lib/homecompute-nod
project="$upstream/deployment/self-host"
revision=407cc0526bb99612d37700005ec452c76009edb6
bridge="$state/hermes-bridge"
bridge_source="$bridge/src-v$version"
base_override="$release/deploy/nod/compose.override.yaml"
base_compose=(docker compose --project-name "$project_name"
  --env-file "$project/.env" --env-file "$state/model.env"
  -f "$project/compose.yaml" -f "$base_override")

if [[ $action == install || $action == upgrade ]]; then
  install -d -m 0700 "$state"
  exec 9>"$state/deploy.lock"
  flock -n 9
  [[ -f "$state/model.env" && ! -L "$state/model.env" && $(stat -c '%a:%u' "$state/model.env") == 600:0 ]]
  [[ -s "$state/gateway-ca.crt" && ! -L "$state/gateway-ca.crt" ]]
  if ! command -v docker >/dev/null || ! docker compose version >/dev/null; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 git ca-certificates
  fi
  systemctl start docker.service
  if [[ ! -e "$upstream" ]]; then
    scratch="$(mktemp -d /opt/.homecompute-nod.XXXXXX)"
    trap 'rm -rf -- "$scratch"' EXIT
    git clone --depth 1 --branch "nod-v$version" https://github.com/n8n-io/nod.git "$scratch/source"
    [[ $(git -C "$scratch/source" rev-parse HEAD) == "$revision" ]]
    mv "$scratch/source" "$upstream"
  fi
fi

[[ $(git -C "$upstream" rev-parse HEAD) == "$revision" ]]
[[ -z $(git -C "$upstream" status --porcelain --untracked-files=no) ]]
unset NOD_ENV_FILE NOD_BIND_ADDRESS NOD_PUBLIC_URL NOD_IMAGE_TAG PORT
unset LLM_PROVIDER LLM_MODEL OPENAI_COMPATIBLE_BASE_URL OPENAI_COMPATIBLE_API_KEY
export NOD_IMAGE_TAG="homecompute-$version"
export PORT=4310 NOD_BIND_ADDRESS=10.77.60.2 NOD_PUBLIC_URL=https://nod.home.arpa

if [[ $action == stop || $action == reconfigure || $action == enable-* || $action == disable-* ]]; then
  exec 9>"$state/deploy.lock"
  flock -n 9
fi

validate_token() {
  local file="$1" name="$2"
  [[ -f "$file" && ! -L "$file" && $(stat -c '%a:%u:%h' "$file") == 600:0:1 ]] &&
    [[ $(wc -c < "$file") -eq $(("${#name}" + 49)) ]] &&
    LC_ALL=C grep -qxE "$name=nod_[A-Za-z0-9_-]{43}" "$file"
}

configure_bridge() {
  local hermes="$1" openbot="$2"
  local schedules="$bridge/openbot-schedules.json"
  compose=("${base_compose[@]}")
  export NOD_DELEGATION_HERMES_ENV=/dev/null NOD_DELEGATION_OPENBOT_ENV=/dev/null
  export NOD_DELEGATION_SCHEDULES_JSON=
  if [[ $hermes == no && $openbot == no ]]; then
    return
  fi
  [[ -d "$bridge" && ! -L "$bridge" && $(stat -c '%a:%u' "$bridge") == 700:0 ]]
  if [[ $hermes == yes ]]; then
    validate_token "$bridge/token.env" HOMECOMPUTE_NOD_BRIDGE_TOKEN
    NOD_DELEGATION_HERMES_ENV="$bridge/token.env"
  fi
  if [[ $openbot == yes ]]; then
    validate_token "$bridge/openbot.env" HOMECOMPUTE_NOD_OPENBOT_TOKEN
    NOD_DELEGATION_OPENBOT_ENV="$bridge/openbot.env"
    if [[ -e "$schedules" || -L "$schedules" ]]; then
      [[ -f "$schedules" && ! -L "$schedules" && $(stat -c '%a:%u:%h' "$schedules") == 600:0:1 &&
         $(wc -c < "$schedules") -le 8192 ]] || {
        printf 'The Nod schedule allowlist must be a private root-owned file of at most 8192 bytes.\n' >&2
        exit 1
      }
      NOD_DELEGATION_SCHEDULES_JSON="$(< "$schedules")"
    fi
  fi
  if [[ $hermes == yes && $openbot == yes ]] &&
     cmp -s <(cut -d= -f2 "$bridge/token.env") <(cut -d= -f2 "$bridge/openbot.env"); then
    printf 'Nod delegates require distinct credentials.\n' >&2
    exit 1
  fi
  compose+=(-f "$release/deploy/nod/hermes.override.yaml")
}

recreate_server() {
  "${compose[@]}" config --quiet &&
    "${compose[@]}" up -d --no-build --no-deps --wait --wait-timeout 180 server
}

render_bridge() (
  local temporary file
  temporary=$(mktemp -d "$bridge/.render.XXXXXX")
  trap 'rm -rf -- "$temporary"' EXIT
  bridge_files=(src/server/app.ts src/server/access.ts src/server/thread.ts src/runtime/index.ts)
  for file in "${bridge_files[@]}" src/ports/agent.ts; do
    mkdir -p "$temporary/$(dirname "$file")"
    git -C "$upstream" show "$revision:$file" > "$temporary/$file"
  done
  (cd "$temporary" && git apply --unidiff-zero --check "$release/deploy/nod/hermes-bridge.patch" &&
    git apply --unidiff-zero "$release/deploy/nod/hermes-bridge.patch")
  install -m 0444 "$release/deploy/nod/homecompute-hermes.ts" "$temporary/src/server/homecompute-hermes.ts"
  local files=("${bridge_files[@]}" src/server/homecompute-hermes.ts)
  if [[ -d "$bridge_source" ]]; then
    for file in "${files[@]}"; do
      cmp -s "$temporary/$file" "$bridge_source/$file" || {
        printf 'Applied Nod bridge sources differ. Inspect the installed bridge before replacing it.\n' >&2
        exit 1
      }
    done
  else
    for file in "${files[@]}"; do chmod 0444 "$temporary/$file"; done
    mv -T "$temporary" "$bridge_source"
  fi
)

upgrade_v076() (
  legacy_pin=e697ec36504826bb3151907f457e4498fb95cedc
  old_project="$legacy/deployment/self-host"
  old=(docker compose --project-name homecompute-nod --env-file "$old_project/.env" -f "$old_project/compose.yaml")
  if [[ -f "$state/upgrade-v$version.complete" ]]; then
    bash "$release/scripts/setup-nod-guest.sh" verify
    exit
  fi
  [[ $(git -C "$legacy" rev-parse HEAD) == "$legacy_pin" ]]
  [[ -z $(git -C "$legacy" status --porcelain --untracked-files=no) ]]
  [[ ! -e "$project/.env" ]]
  [[ -z $(docker ps --all --quiet --filter "label=com.docker.compose.project=$project_name") ]]
  [[ -z $(docker volume ls --quiet --filter "label=com.docker.compose.project=$project_name") ]]
  for image in nod-server nod-workspace nod-browser; do
    docker image inspect "$image:$NOD_IMAGE_TAG" >/dev/null
  done
  if [[ $hermes == yes || $openbot == yes ]]; then render_bridge; fi
  # Render the new stack before the pause, using the existing private settings.
  local overrides=(-f "$base_override")
  if [[ $hermes == yes || $openbot == yes ]]; then
    overrides+=(-f "$release/deploy/nod/hermes.override.yaml")
  fi
  NOD_ENV_FILE="$old_project/.env" docker compose --project-name "$project_name" \
    --env-file "$old_project/.env" --env-file "$state/model.env" \
    -f "$project/compose.yaml" "${overrides[@]}" config --quiet
  idle() {
    local busy
    busy=$("${old[@]}" exec -T postgres psql -XAt -v ON_ERROR_STOP=1 -U nod -d nod \
      -c "SELECT count(*) FROM turns WHERE status IN ('queued','running')")
    [[ $busy == 0 ]] || { echo 'Nod is processing work. Retry when idle.' >&2; return 1; }
  }
  [[ $(docker inspect --format '{{.State.Health.Status}}' homecompute-nod-server-1) == healthy ]]
  idle
  recovery=$(mktemp -d "$state/upgrade-v$version.XXXXXX")
  # Keep the original containers, mounted sources, image tags and volumes for rollback.
  # Do not create/reconcile that stack from bare upstream Compose.
  # The EXIT trap invokes this function on every cutover failure.
  # shellcheck disable=SC2317,SC2329
  resume_previous() {
    local result=$?
    trap - EXIT HUP INT TERM
    if [[ -e "$project/.env" ]]; then
      "${compose[@]}" stop || { echo 'Could not stop the candidate; previous stack remains stopped.' >&2; exit 1; }
    fi
    "${old[@]}" start || result=1
    exit "$result"
  }
  trap resume_previous EXIT
  trap 'exit 1' HUP INT TERM
  "${old[@]}" stop server
  idle
  sh "$old_project/backup.sh" "$recovery/backup"
  [[ $(< "$recovery/backup/source-commit") == "$legacy_pin" ]]
  for archive in "$recovery/backup/"*.tar.gz; do gzip -t "$archive"; done
  "${old[@]}" stop
  # The upstream restore must run from the exact version that created the backup.
  # It imports into five new volumes and rewrites only the project name in .env.
  git -C "$legacy" archive "$legacy_pin" deployment/self-host | tar -x -C "$recovery"
  restore="$recovery/deployment/self-host"
  printf '%s\n' "$legacy_pin" > "$restore/source-revision"
  sh "$restore/restore.sh" "$recovery/backup" "$project_name"
  install -m 0600 "$restore/.env" "$project/.env"
  "${compose[@]}" config --quiet
  "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300
  bash "$release/scripts/setup-nod-guest.sh" verify
  printf '%s\n' "$recovery" > "$state/upgrade-v$version.complete"
  trap - EXIT HUP INT TERM
  printf 'Nod upgraded. Retained the original project and a private backup at %s.\n' "$recovery"
)

prior_hermes=no prior_openbot=no
[[ ! -f "$bridge/enabled" ]] || prior_hermes=yes
[[ ! -f "$bridge/openbot-enabled" ]] || prior_openbot=yes
hermes="$prior_hermes" openbot="$prior_openbot"
case "$action" in
  enable-hermes) hermes=yes; marker="$bridge/enabled" ;;
  disable-hermes) hermes=no; marker="$bridge/enabled" ;;
  enable-openbot) openbot=yes; marker="$bridge/openbot-enabled" ;;
  disable-openbot) openbot=no; marker="$bridge/openbot-enabled" ;;
esac
if [[ $action != enable-* && $action != disable-* ]]; then
  configure_bridge "$hermes" "$openbot"
fi

case "$action" in
  install)
    if [[ -d "$legacy" && ! -s "$project/.env" ]]; then
      echo 'Use upgrade for the existing Nod installation.' >&2
      exit 1
    fi
    if [[ $hermes == yes || $openbot == yes ]]; then render_bridge; fi
    COMPOSE_PROJECT_NAME="$project_name" sh "$project/setup.sh"
    "${compose[@]}" config --quiet
    "${compose[@]}" up -d --build --wait --wait-timeout 300
    ;;
  upgrade)
    upgrade_v076
    ;;
  reconfigure)
    recreate_server
    ;;
  enable-hermes|enable-openbot)
    configure_bridge "$hermes" "$openbot"
    render_bridge
    if ! recreate_server; then
      configure_bridge "$prior_hermes" "$prior_openbot"
      recreate_server
      exit 1
    fi
    install -m 0600 /dev/null "$marker"
    ;;
  disable-hermes|disable-openbot)
    if [[ -f "$marker" ]]; then
      configure_bridge "$hermes" "$openbot"
      if ! recreate_server; then
        configure_bridge "$prior_hermes" "$prior_openbot"
        recreate_server
        exit 1
      fi
      rm -- "$marker"
    fi
    ;;
  status)
    "${compose[@]}" ps
    ;;
  verify)
    "${compose[@]}" exec -T server node --input-type=module - <<'JS'
import assert from 'node:assert/strict';
import { request } from 'node:http';
const base = process.env.OPENAI_COMPATIBLE_BASE_URL;
const headers = { Authorization: `Bearer ${process.env.OPENAI_COMPATIBLE_API_KEY}` };
assert.equal(process.env.LLM_PROVIDER, 'compatible');
assert.equal(process.env.LLM_MODEL, 'automation-moe');
assert.equal(base, 'https://ai.home.arpa:8444/v1');
const config = await new Promise((resolve, reject) => {
  const probe = request({
    hostname: '127.0.0.1', port: 4310, path: '/api/configuration',
    headers: { Host: 'nod.home.arpa', Authorization: 'Bearer ' + process.env.NOD_AUTH_TOKEN },
    signal: AbortSignal.timeout(10000),
  }, (res) => {
    let body = '';
    res.setEncoding('utf8');
    res.on('data', chunk => { body += chunk; });
    res.on('end', () => resolve({ status: res.statusCode, body }));
    res.on('error', reject);
  });
  probe.on('error', reject);
  probe.end();
});
assert.equal(config.status, 200);
const selected = JSON.parse(config.body);
assert.deepEqual([selected.provider, selected.model, selected.llmReady], ['compatible', 'automation-moe', true]);
const models = await fetch(`${base}/models`, { headers });
assert.equal(models.status, 200);
assert.deepEqual((await models.json()).data.map(({id}) => id), ['automation-moe']);
assert.equal((await fetch(`${base}/models`)).status, 401);
assert.equal((await fetch(new URL('/healthz', base), { headers })).status, 404);
const completion = await fetch(base + '/chat/completions', {
  method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' },
  body: JSON.stringify({ model: selected.model, messages: [{ role: 'user', content: 'Reply with the single word READY.' }],
    max_tokens: 256, temperature: 0 }), signal: AbortSignal.timeout(180000),
});
assert.equal(completion.status, 200);
const reply = await completion.json();
assert.ok(reply.choices?.[0]?.message?.content?.trim());
console.log('Nod selected the local automation-moe provider and received a chat completion.');
console.log('Nod server container verified TLS, restricted model discovery and unauthenticated denial.');
const n8n = 'https://n8n.home.arpa';
const discovery = await fetch(`${n8n}/.well-known/oauth-protected-resource/mcp-server/http`);
assert.equal(discovery.status, 200);
const metadata = await discovery.json();
assert.equal(metadata.resource, `${n8n}/mcp-server/http`);
assert.ok(metadata.scopes_supported.includes('workflow:read'));
assert.equal((await fetch(`${n8n}/mcp-server/http`)).status, 401);
assert.equal((await fetch(`${n8n}/rest/settings`)).status, 404);
console.log('Nod server verified private n8n OAuth discovery, MCP authentication and editor isolation.');
const delegates = [
  ['hermes', process.env.HOMECOMPUTE_NOD_BRIDGE_TOKEN, process.env.HOMECOMPUTE_NOD_OPENBOT_TOKEN],
  ['openbot', process.env.HOMECOMPUTE_NOD_OPENBOT_TOKEN, process.env.HOMECOMPUTE_NOD_BRIDGE_TOKEN],
];
function list(delegate, token) {
  // The relay sets a specific Host. Fetch uses the URL host on this Node build.
  const body = JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' });
  return new Promise((resolve, reject) => {
    const probe = request({
      hostname: '127.0.0.1',
      port: 4310,
      path: `/mcp/${delegate}-nod`,
      method: 'POST',
      timeout: 5000,
      headers: {
        Host: 'homecompute-capabilities.home.arpa',
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(body),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    }, (response) => {
      let data = '';
      response.setEncoding('utf8');
      response.on('data', (chunk) => { data += chunk; });
      response.on('error', reject);
      response.on('end', () => resolve({ status: response.statusCode, data }));
    });
    probe.on('timeout', () => probe.destroy(new Error('Nod bridge probe timed out')));
    probe.on('error', reject);
    probe.end(body);
  });
}
for (const [delegate, bridge, other] of delegates) {
  if (!bridge) continue;
  assert.equal((await list(delegate)).status, 401);
  assert.equal((await list(delegate, process.env.NOD_AUTH_TOKEN)).status, 401);
  if (other) assert.equal((await list(delegate, other)).status, 401);
  const response = await list(delegate, bridge);
  assert.equal(response.status, 200);
  const expected = ['nod_submit', 'nod_status'];
  if (delegate === 'openbot') expected.push('nod_schedule_result');
  assert.deepEqual(JSON.parse(response.data).result.tools.map(({name}) => name), expected);
  console.log(`Nod ${delegate} bridge verified independent authentication and the bounded tool list.`);
}
JS
    [[ $(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 --header "Host: nod.home.arpa" http://10.77.60.2:4310/) == 200 ]]
    printf 'Nod web app answered on its private guest address.\n'
    ;;
  stop)
    "${compose[@]}" stop
    ;;
esac
