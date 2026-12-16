#!/usr/bin/env python3
"""Validate HomeCompute model artifacts, deployments, and capability routes."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "config/model-catalog.json"
ROUTES_PATH = ROOT / "config/capability-routes.json"
LITELLM_PATH = ROOT / "deploy/control-plane/litellm-config.yaml"
YAML_BLOCK = re.compile(r"^model_list:\n.*?(?=^litellm_settings:\n)", re.MULTILINE | re.DOTALL)
REVISION = re.compile(r"^(?:[0-9a-f]{40}|sha256:[0-9a-f]{64})$")
SEMANTIC_ALIAS = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
LIFECYCLES = {"resident", "hot-standby", "cold-standby", "operator-on-demand", "disabled"}
AVAILABILITY = {"active", "intentionally-stopped", "candidate", "unavailable"}
HETZNER_INFERENCE_URL = "https://inference.hetzner.com/v1"
MEDIA_SPEC = importlib.util.spec_from_file_location("model_registry_media", ROOT / "scripts/model_registry_media.py")
assert MEDIA_SPEC and MEDIA_SPEC.loader
MEDIA = importlib.util.module_from_spec(MEDIA_SPEC)
MEDIA_SPEC.loader.exec_module(MEDIA)


class RegistryError(ValueError):
    """The model registry or its generated gateway representation is invalid."""


def obj(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RegistryError(f"{name} must be an object")
    return value


def string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RegistryError(f"{name} must be a non-empty string")
    return value


def string_list(value: Any, name: str, *, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise RegistryError(f"{name} must be a list of non-empty strings")
    if len(value) != len(set(value)):
        raise RegistryError(f"{name} must not contain duplicates")
    if not value and not allow_empty:
        raise RegistryError(f"{name} must not be empty")
    return value


def reject_secrets(value: Any, name: str = "configuration") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(part in normalized for part in ("api_key", "password", "secret", "access_token")):
                raise RegistryError(f"{name} contains secret-bearing field {key!r}")
            reject_secrets(child, f"{name}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_secrets(child, f"{name}[{index}]")


def validate(catalog: dict[str, Any], routes_doc: dict[str, Any]) -> None:
    reject_secrets(catalog, "catalog")
    reject_secrets(routes_doc, "routes")
    if catalog.get("schema_version") != 1 or routes_doc.get("schema_version") != 1:
        raise RegistryError("catalog and routes schema_version must be 1")

    runtime_profiles = obj(catalog.get("runtime_profiles"), "runtime_profiles")
    if not runtime_profiles:
        raise RegistryError("runtime_profiles must not be empty")
    for runtime_id, raw_runtime in runtime_profiles.items():
        runtime = obj(raw_runtime, f"runtime_profiles.{runtime_id}")
        string(runtime.get("family"), f"runtime_profiles.{runtime_id}.family")
        string_list(runtime.get("supported_protocols"), f"runtime_profiles.{runtime_id}.supported_protocols")
        string_list(runtime.get("capabilities"), f"runtime_profiles.{runtime_id}.capabilities")

    artifacts = obj(catalog.get("artifacts"), "artifacts")
    deployments = obj(catalog.get("deployments"), "deployments")
    if not artifacts or not deployments:
        raise RegistryError("artifacts and deployments must not be empty")
    artifact_capability_sets: dict[str, set[str]] = {}
    for artifact_id, raw_artifact in artifacts.items():
        artifact = obj(raw_artifact, f"artifacts.{artifact_id}")
        string(artifact.get("upstream_model_id"), f"artifacts.{artifact_id}.upstream_model_id")
        revision = string(artifact.get("revision"), f"artifacts.{artifact_id}.revision")
        if not REVISION.fullmatch(revision):
            raise RegistryError(f"artifacts.{artifact_id}.revision must be an immutable commit or sha256 digest")
        if artifact.get("tokenizer_revision") != revision or artifact.get("code_revision") != revision:
            raise RegistryError(f"artifacts.{artifact_id} tokenizer/code revisions must be pinned explicitly")
        string(artifact.get("license_id"), f"artifacts.{artifact_id}.license_id")
        string(artifact.get("quantization"), f"artifacts.{artifact_id}.quantization")
        context = artifact.get("max_context_tokens")
        if not isinstance(context, int) or isinstance(context, bool) or context <= 0:
            raise RegistryError(f"artifacts.{artifact_id}.max_context_tokens must be positive")
        artifact_runtimes = string_list(artifact.get("runtime_profiles"), f"artifacts.{artifact_id}.runtime_profiles")
        capabilities = set(string_list(artifact.get("capabilities"), f"artifacts.{artifact_id}.capabilities"))
        if "embedding" in capabilities:
            dimensions = artifact.get("embedding_dimensions")
            if type(dimensions) is not int or dimensions <= 0:
                raise RegistryError(f"artifacts.{artifact_id}.embedding_dimensions must be positive")
        unknown = set(artifact_runtimes) - set(runtime_profiles)
        if unknown:
            raise RegistryError(f"artifacts.{artifact_id} references unknown runtime profile(s): {', '.join(sorted(unknown))}")
        for capability, status in obj(artifact.get("qualification"), f"artifacts.{artifact_id}.qualification").items():
            if status not in {"qualified", "candidate", "failed", "not-tested"}:
                raise RegistryError(f"artifacts.{artifact_id}.qualification.{capability} is invalid")
            if capability == "" or not isinstance(capability, str):
                raise RegistryError(f"artifacts.{artifact_id} qualification names must be non-empty")
        artifact_capability_sets[artifact_id] = capabilities

    for deployment_id, raw_deployment in deployments.items():
        deployment = obj(raw_deployment, f"deployments.{deployment_id}")
        artifact_id = string(deployment.get("artifact"), f"deployments.{deployment_id}.artifact")
        runtime_id = string(deployment.get("runtime_profile"), f"deployments.{deployment_id}.runtime_profile")
        if artifact_id not in artifacts:
            raise RegistryError(f"deployments.{deployment_id} references unknown artifact {artifact_id}")
        if runtime_id not in runtime_profiles or runtime_id not in artifacts[artifact_id]["runtime_profiles"]:
            raise RegistryError(f"deployments.{deployment_id} selects an unsupported runtime profile")
        string(deployment.get("host_role"), f"deployments.{deployment_id}.host_role")
        if deployment.get("network_scope") not in {"private_local", "cloud"}:
            raise RegistryError(f"deployments.{deployment_id}.network_scope is invalid")
        endpoint_env = string(deployment.get("endpoint_env"), f"deployments.{deployment_id}.endpoint_env")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*_BASE_URL", endpoint_env):
            raise RegistryError(f"deployments.{deployment_id}.endpoint_env must reference a named environment variable")
        string(deployment.get("served_model_name"), f"deployments.{deployment_id}.served_model_name")
        if "supports_reasoning" in deployment and not isinstance(deployment["supports_reasoning"], bool):
            raise RegistryError(f"deployments.{deployment_id}.supports_reasoning must be a boolean")
        context = deployment.get("context_tokens")
        if not isinstance(context, int) or isinstance(context, bool) or context <= 0:
            raise RegistryError(f"deployments.{deployment_id}.context_tokens must be positive")
        if context > artifacts[artifact_id]["max_context_tokens"]:
            raise RegistryError(f"deployments.{deployment_id} exceeds its artifact context limit")
        concurrency = deployment.get("concurrency")
        if not isinstance(concurrency, int) or isinstance(concurrency, bool) or concurrency < 1:
            raise RegistryError(f"deployments.{deployment_id}.concurrency must be positive")
        if deployment.get("lifecycle") not in LIFECYCLES:
            raise RegistryError(f"deployments.{deployment_id}.lifecycle is invalid")
        if deployment.get("availability") not in AVAILABILITY:
            raise RegistryError(f"deployments.{deployment_id}.availability is invalid")
        priority = deployment.get("priority")
        if not isinstance(priority, int) or isinstance(priority, bool) or priority < 1:
            raise RegistryError(f"deployments.{deployment_id}.priority must be positive")

    timeouts = obj(routes_doc.get("timeout_profiles"), "timeout_profiles")
    for timeout_id, raw_timeout in timeouts.items():
        timeout = obj(raw_timeout, f"timeout_profiles.{timeout_id}")
        seconds = timeout.get("seconds")
        if not isinstance(seconds, int) or isinstance(seconds, bool) or seconds < 1:
            raise RegistryError(f"timeout_profiles.{timeout_id}.seconds must be a positive integer")
    routes = obj(routes_doc.get("routes"), "routes")
    checkpoint_aliases = {
        re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        for name in [*artifacts, *(artifact["upstream_model_id"] for artifact in artifacts.values())]
    }
    for alias, raw_route in routes.items():
        route = obj(raw_route, f"routes.{alias}")
        if not SEMANTIC_ALIAS.fullmatch(alias):
            raise RegistryError(f"route alias {alias!r} must be a lowercase semantic alias")
        if alias in checkpoint_aliases:
            raise RegistryError(f"route alias {alias!r} is a checkpoint identity; consumers must use semantic aliases")
        if alias == "auto":
            raise RegistryError("auto is not a supported capability; clients must choose an explicit alias")
        state = route.get("state")
        if state not in {"active", "candidate", "disabled"}:
            raise RegistryError(f"routes.{alias}.state is invalid")
        if route.get("privacy") != "local_only":
            raise RegistryError(f"routes.{alias}.privacy must be local_only")
        pricing = route.get("pricing_usd_per_million_tokens")
        if pricing is not None:
            pricing = obj(pricing, f"routes.{alias}.pricing_usd_per_million_tokens")
            expected_pricing_fields = {"input", "output", "cache_read", "cache_creation"}
            if set(pricing) != expected_pricing_fields:
                raise RegistryError(
                    f"routes.{alias}.pricing_usd_per_million_tokens must define "
                    "input, output, cache_read, and cache_creation"
                )
            for field, rate in pricing.items():
                if (
                    isinstance(rate, bool)
                    or not isinstance(rate, (int, float))
                    or not math.isfinite(rate)
                    or rate < 0
                ):
                    raise RegistryError(f"routes.{alias}.pricing_usd_per_million_tokens.{field} must be a finite non-negative number")
        required_capabilities = set(string_list(route.get("required_capabilities"), f"routes.{alias}.required_capabilities"))
        protocols = set(string_list(route.get("required_protocols"), f"routes.{alias}.required_protocols"))
        minimum_context = route.get("minimum_context_tokens")
        if not isinstance(minimum_context, int) or isinstance(minimum_context, bool) or minimum_context <= 0:
            raise RegistryError(f"routes.{alias}.minimum_context_tokens must be positive")
        timeout_id = string(route.get("timeout_profile"), f"routes.{alias}.timeout_profile")
        qualification_capability = route.get("qualification_capability", alias)
        if not isinstance(qualification_capability, str) or not qualification_capability:
            raise RegistryError(f"routes.{alias}.qualification_capability must be non-empty")
        if timeout_id not in timeouts:
            raise RegistryError(f"routes.{alias} references unknown timeout profile {timeout_id}")
        deployment_ids = string_list(route.get("deployments"), f"routes.{alias}.deployments", allow_empty=state == "disabled")
        if state == "disabled" and deployment_ids:
            raise RegistryError(f"disabled route {alias} must not contain deployments")
        if state != "disabled" and not deployment_ids:
            raise RegistryError(f"enabled route {alias} must contain at least one deployment")
        if state == "active" and route.get("kind") in {"candidate", "canary"}:
            raise RegistryError(f"candidate route {alias} cannot be active")
        for deployment_id in deployment_ids:
            if deployment_id not in deployments:
                raise RegistryError(f"routes.{alias} references unknown deployment {deployment_id}")
            deployment = deployments[deployment_id]
            if route["privacy"] == "local_only" and deployment.get("network_scope") != "private_local":
                raise RegistryError(f"local-only route {alias} references a non-local deployment")
            if state == "active" and deployment.get("availability") != "active":
                raise RegistryError(f"active route {alias} references a deployment that is not active")
            if state == "active" and deployment.get("lifecycle") not in {"resident", "hot-standby"}:
                raise RegistryError(f"active route {alias} references a non-resident deployment")
            artifact = artifacts[deployment["artifact"]]
            runtime = runtime_profiles[deployment["runtime_profile"]]
            if not required_capabilities.issubset(artifact_capability_sets[deployment["artifact"]]):
                raise RegistryError(f"deployment {deployment_id} lacks a capability required by {alias}")
            if not required_capabilities.issubset(runtime["capabilities"]):
                raise RegistryError(f"runtime for {deployment_id} lacks a capability required by {alias}")
            if not protocols.issubset(runtime["supported_protocols"]):
                raise RegistryError(f"runtime for {deployment_id} lacks a protocol required by {alias}")
            if deployment["context_tokens"] < minimum_context:
                raise RegistryError(f"deployment {deployment_id} does not meet {alias}'s context requirement")
            if state == "active" and artifact.get("qualification", {}).get(qualification_capability) != "qualified":
                raise RegistryError(f"active route {alias} includes an artifact not qualified for that capability")
    validate_agent_routing(catalog, routes_doc)
    validate_transcription(catalog, routes_doc)
    validate_tts(catalog, routes_doc)
    MEDIA.MediaRegistry(RegistryError).validate_video(catalog, routes_doc)


def positive_integer(value: Any, label: str, maximum: int) -> None:
    if type(value) is not int or not 1 <= value <= maximum:
        raise RegistryError(f"{label} must be an integer from 1 to {maximum}")


def validate_agent_routing(catalog: dict[str, Any], routes_doc: dict[str, Any]) -> None:
    policy = obj(routes_doc.get("agent_routing"), "agent_routing")
    positive_integer(policy.get("cooldown_seconds"), "cooldown_seconds", 600)
    positive_integer(policy.get("max_attempts"), "max_attempts", 5)
    positive_integer(policy.get("key_requests_per_minute"), "key_requests_per_minute", 600)
    positive_integer(policy.get("key_tokens_per_minute"), "key_tokens_per_minute", 1_000_000)
    providers = obj(policy.get("providers"), "agent_routing.providers")
    routes = obj(policy.get("routes"), "agent_routing.routes")
    reserved = {
        alias
        for section in ("routes", "transcription_routes", "tts_routes", "video_routes")
        for alias in routes_doc.get(section, {})
    }
    for name, raw_provider in providers.items():
        provider = obj(raw_provider, f"provider {name}")
        positive_integer(provider.get("timeout"), f"{name}.timeout", 600)
        positive_integer(provider.get("stream_timeout"), f"{name}.stream_timeout", provider["timeout"])
        if type(provider.get("structured_output")) is not bool:
            raise RegistryError(f"{name}.structured_output must record qualification")
        if "deployment" in provider:
            deployment = catalog["deployments"].get(provider["deployment"])
            if not deployment or deployment.get("network_scope") != "private_local":
                raise RegistryError(f"{name} must reference a private local deployment")
            if deployment.get("availability") not in {"active", "candidate"}:
                raise RegistryError(f"{name} must reference an available deployment")
            if set(provider) != {"deployment", "timeout", "stream_timeout", "structured_output"}:
                raise RegistryError(f"unexpected settings for local provider {name}")
            continue
        if "api_base" in provider:
            if name != "hetzner" or provider["api_base"] != HETZNER_INFERENCE_URL:
                raise RegistryError("Hetzner credentials require the official inference endpoint")
            model = string(provider.get("model"), f"{name}.model")
            if not re.fullmatch(r"openai/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", model):
                raise RegistryError(f"{name} must use a case-sensitive OpenAI-compatible model ID")
            if not set(string_list(provider.get("efforts"), f"{name}.efforts")) <= {"low", "high", "max"}:
                raise RegistryError(f"{name} has unsupported reasoning effort")
            context = provider.get("context_tokens")
            if type(context) is not int or context < 1:
                raise RegistryError(f"{name} must declare a positive context window")
            if set(provider) != {
                "model", "api_base", "context_tokens", "efforts", "timeout", "stream_timeout", "structured_output",
            }:
                raise RegistryError(f"unexpected settings for inference provider {name}")
            continue
        alias = string(provider.get("alias"), f"{name}.alias")
        if not SEMANTIC_ALIAS.fullmatch(alias) or alias in reserved:
            raise RegistryError(f"invalid or duplicate provider alias: {alias}")
        reserved.add(alias)
        if not re.fullmatch(r"chatgpt/[a-z0-9.-]+", string(provider.get("model"), f"{name}.model")):
            raise RegistryError(f"{name} must use an enrolled ChatGPT OAuth model")
        if not set(string_list(provider.get("efforts"), f"{name}.efforts", allow_empty=True)) <= {"low", "high"}:
            raise RegistryError(f"{name} has unsupported reasoning effort")
        if set(provider) != {"alias", "model", "efforts", "timeout", "stream_timeout", "structured_output"}:
            raise RegistryError(f"unexpected settings for cloud provider {name}")
    for alias, raw_route in routes.items():
        route = obj(raw_route, f"agent route {alias}")
        if not SEMANTIC_ALIAS.fullmatch(alias) or alias in reserved:
            raise RegistryError(f"invalid or duplicate agent route alias: {alias}")
        positive_integer(route.get("deadline"), f"{alias}.deadline", 600)
        privacy = route.get("privacy")
        if privacy not in {"local_only", "cloud_allowed"} or (alias == "local-only" and privacy != "local_only"):
            raise RegistryError(f"{alias} has an invalid privacy policy")
        chain = string_list(route.get("chain"), f"{alias}.chain")
        names = [target.partition(":")[0] for target in chain]
        if "embedded_images" in route and (route["embedded_images"] is not True
                or privacy != "cloud_allowed" or names != ["hetzner"]):
            raise RegistryError(f"{alias} only qualifies embedded images on the dedicated Hetzner backend")
        if len(chain) > policy["max_attempts"] or len(set(names)) != len(chain):
            raise RegistryError(f"{alias} exceeds the attempt budget or repeats a provider")
        for target in chain:
            name, _, effort = target.partition(":")
            provider = providers.get(name)
            if not provider:
                raise RegistryError(f"{alias} references unknown provider {name}")
            if "deployment" in provider:
                if effort:
                    raise RegistryError(f"{alias} specifies cloud reasoning effort for local provider {name}")
            elif privacy == "local_only" or effort not in provider["efforts"]:
                raise RegistryError(f"{alias} cannot use cloud provider or effort {target}")
    if "local-only" not in routes:
        raise RegistryError("agent routing must include local-only")
    profiles = obj(policy.get("consumer_profiles"), "consumer_profiles")
    for owner, aliases in profiles.items():
        if not SEMANTIC_ALIAS.fullmatch(owner):
            raise RegistryError(f"invalid consumer profile name: {owner}")
        if not set(string_list(aliases, f"consumer profile {owner}")) <= routes.keys():
            raise RegistryError(f"consumer profile {owner} references unknown routes")
        if "local-only" in aliases and aliases != ["local-only"]:
            raise RegistryError("a local-only credential must be dedicated to that route")
    for profile, instances in obj(policy.get("consumer_instance_routes", {}), "consumer_instance_routes").items():
        if profile not in profiles or "local-only" in profiles[profile]:
            raise RegistryError(f"invalid instance route profile: {profile}")
        for instance, aliases in obj(instances, f"{profile} instances").items():
            if not SEMANTIC_ALIAS.fullmatch(instance):
                raise RegistryError(f"invalid consumer instance: {instance}")
            declared = set(string_list(aliases, f"{profile}/{instance} instance routes"))
            if not declared <= routes.keys() or declared.intersection(profiles[profile] + ["local-only"]):
                raise RegistryError(f"{profile}/{instance} requires distinct managed aliases")


def validate_transcription(catalog: dict[str, Any], routes_doc: dict[str, Any]) -> None:
    """Validate audio deployments independently of text context requirements."""
    deployments = obj(catalog.get("transcription_deployments", {}), "transcription_deployments")
    runtimes = catalog["runtime_profiles"]
    for deployment_id, raw_deployment in deployments.items():
        name = f"transcription_deployments.{deployment_id}"
        deployment = obj(raw_deployment, name)
        if any(field in deployment for field in ("context_tokens", "max_context_tokens")):
            raise RegistryError(f"{name} must not declare a text context requirement")
        string(deployment.get("upstream_model_id"), f"{name}.upstream_model_id")
        revision = string(deployment.get("revision"), f"{name}.revision")
        if not REVISION.fullmatch(revision):
            raise RegistryError(f"{name}.revision must be an immutable commit or sha256 digest")
        if deployment.get("tokenizer_revision") != revision or deployment.get("code_revision") != revision:
            raise RegistryError(f"{name} tokenizer/code revisions must be pinned explicitly")
        string(deployment.get("license_id"), f"{name}.license_id")
        string(deployment.get("host_role"), f"{name}.host_role")
        string(deployment.get("served_model_name"), f"{name}.served_model_name")
        endpoint = string(deployment.get("endpoint_env"), f"{name}.endpoint_env")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*_BASE_URL", endpoint):
            raise RegistryError(f"{name}.endpoint_env must reference a named environment variable")
        if deployment.get("network_scope") not in {"private_local", "cloud"}:
            raise RegistryError(f"{name}.network_scope is invalid")
        runtime_id = string(deployment.get("runtime_profile"), f"{name}.runtime_profile")
        runtime = runtimes.get(runtime_id, {})
        if "audio_transcriptions" not in runtime.get("supported_protocols", []) or \
                "audio_transcription" not in runtime.get("capabilities", []):
            raise RegistryError(f"runtime for {deployment_id} lacks the transcription protocol/capability")
        for field in ("concurrency", "priority"):
            value = deployment.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise RegistryError(f"{name}.{field} must be positive")
        if deployment.get("lifecycle") not in LIFECYCLES or deployment.get("availability") not in AVAILABILITY:
            raise RegistryError(f"{name} lifecycle/availability is invalid")
    identities = {
        re.sub(r"[^a-z0-9]+", "-", identity.lower()).strip("-")
        for identity in [*deployments, *(item["upstream_model_id"] for item in deployments.values())]
    }
    for alias, raw_route in obj(routes_doc.get("transcription_routes", {}), "transcription_routes").items():
        name = f"transcription_routes.{alias}"
        route = obj(raw_route, name)
        if not SEMANTIC_ALIAS.fullmatch(alias) or alias == "auto" or alias in identities:
            raise RegistryError(f"{name} must use a lowercase semantic alias, not a checkpoint identity")
        if alias in routes_doc["routes"]:
            raise RegistryError(f"route alias {alias!r} is already used by a text route")
        if "minimum_context_tokens" in route:
            raise RegistryError(f"{name} must not declare a text context requirement")
        state = route.get("state")
        if state not in {"active", "candidate", "disabled"} or route.get("privacy") != "local_only":
            raise RegistryError(f"{name} must have a valid state and local_only privacy")
        timeout_id = string(route.get("timeout_profile"), f"{name}.timeout_profile")
        if timeout_id not in routes_doc["timeout_profiles"]:
            raise RegistryError(f"{name} references unknown timeout profile")
        selected = string_list(route.get("deployments"), f"{name}.deployments", allow_empty=state == "disabled")
        if state == "disabled" and selected:
            raise RegistryError(f"disabled route {alias} must not contain deployments")
        for deployment_id in selected:
            if deployment_id not in deployments:
                raise RegistryError(f"{name} references unknown transcription deployment {deployment_id}")
            deployment = deployments[deployment_id]
            if deployment["network_scope"] != "private_local":
                raise RegistryError(f"local-only route {alias} references a non-local deployment")
            if state == "active" and deployment["availability"] != "active":
                raise RegistryError(f"active route {alias} references a deployment that is not active")
            if state == "active" and deployment["lifecycle"] not in {"resident", "hot-standby"}:
                raise RegistryError(f"active route {alias} references a non-resident deployment")


def validate_tts(catalog: dict[str, Any], routes_doc: dict[str, Any]) -> None:
    MEDIA.MediaRegistry(RegistryError).validate_tts(catalog, routes_doc)


def _yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_model_list(catalog: dict[str, Any], routes_doc: dict[str, Any]) -> str:
    deployments = catalog["deployments"]
    lines = ["model_list:"]
    for alias, route in routes_doc["routes"].items():
        if route["state"] == "disabled":
            continue
        ordered = sorted(route["deployments"], key=lambda deployment_id: deployments[deployment_id]["priority"])
        for position, deployment_id in enumerate(ordered, start=1):
            deployment = deployments[deployment_id]
            timeout = routes_doc["timeout_profiles"][route["timeout_profile"]]["seconds"]
            embedding = "embeddings" in route["required_protocols"]
            lines.extend(
                [
                    f"  - model_name: {_yaml_quote(alias)}",
                    "    litellm_params:",
                    f"      model: {_yaml_quote('openai/' + deployment['served_model_name'])}",
                    f"      order: {position}",
                    f"      api_base: {_yaml_quote('os.environ/' + deployment['endpoint_env'])}",
                    '      api_key: "local"' if embedding else "      api_key: os.environ/COMPUTE_API_KEY",
                    f"      timeout: {timeout}",
                ]
            )
            if embedding:
                artifact = catalog["artifacts"][deployment["artifact"]]
                lines.extend([
                    "    model_info:",
                    "      mode: embedding",
                    f"      max_input_tokens: {deployment['context_tokens']}",
                    f"      output_vector_size: {artifact['embedding_dimensions']}",
                    "      input_cost_per_token: 0",
                    "      output_cost_per_token: 0",
                ])
            else:
                lines.append(f"      stream_timeout: {timeout}")
                pricing = route.get("pricing_usd_per_million_tokens")
                lines.append("    model_info:")
                if "supports_reasoning" in deployment:
                    supports_reasoning = json.dumps(deployment["supports_reasoning"])
                    lines.append(f"      supports_reasoning: {supports_reasoning}")
                if pricing is None:
                    lines.extend([
                        "      input_cost_per_token: 0",
                        "      output_cost_per_token: 0",
                    ])
                else:
                    def per_token(field: str) -> str:
                        return format(pricing[field] / 1_000_000, ".15f").rstrip("0").rstrip(".") or "0"

                    lines.extend([
                        f"      input_cost_per_token: {per_token('input')}",
                        f"      output_cost_per_token: {per_token('output')}",
                        f"      cache_read_input_token_cost: {per_token('cache_read')}",
                        f"      cache_creation_input_token_cost: {per_token('cache_creation')}",
                    ])
    transcription_deployments = catalog.get("transcription_deployments", {})
    for alias, route in routes_doc.get("transcription_routes", {}).items():
        if route["state"] == "disabled":
            continue
        ordered = sorted(route["deployments"], key=lambda item: transcription_deployments[item]["priority"])
        for position, deployment_id in enumerate(ordered, start=1):
            deployment = transcription_deployments[deployment_id]
            timeout = routes_doc["timeout_profiles"][route["timeout_profile"]]["seconds"]
            lines.extend([
                f"  - model_name: {_yaml_quote(alias)}",
                "    litellm_params:",
                f"      model: {_yaml_quote('openai/' + deployment['served_model_name'])}",
                f"      order: {position}",
                f"      api_base: {_yaml_quote('os.environ/' + deployment['endpoint_env'])}",
                "      api_key: os.environ/COMPUTE_API_KEY",
                f"      timeout: {timeout}",
                # Hviske supports JSON; LiteLLM otherwise defaults to verbose_json.
                "      response_format: json",
                "    model_info:",
                "      mode: audio_transcription",
                "      input_cost_per_second: 0",
            ])
    tts_deployments = catalog.get("tts_deployments", {})
    for alias, route in routes_doc.get("tts_routes", {}).items():
        if route["state"] == "disabled":
            continue
        ordered = sorted(route["deployments"], key=lambda item: tts_deployments[item]["priority"])
        for position, deployment_id in enumerate(ordered, start=1):
            deployment = tts_deployments[deployment_id]
            timeout = routes_doc["timeout_profiles"][route["timeout_profile"]]["seconds"]
            lines.extend([
                f"  - model_name: {_yaml_quote(alias)}",
                "    litellm_params:",
                f"      model: {_yaml_quote('openai/' + deployment['served_model_name'])}",
                f"      order: {position}",
                f"      api_base: {_yaml_quote('os.environ/' + deployment['endpoint_env'])}",
                "      api_key: os.environ/COMPUTE_API_KEY",
                f"      timeout: {timeout}",
                f"      stream_timeout: {timeout}",
                "    model_info:",
                "      mode: audio_speech",
                "      output_cost_per_character: 0",
            ])
    lines.extend(MEDIA.MediaRegistry.render_video(catalog, routes_doc))
    lines.extend(render_agent_models(catalog, routes_doc["agent_routing"]))
    return "\n".join(lines) + "\n"


def render_agent_models(catalog: dict[str, Any], policy: dict[str, Any]) -> list[str]:
    lines = []
    providers = policy["providers"]
    # Retain the existing aliases as direct selections with their old defaults.
    for provider in providers.values():
        if "alias" in provider:
            lines.extend([
                f"  - model_name: {_yaml_quote(provider['alias'])}",
                "    litellm_params:",
                f"      model: {_yaml_quote(provider['model'])}",
                "    model_info:",
                "      mode: responses",
                "      input_cost_per_token: 0",
                "      output_cost_per_token: 0",
            ])
    for alias, route in policy["routes"].items():
        for order, target in enumerate(route["chain"], 1):
            name, _, effort = target.partition(":")
            provider = providers[name]
            local = "deployment" in provider
            deployment = catalog["deployments"][provider["deployment"]] if local else None
            model = "openai/" + deployment["served_model_name"] if local else provider["model"]
            lines.extend([
                f"  - model_name: {_yaml_quote(alias)}",
                "    litellm_params:",
                f"      model: {_yaml_quote(model)}",
                f"      order: {order}",
                "      num_retries: 0",
                "      max_retries: 0",
                f"      timeout: {provider['timeout']}",
                f"      stream_timeout: {provider['stream_timeout']}",
            ])
            if local:
                lines.extend([
                    f"      api_base: {_yaml_quote('os.environ/' + deployment['endpoint_env'])}",
                    "      api_key: os.environ/COMPUTE_API_KEY",
                ])
            elif "api_base" in provider:
                lines.extend([
                    f"      api_base: {_yaml_quote(provider['api_base'])}",
                    "      api_key: os.environ/HETZNER_INFERENCE_TOKEN",
                    '      allowed_openai_params: ["reasoning_effort", "tool_choice"]',
                ])
            lines.extend([
                "    model_info:",
                f"      id: {_yaml_quote(alias + ':' + target)}",
                f"      homecompute_alias: {_yaml_quote(alias)}",
                f"      homecompute_privacy: {route['privacy']}",
                f"      homecompute_deadline: {route['deadline']}",
                f"      homecompute_max_fallbacks: {len(route['chain']) - 1}",
                f"      homecompute_effort: {_yaml_quote(effort)}",
                f"      homecompute_provider: {_yaml_quote(name)}",
                f"      homecompute_structured_output: {str(provider['structured_output']).lower()}",
                "      allowed_fails: 0",
                f"      cooldown_time: {policy['cooldown_seconds']}",
            ])
            if route.get("embedded_images"):
                lines.append("      homecompute_embedded_images: true")
            if "context_tokens" in provider:
                lines.append(f"      max_input_tokens: {provider['context_tokens']}")
            else:
                lines.extend([
                    "      input_cost_per_token: 0",
                    "      output_cost_per_token: 0",
                    "      cache_read_input_token_cost: 0",
                    "      cache_creation_input_token_cost: 0",
                ])
    return lines


def render_config(current_text: str, catalog: dict[str, Any], routes_doc: dict[str, Any]) -> str:
    matches = list(YAML_BLOCK.finditer(current_text))
    if len(matches) != 1:
        raise RegistryError("LiteLLM config must contain exactly one model_list block before litellm_settings")
    match = matches[0]
    return current_text[:match.start()] + render_model_list(catalog, routes_doc) + current_text[match.end():]


def select_candidate_deployment(
    catalog: dict[str, Any], routes_doc: dict[str, Any], alias: str, deployment_id: str
) -> dict[str, Any]:
    validate(catalog, routes_doc)
    route = routes_doc.get("routes", {}).get(alias)
    if not isinstance(route, dict) or route.get("state") != "candidate" or route.get("kind") != "candidate":
        raise RegistryError(f"{alias!r} is not an isolated candidate route")
    deployment = catalog.get("deployments", {}).get(deployment_id)
    if not isinstance(deployment, dict):
        raise RegistryError(f"unknown candidate deployment: {deployment_id}")
    if deployment.get("availability") != "candidate" or deployment.get("lifecycle") != "operator-on-demand":
        raise RegistryError("candidate route selection only accepts operator-on-demand candidate deployments")
    old = list(route.get("deployments", []))
    route["deployments"] = [deployment_id]
    try:
        validate(catalog, routes_doc)
    except RegistryError:
        route["deployments"] = old
        raise
    return routes_doc


def load_json(path: Path) -> dict[str, Any]:
    try:
        return obj(json.loads(path.read_text(encoding="utf-8")), str(path))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistryError(f"cannot read {path}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
    validate_parser.add_argument("--routes", type=Path, default=ROUTES_PATH)
    select_parser = subparsers.add_parser("select-candidate")
    select_parser.add_argument("--alias", required=True)
    select_parser.add_argument("--deployment", required=True)
    select_parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
    select_parser.add_argument("--routes", type=Path, default=ROUTES_PATH)
    for command in ("render", "check"):
        command_parser = subparsers.add_parser(command)
        command_parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
        command_parser.add_argument("--routes", type=Path, default=ROUTES_PATH)
        command_parser.add_argument("--config", type=Path, default=LITELLM_PATH)
        if command == "render":
            command_parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        catalog = load_json(args.catalog)
        routes_doc = load_json(args.routes)
        validate(catalog, routes_doc)
        if args.command == "validate":
            print(json.dumps({"catalog_version": catalog["catalog_version"], "valid": True}, sort_keys=True))
            return 0
        if args.command == "select-candidate":
            selected = select_candidate_deployment(catalog, routes_doc, args.alias, args.deployment)
            route_path = args.routes.resolve(strict=True)
            if args.routes.is_symlink():
                raise RegistryError("refusing to replace a symlinked route file")
            fd, temp_name = tempfile.mkstemp(prefix=f".{route_path.name}.", dir=route_path.parent)
            try:
                os.fchmod(fd, stat.S_IMODE(route_path.stat().st_mode))
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(selected, handle, indent=2, ensure_ascii=False)
                    handle.write("\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_name, route_path)
            except Exception:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise
            print(f"Selected {args.deployment} for candidate route {args.alias}; production aliases are unchanged")
            return 0
        current = args.config.read_text(encoding="utf-8")
        rendered = render_config(current, catalog, routes_doc)
        if args.command == "check":
            if rendered != current:
                print("LiteLLM configuration is stale; run scripts/model_registry.py render", file=sys.stderr)
                return 1
            print("LiteLLM configuration matches the canonical registry")
            return 0
        output = args.output or args.config
        output.write_text(rendered, encoding="utf-8")
        print(f"Wrote {output}")
        return 0
    except (RegistryError, OSError) as exc:
        print(f"model-registry: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
