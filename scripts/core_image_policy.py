"""Reviewed Home Core container -> canonical pin, registry and migration policy."""

import re

# First field is the non-secret source file. None for the key means a single
# literal Compose image. Database-backed apps need explicit migration review
# even on a minor/patch release, including apps using an external database.
PINS = {
    'homecompute-control-plane-caddy-1': ('config/control-plane.env.example', 'CADDY_IMAGE', 'library/caddy'),
    'homecompute-homepage-homepage-1': ('config/homepage.env.example', 'HOMEPAGE_IMAGE', 'gethomepage/homepage'),
    'homecompute-immich-redis-1': ('config/immich.env.example', 'IMMICH_VALKEY_IMAGE', 'valkey/valkey'),
    'homecompute-paperclip-paperclip-inference-1': ('deploy/paperclip/compose.yaml', None, 'library/caddy'),
    'homecompute-paperclip-paperclip-connector-egress-1': ('deploy/paperclip/connector-egress.compose.yaml', None, 'library/python'),
    'homecompute-paseo-inference-1': ('deploy/paseo/compose.yaml', None, 'library/node'),
    'homecompute-paseo-github-projects-1': ('deploy/paseo/compose.yaml', None, 'library/python'),
    'homecompute-automation-n8n-1': ('config/automation.env.example', 'N8N_IMAGE', 'n8nio/n8n'),
    'homecompute-control-plane-litellm-1': ('config/control-plane.env.example', 'LITELLM_IMAGE', 'berriai/litellm-non_root'),
    'homecompute-mattermost-mattermost-1': ('config/mattermost.env.example', 'MATTERMOST_IMAGE', 'mattermost/mattermost-team-edition'),
    'homecompute-open-webui-open-webui-1': ('config/open-webui.env.example', 'OPEN_WEBUI_IMAGE', 'open-webui/open-webui'),
    'homecompute-immich-immich-server-1': ('config/immich.env.example', 'IMMICH_SERVER_IMAGE', 'immich-app/immich-server'),
    'homecompute-immich-immich-machine-learning-1': ('config/immich.env.example', 'IMMICH_MACHINE_LEARNING_IMAGE', 'immich-app/immich-machine-learning'),
    'homecompute-books_importer-shelfmark-1': ('config/books_importer.env.example', 'SHELFMARK_IMAGE', 'calibrain/shelfmark'),
    'homecompute-books_importer-cwa-1': ('config/books_importer.env.example', 'CWA_IMAGE', 'crocodilestick/calibre-web-automated'),
    'homecompute-paperclip-paperclip-1': ('deploy/paperclip/compose.yaml', None, 'paperclipai/paperclip'),
    'homecompute-control-plane-postgres-1': ('config/control-plane.env.example', 'POSTGRES_IMAGE', 'library/postgres'),
    'homecompute-mattermost-postgres-1': ('config/mattermost.env.example', 'POSTGRES_IMAGE', 'library/postgres'),
    'homecompute-mattermost-proxy-1': ('config/mattermost.env.example', 'CADDY_IMAGE', 'library/caddy'),
}

ROUTINE = {
    ('docker.io', 'library/caddy'), ('ghcr.io', 'gethomepage/homepage'),
    ('docker.io', 'valkey/valkey'), ('docker.io', 'library/python'),
    ('docker.io', 'library/node'),
}


def routine_image(name, ref):
    rule = PINS.get(name)
    # This sidecar has no healthcheck. Keep it on the reviewed release path.
    return bool(name != 'homecompute-paseo-github-projects-1' and rule and rule[2] == ref['repository']
                and (ref['registry'], ref['repository']) in ROUTINE)


PATCH_SERVICES = {
    'homecompute-automation-n8n-1': ('n8n-io/n8n', 'n8n@'),
    'homecompute-mattermost-mattermost-1': ('mattermost/mattermost', 'v'),
}


def collectable_image(name, ref):
    return routine_image(name, ref) or (name in PATCH_SERVICES and ref['registry'] == 'docker.io'
                                         and ref['repository'] == PINS[name][2])


def release_metadata(path):
    import json
    from docker_image_updates import PublicHTTPS
    connection = PublicHTTPS('api.github.com', timeout=12)
    try:
        connection.request('GET', '/repos/' + path, headers={'User-Agent': 'HomeCompute-maintenance'})
        response = connection.getresponse()
        data = response.read(2097153)
        if response.status != 200 or len(data) > 2097152:
            raise ValueError('incomplete upstream release evidence')
        return json.loads(data)
    finally:
        connection.close()


MIGRATION_RISK = re.compile(r'migrat|breaking[ -]change|schema.?version|typeorm|queryrunner|\.sql\b|'
                  r'(?:alter|create|drop|rename|truncate)\s+(?:table|index|column|database)', re.I)


def safe_comparison(diff):
    """Require every changed line in a forward comparison. Callers hold on malformed data."""
    if (diff['status'] != 'ahead' or diff['base_commit']['sha'] != diff['merge_base_commit']['sha']
            or not isinstance(diff['files'], list) or not 0 < len(diff['files']) < 300):
        return False
    for change in diff['files']:
        lines = [line for line in change['patch'].splitlines() if line.startswith(('+', '-'))]
        if len(lines) != change['changes'] or not lines or any(MIGRATION_RISK.search(line) for line in lines):
            return False
        for path in {change['filename'], change.get('previous_filename', '')}:
            if MIGRATION_RISK.search(path):
                return False
            if re.search(r'(?:^|/)(?:db|database|entities|sqlstore|storage)/', path, re.I):
                # n8n publishes version-only package bumps across its monorepo.
                if not path.endswith('/package.json') or not all(
                        re.fullmatch(r'[+-]\s*"version":\s*"\d+\.\d+\.\d+",?', line) for line in lines):
                    return False
    return True


def qualified_patch(name, ref, installed, candidate):
    """Only patch releases with a complete forward comparison and no migration signals."""
    from infrastructure_update_policy import classify_version
    if (name not in PATCH_SERVICES or ref['registry'] != 'docker.io' or ref['repository'] != PINS[name][2]
            or ref['tag'] != candidate or installed.rsplit('.', 1)[0] != candidate.rsplit('.', 1)[0]
            or classify_version(installed, candidate, 'semver')['classification'] != 'routine'):
        return False
    repo, prefix = PATCH_SERVICES[name]
    old, new = prefix + installed, prefix + candidate
    try:
        release = release_metadata(repo + '/releases/tags/' + new)
        if (release['tag_name'] != new or release['draft'] is not False or release['prerelease'] is not False
                or MIGRATION_RISK.search(release['body'] or '')):
            return False
        diff = release_metadata(repo + '/compare/' + old + '...' + new)
        return safe_comparison(diff)
    except Exception:
        # Unavailable, malformed, redirected or truncated evidence never authorizes a patch.
        return False
