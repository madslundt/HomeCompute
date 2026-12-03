#!/usr/bin/env bash
# Refresh the coupled OpenBot pins for a reviewed pull request.
set -Eeuo pipefail

release=$(gh api repos/nightly-labs/openbot/releases/latest --jq 'select(.draft == false and .prerelease == false) | .tag_name')
[[ "$release" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
image=ghcr.io/nightly-labs/openbot
manifest=$(docker buildx imagetools inspect "$image:${release#v}" --format '{{json .Manifest}}')
digest=$(jq -er 'select(any(.manifests[]; .platform.os == "linux" and .platform.architecture == "amd64")) | .digest' <<< "$manifest")
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]

python3 - "$release" "$image@$digest" <<'PY'
import re
import sys
from pathlib import Path

release, image = sys.argv[1:]
root = Path('deploy/openbot')
readme = root / 'README.md'
notes = readme.read_text()
release_link = r'OpenBot ([0-9]+\.[0-9]+\.[0-9]+) release\]\(https://github\.com/nightly-labs/openbot/releases/tag/v\1\)'
versions = re.findall(release_link, notes)
if len(versions) != 1:
    raise SystemExit('Expected exactly one pinned OpenBot release link')

assets = (root / 'compose.yaml', root / 'compose.partner.yaml', root / 'homecompute-openbot-health')
contents = {asset: asset.read_text() for asset in assets}
pattern = r'ghcr\.io/nightly-labs/openbot@sha256:[a-f0-9]{64}(?=\n)'
pins = [re.findall(pattern, content) for content in contents.values()]
if len(pins[0]) != 1 or any(pin != pins[0] for pin in pins):
    raise SystemExit('Expected the same immutable OpenBot pin in both Compose files and the health check')

current = tuple(map(int, versions[0].split('.')))
latest = tuple(map(int, release[1:].split('.')))
if latest < current:
    raise SystemExit('The latest upstream release is older than the pinned version')
if latest == current:
    if pins[0][0] != image:
        raise SystemExit('The pinned OpenBot release tag changed digest. Review it before replacing the pin.')
    print(f'OpenBot {release} is current.')
    sys.exit(0)

for asset, content in contents.items():
    asset.write_text(content.replace(pins[0][0], image))
readme.write_text(re.sub(release_link, f'OpenBot {release[1:]} release](https://github.com/nightly-labs/openbot/releases/tag/{release})', notes))
print(f'Prepared OpenBot {release} at {image}.')
PY
