#!/usr/bin/env python3
"""Contract checks for secret-safe Hermes LiteLLM key delivery."""
from __future__ import annotations

import importlib.util
from io import BytesIO
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
import builtins

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "provision_hermes_litellm_key", ROOT / "scripts/provision-hermes-litellm-key.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ProvisionHermesLiteLLMKeyTest(unittest.TestCase):
    def test_scoped_key_streams_only_to_private_guest_file(self) -> None:
        secret = "sk-private-test-fixture"
        calls: list[tuple[list[str], dict[str, object]]] = []

        def fake_run(args, **kwargs):
            calls.append((args, kwargs))
            if len(calls) == 1:
                return subprocess.CompletedProcess(
                    args, 0,
                    json.dumps({"key": secret, "models": ["automation-moe", "local-only"],
                                "user_id": "hermes-agent", "expires": None,
                                "mcp_access_groups": ["all-harness-mcps"]}), ""
                )
            return subprocess.CompletedProcess(args, 0, "key-installed\n", "")

        with patch.object(MODULE.subprocess, "run", side_effect=fake_run), \
             patch.object(builtins, "print") as mocked_print:
            MODULE.run()

        self.assertEqual(len(calls), 2)
        self.assertIn("key/generate", calls[0][1]["input"])
        self.assertIn("automation-moe", calls[0][1]["input"])
        self.assertIn("local-only", calls[0][1]["input"])
        self.assertIn("all-harness-mcps", calls[0][1]["input"])
        self.assertNotIn(secret, " ".join(calls[0][0]))
        self.assertEqual(calls[1][1]["input"], secret + "\n")
        self.assertNotIn(secret, str(calls[1][0]))
        self.assertNotIn(secret, mocked_print.call_args.args[0])

    def test_rejects_broader_model_scope_before_guest_delivery(self) -> None:
        calls: list[list[str]] = []

        def fake_run(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(
                args, 0,
                json.dumps({"key": "sk-private-test-fixture", "models": ["automation-moe", "home"],
                            "user_id": "hermes-agent", "expires": None,
                            "mcp_access_groups": ["all-harness-mcps"]}), ""
            )

        with patch.object(MODULE.subprocess, "run", side_effect=fake_run):
            with self.assertRaisesRegex(RuntimeError, "unexpected scope"):
                MODULE.run()
        self.assertEqual(len(calls), 1)

    def test_existing_key_adds_only_the_private_alias_and_is_idempotent(self) -> None:
        digest = 'a' * 64
        data = {'key_alias': 'hermes-agent', 'user_id': 'hermes-agent',
                'models': ['automation-moe'],
                'object_permission': {'mcp_access_groups': ['all-harness-mcps']}}
        updates = []

        def fake_urlopen(request, timeout):
            if request.full_url.endswith('/v1/models'):
                return BytesIO(json.dumps({'data': [{'id': model} for model in MODULE.MODELS]}).encode())
            if request.full_url.endswith('/key/update'):
                update = json.loads(request.data)
                updates.append(update)
                data['models'] = update['models']
            return BytesIO(json.dumps({'info': data}).encode())

        variables = {'digest': digest, 'owner': MODULE.OWNER, 'models': MODULE.MODELS}
        with patch('urllib.request.urlopen', side_effect=fake_urlopen), \
             patch.object(builtins, 'open'), patch.object(builtins, 'print') as output:
            for mode in ('plan', 'apply', 'apply', 'rollback'):
                exec(MODULE.RECONCILE_SCRIPT, {**variables, 'mode': mode})
            self.assertEqual(json.loads(output.call_args_list[0].args[0])['models'], ['automation-moe'])

        self.assertEqual(updates, [
            {'key': digest, 'models': ['automation-moe', 'local-only']},
            {'key': digest, 'models': ['automation-moe']},
        ])

    def test_apply_refuses_an_unavailable_alias_before_updating(self) -> None:
        info = {'key_alias': MODULE.OWNER, 'user_id': MODULE.OWNER,
                'models': ['automation-moe'],
                'object_permission': {'mcp_access_groups': ['all-harness-mcps']}}
        responses = [BytesIO(json.dumps({'info': info}).encode()),
                     BytesIO(b'{"data":[{"id":"automation-moe"}]}')]
        variables = {'digest': 'a' * 64, 'owner': MODULE.OWNER, 'models': MODULE.MODELS,
                     'mode': 'apply'}
        with patch('urllib.request.urlopen', side_effect=responses) as request, \
             patch.object(builtins, 'open'), self.assertRaises(SystemExit) as result:
            exec(MODULE.RECONCILE_SCRIPT, variables)
        self.assertEqual(result.exception.code, 42)
        self.assertEqual(request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
