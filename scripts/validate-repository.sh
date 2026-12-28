#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
temporary_root="$(mktemp -d "${TMPDIR:-/tmp}/homecompute-validation.XXXXXX")"
trap 'rm -rf -- "$temporary_root"' EXIT

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    printf '[validate] missing required command: %s\n' "$1" >&2
    exit 1
  }
}

for command_name in bash shellcheck jq docker python3 rg; do
  require_command "$command_name"
done
docker compose version >/dev/null

printf '[validate] NixOS/Home Manager boundaries\n'
obsolete_paths=(
  "$REPO_ROOT/scripts/setup-control-plane.sh"
  "$REPO_ROOT/scripts/setup-services-node.sh"
  "$REPO_ROOT/config/services-node.env.example"
  "$REPO_ROOT/deploy/services-node"
)
for obsolete_path in "${obsolete_paths[@]}"; do
  [[ ! -e "$obsolete_path" ]] || {
    printf '[validate] obsolete host provisioning path remains: %s\n' "$obsolete_path" >&2
    exit 1
  }
done
if rg -n '(^|[[:space:]])(boot|fileSystems|networking|services|sops|systemd|users|virtualisation)\.' \
  "$REPO_ROOT/home"; then
  printf '[validate] system-level option found in Home Manager configuration\n' >&2
  exit 1
fi
if rg -n 'homeConfigurations' "$REPO_ROOT/flake.nix"; then
  printf '[validate] standalone Home Manager output is not allowed\n' >&2
  exit 1
fi

shell_files=(
  "$REPO_ROOT/scripts/deploy-books-importer.sh"
  "$REPO_ROOT/scripts/setup-compute-flash-next.sh"
  "$REPO_ROOT/scripts/setup-compute-qwen4-trial.sh"
  "$REPO_ROOT/scripts/prepare-qwen-image-comfyui-spark.sh"
  "$REPO_ROOT/scripts/lib/config.sh"
  "$REPO_ROOT/scripts/lib/podwave-backup.sh"
  "$REPO_ROOT/scripts/configure-compute-firewall.sh"
  "$REPO_ROOT/scripts/setup-compute-node.sh"
  "$REPO_ROOT/scripts/setup-compute-automation-moe.sh"
  "$REPO_ROOT/scripts/setup-compute-automation-nvidia.sh"
  "$REPO_ROOT/scripts/setup-compute-plapre.sh"
  "$REPO_ROOT/scripts/setup-compute-hviske-stt.sh"
  "$REPO_ROOT/scripts/setup-compute-modalities.sh"
  "$REPO_ROOT/scripts/setup-home-core-piper.sh"
  "$REPO_ROOT/scripts/setup-home-core-stt.sh"
  "$REPO_ROOT/scripts/setup-openbot-guest.sh"
  "$REPO_ROOT/scripts/propose-openbot-image.sh"
  "$REPO_ROOT/deploy/openbot/install-partner.sh"
  "$REPO_ROOT/deploy/openbot/install-partner-hermes.sh"
  "$REPO_ROOT/deploy/openbot/homecompute-openbot-health"
  "$REPO_ROOT/scripts/setup-nod-guest.sh"
  "$REPO_ROOT/scripts/setup-hermes-guest.sh"
  "$REPO_ROOT/scripts/setup-hermes-conduit.sh"
  "$REPO_ROOT/scripts/setup-hermes-mobile-plugin.sh"
  "$REPO_ROOT/scripts/setup-hermes-native-backup.sh"
  "$REPO_ROOT/scripts/export-hermes-state.sh"
  "$REPO_ROOT/scripts/setup-selected-nas-recovery.sh"
  "$REPO_ROOT/deploy/openclaw/entrypoint.sh"
  "$REPO_ROOT/scripts/deploy-home-core.sh"
  "$REPO_ROOT/deploy/paperclip/prepare-gateway-ca.sh"
  "$REPO_ROOT/scripts/deploy-paseo.sh"
  "$REPO_ROOT/scripts/deploy-podwave.sh"
  "$REPO_ROOT/scripts/immich-db-backup.sh"
  "$REPO_ROOT/scripts/set-synology-immich-secret.sh"
  "$REPO_ROOT/scripts/set-hetzner-inference-token.sh"
  "$REPO_ROOT/scripts/import-google-photos.sh"
  "$REPO_ROOT/scripts/restore-immich.sh"
  "$REPO_ROOT/scripts/deploy-home-spark.sh"
  "$REPO_ROOT/scripts/validate-repository.sh"
  "$REPO_ROOT/scripts/homecompute"
  "$REPO_ROOT/tests/config-loader-test.sh"
)

printf '[validate] Bash syntax\n'
for shell_file in "${shell_files[@]}"; do
  bash -n "$shell_file"
done
for shell_file in \
  "$REPO_ROOT/deploy/control-plane/caddy-entrypoint.sh" \
  "$REPO_ROOT/deploy/control-plane/litellm-entrypoint.sh" \
  "$REPO_ROOT/deploy/control-plane/postgres-init.sh"; do
  sh -n "$shell_file"
done

printf '[validate] ShellCheck\n'
shellcheck "${shell_files[@]}"
# Keep the wizard skill's immutable library verbatim. Its known SC1087 and
# unused-helper SC2329 diagnostics are upstream-only; a test pins that prefix.
bash -n "$REPO_ROOT/scripts/spark-rollout-wizard.sh"
shellcheck --exclude=SC1087,SC2329 "$REPO_ROOT/scripts/spark-rollout-wizard.sh"

printf '[validate] configuration-loader tests\n'
bash "$REPO_ROOT/tests/config-loader-test.sh"
printf '[validate] Nix update workflow tests\n'
python3 "$REPO_ROOT/tests/flake-update-workflow-test.py"
python3 "$REPO_ROOT/tests/openbot-agent-roster-test.py"
python3 "$REPO_ROOT/tests/openbot-personal-models-test.py"
python3 "$REPO_ROOT/tests/openbot-sol-acp-test.py"
python3 "$REPO_ROOT/tests/provision-openbot-chatgpt-key-test.py"
python3 "$REPO_ROOT/tests/provision-openbot-maintenance-key-test.py"
python3 "$REPO_ROOT/tests/provision-hermes-litellm-key-test.py"
printf '[validate] agents VM boundary tests\n'
python3 "$REPO_ROOT/tests/agents-vm-module-test.py"
python3 "$REPO_ROOT/tests/toolbox-vm-module-test.py"
python3 "$REPO_ROOT/tests/deploy-home-core-backup-deferral-test.py"
python3 "$REPO_ROOT/tests/tailscale-module-test.py"
python3 "$REPO_ROOT/tests/nas-recovery-backup-test.py"
python3 "$REPO_ROOT/tests/selected-nas-recovery-backup-test.py"
python3 "$REPO_ROOT/tests/hermes-native-home-snapshot-test.py"
python3 "$REPO_ROOT/tests/certificate-maintenance-test.py"
bash -n "$REPO_ROOT/scripts/setup-certificate-maintenance.sh"
python3 "$REPO_ROOT/tests/home-core-service-recovery-test.py"
python3 "$REPO_ROOT/tests/platform-health-test.py"
python3 "$REPO_ROOT/tests/platform-observability-setup-test.py"
python3 "$REPO_ROOT/tests/release-overrides-test.py"
python3 "$REPO_ROOT/tests/paperclip-deployment-test.py"
python3 "$REPO_ROOT/tests/paseo-github-projects-test.py"
python3 "$REPO_ROOT/tests/paseo-configuration-test.py"
docker run --rm --network none -v "$REPO_ROOT:/repo:ro" \
  node:24.22.3-bookworm@sha256:49f7adaf9f1574bc45c20ea317139b39a59d7e758d0e93745e112fd85cb42623 \
  node --test /repo/tests/paseo-inference-test.mjs
python3 "$REPO_ROOT/tests/orca-retirement-test.py"
python3 "$REPO_ROOT/tests/podwave-deployment-test.py"
python3 "$REPO_ROOT/tests/podwave-deploy-lifecycle-test.py"
python3 "$REPO_ROOT/tests/podwave-network-test.py"
python3 "$REPO_ROOT/tests/podwave-upstream-patch-test.py"
python3 "$REPO_ROOT/tests/podwave-server-settings-test.py"
python3 "$REPO_ROOT/tests/openclaw-machine-snapshot-test.py"
python3 "$REPO_ROOT/tests/n8n-observations-test.py"
python3 "$REPO_ROOT/tests/nas-backup-credentials-test.py"
python3 "$REPO_ROOT/tests/nas-recovery-setup-test.py"
python3 "$REPO_ROOT/tests/backup-application-recovery-test.py"
python3 "$REPO_ROOT/tests/openclaw-managed-candidate-test.py"
python3 "$REPO_ROOT/tests/openclaw-cli-build-test.py"
python3 "$REPO_ROOT/tests/openclaw-native-lifecycle-test.py"
python3 "$REPO_ROOT/tests/openclaw-restored-upgrade-test.py"
python3 "$REPO_ROOT/tests/openclaw-managed-deployment-test.py"
python3 "$REPO_ROOT/tests/openclaw-operator-archive-test.py"
python3 "$REPO_ROOT/tests/speech-boundary-test.py"
python3 "$REPO_ROOT/tests/whisper-cuda-network-test.py"
python3 "$REPO_ROOT/tests/omnivoice-deployment-test.py"
python3 "$REPO_ROOT/tests/omnivoice-wyoming-test.py"
python3 "$REPO_ROOT/tests/speech-rollback-test.py"
python3 "$REPO_ROOT/tests/speech-cutover-firewall-test.py"
python3 "$REPO_ROOT/tests/spark-rollout-test.py"
python3 "$REPO_ROOT/tests/approved-speech-capacity-test.py"
python3 "$REPO_ROOT/tests/speech-startup-diagnostic-test.py"
python3 "$REPO_ROOT/tests/speech-boundary-container-test.py"
python3 "$REPO_ROOT/tests/speech-capacity-test.py"
python3 "$REPO_ROOT/tests/speech-capacity-benchmark-test.py"
python3 "$REPO_ROOT/tests/application-recovery-test.py"
python3 "$REPO_ROOT/tests/application-recovery-engine-test.py"
python3 "$REPO_ROOT/tests/openclaw-recovery-verification-test.py"
python3 "$REPO_ROOT/tests/home-core-embeddings-test.py"
printf '[validate] Hermes guest runtime tests\n'
python3 "$REPO_ROOT/tests/hermes-guest-runtime-test.py"
python3 "$REPO_ROOT/tests/hermes-dashboard-watch-test.py"
python3 "$REPO_ROOT/tests/hermes-runtime-store-lock-test.py"
python3 "$REPO_ROOT/tests/hermes-env-ownership-recovery-test.py"
printf '[validate] scoped proactive assistant context tests\n'
python3 "$REPO_ROOT/tests/assistant-context-store-test.py"
python3 "$REPO_ROOT/tests/assistant-context-sources-test.py"
python3 "$REPO_ROOT/tests/assistant-attention-test.py"
python3 "$REPO_ROOT/tests/assistant-context-api-test.py"
python3 "$REPO_ROOT/tests/assistant-context-bridge-test.py"
python3 "$REPO_ROOT/tests/assistant-context-credentials-test.py"
python3 "$REPO_ROOT/tests/assistant-context-inference-credentials-test.py"
python3 "$REPO_ROOT/tests/assistant-context-sync-config-test.py"
python3 "$REPO_ROOT/tests/assistant-context-port-test.py"
python3 "$REPO_ROOT/tests/assistant-context-delivery-test.py"
python3 "$REPO_ROOT/tests/assistant-context-integration-test.py"
python3 "$REPO_ROOT/tests/assistant-context-retrieval-test.py"
python3 "$REPO_ROOT/tests/assistant-context-briefings-test.py"
python3 "$REPO_ROOT/tests/assistant-context-delegation-test.py"
python3 "$REPO_ROOT/tests/assistant-context-worker-ssh-test.py"
python3 "$REPO_ROOT/tests/assistant-context-recovery-test.py"
python3 "$REPO_ROOT/tests/assistant-context-nas-restore-test.py"
python3 "$REPO_ROOT/tests/assistant-context-improvements-test.py"
python3 "$REPO_ROOT/tests/assistant-context-workflow-test.py"
python3 "$REPO_ROOT/tests/assistant-context-phases-test.py"
python3 "$REPO_ROOT/tests/hermes-addons-test.py"
python3 "$REPO_ROOT/tests/hermes-dashboard-host-test.py"
python3 "$REPO_ROOT/tests/hermes-dashboard-relay-test.py"
python3 "$REPO_ROOT/tests/hermes-speech-test.py"
python3 "$REPO_ROOT/tests/hermes-systemd-boot-test.py"
python3 "$REPO_ROOT/tests/hermes-system-boot-install-test.py"
python3 "$REPO_ROOT/tests/hermes-mcp-test.py"
python3 "$REPO_ROOT/tests/hermes-specialists-test.py"
python3 "$REPO_ROOT/tests/hermes-desktop-bots-test.py"
python3 "$REPO_ROOT/tests/hermes-chatgpt-profiles-test.py"
node "$REPO_ROOT/tests/hermes-browser-client.test.mjs"
printf '[validate] OpenClaw task broker and plugin tests\n'
python3 "$REPO_ROOT/tests/openclaw-worker-test.py"
python3 "$REPO_ROOT/tests/openclaw-nemoclaw-test.py"
python3 "$REPO_ROOT/tests/openclaw-tools-test.py"
python3 "$REPO_ROOT/tests/openclaw-public-browser-setup-test.py"
python3 "$REPO_ROOT/tests/openclaw-mcp-test.py"
python3 "$REPO_ROOT/tests/openclaw-actions-test.py"
python3 "$REPO_ROOT/tests/openclaw-action-api-test.py"
python3 "$REPO_ROOT/tests/openclaw-action-flow-test.py"
python3 "$REPO_ROOT/tests/system-monitoring-test.py"
python3 "$REPO_ROOT/tests/n8n-observations-test.py"
python3 "$REPO_ROOT/tests/homeassistant-observations-test.py"
python3 "$REPO_ROOT/tests/homeassistant-actions-test.py"
python3 "$REPO_ROOT/tests/native-capabilities-setup-test.py"
python3 "$REPO_ROOT/tests/openclaw-speech-setup-test.py"
python3 "$REPO_ROOT/tests/open-webui-speech-test.py"
python3 "$REPO_ROOT/tests/open-webui-embeddings-test.py"
python3 "$REPO_ROOT/tests/openclaw-speech-bridge-test.py"
python3 "$REPO_ROOT/tests/wyoming-tts-client-test.py"
python3 "$REPO_ROOT/tests/openclaw-public-dns-launcher-test.py"
python3 "$REPO_ROOT/tests/openclaw-public-dns-wire-test.py"
python3 "$REPO_ROOT/tests/openclaw-chat-test.py"
python3 "$REPO_ROOT/tests/openclaw-communication-test.py"
python3 "$REPO_ROOT/tests/openclaw-services-test.py"
python3 "$REPO_ROOT/tests/openclaw-services-wiring-test.py"
python3 "$REPO_ROOT/tests/openclaw-integrations-test.py"
python3 "$REPO_ROOT/tests/openclaw-integration-policy-test.py"
python3 "$REPO_ROOT/tests/openclaw-integration-instructions-test.py"
python3 "$REPO_ROOT/tests/openclaw-household-test.py"
python3 "$REPO_ROOT/tests/openclaw-ha-websocket-test.py"
python3 "$REPO_ROOT/tests/openclaw-household-shopping-test.py"
python3 "$REPO_ROOT/tests/openclaw-household-storage-test.py"
python3 "$REPO_ROOT/tests/openclaw-household-tasks-test.py"
python3 "$REPO_ROOT/tests/openclaw-location-tasks-test.py"
python3 "$REPO_ROOT/tests/openclaw-location-transport-test.py"
python3 "$REPO_ROOT/tests/openclaw-location-daemon-test.py"
python3 "$REPO_ROOT/tests/openclaw-location-delivery-test.py"
python3 "$REPO_ROOT/tests/openclaw-family-projection-test.py"
python3 "$REPO_ROOT/tests/openclaw-mail-test.py"
python3 "$REPO_ROOT/tests/openclaw-calendar-test.py"
python3 "$REPO_ROOT/tests/openclaw-calendar-workflow-test.py"
python3 "$REPO_ROOT/tests/openclaw-calendar-setup-test.py"
python3 "$REPO_ROOT/tests/workflow-retrieval-test.py"
python3 "$REPO_ROOT/tests/workflow-calendar-semantic-test.py"
python3 "$REPO_ROOT/tests/workflow-school-embeddings-test.py"
python3 "$REPO_ROOT/tests/workflow-research-embeddings-test.py"
python3 "$REPO_ROOT/tests/workflow-battery-embeddings-test.py"
python3 "$REPO_ROOT/tests/homepage-maintenance-test.py"
python3 "$REPO_ROOT/tests/homepage-update-check-test.py"
python3 "$REPO_ROOT/tests/openclaw-maintenance-test.py"
python3 "$REPO_ROOT/tests/infrastructure-update-policy-test.py"
python3 "$REPO_ROOT/tests/infrastructure-maintenance-test.py"
python3 "$REPO_ROOT/tests/infrastructure-maintenance-integration-test.py"
python3 "$REPO_ROOT/tests/infrastructure-maintenance-operator-test.py"
python3 "$REPO_ROOT/tests/spark-maintenance-preparation-test.py"
python3 "$REPO_ROOT/tests/docker-maintenance-preparation-test.py"
python3 "$REPO_ROOT/tests/homeassistant-maintenance-test.py"
python3 "$REPO_ROOT/tests/core-maintenance-preparation-test.py"
python3 "$REPO_ROOT/tests/maintenance-plan-preparation-test.py"
python3 "$REPO_ROOT/tests/mcp-maintenance-test.py"
python3 "$REPO_ROOT/tests/mcp-maintenance-setup-test.py"
python3 "$REPO_ROOT/tests/docker-maintenance-test.py"
python3 "$REPO_ROOT/tests/host-maintenance-test.py"
python3 "$REPO_ROOT/tests/host-maintenance-setup-test.py"
python3 "$REPO_ROOT/tests/host-update-notify-test.py"
python3 "$REPO_ROOT/tests/core-update-build-test.py"
python3 "$REPO_ROOT/tests/core-update-pins-test.py"
python3 "$REPO_ROOT/tests/container-maintenance-test.py"
python3 "$REPO_ROOT/tests/openclaw-task-feed-test.py"
python3 "$REPO_ROOT/tests/openclaw-worker-api-test.py"
python3 "$REPO_ROOT/tests/codex-guest-bootstrap-test.py"
python3 "$REPO_ROOT/tests/openclaw-infrastructure-test.py"
python3 "$REPO_ROOT/tests/openclaw-telegram-test.py"
python3 "$REPO_ROOT/tests/telegram-retirement-test.py"
python3 "$REPO_ROOT/tests/openclaw-bitwarden-test.py"
python3 "$REPO_ROOT/tests/openclaw-bitwarden-tty-test.py"
python3 "$REPO_ROOT/tests/openclaw-access-grants-test.py"
python3 "$REPO_ROOT/tests/openclaw-access-auth-test.py"
python3 "$REPO_ROOT/tests/openclaw-access-setup-test.py"
python3 "$REPO_ROOT/tests/openclaw-access-notifications-test.py"
python3 "$REPO_ROOT/tests/notification-presentation-refresh-test.py"
python3 "$REPO_ROOT/tests/openclaw-access-bridge-test.py"
python3 "$REPO_ROOT/tests/openclaw-access-native-test.py"
printf '[validate] registered-site grants, private owner sessions and isolated workers\n'
python3 "$REPO_ROOT/tests/openclaw-site-registry-test.py"
python3 "$REPO_ROOT/tests/openclaw-sites-setup-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-executor-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-egress-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-transactions-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-transaction-page-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-owner-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-owner-mobile-browser-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-fill-feedback-test.py"
python3 "$REPO_ROOT/tests/openclaw-sites-owner-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-sessions-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-worker-test.py"
# Real Chromium and optional parser checks report explicit dependency skips.
python3 "$REPO_ROOT/tests/openclaw-site-session-worker-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-network-health-test.py"
python3 "$REPO_ROOT/tests/openclaw-site-worker-browser-test.py"
python3 "$REPO_ROOT/tests/mattermost-service-test.py"
python3 "$REPO_ROOT/tests/mattermost-bootstrap-test.py"
python3 "$REPO_ROOT/tests/mattermost-organization-test.py"
python3 "$REPO_ROOT/tests/mattermost-consolidation-test.py"
python3 "$REPO_ROOT/tests/mattermost-agent-accounts-test.py"
python3 "$REPO_ROOT/tests/mattermost-atlas-membership-test.py"
python3 "$REPO_ROOT/tests/mattermost-team-verification-test.py"
python3 "$REPO_ROOT/tests/mattermost-n8n-test.py"
python3 "$REPO_ROOT/tests/mattermost-household-test.py"
python3 "$REPO_ROOT/tests/openclaw-team-test.py"
python3 "$REPO_ROOT/tests/openclaw-team-recovery-test.py"
python3 "$REPO_ROOT/tests/agent-office-ingress-test.py"
python3 "$REPO_ROOT/tests/openclaw-retirement-test.py"
python3 "$REPO_ROOT/tests/openclaw-child-results-test.py"
python3 "$REPO_ROOT/tests/openclaw-performance-test.py"
python3 "$REPO_ROOT/tests/openclaw-yield-acknowledgment-test.py"
python3 "$REPO_ROOT/tests/openclaw-team-calendar-test.py"
python3 "$REPO_ROOT/tests/openclaw-team-household-test.py"
python3 "$REPO_ROOT/tests/openclaw-workflow-skills-test.py"
python3 "$REPO_ROOT/tests/openclaw-task-followups-test.py"
python3 "$REPO_ROOT/tests/openclaw-atlas-deployment-test.py"
python3 "$REPO_ROOT/tests/openclaw-task-context-test.py"
python3 "$REPO_ROOT/tests/openclaw-task-delivery-test.py"
python3 "$REPO_ROOT/tests/openclaw-handoff-verifier-test.py"
python3 "$REPO_ROOT/scripts/setup-openclaw-routines.py" --check
python3 "$REPO_ROOT/tests/openclaw-mattermost-test.py"
python3 "$REPO_ROOT/tests/agent-roster-test.py"
if command -v node >/dev/null 2>&1; then
  node --test "$REPO_ROOT/tests/agent-office.test.mjs"
  node --test "$REPO_ROOT/tests/openclaw-broker-plugin.test.mjs"
  node --test "$REPO_ROOT/tests/openclaw-n8n-communication.test.mjs"
  node --test "$REPO_ROOT/tests/system-monitoring-ha-workflow.test.mjs"
  node --test "$REPO_ROOT/tests/homeassistant-action-workflow.test.mjs"
  node --test "$REPO_ROOT/tests/household-routines.test.mjs"
  node --test "$REPO_ROOT/tests/openclaw-safety-plugin.test.mjs"
  node --test "$REPO_ROOT/tests/openclaw-performance.test.mjs"
  node --test "$REPO_ROOT/tests/openclaw-public-dns.test.mjs"
  node --test "$REPO_ROOT/tests/native-llm-queue.test.mjs"
  node --check "$REPO_ROOT/deploy/openclaw/qualification/native-fixtures.mjs"
  node --test "$REPO_ROOT/tests/openclaw-native-loader.test.mjs"
  node --test "$REPO_ROOT/tests/openclaw-native-public-browser.test.mjs"
  node --test "$REPO_ROOT/tests/workflow-shopping-semantic.test.mjs"
  node --test "$REPO_ROOT/tests/workflow-calendar-caller.test.mjs"
  node --test "$REPO_ROOT/tests/workflow-research-embeddings.test.mjs"
  node --test "$REPO_ROOT/tests/workflow-battery-embeddings.test.mjs"
  node --test "$REPO_ROOT/tests/token-usage-dashboard.test.mjs"
else
  printf '[validate] Node unavailable; OpenClaw plugin tests require Node on CI\n'
fi
printf '[validate] compute configuration migration tests\n'
python3 "$REPO_ROOT/tests/migrate-compute-config-test.py"
printf '[validate] bounded model-cache acquisition tests\n'
python3 "$REPO_ROOT/tests/model-cache-integrity-test.py"
printf '[validate] compute edge relay tests\n'
python3 "$REPO_ROOT/tests/tcp-edge-proxy-test.py"
python3 "$REPO_ROOT/tests/openai-stt-relay-test.py"
printf '[validate] Hviske Wyoming adapter tests\n'
python3 "$REPO_ROOT/tests/wyoming-openai-stt-test.py"
python3 "$REPO_ROOT/tests/ha-speech-migration-test.py"
printf '[validate] Plapre deployment and Wyoming adapter tests\n'
python3 "$REPO_ROOT/tests/plapre-deployment-test.py"
python3 "$REPO_ROOT/tests/plapre-wyoming-test.py"
printf '[validate] TTS adapter tests\n'
python3 "$REPO_ROOT/tests/openai-wyoming-tts-test.py"
python3 "$REPO_ROOT/tests/tts-qualification-test.py"


printf '[validate] benchmark harness tests\n'
python3 "$REPO_ROOT/tests/codex-local-trial-test.py"
python3 -m unittest "$REPO_ROOT/tests/benchmark-harness-test.py"
python3 -m unittest "$REPO_ROOT/tests/benchmark-security-test.py"
python3 -m unittest "$REPO_ROOT/tests/benchmark_correctness_test.py"
python3 "$REPO_ROOT/tests/model-update-check-test.py"
python3 "$REPO_ROOT/tests/android-gateway-test.py"
python3 "$REPO_ROOT/tests/openbot-network-policy-test.py"
python3 "$REPO_ROOT/tests/openbot-partner-hermes-test.py"
python3 "$REPO_ROOT/tests/openbot-scoped-rollout-test.py"
python3 "$REPO_ROOT/tests/android-notifications-setup-test.py"
python3 "$REPO_ROOT/tests/gb10-model-roster-test.py"
python3 "$REPO_ROOT/tests/speech-routing-policy-test.py"
python3 "$REPO_ROOT/tests/whisper-migration-test.py"
python3 "$REPO_ROOT/tests/whisper-cpp-stt-test.py"
python3 "$REPO_ROOT/tests/whisper-cpp-request-rng-test.py"
python3 "$REPO_ROOT/tests/whisper-cpp-window-test.py"
python3 "$REPO_ROOT/tests/whisper-cuda-replacement-test.py"
python3 "$REPO_ROOT/tests/whisper-retained-command-test.py"
python3 -m unittest "$REPO_ROOT/tests/qwen27b-qualification-test.py"
python3 -m unittest "$REPO_ROOT/tests/compute-node-cache-preparation-test.py"
python3 "$REPO_ROOT/tests/model-registry-test.py"
python3 "$REPO_ROOT/tests/agent-routing-keys-test.py"
python3 "$REPO_ROOT/tests/private-consumer-routing-test.py"
python3 "$REPO_ROOT/tests/flash-next-lifecycle-test.py"
python3 "$REPO_ROOT/tests/comfyui-lifecycle-test.py"
python3 "$REPO_ROOT/tests/comfyui-media-lifecycle-test.py"
python3 "$REPO_ROOT/tests/comfyui-model-controls-setup-test.py"
python3 "$REPO_ROOT/tests/qwen-image21-prepare-test.py"
python3 "$REPO_ROOT/tests/ltx25-prepare-test.py"
python3 "$REPO_ROOT/tests/ltx25-comfyui-stage-test.py"
python3 "$REPO_ROOT/tests/ltx25-workflow-test.py"
python3 "$REPO_ROOT/tests/ltx25-generation-test.py"
python3 "$REPO_ROOT/tests/comfyui-progress-test.py"
node "$REPO_ROOT/tests/comfyui-controls-test.mjs"
node "$REPO_ROOT/tests/homepage-model-controls-test.mjs"
python3 "$REPO_ROOT/tests/comfyui-access-test.py"
python3 "$REPO_ROOT/tests/llm-admission-test.py"
python3 "$REPO_ROOT/tests/llm-workflow-activity-test.py"
python3 "$REPO_ROOT/tests/llm-workflow-queue-test.py"
python3 "$REPO_ROOT/tests/llm-queue-budget-repair-test.py"
python3 "$REPO_ROOT/tests/image-chat-test.py"
python3 "$REPO_ROOT/tests/open-webui-videos-test.py"
python3 "$REPO_ROOT/tests/open-webui-video-images-test.py"
python3 "$REPO_ROOT/tests/open-webui-videos-setup-test.py"
python3 "$REPO_ROOT/tests/video-api-service-test.py"
python3 "$REPO_ROOT/tests/video-api-setup-test.py"
python3 "$REPO_ROOT/tests/native-llm-activity-test.py"
python3 "$REPO_ROOT/tests/modelctl-test.py"
python3 "$REPO_ROOT/tests/homecompute-cli-test.py"
python3 "$REPO_ROOT/tests/client-model-access-test.py"
python3 "$REPO_ROOT/tests/litellm-routing-integration-test.py"
python3 "$REPO_ROOT/tests/control-plane-routing-test.py"
python3 "$REPO_ROOT/tests/deploy-litellm-chatgpt-test.py"
python3 "$REPO_ROOT/tests/litellm-mcp-gateway-test.py"
python3 "$REPO_ROOT/tests/homeassistant-mcp-access-test.py"
python3 "$REPO_ROOT/tests/openbot-fjord-test.py"
python3 "$REPO_ROOT/tests/blender-mcp-test.py"
python3 "$REPO_ROOT/tests/openclaw-outlook-test.py"
python3 "$REPO_ROOT/tests/openclaw-outlook-setup-test.py"
python3 "$REPO_ROOT/tests/outlook-mcp-test.py"
python3 "$REPO_ROOT/tests/token-usage-test.py"
python3 "$REPO_ROOT/scripts/gb10_model_roster.py" \
  --roster "$REPO_ROOT/config/gb10-model-roster.json"
python3 "$REPO_ROOT/scripts/model_registry.py" validate
python3 "$REPO_ROOT/scripts/model_registry.py" check
python3 "$REPO_ROOT/scripts/speech_routing_policy.py" \
  --policy "$REPO_ROOT/config/speech-routing-policy.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/smoke.json" \
  --release "$REPO_ROOT/benchmarks/manifests/release.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/flash-next-profile-ab.json" \
  --release "$REPO_ROOT/benchmarks/manifests/flash-next-profile-ab.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/flash-next-hermes-loop-ab.json" \
  --release "$REPO_ROOT/benchmarks/manifests/flash-next-hermes-loop-ab.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/hermes-local-runtime-smoke.json" \
  --release "$REPO_ROOT/benchmarks/manifests/hermes-local-runtime-smoke.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/n8n-smoke.example.json" \
  --release "$REPO_ROOT/benchmarks/manifests/n8n-openrouter.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/n8n-aula-real-mcp.example.json" \
  --release "$REPO_ROOT/benchmarks/manifests/n8n-openrouter.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/n8n-tavily.example.json" \
  --release "$REPO_ROOT/benchmarks/manifests/n8n-openrouter.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/code-openrouter.example.json" \
  --release "$REPO_ROOT/benchmarks/manifests/code-openrouter.example.json"
python3 "$REPO_ROOT/benchmarks/harness.py" validate \
  --plan "$REPO_ROOT/benchmarks/plans/code-understanding-openrouter.example.json" \
  --release "$REPO_ROOT/benchmarks/manifests/openrouter-direct.example.json"

printf '[validate] JSON syntax\n'
while IFS= read -r -d '' json_file; do
  jq empty "$json_file"
done < <(find "$REPO_ROOT/.codex" "$REPO_ROOT/automations" "$REPO_ROOT/benchmarks" "$REPO_ROOT/config" -type f -name '*.json' -print0)

if command -v ruby >/dev/null 2>&1; then
  printf '[validate] YAML syntax\n'
  ruby -e 'require "yaml"; ARGV.each { |path| YAML.safe_load(File.read(path), permitted_classes: [], permitted_symbols: [], aliases: true) }' \
    "$REPO_ROOT/deploy/control-plane/compose.yaml" \
    "$REPO_ROOT/deploy/openclaw/compose.yaml" \
    "$REPO_ROOT/deploy/codex-worker/compose.yaml" \
    "$REPO_ROOT/deploy/control-plane/litellm-config.yaml" \
    "$REPO_ROOT/deploy/compute-node/compose.yaml" \
    "$REPO_ROOT/deploy/compute-node/plapre/compose.yaml" \
    "$REPO_ROOT/deploy/hviske-stt/compose.yaml" \
    "$REPO_ROOT/deploy/whisper-stt/compose.yaml" \
    "$REPO_ROOT/deploy/whisper-cpp-stt/compose.yaml" \
    "$REPO_ROOT/deploy/whisper-cpp-stt/compose-cuda.yaml" \
    "$REPO_ROOT/deploy/whisper-cpp-stt/compose-cuda-production.yaml" \
    "$REPO_ROOT/deploy/homepage/compose.yaml" \
    "$REPO_ROOT/deploy/piper-tts/compose.yaml" \
    "$REPO_ROOT/deploy/ttlock-webhook/compose.yaml" \
    "$REPO_ROOT/deploy/ttlock-webhook/home-assistant-automation.yaml" \
    "$REPO_ROOT/deploy/wyoming-stt/compose.yaml" \
    "$REPO_ROOT/deploy/immich/compose.yaml" \
    "$REPO_ROOT/deploy/podwave/compose.yaml" \
    "$REPO_ROOT/deploy/homepage/config/services.yaml" \
    "$REPO_ROOT/deploy/homepage/config/settings.yaml" \
    "$REPO_ROOT/deploy/homepage/config/widgets.yaml" \
    "$REPO_ROOT/deploy/homepage/config/proxmox.yaml" \
    "$REPO_ROOT/.github/dependabot.yml" \
    "$REPO_ROOT/.github/workflows/update-flake.yml" \
    "$REPO_ROOT/.github/workflows/validate.yml"
else
  printf '[validate] Ruby not installed; YAML syntax check skipped\n'
fi

secret_file="$temporary_root/dummy-secret"
printf 'validation-only\n' >"$secret_file"
chmod 0600 "$secret_file"
compose_env="$temporary_root/compute.env"
cat >"$compose_env" <<EOF
VLLM_IMAGE=example.invalid/vllm@sha256:0000000000000000000000000000000000000000000000000000000000000000
PIPER_IMAGE=example.invalid/piper@sha256:0000000000000000000000000000000000000000000000000000000000000000
MODEL_ID=unsloth/Qwen3.8-27B-NVFP4
MODEL_REVISION=1111111111111111111111111111111111111111
TOKENIZER_REVISION=1111111111111111111111111111111111111111
CODE_REVISION=1111111111111111111111111111111111111111
CHAT_TEMPLATE_SHA256=2222222222222222222222222222222222222222222222222222222222222222
GB10_ROOT=$temporary_root/runtime
GB10_RUNTIME_UID=1000
GB10_RUNTIME_GID=1000
GB10_BIND_ADDRESS=127.0.0.1
COMPUTE_HOST_PORTS=8000,8001,8002,8003,8004,8005,10200,10201,10301,18300
VLLM_HOST_PORT=8000
EMBEDDING_HOST_PORT=8001
VISION_HOST_PORT=8002
STT_HOST_PORT=8003
TTS_HOST_PORT=8004
AUTOMATION_HOST_PORT=8005
FLASH_NEXT_HOST_PORT=18300
WYOMING_TTS_HOST_PORT=10200
PLAPRE_WYOMING_PORT=10201
HVISKE_WYOMING_PORT=10301
HF_TOKEN_FILE=$secret_file
VLLM_API_KEY_FILE=$secret_file
AUTOMATION_MODEL_ID=unsloth/Qwen3.6-35B-A3B-NVFP4
AUTOMATION_MODEL_REVISION=739af1e7aac320af1682ed1e0cce369af4c5265d
AUTOMATION_TOKENIZER_REVISION=739af1e7aac320af1682ed1e0cce369af4c5265d
AUTOMATION_CODE_REVISION=739af1e7aac320af1682ed1e0cce369af4c5265d
AUTOMATION_MODEL_LICENSE_ID=apache-2.0
AUTOMATION_MODEL_QUANTIZATION=NVFP4
AUTOMATION_CHAT_TEMPLATE_SHA256=e84f32a23fdda27689f868aa4a1a5621f41133e51a48d7f3efcbea2839574259
AUTOMATION_ARTIFACT_MAX_BYTES=28000000000
AUTOMATION_ARTIFACT_MAX_FILES=32
AUTOMATION_MAX_MODEL_LEN=131072
AUTOMATION_MAX_NUM_SEQS=4
AUTOMATION_MAX_BATCHED_TOKENS=8192
AUTOMATION_GPU_MEMORY_UTILIZATION=0.40
AUTOMATION_MOE_BACKEND=cutlass
AUTOMATION_FP8_MOE_BACKEND=triton
AUTOMATION_TOOL_CALL_PARSER=qwen3_coder
AUTOMATION_SPECULATIVE_CONFIG=''
AUTOMATION_DEFAULT_CHAT_TEMPLATE_KWARGS='{"enable_thinking":false}'
NVIDIA_AUTOMATION_VLLM_IMAGE=example.invalid/vllm-nvidia@sha256:0000000000000000000000000000000000000000000000000000000000000000
NVIDIA_AUTOMATION_MODEL_ID=nvidia/Qwen3.6-35B-A3B-NVFP4
NVIDIA_AUTOMATION_MODEL_REVISION=1355db6a052410cfd62085d94b58866fd0f2c3c5
NVIDIA_AUTOMATION_TOKENIZER_REVISION=1355db6a052410cfd62085d94b58866fd0f2c3c5
NVIDIA_AUTOMATION_CODE_REVISION=1355db6a052410cfd62085d94b58866fd0f2c3c5
NVIDIA_AUTOMATION_MODEL_LICENSE_ID=apache-2.0
NVIDIA_AUTOMATION_MODEL_QUANTIZATION=NVFP4
NVIDIA_AUTOMATION_MODEL_PROVENANCE_URL=https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4
NVIDIA_AUTOMATION_MODEL_WEIGHT_FORMAT=modelopt-safetensors
NVIDIA_AUTOMATION_CHAT_TEMPLATE_SHA256=e84f32a23fdda27689f868aa4a1a5621f41133e51a48d7f3efcbea2839574259
NVIDIA_AUTOMATION_ARTIFACT_MAX_BYTES=28000000000
NVIDIA_AUTOMATION_ARTIFACT_MAX_FILES=32
NVIDIA_AUTOMATION_HOST_PORT=8005
NVIDIA_AUTOMATION_MAX_MODEL_LEN=131072
NVIDIA_AUTOMATION_MAX_NUM_SEQS=4
NVIDIA_AUTOMATION_MAX_BATCHED_TOKENS=8192
NVIDIA_AUTOMATION_GPU_MEMORY_UTILIZATION=0.5
NVIDIA_AUTOMATION_ATTENTION_BACKEND=flashinfer
NVIDIA_AUTOMATION_MOE_BACKEND=marlin
NVIDIA_AUTOMATION_REASONING_PARSER=qwen3
NVIDIA_AUTOMATION_TOOL_CALL_PARSER=qwen3_coder
NVIDIA_AUTOMATION_SPECULATIVE_CONFIG='{"method":"mtp","num_speculative_tokens":3,"moe_backend":"triton"}'
NVIDIA_AUTOMATION_DEFAULT_CHAT_TEMPLATE_KWARGS='{"enable_thinking":false}'
EMBEDDING_MODEL_ID=Qwen/Qwen3-VL-Embedding-2B
EMBEDDING_MODEL_REVISION=3333333333333333333333333333333333333333
EMBEDDING_MODEL_LICENSE_ID=Apache-2.0
EMBEDDING_GPU_MEMORY_UTILIZATION=0.10
VISION_MODEL_ID=microsoft/Phi-4-multimodal-instruct
VISION_MODEL_REVISION=4444444444444444444444444444444444444444
VISION_MODEL_LICENSE_ID=MIT
VISION_GPU_MEMORY_UTILIZATION=0.18
STT_MODEL_ID=openai/whisper-large-v3-turbo
STT_MODEL_REVISION=5555555555555555555555555555555555555555
STT_MODEL_LICENSE_ID=MIT
STT_GPU_MEMORY_UTILIZATION=0.06
PIPER_VOICE_ID=da_DK-talesyntese-medium
PIPER_VOICE_REVISION=6666666666666666666666666666666666666666
PIPER_VOICE_LICENSE_ID=CC0-1.0
PIPER_MODEL_SHA256=7777777777777777777777777777777777777777777777777777777777777777
PIPER_CONFIG_SHA256=8888888888888888888888888888888888888888888888888888888888888888
PIPER_MODEL_CARD_SHA256=9999999999999999999999999999999999999999999999999999999999999999
TTS_MODEL_ALIAS=tts
TTS_VOICE_ALIAS=danish-default
TTS_MAX_INPUT_CHARS=2000
VLLM_MAX_MODEL_LEN=131072
VLLM_MAX_NUM_SEQS=2
VLLM_MAX_BATCHED_TOKENS=8192
VLLM_GPU_MEMORY_UTILIZATION=0.40
VLLM_SHM_SIZE=16gb
VLLM_ATTENTION_BACKEND=flashinfer
VLLM_MOE_BACKEND=marlin
VLLM_REASONING_PARSER=qwen3
VLLM_TOOL_CALL_PARSER=qwen3_coder
TEXT_ARTIFACT_MAX_BYTES=25000000000
TEXT_ARTIFACT_MAX_FILES=32
EMBEDDING_ARTIFACT_MAX_BYTES=5000000000
EMBEDDING_ARTIFACT_MAX_FILES=32
VISION_ARTIFACT_MAX_BYTES=25000000000
VISION_ARTIFACT_MAX_FILES=64
STT_ARTIFACT_MAX_BYTES=7000000000
STT_ARTIFACT_MAX_FILES=32
HF_CACHE_MAX_BYTES=536870912000
HF_CACHE_MAX_FILES=50000
MIN_FREE_DISK_GIB=200
VLLM_SPECULATIVE_CONFIG='{"method":"qwen3_5_mtp","num_speculative_tokens":3}'
VLLM_DEFAULT_CHAT_TEMPLATE_KWARGS='{"enable_thinking":false}'
EOF

printf '[validate] Compose rendering\n'
assistant_env="$temporary_root/openclaw.env"
cat >"$assistant_env" <<EOF
OPENCLAW_SECRET_GID=992
OPENCLAW_STATE_ROOT=$temporary_root/assistant-state
OPENCLAW_WORK_ROOT=$temporary_root/assistant-work
OPENCLAW_CONFIG_FILE=$REPO_ROOT/config/openclaw.json
OPENCLAW_GATEWAY_TOKEN_FILE=$secret_file
OPENCLAW_MODEL_KEY_FILE=$secret_file
OPENCLAW_BROKER_TOKEN_FILE=$secret_file
OPENCLAW_MODEL_CA_FILE=$secret_file
CODEX_PROJECTS_FILE=$REPO_ROOT/config/codex-projects.json
CODEX_WORKER_TOKEN_FILE=$secret_file
CODEX_OPERATOR_TOKEN_FILE=$secret_file
CODEX_SNAPSHOT_TOKEN_FILE=$secret_file
CODEX_GITHUB_TOKEN_FILE=$secret_file
CODEX_GITHUB_CHECKOUT_TOKEN_FILE=$secret_file
CODEX_API_KEY_FILE=$secret_file
EOF
docker compose --env-file "$assistant_env" --profile assistant \
  -f "$REPO_ROOT/deploy/openclaw/compose.yaml" config --format json >"$temporary_root/assistant.json"
jq -e '
  ((.services | keys) == ["broker", "codex-worker", "egress", "model-relay", "openclaw"]) and
  all(.services[]; .read_only == true and (.cap_drop | index("ALL") != null) and
    (.security_opt | index("no-new-privileges:true") != null) and
    (.privileged // false) == false and (.network_mode // "") != "host") and
  (.networks.assistant.internal == true) and (.networks.worker.internal == true) and
  ((.services.openclaw.networks | keys) == ["assistant"]) and
  ((.services["codex-worker"].networks | keys) == ["worker"]) and
  ([.services[].ports[]?.host_ip] | unique == ["127.0.0.1"]) and
  (.services["codex-worker"].secrets | map(.source) | sort == ["codex_api_key", "github_checkout_token", "worker_token"])
' "$temporary_root/assistant.json" >/dev/null
docker compose --env-file "$compose_env" \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --quiet
docker compose --env-file "$compose_env" --profile prepare \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --quiet

docker compose --env-file "$compose_env" --profile prepare-modalities \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --quiet
docker compose --env-file "$compose_env" --profile modalities \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --quiet
docker compose --env-file "$compose_env" --profile prepare-automation --profile automation-moe \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --quiet
compute_default_json="$temporary_root/compute-default.json"
compute_modalities_json="$temporary_root/compute-modalities.json"
compute_automation_json="$temporary_root/compute-automation.json"
docker compose --env-file "$compose_env" \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --format json >"$compute_default_json"
docker compose --env-file "$compose_env" --profile prepare --profile prepare-modalities --profile modalities \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --format json >"$compute_modalities_json"
docker compose --env-file "$compose_env" --profile prepare-automation --profile automation-moe \
  -f "$REPO_ROOT/deploy/compute-node/compose.yaml" config --format json >"$compute_automation_json"
jq -e '
  ((.services | keys) == ["text-edge", "text-primary"]) and
  (.services["text-primary"].read_only == true) and
  (.services["text-primary"].cap_drop | index("ALL") != null) and
  (.services["text-primary"].ports == null) and
  (.services["text-primary"].networks | has("inference")) and
  (.services["text-edge"].ports[0].published == "8000") and
  (.services["text-edge"].networks | has("edge")) and
  (.services["text-edge"].networks | has("inference")) and
  (.networks.inference.internal == true) and
  (.networks.edge.internal != true)
' "$compute_default_json" >/dev/null
jq -e --arg runtime_root "$temporary_root/runtime/runtime" '
  ((.services | keys) == ["embedding-primary", "modality-fetch", "model-fetch", "stt-primary", "text-edge", "text-primary", "tts-openai-adapter", "tts-primary", "vision-primary"]) and
  all(.services[]; (.privileged // false) == false and (.network_mode // "") != "host") and
  all(.services[]; ((.devices // []) | length) == 0) and
  all(.services[]; .read_only == true and (.cap_drop | index("ALL") != null) and (.security_opt | index("no-new-privileges:true") != null)) and
  (.services["modality-fetch"].secrets == null) and
  (.services["modality-fetch"].environment.HF_TOKEN == null) and
  (.services["text-primary"].ports == null) and
  (.services["text-edge"].ports[0].published == "8000") and
  (.services["text-edge"].networks | has("edge")) and
  (.services["text-edge"].networks | has("inference")) and
  ([.services[].ports[]?.host_ip] | unique == ["127.0.0.1"]) and
  ([.services["model-fetch"], .services["modality-fetch"]] | all(.[]; .cpus == 4 and .mem_limit == "8589934592" and .pids_limit == 256)) and
  ([.services[].ports[]?.published] | sort == ["10200", "8000", "8001", "8002", "8003", "8004"]) and
  (any(.services["text-primary"].volumes[]; .source == ($runtime_root + "/model-cache-integrity.py") and .target == "/opt/homecompute/model-cache-integrity.py")) and
  (any(.services["embedding-primary"].volumes[]; .source == ($runtime_root + "/model-cache-integrity.py") and .target == "/opt/homecompute/model-cache-integrity.py")) and
  (any(.services["tts-openai-adapter"].volumes[]; .source == ($runtime_root + "/openai-wyoming-tts.py") and .target == "/app/openai-wyoming-tts.py")) and
  (any(.services["model-fetch"].volumes[]; .source == ($runtime_root + "/model-cache-integrity.py") and .target == "/opt/homecompute/model-cache-integrity.py")) and
  (any(.services["modality-fetch"].volumes[]; .source == ($runtime_root + "/model-cache-integrity.py") and .target == "/opt/homecompute/model-cache-integrity.py")) and
  (.services["model-fetch"].command | join(" ") | contains("model-cache-integrity.py fetch") and contains("--max-cache-bytes")) and
  (.services["modality-fetch"].command | join(" ") | contains("model-cache-integrity.py fetch") and contains("--max-cache-bytes")) and
  (.services["text-primary"].environment.VLLM_DEFAULT_CHAT_TEMPLATE_KWARGS == "{\"enable_thinking\":false}") and
  (.services["text-primary"].command | join(" ") | contains("--tool-call-parser \"qwen3_coder\"") and contains("--enable-auto-tool-choice") and contains("--no-enable-log-requests") and contains("--default-chat-template-kwargs") and (contains("--disable-log-requests") | not)) and
  (.services["embedding-primary"].command | join(" ") | contains("--no-enable-log-requests") and (contains("--disable-log-requests") | not)) and
  (.services["stt-primary"].command | join(" ") | contains("--no-enable-log-requests") and (contains("--disable-log-requests") | not)) and
  (.services["vision-primary"].command | join(" ") | contains("--no-enable-log-requests") and contains("--gpu-memory-utilization \"0.18\"") and (contains("--lora-extra-vocab-size") | not)) and
  (.services["vision-primary"].command | join(" ") | contains("--allowed-media-domains invalid.homecompute.invalid")) and
  ((.services["stt-primary"].command | join(" ") | contains("--runner transcription")) | not) and
  (.services["modality-fetch"].command | join(" ") | contains("63_201_294") and contains("os.link(temporary, target)")) and
  (.networks.inference.internal == true) and
  (.networks.edge.internal != true) and
  (.networks["artifact-fetch"].internal != true)
' "$compute_modalities_json" >/dev/null
jq -e --arg runtime_root "$temporary_root/runtime/runtime" '
  ((.services | keys) == ["automation-edge", "automation-fetch", "automation-primary", "text-edge", "text-primary"]) and
  all(.services[]; (.privileged // false) == false and (.network_mode // "") != "host") and
  all(.services[]; .read_only == true and (.cap_drop | index("ALL") != null) and (.security_opt | index("no-new-privileges:true") != null)) and
  (.services["automation-fetch"].secrets == null) and
  (.services["automation-primary"].ports == null) and
  (.services["automation-edge"].ports[0].published == "8005") and
  (.services["automation-edge"].networks | has("edge") and has("inference")) and
  (.services["automation-primary"].networks | has("inference")) and
  (.services["automation-primary"].environment.CUTE_DSL_ARCH == "sm_121a") and
  (.services["automation-primary"].environment.VLLM_SPECULATIVE_CONFIG == "") and
  (.services["automation-primary"].environment.VLLM_DEFAULT_CHAT_TEMPLATE_KWARGS == "{\"enable_thinking\":false}") and
  (.services["automation-primary"].command | join(" ") | contains("--served-model-name automation-moe") and contains("--moe-backend \"cutlass\"") and contains("--tool-call-parser \"qwen3_coder\"") and contains("--no-enable-log-requests")) and
  .services["automation-primary"].environment.VLLM_FP8_MOE_BACKEND == "triton" and
  (any(.services["automation-primary"].volumes[]; .source == ($runtime_root + "/model-cache-integrity.py") and .target == "/opt/homecompute/model-cache-integrity.py")) and
  (any(.services["automation-edge"].volumes[]; .source == ($runtime_root + "/tcp-edge-proxy.py") and .target == "/opt/homecompute/tcp-edge-proxy.py")) and
  (.services["automation-fetch"].command | join(" ") | contains("model-cache-integrity.py fetch") and contains("--max-cache-bytes")) and
  (.networks.inference.internal == true) and
  (.networks.edge.internal != true) and
  (.networks["artifact-fetch"].internal != true)
' "$compute_automation_json" >/dev/null
control_plane_env="$temporary_root/control-plane.env"
control_plane_state="$temporary_root/state/control-plane"
mkdir -p \
  "$control_plane_state/caddy-data" \
  "$control_plane_state/caddy-config" \
  "$control_plane_state/postgres-data"
cat >"$control_plane_env" <<EOF
TIMEZONE=Europe/Copenhagen
CONTROL_PLANE_STATE_ROOT=$control_plane_state
CONTROL_PLANE_SECRET_GID=1
CONTROL_PLANE_EDGE_SUBNET=172.28.200.0/24
CONTROL_PLANE_EDGE_GATEWAY=172.28.200.1
CADDY_EDGE_IP=172.28.200.2
LITELLM_EDGE_IP=172.28.200.3
PLAPRE_PROXY_EDGE_IP=172.28.200.4
HVISKE_PROXY_EDGE_IP=172.28.200.5
CONTROL_PLANE_CLIENTS_SUBNET=172.28.210.0/24
CADDY_CLIENTS_IP=172.28.210.2
LITELLM_CLIENTS_IP=172.28.210.3
CONTROL_PLANE_MCP_WEB_SUBNET=172.28.214.0/24
CADDY_MCP_WEB_IP=172.28.214.2
LITELLM_MCP_WEB_IP=172.28.214.3
CONTROL_PLANE_MCP_CLIENTS_SUBNET=172.28.211.0/24
CONTROL_PLANE_MCP_CLIENTS_GATEWAY=172.28.211.1
LITELLM_MCP_CLIENTS_IP=172.28.211.2
CONTROL_PLANE_MCP_BACKENDS_SUBNET=172.28.212.0/24
CONTROL_PLANE_MCP_BACKENDS_GATEWAY=172.28.212.1
LITELLM_MCP_BACKENDS_IP=172.28.212.2
CONTROL_PLANE_TAILSCALE_BIND_ADDRESS=127.0.0.1
CONTROL_PLANE_LAN_BIND_ADDRESS=127.0.0.2
CONTROL_PLANE_TAILSCALE_HTTPS_PORT=8443
CONTROL_PLANE_LAN_HTTPS_PORT=8443
AI_FQDN=ai.home.arpa
AI_LEGACY_FQDN=home-core.invalid
N8N_FQDN=n8n.home.arpa
N8N_UPSTREAM=http://192.168.30.122:15678
CHAT_FQDN=chat.home.arpa
MODELS_FQDN=models.home.arpa
LLM_FQDN=llm.home.arpa
MCP_LEGACY_FQDN=mcp.home.arpa
CADDY_IMAGE=example.invalid/caddy@sha256:0000000000000000000000000000000000000000000000000000000000000000
LITELLM_IMAGE=example.invalid/litellm@sha256:0000000000000000000000000000000000000000000000000000000000000000
POSTGRES_IMAGE=example.invalid/postgres@sha256:0000000000000000000000000000000000000000000000000000000000000000
SPEECH_PROXY_IMAGE=example.invalid/python@sha256:0000000000000000000000000000000000000000000000000000000000000000
PLAPRE_OPENAI_TTS_IMAGE=homecompute/plapre-openai-tts:validate
AUTOMATION_BACKUP_IMAGE=ghcr.io/ggml-org/llama.cpp:server@sha256:472fde764c6c0d48d76f6563aeef68fedb7bb3514b2e2b5b71997cae26412ccb
AUTOMATION_BACKUP_STATE_ROOT=/srv/state/automation-backup
AUTOMATION_BACKUP_THREADS=8
AUTOMATION_BACKUP_BATCH_THREADS=10
AUTOMATION_BACKUP_CONTEXT_SIZE=32768
AUTOMATION_BACKUP_CPUS=8.0
AUTOMATION_BACKUP_MEMORY_LIMIT=28g
COMPUTE_OPENAI_BASE_URL=https://10.77.10.10:8000/v1
COMPUTE_AUTOMATION_BASE_URL=https://10.77.10.10:8005/v1
COMPUTE_AUTOMATION_CANDIDATE_BASE_URL=https://10.77.10.10:18300/v1
COMPUTE_HOME_BASE_URL=https://10.77.10.10:8006/v1
COMPUTE_TRANSPORT=dedicated-link
PLAPRE_WYOMING_UPSTREAM_HOST=10.77.10.10
PLAPRE_WYOMING_UPSTREAM_PORT=8004
PLAPRE_WYOMING_LAN_PORT=10201
HVISKE_WYOMING_UPSTREAM_HOST=10.77.10.10
HVISKE_WYOMING_UPSTREAM_PORT=8003
HVISKE_WYOMING_LAN_PORT=10301
COMPUTE_EMBEDDING_BASE_URL=http://10.77.10.10:8001/v1
COMPUTE_VISION_BASE_URL=http://10.77.10.10:8002/v1
COMPUTE_STT_BASE_URL=http://10.77.10.10:8003/v1
COMPUTE_TTS_BASE_URL=http://10.77.10.10:8004/v1
COMPUTE_API_KEY_FILE=$secret_file
LITELLM_MASTER_KEY_FILE=$secret_file
LITELLM_SALT_KEY_FILE=$secret_file
N8N_MCP_TOKEN_FILE=$secret_file
HETZNER_INFERENCE_TOKEN_FILE=$secret_file
POSTGRES_ADMIN_PASSWORD_FILE=$secret_file
POSTGRES_APP_PASSWORD_FILE=$secret_file
EOF
docker compose --env-file "$control_plane_env" \
  -f "$REPO_ROOT/deploy/control-plane/compose.yaml" config --quiet
control_plane_json="$temporary_root/control-plane.json"
docker compose --env-file "$control_plane_env" \
  -f "$REPO_ROOT/deploy/control-plane/compose.yaml" config --format json >"$control_plane_json"
jq -e '
  ((.services | keys) == ["blender-mcp", "caddy", "litellm", "postgres"]) and
  all(.services[]; (.privileged // false) == false and (.network_mode // "") != "host") and
  all(.services[]; ((.devices // []) | length) == 0) and
  ([.services[].volumes[]? | select(.type == "bind" and .read_only != true) | .target] | sort) ==
    ["/config", "/data", "/run/homecompute/chatgpt", "/var/lib/postgresql/data"] and
  ([.services[].volumes[]? | select(.type == "bind") | .target] | sort) ==
    ["/config", "/data", "/docker-entrypoint-initdb.d/10-litellm-role.sh", "/etc/caddy/Caddyfile", "/etc/litellm/config.yaml", "/opt/blender-mcp/blender-preview.py", "/opt/blender-mcp/server.py", "/opt/homecompute/caddy-entrypoint.sh", "/opt/homecompute/homecompute_routing.py", "/opt/homecompute/litellm-entrypoint.sh", "/run/homecompute/chatgpt", "/run/homecompute/home-core-root.crt", "/var/lib/postgresql/data"] and
  (.services.caddy.ports | length == 3) and
  ([.services.caddy.ports[].host_ip] | sort == ["127.0.0.1", "127.0.0.2", "127.0.0.2"]) and
  ([.services.caddy.ports[] | select(.host_ip == "127.0.0.2" and .published == "80" and .target == 8080)] | length == 1) and
  (all(.services.caddy.ports[]; .protocol == "tcp")) and
  (.services.litellm.ports == null) and
  ([.services | to_entries[] | select(any(.value.secrets[]?; .source == "hetzner_inference_token")) | .key] == ["litellm"]) and
  (any(.services.litellm.volumes[]; .source == "/etc/homecompute/control-plane/home-core-root.crt" and .target == "/run/homecompute/home-core-root.crt" and .read_only == true)) and
  (.services.postgres.ports == null) and
  (.networks["mcp-web"].internal == true) and
  (.networks["mcp-clients"].internal == true) and
  (.networks["mcp-clients"].driver_opts["com.docker.network.bridge.name"] == "br-hc-mcpcl") and
  (.networks["mcp-backends"].internal == true) and
  (.services["blender-mcp"] |
    .ports == null and .read_only and .user == "65532:65532" and .cap_drop == ["ALL"] and
    .security_opt == ["no-new-privileges:true"] and .logging.driver == "none" and
    .environment.BLENDER_MCP_CLIENT_IP == "172.28.212.2" and
    .build.target == "blender-mcp" and .pull_policy == "never" and
    (.networks | keys == ["mcp-backends"]) and .networks["mcp-backends"].ipv4_address == "172.28.212.5") and
  (.services.caddy.networks["mcp-web"].ipv4_address == "172.28.214.2") and
  (.services.litellm.networks["mcp-web"].ipv4_address == "172.28.214.3") and
  (.services.litellm.networks["mcp-clients"].ipv4_address == "172.28.211.2") and
  (.services.litellm.networks["mcp-backends"].ipv4_address == "172.28.212.2") and
  (.services.postgres.user == "70:70") and
  (.services.postgres.cap_add == null) and
  (.services.postgres.cap_drop | index("ALL") != null) and
  (.services.caddy.cap_add == ["NET_BIND_SERVICE"]) and
  (.networks.edge.ipam.config[0].gateway == "172.28.200.1") and
  (.networks.edge.driver_opts["com.docker.network.bridge.name"] == "br-hc-ctrl") and
  ((.services.caddy.networks.podwave.aliases // []) | index("ai.home.arpa") != null) and
  (.networks.state.internal == true) and
  (.services.caddy.networks.state == null) and
  (.services.postgres.networks.edge == null)
' "$control_plane_json" >/dev/null

paperclip_env="$temporary_root/paperclip.env"
printf 'BETTER_AUTH_SECRET=validation-only\n' > "$paperclip_env"
PAPERCLIP_SECRETS_FILE="$paperclip_env" docker compose \
  -f "$REPO_ROOT/deploy/paperclip/compose.yaml" config --format json |
jq -e '
  (.services | keys == ["paperclip"]) and
  (.networks.paperclip.external == true and .networks.paperclip.name == "homecompute-paperclip") and
  (.services.paperclip |
    (.image | test("^ghcr[.]io/paperclipai/paperclip:[0-9.]+@sha256:[a-f0-9]{64}$")) and
    .user == "1000:1000" and .cap_drop == ["ALL"] and
    (.cap_add // [] | length == 0) and
    (.security_opt | index("no-new-privileges:true") != null and
      any(test("^seccomp=.*codex-seccomp[.]json$"))) and
    .ports == null and (.privileged // false | not) and
    (.networks | keys == ["paperclip"]) and
    ([.volumes[] | [.source, .target]] == [["/srv/state/paperclip", "/paperclip"]]) and
    .environment.PAPERCLIP_DEPLOYMENT_MODE == "authenticated" and
    .environment.PAPERCLIP_DEPLOYMENT_EXPOSURE == "private" and
    .environment.PAPERCLIP_PUBLIC_URL == "https://paperclip.home.arpa")
' >/dev/null
PAPERCLIP_SECRETS_FILE="$paperclip_env" docker compose --profile inference \
  -f "$REPO_ROOT/deploy/paperclip/compose.yaml" config --format json |
jq -e '
  (.services | keys == ["paperclip", "paperclip-inference"]) and
  (.services["paperclip-inference"] |
    .network_mode == "service:paperclip" and
    .depends_on.paperclip.condition == "service_healthy" and .depends_on.paperclip.restart == true and
    .ports == null and .networks == null and .user == "10001:10001" and .read_only and
    ([.volumes[] | select(.target == "/run/paperclip/inference-key" and .read_only == true)
      | .source] == ["/var/lib/homecompute/paperclip/inference-key"]))
' >/dev/null
rg -Fx $'\tbind 127.0.0.1' "$REPO_ROOT/deploy/paperclip/inference.Caddyfile" >/dev/null
PAPERCLIP_SECRETS_FILE="$paperclip_env" docker compose \
  -f "$REPO_ROOT/deploy/paperclip/compose.yaml" \
  -f "$REPO_ROOT/deploy/paperclip/connector-egress.compose.yaml" config --format json |
jq -e '
  (.services | keys == ["paperclip", "paperclip-connector-egress"]) and
  .networks.connector.internal == true and
  .networks["github-metadata"].internal == true and
  (.services.paperclip.networks | keys == ["connector", "github-metadata", "paperclip"]) and
  (.services.paperclip.networks.connector.ipv4_address == "172.30.198.3") and
  (.services.paperclip.networks["github-metadata"].ipv4_address == "172.30.198.11") and
  (.services.paperclip.extra_hosts | sort == ["api.githubcopilot.com=172.30.198.2", "github.com=172.30.198.10"]) and
  (.services["paperclip-connector-egress"] |
    (.image | test("^python:[0-9.]+-slim-bookworm@sha256:[a-f0-9]{64}$")) and
    .read_only == true and (.ports // [] | length == 0) and
    (.networks | keys == ["connector", "connector-uplink", "github-metadata"])) and
  .services.paperclip.environment.https_proxy == "http://172.30.198.2:3128" and
  (.services.paperclip.environment | has("HTTPS_PROXY") | not)' >/dev/null

jq -e '
  .services.caddy.networks.paperclip != null and
  .networks.paperclip.internal == true and
  .networks.paperclip.name == "homecompute-paperclip" and
  .services.caddy.networks["paperclip-inference"].ipv4_address == "172.28.216.2" and
  .networks["paperclip-inference"].internal == true and
  .networks["paperclip-inference"].driver_opts["com.docker.network.bridge.gateway_mode_ipv4"] == "isolated" and
  ([.services | to_entries[] | select(.value.networks.paperclip != null) | .key] == ["caddy"])
' "$control_plane_json" >/dev/null
jq -e '
  .zone == "home.arpa" and
  .records == [{"name": "paperclip.home.arpa", "type": "A", "value": "192.168.30.122", "ttl": 300}]
' "$REPO_ROOT/config/paperclip-dns.json" >/dev/null
PAPERCLIP_SECRETS_FILE="$paperclip_env" docker compose \
  -f "$REPO_ROOT/deploy/paperclip/compose.yaml" \
  -f "$REPO_ROOT/deploy/paperclip/gateway.compose.yaml" config --format json |
jq -e '
  .services.paperclip.networks["paperclip-inference"].ipv4_address == "172.28.216.3" and
  .services.paperclip.extra_hosts == ["llm.home.arpa=172.28.216.2"] and
  .services.paperclip.environment.NODE_EXTRA_CA_CERTS == "/run/homecompute/home-core-root.crt" and
  .services.paperclip.environment.SSL_CERT_FILE == "/etc/ssl/certs/ca-certificates.crt" and
  any(.services.paperclip.volumes[];
    .source == "/var/lib/homecompute/paperclip/gateway-ca-bundle.crt" and
    .target == "/etc/ssl/certs/ca-certificates.crt" and .read_only and (.bind.create_host_path != true)) and
  .networks["paperclip-inference"].external == true and
  .networks["paperclip-inference"].name == "homecompute-paperclip-inference"
' >/dev/null
rg -F 'href: https://paperclip.home.arpa/' "$REPO_ROOT/deploy/homepage/config/services.yaml" >/dev/null

printf '[validate] Paseo Compose boundary\n'
jq -e '
  .networks["paseo-inference"] |
  .name == "homecompute-paseo-inference" and .internal and
  .driver_opts["com.docker.network.bridge.gateway_mode_ipv4"] == "isolated"
' "$control_plane_json" >/dev/null
jq -e '
  ([.services | to_entries[] | select(.value.networks["paseo-inference"] != null) | .key] == ["caddy"]) and
  .services.caddy.networks["paseo-inference"].aliases == ["llm.home.arpa"]
' "$control_plane_json" >/dev/null
jq -e '
  .networks["paseo-ingress"].name == "homecompute-paseo-ingress" and
  .networks["paseo-ingress"].internal and
  .networks["paseo-ingress"].driver_opts["com.docker.network.bridge.gateway_mode_ipv4"] == "isolated" and
  ([.services | to_entries[] | select(.value.networks | has("paseo-ingress")) | .key] == ["caddy"])
' "$control_plane_json" >/dev/null
jq -e '.zone == "home.arpa" and .records == [
  {"name": "paseo.home.arpa", "type": "A", "value": "192.168.30.122", "ttl": 300}
]' "$REPO_ROOT/config/paseo-dns.json" >/dev/null
paseo_env="$temporary_root/paseo.env"
printf 'PASEO_PASSWORD=validation-only\n' >"$paseo_env"
PASEO_RELEASE=validate PASEO_RUNTIME_ENV="$paseo_env" \
  docker compose -f "$REPO_ROOT/deploy/paseo/compose.yaml" config --format json |
  jq -e '
    .networks.inference.internal and .networks.gateway.external and
    .networks.gateway.name == "homecompute-paseo-inference" and
    .networks.ingress.external and .networks.ingress.name == "homecompute-paseo-ingress" and
    all(.services[]; .read_only and .cap_drop == ["ALL"] and .logging.driver == "none") and
    (.services.paseo |
      .user == "12074:12074" and .environment.PASEO_RELAY_ENABLED == "false" and
      (.security_opt | index("seccomp:/var/lib/homecompute/paseo/seccomp.json") != null) and
      (.networks | keys == ["default", "inference", "ingress"]) and
      .tmpfs == ["/tmp:rw,nosuid,nodev,size=768m,mode=1777"] and
      (.ports | length == 1 and .[0].host_ip == "127.0.0.1" and .[0].published == "6767") and
      any(.volumes[]; .target == "/home/paseo/.paseo/plugin-settings/better-paseo/title-generation.json" and .read_only) and
      (all(.volumes[]; .target != "/run/homecompute/inference-key" and .target != "/run/github-projects/credentials"))) and
    (.services.inference | .user == "12075:12075" and .ports == null and
      (.networks | keys == ["gateway", "inference"]) and
      any(.volumes[]; .target == "/run/homecompute/inference-key" and .read_only)) and
    (.services["github-projects"] | .ports == null and (.networks | keys == ["projects"]))
  ' >/dev/null

podwave_json="$temporary_root/podwave.json"
docker compose -f "$REPO_ROOT/deploy/podwave/compose.yaml" config --format json >"$podwave_json"
jq -e '
  (.services | keys == ["podwave"]) and
  (.services.podwave.image == "homecompute/podwave:ee4037c022a4660199402e11a3b8490f691621cc") and
  (.services.podwave.ports == null and .services.podwave.read_only == true) and
  (.services.podwave.cap_drop == ["ALL"] and (.services.podwave.privileged // false) == false) and
  ([.services.podwave.volumes[] | select(.target == "/data" and .source == "/srv/state/podwave" and .read_only != true)] | length == 1) and
  ([.services.podwave.volumes[] | select(.target == "/run/homecompute/home-core-root.crt" and .source == "/etc/homecompute/control-plane/home-core-root.crt" and .read_only == true)] | length == 1) and
  (.services.podwave.networks | keys == ["inference", "podwave"]) and
  (.services.podwave.networks.inference.ipv4_address == "172.28.217.3") and
  (.networks.inference.name == "homecompute-podwave-inference" and .networks.inference.external == true) and
  (.networks.podwave.external == true and .networks.podwave.name == "homecompute-podwave")
' "$podwave_json" >/dev/null
control_plane_speech_json="$temporary_root/control-plane-speech.json"
docker compose --profile speech-proxies --env-file "$control_plane_env" \
  -f "$REPO_ROOT/deploy/control-plane/compose.yaml" config --format json >"$control_plane_speech_json"
jq -e '(.services | keys) == ["blender-mcp", "caddy", "hviske-wyoming-proxy", "litellm", "postgres"]' "$control_plane_speech_json" >/dev/null
# Historical Plapre definitions are reachable only with this explicit rollback profile.
docker compose --profile speech-proxies --profile retired-plapre --env-file "$control_plane_env" \
  -f "$REPO_ROOT/deploy/control-plane/compose.yaml" config --format json >"$control_plane_speech_json"
jq -e '
  ((.services | keys) == ["blender-mcp", "caddy", "hviske-wyoming-proxy", "litellm", "plapre-openai-tts", "plapre-wyoming-proxy", "postgres"]) and
  (.services["plapre-wyoming-proxy"].profiles == ["retired-plapre"]) and
  (.services["hviske-wyoming-proxy"].profiles == ["speech-proxies"]) and
  (.services["plapre-openai-tts"].profiles == ["retired-plapre"]) and
  (.services["plapre-openai-tts"].ports == null) and
  (.services["plapre-openai-tts"].expose == ["8004"]) and
  (.services["plapre-openai-tts"].networks | has("edge")) and
  ([.services["plapre-openai-tts"].secrets[].source] == ["compute_api_key"]) and
  (.services["plapre-openai-tts"].environment.TTS_MODEL_ALIAS == "plapre") and
  (.services["plapre-openai-tts"].environment.WYOMING_URI == "tcp://172.28.200.4:10201") and
  (.services["plapre-wyoming-proxy"].ports[0].host_ip == "127.0.0.2") and
  (.services["plapre-wyoming-proxy"].ports[0].published == "10201") and
  (.services["plapre-wyoming-proxy"].ports[0].target == 10201) and
  (.services["hviske-wyoming-proxy"].ports[0].host_ip == "127.0.0.2") and
  (.services["hviske-wyoming-proxy"].ports[0].published == "10301") and
  (.services["hviske-wyoming-proxy"].ports[0].target == 10301) and
  (.services["plapre-wyoming-proxy"].networks.edge.ipv4_address == "172.28.200.4") and
  (.services["hviske-wyoming-proxy"].networks.edge.ipv4_address == "172.28.200.5") and
  (.services["plapre-wyoming-proxy"].read_only == true and .services["hviske-wyoming-proxy"].read_only == true) and
  (.services["plapre-wyoming-proxy"].cap_drop | index("ALL") != null) and
  (.services["hviske-wyoming-proxy"].cap_drop | index("ALL") != null) and
  ((.services["plapre-wyoming-proxy"].volumes // []) | length == 0) and
  (.services["hviske-wyoming-proxy"].volumes | length == 1) and
  (.services["hviske-wyoming-proxy"].volumes[0].target == "/opt/homecompute/wyoming-openai-stt.py") and
  (.services["hviske-wyoming-proxy"].volumes[0].read_only == true) and
  (.services["hviske-wyoming-proxy"].volumes[0].source | endswith("/scripts/wyoming-openai-stt.py")) and
  (.services["hviske-wyoming-proxy"].environment.STT_MODEL == "whisper") and
  (.services["plapre-wyoming-proxy"].entrypoint == ["python3", "/opt/homecompute/plapre-wyoming.py"]) and
  (.services["hviske-wyoming-proxy"].entrypoint == ["python3", "/opt/homecompute/wyoming-openai-stt.py"]) and
  (.services["plapre-wyoming-proxy"].environment.PLAPRE_UPSTREAM_URL == "http://10.77.10.10:8004") and
  (.services["hviske-wyoming-proxy"].environment.STT_UPSTREAM_URL == "http://10.77.10.10:8003/v1/audio/transcriptions") and
  (.services["plapre-wyoming-proxy"].command | index("--tempo=1.20") != null) and
  (.services["plapre-wyoming-proxy"].command | index("--voice-alias=danish-default") != null) and
  (.services["hviske-wyoming-proxy"].secrets | map(.source) == ["compute_api_key"]) and
  (.services["hviske-wyoming-proxy"].environment.STT_MAX_AUDIO_SECONDS == "60") and
  ([.services["plapre-wyoming-proxy"], .services["hviske-wyoming-proxy"]] |
    all(.[]; .build.dockerfile == "deploy/control-plane/Dockerfile.speech-adapters" and
      .deploy.resources.reservations.devices == null and
      .healthcheck.test[2] == "/opt/homecompute/speech-adapter-health.py"))
' "$control_plane_speech_json" >/dev/null
rg -F 'iptables -w -A HC-AUTOMATION -d 172.28.200.2/32 -p tcp --dport 8443 -j RETURN' \
  "$REPO_ROOT/modules/nixos/automation-network.nix" >/dev/null
rg -F 'iptables -w -A HC-CADDY-LAN -i br-hc-n8n -s 172.28.201.2/32 -j RETURN' \
  "$REPO_ROOT/modules/nixos/automation-network.nix" >/dev/null
rg -F 'speech_gateway=(docker compose --profile speech-proxies' \
  "$REPO_ROOT/scripts/deploy-home-core.sh" >/dev/null
rg -F '"${speech_gateway[@]}" down' \
  "$REPO_ROOT/scripts/deploy-home-core.sh" >/dev/null
rg -F 'for port in 10201 10301; do' \
  "$REPO_ROOT/modules/nixos/automation-network.nix" >/dev/null
rg -F 'HC-COMPUTE-V3 -s 172.28.200.4/32 -d 10.77.10.10/32 -o enp45s0 -p tcp --dport 8004' \
  "$REPO_ROOT/modules/nixos/compute-link.nix" >/dev/null
rg -F 'HC-COMPUTE-V3 -s 172.28.200.5/32 -d 10.77.10.10/32 -o enp45s0 -p tcp --dport 8003' \
  "$REPO_ROOT/modules/nixos/compute-link.nix" >/dev/null
rg -F 'homecompute.computeSshTunnel.enable = lib.mkDefault true;' \
  "$REPO_ROOT/hosts/home-core/default.nix" >/dev/null
rg -F 'COMPUTE_AUTOMATION_BASE_URL=http://172.28.200.1:18005/v1' \
  "$REPO_ROOT/modules/nixos/application-config.nix" >/dev/null
rg -F 'COMPUTE_AUTOMATION_CANDIDATE_BASE_URL=http://172.28.200.1:18005/v1' \
  "$REPO_ROOT/modules/nixos/application-config.nix" >/dev/null
rg -F 'COMPUTE_HOME_BASE_URL=http://172.28.200.1:18006/v1' \
  "$REPO_ROOT/modules/nixos/application-config.nix" >/dev/null
rg -F 'PLAPRE_WYOMING_UPSTREAM_PORT=18201' \
  "$REPO_ROOT/modules/nixos/application-config.nix" >/dev/null
rg -F 'HVISKE_WYOMING_UPSTREAM_PORT=18301' \
  "$REPO_ROOT/modules/nixos/application-config.nix" >/dev/null
rg -F -- '-o ExitOnForwardFailure=yes' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F -- '-o ServerAliveInterval=15' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F -- 'exec ssh -F /dev/null -N -T' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F -- '-L "$bind_address:18005:127.0.0.1:18400"' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F -- '-L "$bind_address:18006:127.0.0.1:8006"' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F -- '-L "$bind_address:18201:127.0.0.1:8004"' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F -- '-L "$bind_address:18301:127.0.0.1:8003"' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
[[ $(rg -c '^[[:space:]]+-L ' "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix") == 6 ]]
if rg -n '^[[:space:]]+-(D|R) ' "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix"; then
  printf '[validate] compute SSH fallback contains an unapproved dynamic or remote forward\n' >&2
  exit 1
fi
rg -F 'HC-COMPUTE-TUNNEL -s 172.28.200.3/32 -d 172.28.200.1/32 -p tcp --dport 18005' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F 'HC-COMPUTE-TUNNEL -s 172.28.200.3/32 -d 172.28.200.1/32 -p tcp --dport 18006' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F 'HC-COMPUTE-TUNNEL -s 172.28.200.4/32 -d 172.28.200.1/32 -p tcp --dport 18201' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
rg -F 'HC-COMPUTE-TUNNEL -s 172.28.200.5/32 -d 172.28.200.1/32 -p tcp --dport 18301' \
  "$REPO_ROOT/modules/nixos/compute-ssh-tunnel.nix" >/dev/null
printf '[validate] Application project isolation (ADR-017)\n'
docker compose -f "$REPO_ROOT/deploy/outlook-mcp/compose.yaml" config --format json |
  jq -e '
    (.services | keys == ["outlook-mcp"]) and
    (.services["outlook-mcp"] |
      (.image | test("@sha256:[0-9a-f]{64}$")) and
      .user == "65532:65532" and .read_only and .cap_drop == ["ALL"] and
      .security_opt == ["no-new-privileges:true"] and .privileged != true and
      .ports == null and .network_mode == null and .cap_add == null and
      .mem_limit != null and .cpus > 0 and .pids_limit > 0 and
      (.networks | keys == ["mcp-clients","outbound"]) and
      (.volumes | length == 7 and all(.[];
        .type == "bind" and (if .target == "/var/lib/homecompute-openclaw/config"
        then .source == "/srv/state/outlook-mcp/oauth"
        elif .target == "/run/outlook"
        then .read_only and .source == "/srv/state/outlook-mcp/relay"
        else .read_only and (.target | startswith("/app/")) and (.source | endswith(".py")) end)))) and
    (.networks.outbound | .driver == "bridge" and .external != true) and
    (.networks["mcp-clients"] | .external and .name == "homecompute-control-plane_mcp-clients")
  ' >/dev/null
automation_json="$temporary_root/automation-compose.json"
INBOX_WEBHOOK_ID=validation-only docker compose \
  --env-file "$REPO_ROOT/config/automation.env.example" \
  -f "$REPO_ROOT/deploy/automation/compose.yaml" config --format json >"$automation_json"
jq -e '
  (.services.n8n.user == "1000:1000") and
  (.services.n8n.read_only == true) and
  (.services.n8n.cap_drop | index("ALL") != null) and
  (.services.n8n.security_opt | index("no-new-privileges:true") != null) and
  (.services.n8n.ports == null) and
  (.services["aula-mcp"] == null) and
  (.services.n8n.mem_limit != null) and
  (.services.n8n.cpus != null) and
  (.networks.migration.internal == true)
' "$automation_json" >/dev/null
homepage_json="$temporary_root/homepage.json"
docker compose --env-file "$REPO_ROOT/config/homepage.env.example" \
  -f "$REPO_ROOT/deploy/homepage/compose.yaml" config --format json >"$homepage_json"
jq -e '
  ((.services | keys) == ["homepage"]) and
  (.services.homepage.image | test("@sha256:[0-9a-f]{64}$")) and
  (.services.homepage.user == "1000:1000") and
  (.services.homepage.read_only == true) and
  (.services.homepage.cap_drop | index("ALL") != null) and
  (.services.homepage.security_opt | index("no-new-privileges:true") != null) and
  (.services.homepage.ports | length == 2) and
  ([.services.homepage.ports[].host_ip] | sort == ["100.110.248.102", "127.0.0.1"]) and
  all(.services.homepage.ports[]; .published == "80" and .target == 3000 and .protocol == "tcp") and
  all(.services.homepage.volumes[]; .type == "bind" and .read_only == true) and
  (.services.homepage.mem_limit > 0 and .services.homepage.cpus > 0 and .services.homepage.pids_limit > 0)
' "$homepage_json" >/dev/null
printf '[validate] Immich deployment boundary\n'
immich_json="$temporary_root/immich-compose.json"
DB_PASSWORD=validation-only docker compose \
  --env-file "$REPO_ROOT/config/immich.env.example" \
  -f "$REPO_ROOT/deploy/immich/compose.yaml" config --format json >"$immich_json"
jq -e '
  ((.services | keys) == ["database", "immich-machine-learning", "immich-server", "redis"]) and
  all(.services[];
    (.image | test("@sha256:[0-9a-f]{64}$")) and
    (.restart == "unless-stopped") and
    (.security_opt | index("no-new-privileges:true") != null) and
    (.cap_drop | index("ALL") != null) and
    (.cpus != null and .mem_limit != null and .pids_limit != null) and
    (.logging.driver == "local") and
    (.logging.options["max-size"] == "10m") and
    (.logging.options["max-file"] == "3") and
    ((.privileged // false) == false) and
    ((.network_mode // "") != "host") and
    ((.pid // "") != "host") and
    ((.ipc // "") != "host") and
    ([.volumes[]?.source] | all(contains("docker.sock") | not))
  ) and
  ([.services[].ports[]?.host_ip] | sort == ["100.110.248.102", "127.0.0.1", "192.168.30.122"]) and
  (.services["immich-server"].ports | length == 3) and
  (.services.database.ports == null) and
  (.services.redis.ports == null) and
  (.services["immich-machine-learning"].ports == null) and
  (.services.database.mem_limit == "2147483648") and
  (.services.redis.mem_limit == "536870912") and
  (any(.services["immich-server"].volumes[]; .source == "/srv/state/immich/library" and .target == "/data")) and
  (any(.services.database.volumes[]; .source == "/srv/state/immich/database" and .target == "/var/lib/postgresql/data")) and
  (all(.services[]; .networks | has("backend"))) and
  (.services["immich-server"].environment.DB_PASSWORD == "validation-only") and
  (.services.database.environment.POSTGRES_PASSWORD == "validation-only")
' "$immich_json" >/dev/null

ttlock_json="$temporary_root/ttlock-webhook.json"
docker compose --env-file "$REPO_ROOT/config/ttlock-webhook.env.example" \
  -f "$REPO_ROOT/deploy/ttlock-webhook/compose.yaml" config --format json >"$ttlock_json"
jq -e '
  ((.services | keys) == ["gateway"]) and
  (.services.gateway.build != null) and
  (.services.gateway.user == "10001:10001") and
  (.services.gateway.read_only == true) and
  (.services.gateway.cap_drop | index("ALL") != null) and
  (.services.gateway.security_opt | index("no-new-privileges:true") != null) and
  (.services.gateway.ports | length == 1) and
  (.services.gateway.ports[0].host_ip == "127.0.0.1") and
  (.services.gateway.ports[0].published == "8085") and
  (.services.gateway.ports[0].target == 8080) and
  (.services.gateway.extra_hosts == ["homeassistant.local=192.168.30.30"]) and
  (.services.gateway.mem_limit > 0 and .services.gateway.cpus > 0 and .services.gateway.pids_limit > 0) and
  (.networks.gateway.enable_ipv6 == false) and
  (.networks.gateway.driver_opts["com.docker.network.bridge.host_binding_ipv4"] == "127.0.0.1")
' "$ttlock_json" >/dev/null
python3 -m py_compile "$REPO_ROOT/deploy/ttlock-webhook/app/"*.py \
  "$REPO_ROOT/deploy/ttlock-webhook/healthcheck.py"
rg -x 'FROM python:3\.15\.[0-9]+-slim-bookworm@sha256:[0-9a-f]{64}' \
  "$REPO_ROOT/deploy/ttlock-webhook/Dockerfile" >/dev/null
rg -F 'pip install --no-compile --require-hashes -r requirements.lock' \
  "$REPO_ROOT/deploy/ttlock-webhook/Dockerfile" >/dev/null
INBOX_WEBHOOK_ID=validation-only docker compose \
  --env-file "$REPO_ROOT/config/automation.env.example" \
  -f "$REPO_ROOT/deploy/automation/compose.yaml" \
  -f "$REPO_ROOT/deploy/automation/production.yaml" config --format json >"$automation_json"
jq -e '
  (.services.n8n.ports | length == 3) and
  ([.services.n8n.ports[].host_ip] | sort == ["100.110.248.102", "127.0.0.1", "192.168.30.122"]) and
  (.services.n8n.environment.NODE_EXTRA_CA_CERTS == "/etc/ssl/certs/homecompute-caddy-root.crt") and
  (any(.services.n8n.volumes[]; .source == "/srv/state/automation/certs/homecompute-caddy-root.crt" and .target == "/etc/ssl/certs/homecompute-caddy-root.crt" and .read_only == true)) and
  (.networks.migration.internal != true) and
  (.networks.migration.enable_ipv6 == false) and
  (.networks.migration.driver_opts["com.docker.network.bridge.name"] == "br-hc-n8n") and
  (.services.n8n.networks.migration.ipv4_address == "172.28.201.2") and
  (.services["banknorwegian-mcp"] == null) and
  (.services.n8n.networks["mcp-clients"].ipv4_address == "172.28.211.3") and
  (.networks["mcp-clients"].name == "homecompute-control-plane_mcp-clients") and
  (.networks["mcp-backends"].name == "homecompute-control-plane_mcp-backends")
' "$automation_json" >/dev/null
jq -e '
  .services["aula-mcp"] |
  (.ports | length == 1) and
  (.ports[0].host_ip == "127.0.0.1" and .ports[0].target == 7878) and
  (.networks.migration.ipv4_address == "172.28.201.3") and
  (.networks["mcp-backends"].ipv4_address == "172.28.212.3") and
  (.networks | keys == ["mcp-backends", "migration"]) and
  (.user == "1000:1000" and .read_only == true) and
  (.cap_drop | index("ALL") != null) and
  (.security_opt | index("no-new-privileges:true") != null) and
  (.environment.AULA_MCP_WRITE == "0" and .environment.AULA_MCP_RAW == "0") and
  (.environment.AULA_MCP_HTTP_MAX_SESSIONS == "32") and
  (.environment.AULA_MCP_HTTP_IDLE_MS == "60000") and
  (.environment.AULA_MCP_INGRESS_PORT == null) and
  (.volumes | length == 1) and
  (.volumes[0].source == "/srv/state/automation/aula-mcp" and .volumes[0].target == "/data") and
  (.mem_limit > 0 and .cpus > 0 and .pids_limit > 0)
' "$automation_json" >/dev/null
jq -e '
  (.services["tilbudstrolden-mcp"].networks.migration.ipv4_address == "172.28.201.4") and
  (.services["tilbudstrolden-mcp"].networks["mcp-backends"].ipv4_address == "172.28.212.4") and
  (.services["tilbudstrolden-mcp"].networks | keys == ["mcp-backends", "migration"])
' "$automation_json" >/dev/null
manager_json="$temporary_root/ai-automation-manager.json"
CONTROL_PLANE_SECRET_GID=992 CADDY_CLIENTS_IP=172.28.210.2 docker compose \
  --env-file "$REPO_ROOT/config/automation.env.example" \
  -f "$REPO_ROOT/deploy/ai-automation-manager/compose.yaml" \
  -f "$REPO_ROOT/deploy/ai-automation-manager/production.yaml" config --format json >"$manager_json"
jq -es '
  .[1].services["ai-automation-manager"].networks.migration.ipv4_address as $manager |
  $manager == "172.28.201.5" and
  all(.[0].services[]; .networks.migration.ipv4_address != $manager)
' "$automation_json" "$manager_json" >/dev/null

# Books is reconciled separately from the general deployment. Validate its
# explicit host bindings, resource limits, and image pins before accepting it.
books_json="$temporary_root/books.json"
docker compose --env-file "$REPO_ROOT/config/books_importer.env.example" \
  --env-file "$REPO_ROOT/config/books_importer-secrets.env.example" \
  -f "$REPO_ROOT/deploy/books_importer/compose.yaml" config --format json >"$books_json"
jq -e '
  ((.services | keys) == ["cwa", "shelfmark", "shelfmark-automated"]) and
  all(.services[];
    (.image | test("@sha256:[0-9a-f]{64}$")) and
    (.mem_limit > 0) and (.cpus > 0) and (.pids_limit > 0) and
    (.security_opt | index("no-new-privileges:true") != null) and
    (.logging.driver == "local") and
    all(.volumes[]; .type == "bind" and (.source | startswith("/srv/state/books_importer/")))) and
  all([.services.cwa, .services.shelfmark][];
    (.ports | length == 3) and
    ([.ports[].host_ip] | sort == ["100.110.248.102", "127.0.0.1", "192.168.30.122"])) and
  (.services["shelfmark-automated"].ports == null) and
  (.services["shelfmark-automated"].environment |
    (has("SHELFMARK_URL") or has("SHELFMARK_PASSWORD") or has("GOODREADS_RSS_URL")) | not) and
  (.services.cwa.environment.PUID == "911") and
  (.services.shelfmark.environment.PUID == .services.cwa.environment.PUID) and
  (.services.shelfmark.environment |
    .LIBRARY_CHECK_CALIBRE_ENABLED == "true" and
    .HARDCOVER_SYNC_ENABLED == "true" and .HARDCOVER_SYNC_CONTENT_TYPE == "ebook" and
    .HARDCOVER_SYNC_STATUSES == "1" and .AUTO_DOWNLOAD_ENABLED == "true" and
    .AA_MIRROR_URLS == "" and .IRC_SERVER == "" and
    .LIBGEN_SEARCH_ENABLED == "true" and (.LIBGEN_MIRROR_URLS | startswith("https://")) and
    (.OCEANOFPDF_MIRROR_URLS | startswith("https://")) and
    (.SOURCE_PRIORITY | fromjson | map(select(.enabled).id) == ["oceanofpdf"]) and
    (.AUTO_DOWNLOAD_EBOOK_SOURCE_PRIORITY | fromjson | map(select(.enabled).id) == ["direct_download","libgen"])) and
  (.services.shelfmark.volumes | any(.target == "/calibre-library" and .read_only == true
    and .source == "/srv/state/books_importer/library")) and
  (.networks.default.driver_opts["com.docker.network.bridge.host_binding_ipv4"] == "127.0.0.1")
' "$books_json" >/dev/null

piper_json="$temporary_root/piper.json"
docker compose --env-file "$REPO_ROOT/config/piper-tts.env.example" \
  -f "$REPO_ROOT/deploy/piper-tts/compose.yaml" config --format json >"$piper_json"
jq -e '
  ((.services | keys) == ["moss", "piper"]) and
  (.services.moss.build.dockerfile == "Dockerfile.moss") and
  (.services.moss.user == "1000:1000") and
  (.services.moss.read_only == true) and
  (.services.moss.cap_drop | index("ALL") != null) and
  (.services.moss.security_opt | index("no-new-privileges:true") != null) and
  (.services.moss.ports | length == 2) and
  ([.services.moss.ports[].host_ip] | sort == ["127.0.0.1", "192.168.30.122"]) and
  all(.services.moss.ports[]; .published == "10200" and .target == 10200 and .protocol == "tcp") and
  (.services.moss.networks.tts.ipv4_address == "172.28.202.3") and
  (.services.moss.mem_limit > 0 and .services.moss.cpus > 0 and .services.moss.pids_limit > 0) and
  (.services.piper.image | test("@sha256:[0-9a-f]{64}$")) and
  (.services.piper.user == "1000:1000") and
  (.services.piper.read_only == true) and
  (.services.piper.cap_drop | index("ALL") != null) and
  (.services.piper.security_opt | index("no-new-privileges:true") != null) and
  (.services.piper.ports == null) and
  (.services.piper.volumes | length == 1) and
  (.services.piper.volumes[0].source == "/srv/state/piper-tts/models") and
  (.services.piper.volumes[0].read_only == true) and
  (.services.piper.networks.tts.ipv4_address == "172.28.202.2") and
  (.services.piper.mem_limit > 0 and .services.piper.cpus > 0 and .services.piper.pids_limit > 0) and
  (.networks.tts.internal != true) and
  (.networks.tts.enable_ipv6 == false) and
  (.networks.tts.driver_opts["com.docker.network.bridge.name"] == "br-hc-piper") and
  (.networks.tts.ipam.config[0].subnet == "172.28.202.0/24")
' "$piper_json" >/dev/null
python3 -m py_compile \
  "$REPO_ROOT/deploy/piper-tts/moss-wyoming.py" \
  "$REPO_ROOT/deploy/piper-tts/moss-health-check.py"
rg -F 'iptables -w -A HC-PIPER-EGRESS -s 172.28.202.3/32 -d 172.28.202.2/32 -p tcp --dport 10200 -j RETURN' \
  "$REPO_ROOT/modules/nixos/automation-network.nix" >/dev/null

stt_json="$temporary_root/wyoming-stt.json"
docker compose --env-file "$REPO_ROOT/config/wyoming-stt.env.example" \
  -f "$REPO_ROOT/deploy/wyoming-stt/compose.yaml" config --format json >"$stt_json"
jq -e '
  ((.services | keys) == ["stt"]) and
  (.services.stt.image | test("@sha256:[0-9a-f]{64}$")) and
  (.services.stt.user == "1000:1000") and
  (.services.stt.read_only == true) and
  (.services.stt.cap_drop | index("ALL") != null) and
  (.services.stt.security_opt | index("no-new-privileges:true") != null) and
  (.services.stt.environment.WYO_WHISPER_MODEL == "small-int8") and
  (.services.stt.environment.WYO_WHISPER_LANGUAGE == "da") and
  (.services.stt.environment.WYO_WHISPER_BEAM_SIZE == "1") and
  (.services.stt.environment.HF_HUB_DISABLE_XET == "1") and
  (.services.stt.environment.HF_HUB_OFFLINE == "1") and
  (.services.stt.environment.XDG_CACHE_HOME == "/data/cache") and
  (.services.stt.environment.WYO_WHISPER_LOCAL_FILES_ONLY == "true") and
  (.services.stt.healthcheck.test == ["CMD", "/usr/src/.venv/bin/python3", "/opt/homecompute/wyoming-stt-health-check.py"]) and
  (.services.stt.healthcheck.start_period == "5m0s") and
  (.services.stt.ports | length == 2) and
  ([.services.stt.ports[].host_ip] | sort == ["127.0.0.1", "192.168.30.122"]) and
  all(.services.stt.ports[]; .published == "10300" and .target == 10300 and .protocol == "tcp") and
  (.services.stt.volumes | length == 2) and
  (any(.services.stt.volumes[]; .source == "/srv/state/wyoming-stt/models" and .target == "/data" and .read_only != true)) and
  (any(.services.stt.volumes[]; (.source | endswith("/deploy/wyoming-stt/health-check.py")) and .target == "/opt/homecompute/wyoming-stt-health-check.py" and .read_only == true)) and
  (.services.stt.networks.stt.ipv4_address == "172.28.203.2") and
  (.services.stt.mem_limit > 0 and .services.stt.cpus > 0 and .services.stt.pids_limit > 0) and
  (.networks.stt.enable_ipv6 == false) and
  (.networks.stt.driver_opts["com.docker.network.bridge.name"] == "br-hc-stt") and
  (.networks.stt.ipam.config[0].subnet == "172.28.203.0/24")
' "$stt_json" >/dev/null

stt_prepare_json="$temporary_root/wyoming-stt-prepare.json"
docker compose --env-file "$REPO_ROOT/config/wyoming-stt.env.example" --profile prepare \
  -f "$REPO_ROOT/deploy/wyoming-stt/compose.yaml" config --format json >"$stt_prepare_json"
jq -e '
  ((.services | keys) == ["stt", "stt-model-fetch"]) and
  (.services["stt-model-fetch"].ports == null) and
  (.services["stt-model-fetch"].restart == "no") and
  (.services["stt-model-fetch"].environment.WYO_WHISPER_LOCAL_FILES_ONLY == null) and
  (.services["stt-model-fetch"].networks["model-fetch"].ipv4_address == "172.28.204.2") and
  (.networks["model-fetch"].driver_opts["com.docker.network.bridge.name"] == "br-hc-sttfetch") and
  (.networks["model-fetch"].ipam.config[0].subnet == "172.28.204.0/24")
' "$stt_prepare_json" >/dev/null

hviske_json="$temporary_root/hviske-stt.json"
docker compose --env-file "$REPO_ROOT/config/hviske-stt.env.example" \
  --profile prepare --profile hviske --profile hviske-http \
  -f "$REPO_ROOT/deploy/hviske-stt/compose.yaml" config --format json >"$hviske_json"
jq -e '
  ((.services | keys) == ["hviske-fetch", "hviske-http", "hviske-primary"]) and
  (.services["hviske-primary"].ports == null) and
  (.services["hviske-primary"].read_only == true) and
  (.services["hviske-primary"].cap_drop | index("ALL") != null) and
  (.services["hviske-primary"].environment.HF_HUB_OFFLINE == "1") and
  (.services["hviske-primary"].command | join(" ") | contains("--served-model-name stt-danish") and contains("--no-enable-log-requests")) and
  (.services["hviske-fetch"].ports == null) and
  (.networks.inference.internal == true) and
  (.networks["artifact-fetch"].internal != true)
' "$hviske_json" >/dev/null
# Legacy Wyoming is available only for an explicit rollback, never normal up.
hviske_legacy_json="$temporary_root/hviske-stt-legacy.json"
docker compose --env-file "$REPO_ROOT/config/hviske-stt.env.example" \
  --profile hviske --profile legacy-wyoming \
  -f "$REPO_ROOT/deploy/hviske-stt/compose.yaml" config --format json >"$hviske_legacy_json"
jq -e '
  ((.services | keys) == ["hviske-primary", "hviske-wyoming"]) and
  (.services["hviske-wyoming"].profiles == ["legacy-wyoming"]) and
  (.services["hviske-wyoming"].ports[0].host_ip == "127.0.0.1") and
  (.services["hviske-wyoming"].ports[0].published == "10301") and
  (.services["hviske-wyoming"].ports[0].target == 10301) and
  (.services["hviske-wyoming"].environment.STT_LANGUAGE == "da") and
  (.services["hviske-wyoming"].environment.STT_MAX_AUDIO_SECONDS == "60") and
  (.services["hviske-wyoming"].read_only == true)
' "$hviske_legacy_json" >/dev/null

hviske_http_json="$temporary_root/hviske-http.json"
docker compose --env-file "$REPO_ROOT/config/hviske-stt.env.example" \
  --profile hviske-http -f "$REPO_ROOT/deploy/hviske-stt/compose.yaml" \
  config --format json >"$hviske_http_json"
jq -e '
  ((.services | keys) == ["hviske-http"]) and
  (.services["hviske-http"].ports[0].host_ip == "127.0.0.1") and
  (.services["hviske-http"].ports[0].published == "8003") and
  (.services["hviske-http"].read_only == true) and
  (.services["hviske-http"].cap_drop | index("ALL") != null) and
  (.services["hviske-http"].environment.STT_MAX_UPLOAD_BYTES == "10000000") and
  (.services["hviske-http"].environment.STT_MAX_AUDIO_SECONDS == "60") and
  (.services["hviske-http"].deploy.resources.reservations.devices == null) and
  (.networks.inference.internal == true)
' "$hviske_http_json" >/dev/null

whisper_json="$temporary_root/whisper-stt.json"
WHISPER_CPP_ROLE_API_KEY_FILE="$secret_file" \
docker compose --env-file "$REPO_ROOT/config/hviske-stt.env.example" \
  -f "$REPO_ROOT/deploy/whisper-stt/compose.yaml" config --format json >"$whisper_json"
jq -e '
  (.services["whisper-primary"].ports == null) and
  (.services["whisper-primary"].read_only == true) and
  (.services["whisper-primary"].cap_drop | index("ALL") != null) and
  (.services["whisper-primary"].environment.HF_HUB_OFFLINE == "1") and
  (.services["whisper-primary"].command | join(" ") | contains("--gpu-memory-utilization 0.08") and contains("--max-num-seqs 1")) and
  (.services["whisper-http"].ports[0].host_ip == "127.0.0.1") and
  (.services["whisper-http"].ports[0].published == "8007") and
  (.services["whisper-http"].read_only == true) and
  ((.services["whisper-http"].group_add | index("10001") != null)) and
  (.services["whisper-http"].volumes | any(.target == "/run/secrets/whisper_cpp_api_key" and .read_only == true)) and
  (.services["whisper-http"].environment.STT_MAX_CONNECTIONS == "1") and
  (.services["whisper-http"].mem_limit == "268435456") and
  (.services["whisper-cpp-http"] == null) and
  (.networks.inference.internal == true)
' "$whisper_json" >/dev/null

whisper_cpp_relay_json="$temporary_root/whisper-cpp-relay.json"
WHISPER_CPP_ROLE_API_KEY_FILE="$secret_file" \
docker compose --profile cpp-production --env-file "$REPO_ROOT/config/hviske-stt.env.example" \
  -f "$REPO_ROOT/deploy/whisper-stt/compose.yaml" config --format json >"$whisper_cpp_relay_json"
jq -e '
  (.services["whisper-cpp-http"].container_name == "gb10-whisper-cpp-http") and
  (.services["whisper-cpp-http"].mem_limit == "536870912") and
  (.services["whisper-cpp-http"].restart == "no") and
  (.services["whisper-cpp-http"].ports[0].host_ip == "127.0.0.1") and
  (.services["whisper-cpp-http"].ports[0].published == "8007") and
  (.services["whisper-cpp-http"].ports[1].host_ip == "127.0.0.1") and
  (.services["whisper-cpp-http"].ports[1].published == "8003") and
  (.services["whisper-cpp-http"].environment.STT_RECORDING_MAX_UPLOAD_BYTES == "40000000") and
  (.services["whisper-cpp-http"].environment.STT_RECORDING_MAX_AUDIO_SECONDS == "1200") and
  (.services["whisper-cpp-http"].environment.STT_RECORDING_UPSTREAM_TIMEOUT_SECONDS == "1800") and
  (.services["whisper-cpp-http"].volumes | any(.target == "/run/secrets/whisper_cpp_api_key" and .read_only == true))
' "$whisper_cpp_relay_json" >/dev/null

whisper_cpp_cuda_json="$temporary_root/whisper-cpp-cuda.json"
WHISPER_CPP_HOME_COMPUTE_REVISION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
WHISPER_CPP_IMAGE_ID=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \
WHISPER_CPP_MODEL_FILE=/validation/ggml-large-v3.bin \
WHISPER_CPP_API_KEY_FILE=/validation/whisper_cpp_role_key \
WHISPER_CPP_CUDA_PATCHER_SHA256=dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd \
  docker compose --profile cuda-candidate --project-name whisper-cpp-gb10-cuda \
  -f "$REPO_ROOT/deploy/whisper-cpp-stt/compose-cuda.yaml" config --format json >"$whisper_cpp_cuda_json"
jq -e '
  ((.services | keys) == ["whisper-cpp-cuda"]) and
  (.services["whisper-cpp-cuda"].platform == "linux/arm64") and
  (.services["whisper-cpp-cuda"].ports == null) and
  (.services["whisper-cpp-cuda"].environment.WHISPER_CPP_HOME_COMPUTE_REVISION == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa") and
  (.services["whisper-cpp-cuda"].environment.WHISPER_CPP_IMAGE_ID == "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") and
  (.services["whisper-cpp-cuda"].environment.WHISPER_CPP_MAX_AUDIO_SECONDS == "180") and
  (.services["whisper-cpp-cuda"].networks.candidate == null) and
  (.networks.candidate.internal == true) and
  (.networks | has("inference") | not)
' "$whisper_cpp_cuda_json" >/dev/null

whisper_cpp_production_json="$temporary_root/whisper-cpp-cuda-production.json"
WHISPER_CPP_HOME_COMPUTE_REVISION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
WHISPER_CPP_IMAGE_ID=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \
WHISPER_CPP_MODEL_FILE=/validation/ggml-large-v3.bin \
WHISPER_CPP_API_KEY_FILE=/validation/whisper_cpp_role_key \
WHISPER_CPP_CUDA_PATCHER_SHA256=dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd \
  docker compose --profile cuda-candidate --project-name whisper-cpp-gb10-cuda \
  -f "$REPO_ROOT/deploy/whisper-cpp-stt/compose-cuda.yaml" \
  -f "$REPO_ROOT/deploy/whisper-cpp-stt/compose-cuda-production.yaml" \
  config --format json >"$whisper_cpp_production_json"
jq -e '
  (.services["whisper-cpp-cuda"].networks.inference.aliases == ["whisper-primary", "whisper-cpp-recording"]) and
  (.networks.inference.external == true) and
  (.networks.inference.name == "whisper-large-v3-stt_inference") and
  (.services["whisper-cpp-cuda"].ports == null)
' "$whisper_cpp_production_json" >/dev/null

whisper_cpp_json="$temporary_root/whisper-cpp-stt.json"
WHISPER_CPP_HOME_COMPUTE_REVISION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
WHISPER_CPP_IMAGE_ID=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \
WHISPER_CPP_MODEL_FILE=/validation/ggml-large-v3.bin \
WHISPER_CPP_API_KEY_FILE=/validation/qualification-api-key \
  docker compose --profile candidate -f "$REPO_ROOT/deploy/whisper-cpp-stt/compose.yaml" \
  config --format json >"$whisper_cpp_json"
jq -e '
  ((.services | keys) == ["whisper-cpp"]) and
  (.services["whisper-cpp"].ports == null) and
  (.services["whisper-cpp"].profiles == ["candidate"]) and
  (.services["whisper-cpp"].platform == "linux/amd64") and
  (.services["whisper-cpp"].restart == "no") and
  (.services["whisper-cpp"].read_only == true) and
  (.services["whisper-cpp"].cpus == 4) and
  (.services["whisper-cpp"].mem_limit == "12884901888") and
  (.services["whisper-cpp"].pids_limit == 128) and
  (.services["whisper-cpp"].logging.driver == "none") and
  (.services["whisper-cpp"].environment.WHISPER_CPP_MAX_AUDIO_SECONDS == "180") and
  (.services["whisper-cpp"].environment.WHISPER_CPP_MAX_UPLOAD_BYTES == "6000000") and
  (.services["whisper-cpp"].environment.WHISPER_CPP_IMAGE_ID == "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") and
  (.services["whisper-cpp"].build.args.HOME_COMPUTE_REVISION == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa") and
  (.networks.candidate.internal == true)
' "$whisper_cpp_json" >/dev/null
jq -e . "$REPO_ROOT/deploy/whisper-cpp-stt/model-pin.json" >/dev/null

printf '[validate] approved trusted communication relay boundary\n'
communication_json="$temporary_root/openclaw-communication.json"
COMMUNICATION_TLS_CERT=/validation/communication.crt COMMUNICATION_TLS_KEY=/validation/communication.key \
  docker compose -f "$REPO_ROOT/deploy/openclaw/communication/compose.yaml" \
  --profile approved-synthetic-communication config --format json >"$communication_json"
jq -e --arg relay_config "$REPO_ROOT/deploy/openclaw/communication/Caddyfile" '
  (.services | keys == ["private-relay"]) and
  (.services["private-relay"] |
    (.profiles == ["approved-synthetic-communication"]) and
    (.image == "caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0") and
    (.pull_policy == "never" and .restart == "always") and
    (.user == "1000:1000" and .read_only == true) and
    (.cap_drop == ["ALL"] and .cap_add == null) and
    (.security_opt == ["no-new-privileges:true"]) and
    ((.privileged // false) == false) and
    (.network_mode == "host" and .ports == null and .pid == null and .ipc == null) and
    (.cpus == 0.25 and .mem_limit == "134217728" and .pids_limit == 32) and
    (.environment == null) and
    (.entrypoint == ["/bin/sh", "-ec"]) and
    (.command == ["cp /usr/bin/caddy /runtime/caddy; exec /runtime/caddy run --config /etc/caddy/Caddyfile --adapter caddyfile"]) and
    (.volumes | length == 3) and
    ([.volumes[].target] | sort == ["/etc/caddy/Caddyfile", "/run/tls/communication.crt", "/run/tls/communication.key"]) and
    (any(.volumes[]; .target == "/etc/caddy/Caddyfile" and .source == $relay_config)) and
    (any(.volumes[]; .target == "/run/tls/communication.crt" and .source == "/validation/communication.crt")) and
    (any(.volumes[]; .target == "/run/tls/communication.key" and .source == "/validation/communication.key")) and
    (all(.volumes[]; .type == "bind" and .read_only == true)))
' "$communication_json" >/dev/null
# Pin the exact already-reviewed listener/source/path contract for this narrow
# host-network exception; changing it requires reviewing this gate too.
python3 - "$REPO_ROOT/deploy/openclaw/communication/Caddyfile" <<'PY'
import hashlib, pathlib, sys
assert hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest() == "02f2c75b79b27fda0c772b79189811e55af11284af3aad819a2a3bc30d13149a"
PY

# ADR-017 puts the gateway, automations, and agent sandboxes on one kernel, so
# per-project container controls are the only boundary left between them. Each
# pattern below removes that boundary outright rather than weakening it, so the
# scan covers every deployment directory instead of only the gateway. It is
# restricted to Compose files so prose describing these risks does not trip it.
if rg -n -g '*.yaml' \
  'docker\.sock|privileged:[[:space:]]*true|pid:[[:space:]]*host|ipc:[[:space:]]*host' \
  "$REPO_ROOT/deploy"; then
  printf '[validate] forbidden capability, namespace, or socket reference under deploy/\n' >&2
  exit 1
fi
# The fixed Mattermost TLS proxy needs host loopback to the dedicated app.
# Its only external listener is the exact tailnet address. Pin its routes and
# validate its services before allowing this additional host-network exception.
mattermost_json="$temporary_root/mattermost.json"
docker compose --env-file "$REPO_ROOT/config/mattermost.env.example" \
  -f "$REPO_ROOT/deploy/mattermost/compose.yaml" config --format json >"$mattermost_json"
jq -e '
  (.services | keys) == ["mattermost", "postgres", "proxy"] and
  .services.proxy.network_mode == "host" and
  (.services.proxy.ports // [] | length) == 0 and
  .services.proxy.read_only == true and
  .services.proxy.cap_drop == ["ALL"] and
  .services.proxy.cap_add == ["NET_BIND_SERVICE"] and
  (.services.proxy.security_opt | index("no-new-privileges:true")) != null and
  (.services.proxy.volumes | all(.read_only == true)) and
  .services.proxy.environment.MATTERMOST_TAILSCALE_ADDRESS == "100.110.248.102" and
  .services.mattermost.ports[0].host_ip == "127.0.0.1" and
  .services.mattermost.ports[0].published == "18065" and
  (.services.mattermost.ports | length) == 1 and
  (.services.postgres.ports // [] | length) == 0 and
  .networks.database.internal == true
' "$mattermost_json" >/dev/null
python3 - "$REPO_ROOT/deploy/mattermost/Caddyfile" <<'PY'
import hashlib, pathlib, sys
assert hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest() == "319eafea4208a3366fac753179e47b4960a1e804681db35f45eb398dad831ccc"
PY
# The communication relay is separately constrained above. Every other
# deployment retains the host-network denial.
if rg -n -g '*.yaml' -g '!**/openclaw/communication/compose.yaml' -g '!**/mattermost/compose.yaml' \
  'network_mode:[[:space:]]*host' "$REPO_ROOT/deploy"; then
  printf '[validate] unapproved host networking under deploy/\n' >&2
  exit 1
fi

printf '[validate] OpenBot guest container boundary\n'
openbot_json="$temporary_root/openbot.json"
docker compose --project-directory "$REPO_ROOT/deploy/openbot" \
  -f "$REPO_ROOT/deploy/openbot/compose.yaml" config --format json >"$openbot_json"
jq -e '
  (.services | keys == ["openbot"]) and
  (.services.openbot.image | test("^ghcr[.]io/nightly-labs/openbot@sha256:[0-9a-f]{64}$")) and
  (.services.openbot.platform == "linux/amd64") and
  (.services.openbot.cap_drop == ["ALL"] and .services.openbot.cap_add == ["SYS_CHROOT"]) and
  (.services.openbot.security_opt | index("no-new-privileges:true") != null) and
  (.services.openbot.ports == null and .services.openbot.network_mode != "host") and
  (.services.openbot.environment.NODE_EXTRA_CA_CERTS == "/run/homecompute/home-core-root.crt") and
  (.services.openbot.environment.CODEX_CA_CERTIFICATE == "/run/homecompute/home-core-root.crt") and
  (.services.openbot.environment.SSL_CERT_FILE == "/run/homecompute/agent-ca-bundle.pem") and
  (.services.openbot.extra_hosts | any(. == "homecompute-capabilities.home.arpa=10.77.20.1")) and
  (.services.openbot.volumes | length == 3 and any(.[]; .target == "/data" and .read_only != true) and
   any(.[]; .source == "/etc/homecompute-openbot/home-core-root.crt" and .target == "/run/homecompute/home-core-root.crt" and .read_only == true) and
   any(.[]; .source == "/etc/homecompute-openbot/agent-ca-bundle.pem" and .target == "/run/homecompute/agent-ca-bundle.pem" and .read_only == true)) and
  (.services.openbot.shm_size == "1073741824" and .services.openbot.stop_grace_period == "1m0s") and
  (.services.openbot.mem_limit == "8589934592" and .services.openbot.pids_limit == 2048)
' "$openbot_json" >/dev/null
grep -Fqx 'ExecStartPre=/usr/bin/docker compose --project-name homecompute-openbot --file compose.yaml pull' \
  "$REPO_ROOT/deploy/openbot/homecompute-openbot.service"
grep -Fqx "readonly IMAGE_REF=$(jq -er '.services.openbot.image' "$openbot_json")" \
  "$REPO_ROOT/deploy/openbot/homecompute-openbot-health"
grep -Fq 'release_image_id=' \
  "$REPO_ROOT/deploy/openbot/homecompute-openbot-health"

docker compose --project-directory "$REPO_ROOT/deploy/openbot" \
  -f "$REPO_ROOT/deploy/openbot/compose.vision.yaml" config --format json |
  jq -e '
    (.services | keys == ["vision"]) and
    (.services.vision |
      (.image | test("^ghcr[.]io/ggml-org/llama[.]cpp:[^@]+@sha256:[0-9a-f]{64}$")) and
      .platform == "linux/amd64" and
      .read_only and .cap_drop == ["ALL"] and .ports == null and
      (.networks | keys == ["private"]) and .logging.driver == "none" and
      (.volumes | length == 1 and .[0].target == "/models" and .[0].read_only)) and
    (.networks.private | .internal == true and .enable_ipv6 != true and
      .driver_opts["com.docker.network.bridge.gateway_mode_ipv4"] == "isolated")
  ' >/dev/null
python3 "$REPO_ROOT/tests/openbot-vision-test.py"

docker compose --project-directory "$REPO_ROOT/deploy/openbot" \
  -f "$REPO_ROOT/deploy/openbot/compose.partner.yaml" config --format json |
  jq -e --slurpfile config "$REPO_ROOT/config/openbot-network.json" '
    $config[0].partner as $partner |
    (.services | keys == ["openbot"]) and
    (.services.openbot |
      .container_name == "homecompute-openbot-partner" and
      (.image | test("^ghcr[.]io/nightly-labs/openbot@sha256:[0-9a-f]{64}$")) and
      .platform == "linux/amd64" and .restart == "no" and
      .cap_drop == ["ALL"] and .cap_add == ["SYS_CHROOT"] and
      (.security_opt | index("no-new-privileges:true") != null) and
      (.security_opt | index("seccomp=/etc/homecompute-openbot-partner/current/seccomp.json") != null) and
      .ports == null and .network_mode == null and .privileged != true and
      .environment == {"NODE_EXTRA_CA_CERTS":"/run/homecompute/home-core-root.crt",
                       "SSL_CERT_FILE":"/run/homecompute/agent-ca-bundle.pem"} and
      (.extra_hosts | sort) == ["ai.home.arpa=10.77.20.1", "llm.home.arpa=10.77.20.1"] and
      (.volumes | length == 3 and
        all(.[]; .type == "bind" and .bind.create_host_path != true) and
        any(.[]; .source == "/var/lib/homecompute-openbot-partner/data" and .target == "/data" and .read_only != true) and
        any(.[]; .source == "/etc/homecompute-openbot/home-core-root.crt" and
          .target == "/run/homecompute/home-core-root.crt" and .read_only == true) and
        any(.[]; .source == "/etc/homecompute-openbot/agent-ca-bundle.pem" and
          .target == "/run/homecompute/agent-ca-bundle.pem" and .read_only == true)) and
      .cpus == 2 and .mem_limit == "4294967296" and .pids_limit == 1024 and
      (.networks | keys == ["partner"]) and .networks.partner.ipv4_address == $partner.container_address) and
    (.networks | keys == ["partner"]) and
    (.networks.partner | .name == "homecompute-openbot-partner" and .driver == "bridge" and
      .driver_opts["com.docker.network.bridge.name"] == $partner.bridge and
      .enable_ipv6 != true and .ipam.config[0].subnet == $partner.docker_subnet)
  ' >/dev/null
grep -Fqx 'BindsTo=homecompute-openbot-partner-firewall.service docker.service' \
  "$REPO_ROOT/deploy/openbot/homecompute-openbot-partner.service"
grep -Fqx 'After=homecompute-openbot-partner-firewall.service docker.service' \
  "$REPO_ROOT/deploy/openbot/homecompute-openbot-partner.service"

# Adding a project here is the point at which its isolation gets reviewed.
# Without this check a new deploy/<name>/compose.yaml would inherit none of the
# service-level assertions above, and ADR-017's controls would quietly become
# documentation of an arrangement that no longer exists.
# Certificate maintenance uses host systemd units and the installed OpenBot container.
[[ ! -e "$REPO_ROOT/deploy/certificate-maintenance/compose.yaml" ]]
grep -Fqx 'OnCalendar=hourly' \
  "$REPO_ROOT/deploy/certificate-maintenance/homecompute-openbot-tls-monitor.timer"

# Hermes is guest-operated through its fail-closed lifecycle helper; it must
# not silently grow a host-side Compose project beside the NixOS VM boundary.
[[ -f "$REPO_ROOT/deploy/hermes/README.md" ]]
[[ ! -e "$REPO_ROOT/deploy/hermes/compose.yaml" ]]
# Optional agent office runs inside the existing sandbox, not a host container.
[[ ! -e "$REPO_ROOT/deploy/agent-office/compose.yaml" ]]
# Assistant context is an opt-in NixOS service with a private user and loopback
# API. This directory is its runbook, not a second container lifecycle.
[[ ! -e "$REPO_ROOT/deploy/assistant-context/compose.yaml" ]]
# OpenCode is an opt-in NixOS service with a private user, loopback listener,
# and Tailscale Serve route. Its runbook does not define a Compose workload.
[[ ! -e "$REPO_ROOT/deploy/opencode/compose.yaml" ]]
# Craft Anything uses a dedicated Home Core KVM guest and has no host Compose
# project or listener.
[[ ! -e "$REPO_ROOT/deploy/toolbox/compose.yaml" ]]
# Nod is a Compose overlay for a separate KVM guest with its own Docker daemon.
# whisper-cpp-stt is an opt-in CPU qualification project: internal network,
# no host ports, no production route or alias, and no restart policy.
expected_deployment_projects="$(printf '%s\n' agent-office ai-automation-manager assistant-context automation books_importer certificate-maintenance codex-worker comfyui-control compute-node control-plane embeddings hermes hviske-stt homepage immich mattermost model-manager nod omnivoice open-webui openbot openclaw opencode outlook-mcp paperclip piper-tts paseo podwave toolbox ttlock-webhook whisper-cpp-stt whisper-stt wyoming-stt | LC_ALL=C sort)"
actual_deployment_projects="$(
  cd "$REPO_ROOT/deploy" && find . -mindepth 1 -maxdepth 1 -type d |
    sed 's|^\./||' | LC_ALL=C sort
)"
if [[ "$expected_deployment_projects" != "$actual_deployment_projects" ]]; then
  printf '[validate] deploy/ project list changed; review isolation controls and update this check\n' >&2
  printf '[validate] expected: %s\n' "$(printf '%s' "$expected_deployment_projects" | tr '\n' ' ')" >&2
  printf '[validate] found:    %s\n' "$(printf '%s' "$actual_deployment_projects" | tr '\n' ' ')" >&2
  exit 1
fi

if command -v d2 >/dev/null 2>&1; then
  printf '[validate] D2 syntax/rendering\n'
  while IFS= read -r -d '' d2_file; do
    d2 "$d2_file" "$temporary_root/$(basename "${d2_file%.d2}").svg"
  done < <(find "$REPO_ROOT/diagrams" -maxdepth 1 -type f -name '*.d2' -print0)
else
  printf '[validate] D2 not installed; diagram rendering skipped\n'
fi

if command -v nix >/dev/null 2>&1; then
  printf '[validate] Nix flake evaluation\n'
  nix --extra-experimental-features 'nix-command flakes' flake check \
    "path:$REPO_ROOT" --no-build --all-systems
  nix --extra-experimental-features 'nix-command flakes' eval --impure --raw --expr \
    "let f = builtins.getFlake \"path:$REPO_ROOT\"; in (f.nixosConfigurations.home-core.extendModules { modules = [ { homecompute.computeSshTunnel.enable = true; } ]; }).config.system.build.toplevel.drvPath" \
    >/dev/null
  nix --extra-experimental-features 'nix-command flakes' eval --impure --raw --expr \
    "let f = builtins.getFlake \"path:$REPO_ROOT\"; in assert import (f.outPath + \"/tests/assistant-context-network.nix\") { flake = f; }; (f.nixosConfigurations.home-core.extendModules { modules = [ { homecompute.assistantContext = { enable = true; mode = \"active\"; inference.embedding = true; inference.briefings = true; delegation.enable = true; delivery.enable = true; managedBriefings = true; sync.enable = true; improvements.enable = true; improvements.applyReviewed = true; }; } ]; }).config.system.build.toplevel.drvPath" \
    >/dev/null
else
  printf '[validate] Nix flake evaluation (containerized)\n'
  docker run --rm \
    -v "$REPO_ROOT:/src:ro" \
    -w /src \
    nixos/nix:2.34.1@sha256:1d59121e0c361076b4f23c158d236702f2f045b3b477b51075b81ceb6188d34a \
    sh -ec \
      'nix --extra-experimental-features "nix-command flakes" flake check path:/src --no-build --all-systems
       nix --extra-experimental-features "nix-command flakes" eval --impure --raw --expr '\''let f = builtins.getFlake "path:/src"; in (f.nixosConfigurations.home-core.extendModules { modules = [ { homecompute.computeSshTunnel.enable = true; } ]; }).config.system.build.toplevel.drvPath'\'' >/dev/null
       nix --extra-experimental-features "nix-command flakes" eval --impure --raw --expr '\''let f = builtins.getFlake "path:/src"; in assert import (f.outPath + "/tests/assistant-context-network.nix") { flake = f; }; (f.nixosConfigurations.home-core.extendModules { modules = [ { homecompute.assistantContext = { enable = true; mode = "active"; inference.embedding = true; inference.briefings = true; delegation.enable = true; delivery.enable = true; managedBriefings = true; sync.enable = true; improvements.enable = true; improvements.applyReviewed = true; }; } ]; }).config.system.build.toplevel.drvPath'\'' >/dev/null'
fi

printf '[validate] PASS\n'
