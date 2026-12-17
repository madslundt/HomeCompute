#!/usr/bin/env python3
"""Apply or roll back scoped LiteLLM configuration changes on Home Core."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
from pathlib import Path


REPOSITORY = "https://github.com/madslundt/HomeCompute.git"
RELEASES = Path("/srv/homecompute/releases")
STATE = Path("/var/lib/homecompute")
CONFIG = Path("deploy/control-plane/litellm-config.yaml")
COMPOSE = Path("deploy/control-plane/compose.yaml")
MOUNT = "/etc/litellm/config.yaml"
CONTAINER = "homecompute-control-plane-litellm-1"
SHA = re.compile(r"[0-9a-f]{40}")
MODEL_LIST = re.compile(r"^model_list:\n.*?(?=^litellm_settings:\n)", re.M | re.S)


def subscription_entry(model_list, family, *, optional=False):
    alias = f"chatgpt-{family}-latest"
    entries = list(re.finditer(
        rf'^  - model_name: "{alias}"\n.*?(?=^  - model_name:|\Z)',
        model_list, re.M | re.S,
    ))
    if not entries and optional:
        return None
    expected = (
        f'  - model_name: "{alias}"\n'
        '    litellm_params:\n'
        rf'      model: "chatgpt/gpt-[0-9]+(?:\.[0-9]+)*-{family}"' '\n'
        '    model_info:\n'
        '      mode: responses\n'
        '      input_cost_per_token: 0\n'
        '      output_cost_per_token: 0\n'
    )
    if len(entries) != 1 or not re.fullmatch(expected, entries[0][0]):
        raise ValueError(f"Expected a single generated subscription route for {alias}")
    return entries[0]


def render_aliases(baseline, source):
    base_blocks = list(MODEL_LIST.finditer(baseline))
    source_blocks = list(MODEL_LIST.finditer(source))
    if len(base_blocks) != 1 or len(source_blocks) != 1:
        raise ValueError("Expected a single generated model_list in each config")
    base_block, source_block = base_blocks[0], source_blocks[0]
    model_list = base_block[0]
    sol = subscription_entry(model_list, "sol")
    astra = subscription_entry(model_list, "astra", optional=True)
    desired_sol = subscription_entry(source_block[0], "sol")[0]
    desired_astra = subscription_entry(source_block[0], "astra")[0]

    if astra:
        model_list = model_list[:astra.start()] + desired_astra + model_list[astra.end():]
        sol = subscription_entry(model_list, "sol")
    else:
        desired_sol += desired_astra
    model_list = model_list[:sol.start()] + desired_sol + model_list[sol.end():]
    return baseline[:base_block.start()] + model_list + baseline[base_block.end():]


def render_automation_reasoning(baseline, source):
    entry = re.compile(r'^  - model_name: "automation-moe"\n.*?(?=^  - model_name:|\Z)', re.M | re.S)
    flag = "      supports_reasoning: true\n"
    model_info = "    model_info:\n"
    entries = []
    for config in (baseline, source):
        blocks = list(MODEL_LIST.finditer(config))
        if len(blocks) != 1:
            raise ValueError("Expected a single generated model_list in each config")
        matches = list(entry.finditer(config, blocks[0].start(), blocks[0].end()))
        if len(matches) != 1 or '      model: "openai/automation-qualification"\n' not in matches[0][0]:
            raise ValueError("Expected one automation-moe entry for the Flash-Next deployment")
        entries.append(matches[0])
    current, desired = entries
    if desired[0].count(model_info + flag) != 1:
        raise ValueError("Published automation-moe entry must declare reasoning support")
    if current[0] == desired[0]:
        return baseline
    if current[0] != desired[0].replace(model_info + flag, model_info, 1):
        raise ValueError("Expected reasoning support to be the only automation-moe change")
    return baseline[:current.start()] + desired[0] + baseline[current.end():]


def render_fjord(baseline, source):
    """Only accept the addition of the reviewed Fjord server to the running config."""
    section = re.compile(r"^  fjord:\n(?:    [^\n]+\n)+", re.M)
    blocks = section.findall(source)
    if len(blocks) != 1 or source.count("  fjord:\n") != 1:
        raise ValueError("Expected one Fjord MCP server")
    if baseline != source and (section.search(baseline) or source.replace(blocks[0], "") != baseline):
        raise ValueError("Expected the Fjord MCP server to be the only config change")
    return source


def verify_fjord_prior(baseline, prior):
    # Revalidate both steps when the active mount includes the import alias.
    read_only = re.sub(r"^  fjordimport:\n(?:    [^\n]+\n)+", "", prior, flags=re.M)
    render_fjord(baseline, read_only)
    if read_only != prior:
        render_fjord_access(read_only, prior)


ASSIST_PREFIX = """  homeassistant:
    url: http://192.168.30.30/api/mcp/assist
    transport: http
"""
ASSIST_DELEGATED = ASSIST_PREFIX + "    auth_type: oauth_delegate\n"
ASSIST_AUTH = ASSIST_PREFIX + """    auth_type: oauth2
    oauth2_flow: authorization_code
    authorization_url: http://192.168.30.30/auth/authorize
    token_url: http://192.168.30.30/auth/token
"""


ASSIST_ANCHOR = "      - homeassistant__GetLiveContext\n"
DASHBOARD_TOOLS = """      - hygge_dashboard__get_shopping_list
      - hygge_dashboard__get_discounts
      - hygge_dashboard__search_inventory
      - hygge_dashboard__get_expiring_items
      - hygge_dashboard__get_meal_plan
      - hygge_dashboard__get_energy_plan
      - hygge_dashboard__get_electricity_prices
"""


def render_assist_upgrade(baseline: str, source: str) -> str:
    """Upgrade the verified prior Assist mount without changing any other grants."""
    if baseline.count(ASSIST_AUTH) == 1 and DASHBOARD_TOOLS not in baseline:
        if (baseline.count(ASSIST_ANCHOR) == 1
                and baseline.replace(ASSIST_ANCHOR, ASSIST_ANCHOR + DASHBOARD_TOOLS) == source):
            return source
        raise ValueError("Expected only the seven dashboard reads")

    if baseline.count(ASSIST_DELEGATED) != 1 or baseline.replace(ASSIST_DELEGATED, ASSIST_AUTH) != source:
        raise ValueError("Expected only the Assist per-user authentication change")
    return source


def render_homeassistant(baseline: str, source: str) -> str:
    """Pin the reviewed Assist endpoint, credential policy and exact tool list."""
    digest = "f7c50d68272d25e539a828757e309608accb3ae986925c82d36a5686ad3d733f"
    entries = re.findall(r"^  homeassistant:\n(?:    [^\n]+\n)+", source, re.M)
    if "  homeassistant:\n" in baseline or len(entries) != 1 or source.replace(entries[0], "") != baseline:
        raise ValueError("Expected only the reviewed Home Assistant MCP registration")
    entry = entries[0]
    if entry.startswith(ASSIST_AUTH):
        entry = entry.replace(ASSIST_ANCHOR + DASHBOARD_TOOLS, ASSIST_ANCHOR, 1)
    if hashlib.sha256(entry.replace(ASSIST_AUTH, ASSIST_DELEGATED).encode()).hexdigest() != digest:
        raise ValueError("Unexpected Home Assistant MCP settings or tools")
    return source


def render_goma(baseline, source):
    """Add only Goma and its private OAuth callback origin."""
    origin = """environment_variables:
  PROXY_BASE_URL: https://llm.home.arpa

"""
    entry = """  goma:
    url: https://mcp.goma.gg/mcp/konto
    transport: http
    auth_type: oauth2
    oauth2_flow: authorization_code
    issuer: https://huossryriofxgfiykcme.supabase.co/auth/v1
    scopes: [email]
    description: Danish grocery prices, offers, recipes and personal Goma account tools
    allow_all_keys: false
    available_on_public_internet: false
    access_groups: [goma-account]
"""
    if ("  goma:\n" in baseline or "environment_variables:" in baseline
            or source.count(entry) != 1 or source.count(origin) != 1
            or source.replace(entry, "").replace(origin, "") != baseline):
        raise ValueError("Expected only the private Goma MCP and its OAuth callback origin")
    return source


def render_drafts(baseline, source):
    before = """    description: Owner personal Outlook mailbox, read-only
    allow_all_keys: false
    available_on_public_internet: false
    access_groups: [outlook-owner]
    allowed_tools: [status, inbox, search, thread]
"""
    after = before.replace("read-only", "read and create unsent drafts").replace("thread]", "thread, create_draft]")
    if baseline.count(before) != 1 or baseline.replace(before, after) != source:
        raise ValueError("Expected only the private Outlook draft tool")
    return source


def render_invoice(baseline, source):
    entry = """  bankinvoice:
    url: http://outlook-mcp:18097/mcp/invoice
    transport: http
    auth_type: oauth_delegate
    description: Transfer the current Bank Norwegian invoice to Fjord without returning mail or documents
    allow_all_keys: false
    available_on_public_internet: false
    access_groups: [bank-invoice-routine]
    allowed_tools: [sync]
"""
    if "  bankinvoice:\n" in baseline or source.count(entry) != 1 or source.replace(entry, "") != baseline:
        raise ValueError("Expected only the restricted Bank Norwegian invoice MCP alias")
    return source


def render_outlook(baseline, source):
    """Preserve every existing route, including any scoped Fjord rollout."""
    section = re.compile(r"^  outlook:\n(?:    [^\n]+\n)+", re.M)
    blocks = section.findall(source)
    if (len(blocks) != 1 or source.count("  outlook:\n") != 1
            or "    access_groups: [outlook-owner]\n" not in blocks[0]
            or "    allow_all_keys: false\n" not in blocks[0]
            or "    auth_type: oauth_delegate\n" not in blocks[0]
            or source.replace(blocks[0], "") != baseline):
        raise ValueError("Expected only the private Outlook MCP addition")
    return source


def render_fjord_access(baseline, source):
    # An existing shared read registration may acquire only this separate,
    # OpenBot-specific two-tool alias. Never widen the read group's grants.
    if "  fjordimport:\n" in source:
        entry = """  fjordimport:
    url: http://192.168.30.122:18088/mcp/
    transport: http
    description: Preview and import Fjord statements for the owner OpenBot server
    allow_all_keys: false
    available_on_public_internet: false
    access_groups: [openbot-fjord]
    allowed_tools: [preview_statement, import_statement]
"""
        if (baseline.count("    access_groups: [fjord-read, all-harness-mcps]\n") != 1
                or "  fjordimport:\n" in baseline or source.count(entry) != 1
                or source.replace(entry, "") != baseline):
            raise ValueError("Expected only the private OpenBot import registration")
        return source
    old = "    access_groups: [fjord-read]\n"
    new = "    access_groups: [fjord-read, all-harness-mcps]\n"
    if baseline.count(old) != 1 or baseline.replace(old, new) != source:
        raise ValueError("Expected only the Fjord harness grant to change")
    return source


def run(*args, env=None, timeout=30):
    result = subprocess.run(
        args, env=env, capture_output=True, text=True, timeout=timeout,
    )
    if result.returncode:
        operation = args[1] if args[0] != "git" or args[1] != "-C" else args[3]
        raise RuntimeError(f"{args[0]} {operation} failed with exit {result.returncode}")
    return result.stdout


def published_config(revision):
    with tempfile.TemporaryDirectory(prefix="homecompute-litellm-source-") as source:
        run("git", "-C", source, "init", "--quiet")
        run("git", "-C", source, "fetch", "--quiet", "--depth=1",
            REPOSITORY, "refs/heads/master", timeout=180)
        if run("git", "-C", source, "rev-parse", "FETCH_HEAD").strip() != revision:
            raise ValueError("Selected revision must match published origin/master")
        return run("git", "-C", source, "show", f"{revision}:{CONFIG}")


def compose(release, source, *args, timeout=30):
    return run(
        "docker", "compose", "--env-file", "/etc/homecompute/control-plane.env",
        "-f", str(release / COMPOSE), *args,
        env={**os.environ, "LITELLM_CONFIG_FILE": str(source)}, timeout=timeout,
    )


def inspection():
    return json.loads(run("docker", "inspect", CONTAINER))[0]


def mounted_source(container):
    mounts = [mount for mount in container["Mounts"] if mount["Destination"] == MOUNT]
    if len(mounts) != 1 or mounts[0]["Type"] != "bind" or mounts[0]["RW"]:
        raise ValueError("Expected a single read-only LiteLLM config bind mount")
    return Path(mounts[0]["Source"])


def verify_container(release, source, container, *, require_healthy=True):
    labels = container["Config"]["Labels"]
    compose_hash = compose(release, source, "config", "--hash", "litellm").split()
    if (
        labels.get("com.docker.compose.project") != "homecompute-control-plane"
        or labels.get("com.docker.compose.project.config_files") != str(release / COMPOSE)
        or compose_hash != ["litellm", labels.get("com.docker.compose.config-hash")]
        or mounted_source(container) != source
    ):
        raise ValueError("Running LiteLLM Compose configuration differs from the source")
    image = container["Config"]["Image"]
    if not re.search(r"@sha256:[0-9a-f]{64}$", image):
        raise ValueError("LiteLLM image is not digest-pinned")
    if run("docker", "image", "inspect", "--format", "{{.Id}}", image).strip() != container["Image"]:
        raise ValueError("Running LiteLLM image differs from the local digest pin")
    state = container["State"]
    healthy = state["Running"] and state.get("Health", {}).get("Status") == "healthy"
    if require_healthy and not healthy:
        raise ValueError("LiteLLM is not running and healthy")
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    if healthy and run("docker", "exec", CONTAINER, "sha256sum", MOUNT).split()[0] != expected:
        raise ValueError("Mounted LiteLLM config differs from its on-disk source")
    return expected


def recreate(release, source, image_id, *, reconcile_legacy_key=True):
    compose(
        release, source, "up", "-d", "--no-deps", "--no-build",
        "--pull", "never", "--wait", "--wait-timeout", "180", "litellm",
        timeout=240,
    )
    container = inspection()
    if container["Image"] != image_id:
        raise ValueError("LiteLLM image changed during the config rollout")
    checksum = verify_container(release, source, container)
    # Older installations can use this scoped lifecycle before the keyless
    # front door is installed. Reconcile only an already provisioned key.
    key_file = Path("/srv/state/control-plane/caddy-data/lan-catalog-key")
    if reconcile_legacy_key and (key_file.exists() or key_file.is_symlink()):
        run(sys.executable, str(Path(__file__).with_name("setup-lan-catalog-key.py")), timeout=180)
    return checksum


def change_config(release, previous, desired, image_id, *, reconcile_legacy_key=True):
    try:
        return recreate(release, desired, image_id, reconcile_legacy_key=reconcile_legacy_key)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        try:
            recreate(release, previous, image_id, reconcile_legacy_key=reconcile_legacy_key)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as rollback:
            raise RuntimeError(f"LiteLLM rollout failed ({error}); rollback failed ({rollback})") from rollback
        raise RuntimeError(f"LiteLLM rollout failed ({error}); prior config restored") from error


def install_config(path, text):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    if path.exists():
        if path.read_bytes() != text.encode():
            raise ValueError("Existing generated LiteLLM config requires review")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(text.encode())
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def deploy(action, revision, *, automation_reasoning=False, fjord_mcp=False,
           previous_fjord_revision=None, outlook_mcp=False, invoice_mcp=False, previous_outlook_revision=None,
           outlook_drafts=False, previous_invoice_revision=None, goma_mcp=False, previous_drafts_revision=None,
           homeassistant_mcp=False, previous_goma_revision=None, previous_assist_revision=None):
    if os.geteuid() != 0 or socket.gethostname() != "home-core":
        raise ValueError("Run as root on home-core")
    with (STATE / "deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        base_revision = (STATE / "deployed-revision").read_text().strip()
        release = RELEASES / base_revision
        if (
            not SHA.fullmatch(base_revision)
            or Path("/srv/homecompute/current").resolve(strict=True) != release
            or run("git", "-C", str(release), "rev-parse", "HEAD").strip() != base_revision
            or run("git", "-C", str(release), "status", "--porcelain", "--untracked-files=all")
        ):
            raise ValueError("The full-release marker and clean active checkout must agree")

        baseline = release / CONFIG
        if homeassistant_mcp:
            directory, render = "litellm-homeassistant-mcp", render_homeassistant
        elif goma_mcp:
            directory, render = "litellm-goma-mcp", render_goma
        elif outlook_drafts:
            directory, render = "litellm-outlook-drafts", render_drafts
        elif invoice_mcp:
            directory, render = "litellm-invoice-mcp", render_invoice
        elif outlook_mcp:
            directory, render = "litellm-outlook-mcp", render_outlook
        elif fjord_mcp:
            directory, render = "litellm-fjord-mcp", render_fjord
        elif automation_reasoning:
            directory, render = "litellm-automation-reasoning", render_automation_reasoning
        else:
            directory, render = "litellm-chatgpt", render_aliases
        generated = STATE / directory / f"{base_revision}-{revision}.yaml"
        extend_goma = goma_mcp or (homeassistant_mcp and previous_goma_revision)
        extend_drafts = outlook_drafts or (extend_goma and previous_drafts_revision)
        extend_invoice = invoice_mcp or (extend_drafts and previous_invoice_revision)
        if previous_fjord_revision:
            if (not (fjord_mcp or outlook_mcp or (extend_invoice and previous_outlook_revision))
                    or not SHA.fullmatch(previous_fjord_revision) or previous_fjord_revision == revision):
                raise ValueError("Expected a distinct prior Fjord rollout revision")
            prior = STATE / "litellm-fjord-mcp" / f"{base_revision}-{previous_fjord_revision}.yaml"
            verify_fjord_prior(baseline.read_text(), prior.read_text())
            baseline = prior
            if fjord_mcp:
                render = render_fjord_access
        if previous_outlook_revision:
            if (not extend_invoice or not SHA.fullmatch(previous_outlook_revision)
                    or previous_outlook_revision == revision):
                raise ValueError("Expected a distinct prior Outlook rollout revision")
            prior = STATE / "litellm-outlook-mcp" / f"{base_revision}-{previous_outlook_revision}.yaml"
            render_outlook(baseline.read_text(), prior.read_text())
            baseline = prior
        if previous_invoice_revision:
            if (not extend_drafts or not SHA.fullmatch(previous_invoice_revision)
                    or previous_invoice_revision == revision):
                raise ValueError("Expected a distinct prior invoice rollout revision")
            prior = STATE / "litellm-invoice-mcp" / f"{base_revision}-{previous_invoice_revision}.yaml"
            render_invoice(baseline.read_text(), prior.read_text())
            baseline = prior
        if previous_drafts_revision:
            if (not extend_goma or not SHA.fullmatch(previous_drafts_revision)
                    or previous_drafts_revision == revision):
                raise ValueError("Expected a distinct prior Outlook drafts rollout revision")
            prior = STATE / "litellm-outlook-drafts" / f"{base_revision}-{previous_drafts_revision}.yaml"
            render_drafts(baseline.read_text(), prior.read_text())
            baseline = prior
        if previous_goma_revision:
            if (not homeassistant_mcp or not SHA.fullmatch(previous_goma_revision)
                    or previous_goma_revision == revision):
                raise ValueError("Expected a distinct prior Goma rollout revision")
            prior = STATE / "litellm-goma-mcp" / f"{base_revision}-{previous_goma_revision}.yaml"
            render_goma(baseline.read_text(), prior.read_text())
            baseline = prior
        if previous_assist_revision:
            if (not homeassistant_mcp or not SHA.fullmatch(previous_assist_revision)
                    or previous_assist_revision == revision):
                raise ValueError("Expected a distinct prior Home Assistant revision")
            prior = STATE / directory / f"{base_revision}-{previous_assist_revision}.yaml"
            render_homeassistant(baseline.read_text(), prior.read_text())
            baseline, render = prior, render_assist_upgrade
        container = inspection()
        current = mounted_source(container)
        if current not in (baseline, generated):
            raise ValueError("LiteLLM already has a different config mount; review it before applying")
        checksum = verify_container(
            release, current, container, require_healthy=action == "apply" or current == baseline,
        )
        desired = baseline
        if action == "apply":
            base_text = baseline.read_text()
            desired_text = render(base_text, published_config(revision))
            if desired_text != base_text:
                install_config(generated, desired_text)
                desired = generated
        if desired != current:
            checksum = change_config(
                release, current, desired, container["Image"],
                reconcile_legacy_key=render is render_aliases,
            )
        print(f"LiteLLM {action} verified on host release {base_revision}")
        print(f"Source revision {revision}; mounted config SHA-256 {checksum}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("apply", "rollback"))
    parser.add_argument("revision")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--homeassistant-mcp", action="store_true", help="Apply only the private Assist MCP change")
    parser.add_argument("--previous-assist-revision", help="Upgrade the existing private Assist alias")
    parser.add_argument("--previous-goma-revision", help="Preserve the active scoped Goma rollout")
    scope.add_argument("--goma-mcp", action="store_true", help="Add only private Goma MCP and its callback origin")
    parser.add_argument("--previous-drafts-revision", help="Preserve the active scoped Outlook drafts rollout")
    scope.add_argument("--outlook-drafts", action="store_true", help="Add only the owner Outlook draft tool")
    parser.add_argument("--previous-invoice-revision", help="Preserve the active scoped invoice rollout")
    scope.add_argument("--invoice-mcp", action="store_true", help="Apply only the restricted invoice MCP alias")
    parser.add_argument("--previous-outlook-revision", help="Preserve the active scoped Outlook rollout")
    scope.add_argument("--outlook-mcp", action="store_true",
                       help="Apply only the private Outlook MCP server")
    scope.add_argument("--fjord-mcp", action="store_true",
                       help="Apply only the addition of the Fjord MCP server")
    scope.add_argument("--automation-reasoning", action="store_true",
                       help="Apply only the automation-moe reasoning capability flag")
    parser.add_argument("--previous-fjord-revision",
                        help="Extend or restore this existing private Fjord rollout")
    args = parser.parse_args()
    if not SHA.fullmatch(args.revision):
        parser.error("revision must be a full lowercase Git SHA")
    try:
        deploy(args.action, args.revision, automation_reasoning=args.automation_reasoning,
               homeassistant_mcp=args.homeassistant_mcp, previous_goma_revision=args.previous_goma_revision,
               previous_assist_revision=args.previous_assist_revision,
               goma_mcp=args.goma_mcp, previous_drafts_revision=args.previous_drafts_revision,
               fjord_mcp=args.fjord_mcp, outlook_mcp=args.outlook_mcp,
               outlook_drafts=args.outlook_drafts, previous_invoice_revision=args.previous_invoice_revision,
               invoice_mcp=args.invoice_mcp, previous_outlook_revision=args.previous_outlook_revision,
               previous_fjord_revision=args.previous_fjord_revision)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"LiteLLM deployment failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
