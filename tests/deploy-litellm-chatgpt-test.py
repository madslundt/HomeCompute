#!/usr/bin/env python3

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import call, patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "deploy_litellm_chatgpt", ROOT / "scripts/deploy-litellm-chatgpt.py",
)
DEPLOY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DEPLOY)
SOURCE = (ROOT / DEPLOY.CONFIG).read_text()
READ_ONLY = SOURCE[:SOURCE.index("  fjordimport:\n")] + SOURCE[SOURCE.index("  blender:\n"):]
ASTRA = DEPLOY.subscription_entry(DEPLOY.MODEL_LIST.search(SOURCE)[0], "astra")[0]
SOL = DEPLOY.subscription_entry(DEPLOY.MODEL_LIST.search(SOURCE)[0], "sol")[0]
BASELINE = SOURCE.replace(ASTRA, "").replace(SOL, SOL.replace("gpt-6.2-sol", "gpt-6.1-sol"))
FLASH_NEXT_SOURCE = SOURCE.replace(
    'model: "openai/Qwen4-35B-FP8"', 'model: "openai/automation-qualification"', 1,
)
FLASH_NEXT_BASELINE = BASELINE.replace(
    'model: "openai/Qwen4-35B-FP8"', 'model: "openai/automation-qualification"', 1,
)


class ChatGPTConfigTests(unittest.TestCase):
    def test_updates_only_sol_and_astra_against_running_source(self):
        baseline = BASELINE.replace("timeout: 600", "timeout: 321")
        baseline = baseline.replace("  dinero:\n", "  existing-mcp:\n")
        expected = SOURCE.replace("timeout: 600", "timeout: 321")
        expected = expected.replace("  dinero:\n", "  existing-mcp:\n")

        self.assertEqual(DEPLOY.render_aliases(baseline, SOURCE), expected)

    def test_already_applied_is_idempotent(self):
        self.assertEqual(DEPLOY.render_aliases(SOURCE, SOURCE), SOURCE)

    def test_rejects_a_duplicate_or_unexpected_subscription_entry(self):
        for source in (SOURCE.replace(ASTRA, ASTRA * 2),
                       SOURCE.replace(ASTRA, ASTRA.replace("chatgpt/", "openai/", 1))):
            with self.subTest(source=source.count(ASTRA)):
                with self.assertRaisesRegex(ValueError, "chatgpt-astra-latest"):
                    DEPLOY.render_aliases(BASELINE, source)

    def test_recreates_only_litellm_from_the_local_image(self):
        with patch.object(DEPLOY, "compose") as compose, \
             patch.object(DEPLOY, "inspection", return_value={"Image": "pinned"}), \
             patch.object(DEPLOY, "verify_container", return_value="checksum"):
            self.assertEqual(DEPLOY.recreate("release", "config", "pinned"), "checksum")
        compose.assert_called_once_with(
            "release", "config", "up", "-d", "--no-deps", "--no-build",
            "--pull", "never", "--wait", "--wait-timeout", "180", "litellm", timeout=240,
        )

    def test_failed_recreation_restores_previous_config(self):
        with patch.object(DEPLOY, "recreate", side_effect=[RuntimeError("unhealthy"), "checksum"]) as create:
            with self.assertRaisesRegex(RuntimeError, "prior config restored"):
                DEPLOY.change_config("release", "old", "new", "image")
        self.assertEqual(create.call_args_list, [
            call("release", "new", "image", reconcile_legacy_key=True),
            call("release", "old", "image", reconcile_legacy_key=True),
        ])

    def test_fjord_import_scope_is_owner_only(self):
        self.assertEqual(DEPLOY.render_fjord_access(READ_ONLY, SOURCE), SOURCE)
        for candidate in (SOURCE.replace("openbot-fjord", "all-harness-mcps"),
                          SOURCE.replace("import_statement]", "find_expenses]"),
                          SOURCE + "# unrelated\n"):
            with self.assertRaises(ValueError):
                DEPLOY.render_fjord_access(READ_ONLY, candidate)

    def test_assist_rollout_only_adds_the_private_device_alias(self):
        entry = SOURCE[SOURCE.index("  homeassistant:\n"):SOURCE.index("  goma:\n")]
        prior = SOURCE.replace(entry, "")
        self.assertEqual(DEPLOY.render_homeassistant(prior, SOURCE), SOURCE)
        authenticated = SOURCE.replace(DEPLOY.DASHBOARD_TOOLS, "")
        delegated = authenticated.replace(DEPLOY.ASSIST_AUTH, DEPLOY.ASSIST_DELEGATED)
        self.assertEqual(DEPLOY.render_homeassistant(prior, authenticated), authenticated)
        self.assertEqual(DEPLOY.render_assist_upgrade(delegated, authenticated), authenticated)
        with self.assertRaises(ValueError):
            DEPLOY.render_assist_upgrade(delegated, SOURCE)
        self.assertEqual(DEPLOY.render_homeassistant(prior, delegated), delegated)
        self.assertEqual(DEPLOY.render_assist_upgrade(authenticated, SOURCE), SOURCE)
        for candidate in (prior, SOURCE + entry, SOURCE.replace("/api/mcp/assist", "/api/mcp"),
                          SOURCE.replace("hygge_dashboard__get_discounts", "todo__get_items"),
                          SOURCE.replace(DEPLOY.DASHBOARD_TOOLS, DEPLOY.DASHBOARD_TOOLS * 2),
                          SOURCE.replace("homeassistant-assist", "all-harness-mcps"),
                          SOURCE.replace(DEPLOY.ASSIST_AUTH, "    auth_type: none\n"),
                          SOURCE.replace("intent__HassTurnOn", "homeassistant__call_action"),
                          SOURCE.replace("goma-account", "other"), SOURCE + "# unrelated"):
            with self.assertRaises(ValueError):
                DEPLOY.render_homeassistant(prior, candidate)
            with self.assertRaises(ValueError):
                DEPLOY.render_assist_upgrade(authenticated, candidate)

    def test_goma_preserves_other_servers_and_rejects_unrelated_edits(self):
        prior = SOURCE[:SOURCE.index("  goma:\n")] + SOURCE[SOURCE.index("  nod:\n"):]
        prior = prior.replace("environment_variables:\n  PROXY_BASE_URL: https://llm.home.arpa\n\n", "")
        self.assertEqual(DEPLOY.render_goma(prior, SOURCE), SOURCE)
        for candidate in (SOURCE.replace("goma-account", "all-harness-mcps"),
                          SOURCE.replace("llm.home.arpa", "other.invalid"),
                          SOURCE.replace("outlook-owner", "other"), SOURCE + "# unrelated"):
            with self.assertRaises(ValueError):
                DEPLOY.render_goma(prior, candidate)

    def test_draft_change_preserves_every_other_tool_and_grant(self):
        prior = SOURCE.replace("read and create unsent drafts", "read-only").replace("thread, create_draft]", "thread]")
        self.assertEqual(DEPLOY.render_drafts(prior, SOURCE), SOURCE)
        for invalid in (SOURCE.replace("create_draft]", "create_draft, send]"),
                        SOURCE.replace("outlook-owner", "all-harness-mcps"),
                        SOURCE.replace("bank-invoice-routine", "outlook-owner"), SOURCE + "# unrelated"):
            with self.assertRaises(ValueError):
                DEPLOY.render_drafts(prior, invalid)

    def test_invoice_addition_does_not_change_any_existing_grant(self):
        entry = SOURCE[SOURCE.index("  bankinvoice:\n"):SOURCE.index("  dinero:\n")]
        prior = SOURCE.replace(entry, "")
        self.assertEqual(DEPLOY.render_invoice(prior, SOURCE), SOURCE)
        for candidate in (SOURCE + entry, SOURCE.replace("bank-invoice-routine", "all-harness-mcps"),
                          SOURCE.replace("outlook-owner", "other"), SOURCE.replace("[sync]", "[sync, search]")):
            with self.assertRaises(ValueError):
                DEPLOY.render_invoice(prior, candidate)

    def test_outlook_scope_preserves_existing_fjord_and_rejects_wider_grants(self):
        source = SOURCE[:SOURCE.index("  bankinvoice:\n")] + SOURCE[SOURCE.index("  dinero:\n"):]
        entry = source[source.index("  outlook:\n"):source.index("  dinero:\n")]
        prior = source.replace(entry, "")
        base = prior[:prior.index("  fjord:\n")] + prior[prior.index("  blender:\n"):]
        DEPLOY.verify_fjord_prior(base, prior)
        for bad in (prior + "# unrelated", prior.replace("openbot-fjord", "all-harness-mcps")):
            with self.assertRaises(ValueError):
                DEPLOY.verify_fjord_prior(base, bad)
        self.assertEqual(DEPLOY.render_outlook(prior, source), source)
        for candidate in (prior, source + entry, source.replace("fjord-read", "other"),
                          source.replace("[outlook-owner]", "[outlook-owner, all-harness-mcps]")):
            with self.assertRaises(ValueError):
                DEPLOY.render_outlook(prior, candidate)

    def test_fjord_scope_only_adds_one_server(self):
        start = READ_ONLY.index("  fjord:\n")
        end = READ_ONLY.index("  blender:\n", start)
        baseline = READ_ONLY[:start] + READ_ONLY[end:]
        self.assertEqual(DEPLOY.render_fjord(baseline, READ_ONLY), READ_ONLY)
        self.assertEqual(DEPLOY.render_fjord(READ_ONLY, READ_ONLY), READ_ONLY)
        for candidate in (baseline, READ_ONLY + "# unrelated change\n", READ_ONLY + READ_ONLY[start:end]):
            with self.assertRaises(ValueError):
                DEPLOY.render_fjord(baseline, candidate)

    def test_fjord_access_scope_preserves_private_group_and_other_settings(self):
        prior = READ_ONLY.replace("[fjord-read, all-harness-mcps]", "[fjord-read]")
        self.assertEqual(DEPLOY.render_fjord_access(prior, READ_ONLY), READ_ONLY)
        for candidate in (READ_ONLY.replace("fjord-read, ", ""), READ_ONLY + "# unrelated\n",
                          READ_ONLY.replace("allow_all_keys: false", "allow_all_keys: true")):
            with self.assertRaises(ValueError):
                DEPLOY.render_fjord_access(prior, candidate)

    def test_reasoning_scope_preserves_the_rest_of_the_running_config(self):
        baseline = FLASH_NEXT_BASELINE.replace("      supports_reasoning: true\n", "", 1)
        expected = FLASH_NEXT_BASELINE
        self.assertEqual(DEPLOY.render_automation_reasoning(baseline, FLASH_NEXT_SOURCE), expected)
        self.assertEqual(DEPLOY.render_automation_reasoning(expected, FLASH_NEXT_SOURCE), expected)

    def test_reasoning_scope_skips_legacy_key_reconciliation(self):
        with patch.object(DEPLOY, "compose"), \
             patch.object(DEPLOY, "inspection", return_value={"Image": "pinned"}), \
             patch.object(DEPLOY, "verify_container", return_value="checksum"), \
             patch.object(DEPLOY, "run") as run, \
             patch.object(DEPLOY.Path, "exists", return_value=True):
            DEPLOY.recreate("release", "config", "pinned", reconcile_legacy_key=False)
        run.assert_not_called()

    def test_reasoning_scope_rejects_other_automation_changes(self):
        baseline = FLASH_NEXT_SOURCE.replace("      supports_reasoning: true\n", "", 1)
        for candidate in (baseline, FLASH_NEXT_SOURCE.replace("      timeout: 600", "      timeout: 321", 1)):
            with self.subTest(candidate_has_flag="supports_reasoning: true" in candidate):
                with self.assertRaisesRegex(ValueError, "reasoning support"):
                    DEPLOY.render_automation_reasoning(baseline, candidate)


if __name__ == "__main__":
    unittest.main()
