# Hermes 1.0.0 qualification

This candidate builds upstream [Hermes Agent v1.0.0](https://github.com/NousResearch/hermes-agent/releases/tag/v1.0.0)
over the existing NVIDIA managed image. The source archive, runtime and base
image are recorded in [qualification.json](qualification.json). The production
selection remains in `config/hermes-release.json`.

The patch uses upstream's profile identity in the new persistence API and
retains the managed ledger's group permissions at the SQLite boundary. It retains
the private gateway control socket, the OpenShell-backed browser relay and
request-dump suppression. Mattermost is a bundled platform plugin in 1.0 and
requires a fresh authentication and owner allowlist check. Verify the browser
and Webapp through their existing client paths.

Build an isolated Linux amd64 image from the reviewed source directory:

```bash
docker build --platform linux/amd64 --progress=plain \
  --file deploy/hermes/Dockerfile.v1 \
  --tag homecompute/hermes-qualification:1.0.0 deploy/hermes
```

The build checks the pinned upstream and runtime artifacts, the NVIDIA CLI
adapter, the unprivileged integration probe and selected upstream regressions.
From a reviewed revision published on `origin/master`, use the existing private
owner configuration to validate the prerequisites and create the separate
`hermes-v1-probe` sandbox:

```bash
./scripts/setup-hermes-guest.sh qualify-v1 --config "$config"
./scripts/setup-hermes-guest.sh probe-v1 --config "$config"
```

The probe disables the candidate's Mattermost listener before granting
authentication-only access. Check restored state with a separate copy before
updating the selected owner sandbox. Retain the prior image, owner state and
verified off-host archive through the
[managed cutover and rollback procedure](../README.md#upgrade-cutover-and-rollback).
