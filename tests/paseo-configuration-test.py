#!/usr/bin/env python3
"""Test the Paseo catalog, voice defaults and project team projection."""

from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import re
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
SETUP = runpy.run_path(str(ROOT / "scripts/setup-paseo.py"))
MODELS = set(re.findall(
    r'^  - model_name: "([^"]+)"$',
    (ROOT / "deploy/control-plane/litellm-config.yaml").read_text(), flags=re.MULTILINE,
))


class PaseoConfigurationTest(unittest.TestCase):
    def test_models_and_speech_are_split_by_capability(self):
        settings, opencode, codex = SETUP["render_settings"](MODELS)
        text, special = SETUP["model_groups"](MODELS)
        self.assertEqual({row["slug"] for row in codex["models"]}, text)
        self.assertEqual(set(opencode["providers"]["homecompute"]["models"]),
                         {model for model in text if not model.startswith("chatgpt-")})
        self.assertTrue({"embedding", "stt-danish", "omnivoice", "video"} <= special)
        self.assertEqual(settings["features"]["dictation"]["stt"]["model"], "stt-danish")
        voice = settings["features"]["voiceMode"]
        self.assertEqual(voice["llm"]["model"], "homecompute/local-only")
        self.assertEqual(voice["tts"]["voice"], "danish-default")
        self.assertFalse(settings["daemon"]["relay"]["enabled"])

    def test_private_url_matches_gateway_and_homepage(self):
        settings, _, _ = SETUP["render_settings"](MODELS)
        dns = json.loads((ROOT / "config/paseo-dns.json").read_text())
        host = dns["records"][0]["name"]
        self.assertIn(host, settings["daemon"]["hostnames"])
        self.assertIn(f"https://{host}", settings["daemon"]["cors"]["allowedOrigins"])
        caddy = (ROOT / "deploy/control-plane/Caddyfile").read_text()
        self.assertIn(f"{host} {{\n\ttls internal", caddy)
        self.assertIn(f"redir https://{host}{{uri}} 308", caddy)
        homepage = (ROOT / "deploy/homepage/config/services.yaml").read_text()
        self.assertIn(f"href: https://{host}/", homepage)
        self.assertNotIn("t3code", homepage.casefold())

    def test_better_paseo_uses_image_source_and_disables_automatic_titles(self):
        settings, _, _ = SETUP["render_settings"](MODELS)
        self.assertTrue(settings["pluginsEnabled"])
        self.assertEqual(settings["plugins"], {
            "better-paseo": {
                "source": "directory",
                "path": "/opt/paseo-plugins/better-paseo",
                "enabled": True,
            },
        })
        title_settings = json.loads((ROOT / "deploy/paseo/better-paseo-title-settings.json").read_text())
        self.assertEqual(title_settings, {"version": 1, "values": {"afterFirstReply": False}})

    def test_trusted_wifi_dhcp_payload_preserves_the_default_route(self):
        dhcp = json.loads((ROOT / "config/paseo-unifi-dhcp.json").read_text())
        dns = json.loads((ROOT / "config/paseo-dns.json").read_text())
        option = dhcp["option"]
        gateway = str(next(IPv4Network(dhcp["subnet"]).hosts()))
        expected_routes = [
            {"destination": dns["records"][0]["value"] + "/32", "gateway": gateway},
            {"destination": "0.0.0.0/0", "gateway": gateway},
        ]
        self.assertEqual(option["code"], 121)
        self.assertEqual(option["routes"], expected_routes)
        wire = bytearray()
        for route in expected_routes:
            network = IPv4Network(route["destination"])
            width = (network.prefixlen + 7) // 8
            wire.append(network.prefixlen)
            wire.extend(network.network_address.packed[:width])
            wire.extend(IPv4Address(route["gateway"]).packed)
        self.assertEqual(option["value"], wire.hex(":"))

    def test_paseo_extends_the_codex_seccomp_rules_for_chromium(self):
        codex = json.loads((ROOT / "deploy/paperclip/codex-seccomp.json").read_text())
        profile = SETUP["render_seccomp"]()
        self.assertEqual(profile["defaultAction"], "SCMP_ACT_ERRNO")
        self.assertEqual(profile["syscalls"][:len(codex["syscalls"])], codex["syscalls"])
        rules = profile["syscalls"][len(codex["syscalls"]):]
        self.assertEqual([rule["names"] for rule in rules], [["clone"], ["clone"], ["clone"], ["chroot"]])
        self.assertEqual([rule["args"][0]["op"] for rule in rules[:-1]], ["SCMP_CMP_EQ"] * 3)

    def test_chromium_launcher_is_in_the_docker_context(self):
        context_allowlist = (ROOT / "deploy/paseo/.dockerignore").read_text().splitlines()
        self.assertIn("!chromium-sandbox", context_allowlist)

    def test_each_checkout_has_a_local_product_owner(self):
        settings, _, _ = SETUP["render_settings"](MODELS)
        profiles = {profile["name"]: profile for profile in settings["daemon"]["agentProfiles"]}
        projects = json.loads((ROOT / "deploy/paseo/projects.json").read_text())
        for project in projects:
            profile = profiles[project["repository"].split("/")[1] + " PO"]
            self.assertEqual(profile["model"], "homecompute/local-only")
        self.assertEqual(profiles["Developer"]["provider"], "codex")
        self.assertEqual(profiles["Hermes Code Review"]["provider"], "hermes")
        self.assertEqual(profiles["QA"]["modeId"], "plan")


if __name__ == "__main__":
    unittest.main()
