#!/usr/bin/env python3
"""Guard the centralized MCP catalog, least-privilege grants, and network path."""

import io
import json
from pathlib import Path
import re
import runpy
import unittest
from unittest.mock import Mock, mock_open, patch


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "deploy/control-plane/litellm-config.yaml").read_text()
COMPOSE = (ROOT / "deploy/control-plane/compose.yaml").read_text()
AUTOMATION = (ROOT / "deploy/automation/production.yaml").read_text()
CADDY = (ROOT / "deploy/control-plane/Caddyfile").read_text()
NETWORK = (ROOT / "modules/nixos/automation-network.nix").read_text()
DEPLOY = (ROOT / "scripts/deploy-home-core.sh").read_text()
DEFAULT_DENY = (ROOT / "scripts/setup-litellm-mcp-default-deny.py").read_text()


class LiteLLMMCPGatewayTests(unittest.TestCase):
    def test_reviewed_local_and_hosted_mcp_servers_are_registered(self) -> None:
        self.assertRegex(CONFIG, r"(?ms)^mcp_servers:\s*\n\s+context7:")
        self.assertIn("url: https://mcp.context7.com/mcp", CONFIG)
        self.assertIn("url: http://n8n:5678/mcp-server/http", CONFIG)
        self.assertEqual(CONFIG.count("url: https://homecompute-capabilities.home.arpa:19445/mcp\n"), 3)
        self.assertIn("url: http://aula-mcp:7878/mcp", CONFIG)
        aula = CONFIG.split("  aula:", 1)[1].split("  tilbudstrolden:", 1)[0]
        self.assertNotIn("allowed_tools:", aula)
        self.assertNotIn("disallowed_tools:", aula)
        aula_patch = (ROOT / "deploy/automation/aula-n8n.patch").read_text()
        attachment_patch = (ROOT / "deploy/automation/aula-attachment-extract.patch").read_text()
        for tool in ("aula_messages_get_attachment", "aula_posts_get_attachment", "aula_utils_extract_pdf_text"):
            self.assertIn(tool, aula_patch)
        self.assertIn("aula_utils_extract_attachment_text", attachment_patch)
        self.assertIn("'catdoc'", attachment_patch)
        self.assertIn("'xls2csv'", attachment_patch)
        self.assertIn("'catppt'", attachment_patch)
        self.assertIn("catdoc=1:0.95-6~deb12u1", (ROOT / "deploy/automation/aula.Dockerfile").read_text())
        self.assertIn("setup-litellm-harness-mcp-access.py", DEPLOY)
        harness_access = (ROOT / "scripts/setup-litellm-harness-mcp-access.py").read_text()
        for alias in ("hermes-desktop-mcp", "hermes-agent", "openbot-agent", "opencode-home-core"):
            self.assertIn(alias, harness_access)
        self.assertIn("mcp_access_groups", harness_access)
        self.assertIn("'all-harness-mcps'", harness_access)
        self.assertIn("'no-mcp-servers'", harness_access)
        self.assertIn("changed['mcp_servers'] = remaining", harness_access)
        self.assertNotIn("print(master", harness_access)
        for group in ("docs-public", "n8n-owner", "hermes-owner-tools",
                      "openbot-android-bounded-ui",
                      "aula-read", "offers-read"):
            self.assertIn(f"access_groups: [{group}, all-harness-mcps]", CONFIG)
        self.assertIn("access_groups: [openbot-maintenance]", CONFIG)
        self.assertIn("homecompute_openbot_maintenance", CONFIG)
        self.assertIn("url: http://tilbudstrolden-mcp:8000/mcp", CONFIG)
        self.assertIn("url: https://mcp.dinero.dk", CONFIG)
        server_names = re.findall(r"(?m)^  ([a-zA-Z0-9_-]+):$", CONFIG[CONFIG.index("mcp_servers:"):])
        self.assertEqual(len(server_names), 16)
        self.assertNotIn("homecompute_openclaw", server_names)
        self.assertTrue(all(re.fullmatch(r"[a-zA-Z0-9_]+", name) for name in server_names))
        self.assertEqual(len(re.findall(r"(?m)^      - (?:[a-z0-9_]+)$", CONFIG[CONFIG.index("  n8n:"):CONFIG.index("  homecompute_hermes:")])), 55)
        self.assertIn("auth_value: os.environ/N8N_MCP_TOKEN", CONFIG)

    def test_server_registration_is_never_public_and_uses_named_access_groups(self) -> None:
        self.assertIn("allow_all_keys: false", CONFIG)
        self.assertEqual(CONFIG.count("all-harness-mcps]"), 8)
        blender = CONFIG.split("  blender:\n", 1)[1].split("  outlook:\n", 1)[0]
        self.assertIn("url: http://blender-mcp:18096/mcp", blender)
        self.assertIn("allow_all_keys: false", blender)
        self.assertIn("access_groups: [all-harness-mcps]", blender)
        self.assertIn("allowed_tools: [preview_scene]", blender)
        dinero = CONFIG.split("  dinero:", 1)[1]
        self.assertIn("access_groups: [dinero-owner]", dinero)
        self.assertNotIn("all-harness-mcps", dinero)
        self.assertIn("auth_type: oauth2", dinero)
        self.assertIn("oauth2_flow: authorization_code", dinero)
        self.assertIn("issuer: https://dinero.oauth.connect.visma.com", dinero)
        maintenance = CONFIG[CONFIG.index("  homecompute_openbot_maintenance:"):CONFIG.index("  aula:")]
        self.assertNotIn("all-harness-mcps", maintenance)
        self.assertIn("      - homecompute_maintenance_proposal", maintenance)
        self.assertEqual(len(re.findall(r"(?m)^      - homecompute_maintenance_[a-z]+$", maintenance)), 6)
        self.assertEqual(len(re.findall(r"(?m)^      - homecompute_android_[a-z_]+$", CONFIG[CONFIG.index("  homecompute_openbot_android:"):CONFIG.index("  aula:")])), 10)
        self.assertIn("require_key_mcp_access_defined: true", CONFIG)
        self.assertIn("mcp_disabled_capabilities: [prompts, resources]", CONFIG)

    def test_grok_binding_preserves_grants_and_refuses_other_owners(self):
        setup = runpy.run_path(str(ROOT / "scripts/setup-grokbot-goma.py"))
        row = dict(key_alias="grokbot-mcp", token="synthetic", models=["no-default-models"],
                   allowed_routes=["/mcp"], object_permission={
                       "mcp_servers": ["g", "existing"], "mcp_tool_permissions": {"g": ["get_recipe"]}})
        writes = []

        def request(path, body=None):
            if path.startswith("/key/list?"):
                return {"keys": [dict(row)], "total_pages": 1}
            if path == "/v1/mcp/server":
                return [dict(server_name="goma", server_id="g", auth_type="oauth2")]
            if path == "/key/update":
                writes.append(body)
                row["user_id"] = body["user_id"]
                return {}
            self.assertEqual(path, "/key/info?key=synthetic")
            return {"info": dict(row, object_permission=dict(row["object_permission"], teams=None))}

        for _ in range(2):
            self.assertEqual(setup["bind"](request), "g")
        self.assertEqual(writes, [{"key": "synthetic", "user_id": "grokbot-mcp"}])
        for change in (dict(user_id="other"), dict(allowed_routes=[]), dict(team_id="team"),
                       dict(blocked=True), dict(models=["model"]), dict(object_permission={"mcp_servers": []})):
            with patch.dict(row, change), self.assertRaises(ValueError):
                setup["bind"](request)
        self.assertEqual(len(writes), 1)

    def test_grok_exchange_removes_temporary_key_on_failure(self):
        exchange = runpy.run_path(str(ROOT / "scripts/setup-grokbot-goma.py"))["exchange"]
        request = Mock(return_value={"key": "synthetic"})
        with patch.dict(exchange.__globals__, {"urlopen": Mock(side_effect=TimeoutError)}):
            with self.assertRaises(TimeoutError):
                exchange(request, "g", {"code": "example"})
        create, delete = request.call_args_list
        self.assertEqual(create.args, ("/key/generate", {
            "user_id": "grokbot-mcp", "duration": "2m", "models": ["no-default-models"],
            "allowed_routes": ["/v1/mcp/server/g/oauth-user-credential"],
            "object_permission": {"mcp_servers": ["g"]}}))
        self.assertEqual(delete.args[0], "/key/delete")
        self.assertRegex(delete.args[1]["keys"][0], r"^[a-f0-9]{64}$")

    def test_homeassistant_requires_a_private_grant_and_user_credential(self) -> None:
        entry = CONFIG.split("  homeassistant:\n", 1)[1].split("  goma:\n", 1)[0]
        settings, tools = entry.split("    allowed_tools:\n")
        self.assertIn("    url: http://192.168.30.30/api/mcp/assist\n", settings)
        self.assertIn("    transport: http\n", settings)
        self.assertIn("    auth_type: oauth2\n", settings)
        self.assertIn("    oauth2_flow: authorization_code\n", settings)
        self.assertNotIn("delegate_auth_to_upstream", settings)
        self.assertNotIn("auth_value:", settings)
        self.assertIn("    allow_all_keys: false\n", settings)
        self.assertIn("    available_on_public_internet: false\n", settings)
        self.assertIn("    access_groups: [homeassistant-assist]\n", settings)
        self.assertNotIn("homeassistant-assist", (ROOT / "scripts/setup-litellm-harness-mcp-access.py").read_text())
        self.assertCountEqual([line.removeprefix("      - ") for line in tools.splitlines()], [
            "homeassistant__GetLiveContext", "intent__HassTurnOn", "intent__HassTurnOff",
            "hygge_dashboard__get_shopping_list",
            "hygge_dashboard__get_discounts",
            "hygge_dashboard__search_inventory",
            "hygge_dashboard__get_expiring_items",
            "hygge_dashboard__get_meal_plan",
            "hygge_dashboard__get_energy_plan",
            "hygge_dashboard__get_electricity_prices",
            "intent__HassSetPosition", "intent__HassStopMoving", "light__HassLightSet",
            "climate__HassClimateSetTemperature", "fan__HassFanSetSpeed",
            "humidifier__HassHumidifierMode", "humidifier__HassHumidifierSetpoint",
            "media_player__HassMediaNext", "media_player__HassMediaPrevious",
            "media_player__HassMediaPause", "media_player__HassMediaUnpause",
            "media_player__HassMediaPlayerMute", "media_player__HassMediaPlayerUnmute",
            "media_player__HassSetVolume", "media_player__HassSetVolumeRelative",
            "media_player__search_media", "media_player__play_media",
            "vacuum__HassVacuumStart", "vacuum__HassVacuumReturnToBase", "vacuum__HassVacuumCleanArea",
            "lawn_mower__HassLawnMowerDock", "lawn_mower__HassLawnMowerStartMowing",
        ])

    def test_goma_uses_private_per_user_oauth(self):
        goma = CONFIG.split("  goma:\n", 1)[1].split("  nod:\n", 1)[0]
        self.assertIn("url: https://mcp.goma.gg/mcp/konto", goma)
        self.assertIn("transport: http", goma)
        self.assertIn("auth_type: oauth2", goma)
        self.assertIn("oauth2_flow: authorization_code", goma)
        self.assertIn("scopes: [email]", goma)
        self.assertIn("allow_all_keys: false", goma)
        self.assertIn("available_on_public_internet: false", goma)
        self.assertIn("access_groups: [goma-account]", goma)
        self.assertNotIn("all-harness-mcps", goma)
        self.assertNotIn("goma", CADDY.lower())
        self.assertIn("PROXY_BASE_URL: https://llm.home.arpa", CONFIG)

    def test_outlook_is_private_and_requires_the_owner_relay_bearer(self):
        outlook, invoice = CONFIG.split("  outlook:\n", 1)[1].split("  dinero:\n", 1)[0].split("  bankinvoice:\n")
        self.assertIn("url: http://outlook-mcp:18097/mcp/invoice", invoice)
        self.assertIn("access_groups: [bank-invoice-routine]", invoice)
        self.assertIn("allowed_tools: [sync]", invoice)
        self.assertIn("auth_type: oauth_delegate", invoice)
        self.assertIn("allow_all_keys: false", invoice)
        self.assertNotIn("all-harness-mcps", invoice)
        self.assertNotIn("bankinvoice", CADDY)
        self.assertIn("url: http://outlook-mcp:18097/mcp", outlook)
        self.assertIn("auth_type: oauth_delegate", outlook)
        self.assertIn("allow_all_keys: false", outlook)
        self.assertIn("available_on_public_internet: false", outlook)
        self.assertIn("access_groups: [outlook-owner]", outlook)
        self.assertIn("allowed_tools: [status, inbox, search, thread, create_draft]", outlook)
        self.assertNotIn("all-harness-mcps", outlook)
        self.assertNotIn("outlook", CADDY)

    def test_fjord_has_only_the_four_private_read_tools(self) -> None:
        fjord, upload = CONFIG.split("  fjord:\n", 1)[1].split("  blender:\n", 1)[0].split("  fjordimport:\n")
        self.assertNotIn("import_statement", fjord)
        self.assertIn("allowed_tools: [preview_statement, import_statement]", upload)
        self.assertIn("access_groups: [openbot-fjord]", upload)
        self.assertNotIn("all-harness-mcps", upload)
        self.assertIn("allow_all_keys: false", upload)
        self.assertIn("url: http://192.168.30.122:18088/mcp/", fjord)
        self.assertIn("transport: http", fjord)
        self.assertIn("allow_all_keys: false", fjord)
        self.assertIn("available_on_public_internet: false", fjord)
        self.assertIn("access_groups: [fjord-read, all-harness-mcps]", fjord)
        self.assertIn("allowed_tools: [spending_summary, spending_period, spending_months, find_expenses]", fjord)
        # Only the web UI is proxied. The private tools stay on the gateway.
        site = CADDY.split("\nfjord.home.arpa {", 1)[1].split("\n}", 1)[0]
        self.assertRegex(site, r"@tools path /mcp /mcp/\*\s+respond @tools 404\s+reverse_proxy 192\.168\.30\.122:18088")
        self.assertEqual(CADDY.count(":18088"), 1)
        self.assertNotIn("fjord", CADDY.replace("fjord.home.arpa", "").replace("@fjord ", ""))

    def test_openbot_nod_is_outside_shared_and_public_mcp_grants(self) -> None:
        nod = CONFIG.split("  nod:\n", 1)[1].split("  n8n:\n", 1)[0]
        self.assertIn("url: https://homecompute-capabilities.home.arpa:19445/mcp/openbot-nod", nod)
        self.assertIn("auth_type: oauth_delegate", nod)
        self.assertIn("allow_all_keys: false", nod)
        self.assertIn("access_groups: [openbot-nod]", nod)
        self.assertIn("allowed_tools: [nod_submit, nod_status, nod_schedule_result]", nod)
        self.assertNotIn("all-harness-mcps", nod)

    def test_targeted_nod_grant_updates_only_the_owner_key(self) -> None:
        self.check_grant("openbot-nod")

    def test_targeted_fjord_grant_updates_only_the_owner_key(self) -> None:
        self.check_grant("openbot-fjord")

    def test_owner_catalog_includes_private_servers_only_for_openbot(self) -> None:
        self.check_grant("openbot-catalog")

    def test_owner_catalog_rejects_unexpected_identity_or_ev_scope(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "identity"):
            self.check_grant("openbot-catalog", owner="admin")
        with self.assertRaisesRegex(RuntimeError, "EV server"):
            self.check_grant("openbot-catalog", ev_tool="other_tool")

    def check_grant(self, group, owner="openbot-agent", ev_tool="find_chargers") -> None:
        code = runpy.run_path(str(ROOT / "scripts/setup-litellm-harness-mcp-access.py"))["LITELLM_CODE"]
        permission = {"mcp_access_groups": ["all-harness-mcps"], "mcp_servers": []}
        grants = {
            alias: {"key_alias": alias, "token": alias, "object_permission": dict(permission)}
            for alias in ("openbot-agent", "hermes-agent", "openbot-partner")
        }
        grants["openbot-agent"].update(user_id=owner, models=["automation-moe"])
        grants["openbot-agent"]["object_permission"]["mcp_servers"] = ["no-mcp-servers", "existing"]
        writes = []

        def request(req, timeout):
            if "/key/list?" in req.full_url:
                value = {"keys": list(grants.values()), "total_pages": 1}
            elif req.full_url.endswith("/v1/mcp/server"):
                value = [{"server_name": "ev_denmark", "server_id": "ev-id", "allowed_tools": [ev_tool]},
                         {"server_name": "unknown", "server_id": "other-id"}]
            elif req.full_url.endswith("/key/update"):
                body = json.loads(req.data)
                writes.append(body["key"])
                grants[body["key"]]["object_permission"] = body["object_permission"]
                value = {}
            elif req.full_url.endswith("/key/info?key=openbot-agent"):
                value = {"info": grants["openbot-agent"]}
            else:
                self.fail(f"Unexpected admin API call {req.full_url}")
            return io.StringIO(json.dumps(value))

        with (patch("builtins.open", mock_open(read_data="synthetic-key")),
              patch("sys.argv", ["-", f"--{group}-only"]),
              patch("urllib.request.urlopen", request),
              patch("sys.stdout", new=io.StringIO())):
            exec(code, {})
            exec(code, {})
        self.assertEqual(writes, ["openbot-agent"])
        actual = grants["openbot-agent"]["object_permission"]
        if group == "openbot-catalog":
            self.assertEqual(actual["mcp_servers"], ["existing", "ev-id"])
            self.assertEqual(actual["mcp_tool_permissions"], {"ev-id": ["find_chargers"]})
            self.assertEqual(actual["mcp_access_groups"], [
                "all-harness-mcps", "bank-invoice-routine", "dinero-owner", "goma-account",
                "openbot-fjord", "openbot-maintenance", "openbot-nod", "outlook-owner"])
        else:
            self.assertEqual(actual["mcp_servers"], ["existing"])
            self.assertEqual(actual["mcp_access_groups"], ["all-harness-mcps", group])
        self.assertEqual(grants["hermes-agent"]["object_permission"], permission)
        self.assertEqual(grants["openbot-partner"]["object_permission"], permission)

    def test_retirement_requires_unchanged_pilots_and_live_replacements(self) -> None:
        code = runpy.run_path(str(ROOT / "scripts/setup-litellm-harness-mcp-access.py"))["LITELLM_CODE"]
        old, nod = "openbot-chatgpt-models", "openbot-nod"
        keys = [
            dict(key_alias="openbot-agent", user_id="openbot-agent", object_permission={"mcp_access_groups": [nod]}),
            dict(key_alias=old + "-2", user_id=old, last_active="today", models=["a", "b"],
                 object_permission={"mcp_servers": ["no-mcp-servers"]}),
            dict(key_alias=old, user_id=old, token="a"*64, created_at="2026-11-12T16:29:37.395000Z",
                 spend=0, models=["a"], object_permission={"mcp_servers": ["no-mcp-servers"]}),
            dict(key_alias=nod, user_id=nod, token="b"*64, created_at="2026-11-20T15:56:50.062000Z",
                 spend=0, last_active="today", object_permission={"mcp_servers": ["nod"]}),
        ]
        writes = []

        def request(req, timeout):
            if "/key/list?" in req.full_url:
                return io.StringIO(json.dumps({"keys": keys, "total_pages": 1}))
            self.assertTrue(req.full_url.endswith("/key/delete"))
            writes.append(json.loads(req.data)["keys"])
            del keys[2:]
            return io.StringIO("{}")

        with (patch("builtins.open", mock_open(read_data="synthetic-key")),
              patch("sys.argv", ["-", "--retire-openbot-duplicates"]),
              patch("urllib.request.urlopen", request),
              patch("sys.stdout", new=io.StringIO())):
            with self.assertRaisesRegex(RuntimeError, "inventory changed"):
                exec(code, {})
            keys[3]["last_active"] = "2026-11-20T20:44:02.485000Z"
            keys[1]["blocked"] = True
            with self.assertRaisesRegex(RuntimeError, "replacement"):
                exec(code, {})
            keys[1]["blocked"] = False
            for _ in range(2):
                with self.assertRaises(SystemExit) as result:
                    exec(code, {})
                self.assertEqual(result.exception.code, 0)
        self.assertEqual(writes, [["a"*64, "b"*64]])

    def test_bank_norwegian_is_disabled_in_production(self) -> None:
        self.assertNotIn("  banknorwegian:", CONFIG)
        self.assertNotIn("banknorwegian-mcp", AUTOMATION)
        self.assertNotIn("--dport 8090", NETWORK)
        self.assertNotIn("BN_CLIENT_ID", DEPLOY)
        self.assertIn("--filter label=com.docker.compose.service=banknorwegian-mcp", DEPLOY)

    def test_gateway_has_dedicated_internal_client_and_backend_networks(self) -> None:
        self.assertIn("mcp-web:", COMPOSE)
        self.assertIn("mcp-clients:", COMPOSE)
        self.assertIn("mcp-backends:", COMPOSE)
        self.assertIn("LITELLM_MCP_BACKENDS_IP", COMPOSE)
        self.assertIn("mcp-clients:", AUTOMATION)
        self.assertIn("mcp-backends:", AUTOMATION)
        self.assertIn('name: homecompute-control-plane_mcp-clients', AUTOMATION)
        self.assertIn('name: homecompute-control-plane_mcp-backends', AUTOMATION)
        self.assertIn("com.docker.network.bridge.name: br-hc-mcpcl", COMPOSE)
        self.assertLessEqual(len("br-hc-mcpcl"), 15)
        self.assertIn("N8N_MCP_TOKEN_FILE", COMPOSE)
        self.assertIn("n8n_mcp_token", COMPOSE)
        self.assertIn("homecompute-capabilities.home.arpa:10.77.20.1", COMPOSE)
        self.assertIn("home-core-root.crt", COMPOSE)
        self.assertIn("/etc/homecompute/control-plane/home-core-root.crt:/run/homecompute/home-core-root.crt:ro", COMPOSE)
        self.assertIn("install -D -m 0644", DEPLOY)
        self.assertIn("/etc/homecompute/control-plane/home-core-root.crt", DEPLOY)
        self.assertIn("N8N_MCP_TOKEN", (ROOT / "deploy/control-plane/litellm-entrypoint.sh").read_text())
        self.assertIn("SSL_CERT_FILE", (ROOT / "deploy/control-plane/litellm-entrypoint.sh").read_text())
        self.assertIn("CHATGPT_TOKEN_DIR: /run/homecompute/chatgpt", COMPOSE)
        self.assertIn("chatgpt-auth:/run/homecompute/chatgpt:rw", COMPOSE)

    def test_private_front_door_and_backend_firewall_are_present(self) -> None:
        self.assertIn("{$LLM_FQDN}", CADDY)
        self.assertIn("{$MCP_LEGACY_FQDN}", CADDY)
        self.assertIn("import litellm_proxy", CADDY)
        self.assertIn("HC-MCP-BACKENDS", NETWORK)
        self.assertIn("172.28.200.3/32", (ROOT / "scripts/setup-native-capabilities.py").read_text())
        self.assertIn("-s 172.28.212.2/32 -d 172.28.212.3/32 -p tcp --dport 7878", NETWORK)
        self.assertIn("-s 172.28.212.2/32 -d 172.28.212.4/32 -p tcp --dport 8000", NETWORK)
        self.assertIn("-s 172.28.212.2/32 -d 172.28.212.5/32 -p tcp --dport 18096", NETWORK)
        self.assertIn("-j REJECT", NETWORK)

    def test_manager_api_is_reachable_only_from_the_n8n_bridge_address(self) -> None:
        rule = "-o br-hc-n8n -s 172.28.201.2/32 -d 172.28.201.5/32 -p tcp --dport 8080 -j RETURN"
        insert = f"-A HC-AUTOMATION {rule}"
        self.assertIn(f"-C HC-AUTOMATION {rule}", NETWORK)
        self.assertLess(NETWORK.index(insert), NETWORK.index('-A HC-AUTOMATION -d "$subnet" -j REJECT'))

    def test_keyless_lan_branch_is_scoped_to_public_mcp(self) -> None:
        matcher = CADDY.split("@lan_public_mcp {", 1)[1].split("handle @lan_public_mcp {", 1)[0]
        self.assertIn("host {$LLM_FQDN}", matcher)
        self.assertIn("remote_ip 192.168.10.0/24", matcher)
        self.assertRegex(matcher, r"(?m)^\s*path /mcp$")
        self.assertIn("header !Authorization", matcher)
        self.assertIn("header !X-Litellm-Api-Key", matcher)
        self.assertIn("{http.request.uri.query} == ''", matcher)
        self.assertIn("header({'Origin': 'https://{$LLM_FQDN}'})", matcher)
        branch = CADDY.split("handle @lan_public_mcp {", 1)[1].split("\n\thandle {", 1)[0]
        self.assertLess(branch.index("request_header -X-Mcp-*"),
                        branch.index("request_header X-Mcp-Servers context7,tilbudstrolden"))
        self.assertIn("request_header X-Litellm-Api-Key \"Bearer {env.LITELLM_LAN_PUBLIC_MCP_KEY}\"", branch)
        entrypoint = (ROOT / "deploy/control-plane/caddy-entrypoint.sh").read_text()
        self.assertIn('cat /data/lan-public-mcp-key', entrypoint)

    def test_public_mcp_key_verifies_exact_routes_and_tools_before_install(self) -> None:
        module = runpy.run_path(str(ROOT / "scripts/setup-lan-catalog-key.py"))
        provision = module["provision_public_mcp"]
        api = Mock()
        pending = Mock()
        scope = {"user_id": "lan-public-mcp", "key_alias": "lan-public-mcp",
                 "models": [], "allowed_routes": ["/mcp"],
                 "object_permission": module["PUBLIC_MCP_PERMISSION"]}
        with patch("os.geteuid", return_value=0), patch.dict(provision.__globals__, {
            "api": api, "prepare_key": Mock(return_value=("sk-synthetic", pending)),
        }):
            api.return_value = {"info": dict(scope, allowed_routes=["/mcp", "/v1/models"])}
            with self.assertRaisesRegex(RuntimeError, "unexpected permissions"):
                provision()
            pending.rename.assert_not_called()
            api.return_value = {"info": scope}
            provision()
            pending.rename.assert_called_once_with(module["MCP_KEY_FILE"])

    def test_existing_unscoped_keys_are_denied_before_caddy_starts(self) -> None:
        self.assertIn("/key/list", DEFAULT_DENY)
        self.assertIn("item.get('token')", DEFAULT_DENY)
        self.assertNotIn("item.get('token_id')", DEFAULT_DENY)
        self.assertIn("'no-mcp-servers'", DEFAULT_DENY)
        self.assertIn("/key/update", DEFAULT_DENY)
        self.assertIn("setup-litellm-mcp-default-deny.py", DEPLOY)
        self.assertLess(DEPLOY.index("setup-litellm-mcp-default-deny.py"), DEPLOY.index('"${gateway[@]}" up -d --wait --wait-timeout 180\n'))
        self.assertNotIn("print(json.dumps({'key':", DEFAULT_DENY)

    def test_gateway_configuration_does_not_add_a_second_mcp_service(self) -> None:
        self.assertNotIn("mcphub:", COMPOSE.lower())
        self.assertNotIn("MCPHUB_", COMPOSE)


if __name__ == "__main__":
    unittest.main()
