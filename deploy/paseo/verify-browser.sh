#!/bin/sh
# Run in an isolated candidate or by the unprivileged user in the live container.
set -eu

AGENT_BROWSER_SOCKET_DIR=$(mktemp -d)
export AGENT_BROWSER_SOCKET_DIR
cleanup() {
    agent-browser close >/dev/null 2>&1 || true
    rmdir "$AGENT_BROWSER_SOCKET_DIR" 2>/dev/null || true
}
trap cleanup EXIT

agent-browser open 'data:text/html,<title>HomeCompute Browser Smoke</title><button>Ready</button>'
test "$(agent-browser get title)" = 'HomeCompute Browser Smoke'
agent-browser snapshot -i | grep -q 'button "Ready"'
agent-browser open chrome://sandbox
agent-browser get text body | grep -q 'You are adequately sandboxed'
printf 'Agent Browser navigation, snapshot and Chromium sandbox verified\n'
