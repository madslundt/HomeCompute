"""Reviewed Home Core container -> canonical pin, registry and migration policy."""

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
