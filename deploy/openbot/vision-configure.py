"""Configure the owner Hermes vision lane and keep its failure path local."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HOME = Path("/data/.hermes")
HERMES = "/data/.local/bin/hermes"
AUXILIARY_CLIENT = HOME / "hermes-agent/agent/auxiliary_client.py"
PREVIOUS = HOME / ".homecompute-vision-previous.json"
KEY = "auxiliary.vision"
SAFE_PRIOR = {
    "provider": "auto", "model": "", "base_url": "", "api_key": "",
    "fallback_chain": [], "extra_body": {},
}
BASE_URL = "http://homecompute-openbot-vision:8080/v1"
MANAGED = {
    "provider": "custom",
    "base_url": BASE_URL,
    "model": "openbot-vision",
    "api_key": "local",
    "api_mode": "chat_completions",
    "fallback_chain": [],
}
# Hermes can otherwise retry an explicit auxiliary route with the active main
# model on capacity errors. The guard applies only to this private endpoint.
ANCHOR = '''    task, tag, resolved_provider = route.task, route.tag, route.resolved_provider
    # Respect explicit provider choice'''
GUARD = f'''    task, tag, resolved_provider = route.task, route.tag, route.resolved_provider
    if task == "vision" and (route.base_info or "").rstrip("/") == {BASE_URL!r}:
        return None  # HomeCompute private vision route
    # Respect explicit provider choice'''


def hermes_config(*args):
    return subprocess.run(
        [HERMES, "config", *args], env={**os.environ, "HERMES_HOME": str(HOME)},
        capture_output=True, check=True, text=True, timeout=30,
    ).stdout


def write_atomic(path, text, mode):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as staged:
        try:
            staged.write(text)
            staged.flush()
            os.fsync(staged.fileno())
            os.chmod(staged.name, mode)
            os.replace(staged.name, path)
        finally:
            Path(staged.name).unlink(missing_ok=True)


def patched_auxiliary(source, enable):
    prior, desired = (ANCHOR, GUARD) if enable else (GUARD, ANCHOR)
    if source.count(desired) == 1 and prior not in source:
        return source
    if source.count(prior) != 1 or desired in source:
        raise RuntimeError("The installed Hermes fallback code needs review")
    updated = source.replace(prior, desired)
    compile(updated, str(AUXILIARY_CLIENT), "exec")
    return updated


def set_vision(value):
    hermes_config("set", KEY, json.dumps(value))
    if any(read_vision().get(key) != expected for key, expected in value.items()):
        raise RuntimeError("Hermes did not retain the expected vision settings")


def read_vision():
    # Hermes masks credential-shaped values even in JSON. Capture the scoped
    # raw value privately so the fixed local placeholder can be verified.
    value = json.loads(hermes_config("get", KEY, "--json", "--raw"))
    if not isinstance(value, dict):
        raise RuntimeError("Hermes vision settings must be a mapping")
    return value


def main(action):
    if any(path.is_symlink() for path in (HOME, HOME / "config.yaml", AUXILIARY_CLIENT, PREVIOUS)):
        raise RuntimeError("Unexpected symlink in the owner Hermes configuration")
    source = AUXILIARY_CLIENT.read_text()
    mode = AUXILIARY_CLIENT.stat().st_mode & 0o777
    current = read_vision()
    managed = all(current.get(key) == value for key, value in MANAGED.items())

    if action == "apply":
        if json.loads(hermes_config("get", "agent.image_input_mode", "--json")) not in {"auto", "text"}:
            raise RuntimeError("Owner Hermes must use automatic or text image input mode")
        patched = patched_auxiliary(source, True)
        if not PREVIOUS.exists():
            if managed:
                raise RuntimeError("Managed vision settings already exist without their rollback record")
            if any(current.get(key, value) != value for key, value in SAFE_PRIOR.items()):
                raise RuntimeError("Review the existing custom vision route before replacing it")
            if current.get("key_env") or current.get("api_key_env"):
                raise RuntimeError("Existing vision credentials require review")
            write_atomic(PREVIOUS, json.dumps(current), 0o600)
        if source != patched:
            write_atomic(AUXILIARY_CLIENT, patched, mode)
        if not managed:
            set_vision({**current, **MANAGED})
    elif action == "rollback":
        prior_source = patched_auxiliary(source, False)
        if PREVIOUS.exists():
            previous = json.loads(PREVIOUS.read_text())
            set_vision(previous)
        if prior_source != source:
            write_atomic(AUXILIARY_CLIENT, prior_source, mode)
        PREVIOUS.unlink(missing_ok=True)
    elif action == "status":
        image_mode = json.loads(hermes_config("get", "agent.image_input_mode", "--json"))
        if image_mode not in {"auto", "text"}:
            raise RuntimeError("Owner Hermes must use automatic or text image input mode")
        if not (managed and source.count(GUARD) == 1 and PREVIOUS.is_file()):
            raise RuntimeError("Owner Hermes local vision settings or fallback guard differ from source")
    else:
        raise RuntimeError("Unknown reconciliation operation")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except subprocess.CalledProcessError:
        raise SystemExit("Failed to reconcile Hermes vision settings") from None
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(str(exc)) from None
