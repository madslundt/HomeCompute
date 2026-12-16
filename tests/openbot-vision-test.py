#!/usr/bin/env python3
"""Check that the pinned Hermes vision route cannot retry on a cloud chat model."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CONFIGURE = Path(__file__).resolve().parents[1] / "deploy/openbot/vision-configure.py"
spec = importlib.util.spec_from_file_location("vision_configure", CONFIGURE)
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


class VisionFallbackTest(unittest.TestCase):
    def setUp(self):
        self.upstream = (
            "def fallback(first_err, route):\n"
            f"{policy.ANCHOR}\n"
            '    yield "other provider"\n'
        )

    def test_only_the_private_vision_endpoint_fails_closed(self):
        enabled = policy.patched_auxiliary(self.upstream, True)
        scope = {}
        exec(enabled, scope)
        route = SimpleNamespace(task="vision", tag="", resolved_provider="custom", base_info=policy.BASE_URL + "/")
        self.assertEqual(list(scope["fallback"](TimeoutError(), route)), [])
        route.base_info = "http://other-provider.test/v1"
        self.assertEqual(list(scope["fallback"](TimeoutError(), route)), ["other provider"])
        route.base_info = policy.BASE_URL
        route.task = "compression"
        self.assertEqual(list(scope["fallback"](TimeoutError(), route)), ["other provider"])

    def test_readback_uses_the_unmasked_local_placeholder(self):
        with patch.object(policy, "hermes_config", return_value='{"api_key":"local"}') as get:
            self.assertEqual(policy.read_vision(), {"api_key": "local"})
            get.assert_called_once_with("get", "auxiliary.vision", "--json", "--raw")

    def test_patch_is_reversible_and_rejects_source_changes(self):
        enabled = policy.patched_auxiliary(self.upstream, True)
        self.assertEqual(policy.patched_auxiliary(enabled, True), enabled)
        self.assertEqual(policy.patched_auxiliary(enabled, False), self.upstream)
        self.assertEqual(policy.patched_auxiliary(self.upstream, False), self.upstream)
        with self.assertRaises(RuntimeError):
            policy.patched_auxiliary("changed", True)


if __name__ == "__main__":
    unittest.main()
