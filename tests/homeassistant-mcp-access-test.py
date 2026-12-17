#!/usr/bin/env python3
"""Exercise the bot-only grants without credentials, devices or a running proxy."""
import hashlib
from pathlib import Path
import re
import runpy
import unittest
from unittest.mock import Mock, patch

access = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/setup-homeassistant-mcp.py'))
grant = access['grant']
store = access['store']
check_user = access['check_user']


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(key_alias=alias, user_id=alias, models=models, token='synthetic',
                          allowed_routes=routes, object_permission={
                              'mcp_access_groups': ['prior'], 'mcp_servers': ['existing'],
                              'mcp_tool_permissions': {'existing': ['existing_read']}})
                     for alias, models, routes in [('openbot-agent', ['automation-moe'], []),
                                                  ('grokbot-mcp', ['no-default-models'], ['/mcp'])]]

    def test_tool_digest_matches_reviewed_config(self):
        source = (Path(__file__).resolve().parents[1] / 'deploy/control-plane/litellm-config.yaml').read_text()
        entry = source.split('  homeassistant:\n', 1)[1].split('  goma:\n', 1)[0]
        tools = sorted(re.findall('^      - (.+)$', entry, re.M))
        self.assertEqual(len(tools), 32)
        self.assertEqual(hashlib.sha256('\n'.join(tools).encode()).hexdigest(), access['TOOLS_SHA256'])

    def test_session_revoked_even_when_user_is_privileged(self):
        issue = access['issue']
        new = dict(id='one', name='LiteLLM Grok', username=None, is_active=True,
                   group_ids=['system-users'], local_only=True, is_owner=False, system_generated=False)
        for privileged in (True, False):
            call = Mock(side_effect=[{'user': new}, None,
                                     dict(id='one', is_admin=privileged, is_owner=False), 'credential'])
            post = Mock(side_effect=[dict(type='form', flow_id='flow'), dict(type='create_entry', result='code'),
                                     dict(access_token='short', refresh_token='temporary'), {}])
            with patch.dict(issue.__globals__, dict(ha_call=call, post=post)):
                if privileged:
                    with self.assertRaises(ValueError):
                        issue('operator', 'grokbot-mcp')
                    self.assertEqual(call.call_count, 3)
                else:
                    self.assertEqual(issue('operator', 'grokbot-mcp'), 'credential')
                    self.assertEqual(call.call_args.args[0], 'short')
                    self.assertEqual(call.call_args.args[1]['lifespan'], 365)
            post.assert_called_with('/auth/revoke', {'token': 'temporary'}, form=True)

    def test_only_the_assist_group_changes(self):
        for row in self.rows:
            before = row['object_permission']
            api = Mock()
            updated = dict(before, mcp_access_groups=['homeassistant-assist', 'prior'])
            api.side_effect = [{}, {'info': dict(row, object_permission=updated)}]
            grant(api, row)
            self.assertEqual(api.call_args_list[0].args, ('/key/update', {
                'key': 'synthetic', 'object_permission': updated}))
            grant(api, dict(row, object_permission=updated))
            self.assertEqual(api.call_count, 2)

    def test_owner_and_scope_guards(self):
        for row in self.rows:
            for change in (dict(blocked=True), dict(user_id='other'), dict(team_id='other'),
                           dict(project_id='other'), dict(models=['other']), dict(allowed_routes=['/all']),
                           dict(object_permission={'mcp_servers': ['no-mcp-servers']})):
                api = Mock()
                with self.assertRaises(ValueError):
                    grant(api, dict(row, **change))
                api.assert_not_called()

    def test_drifted_readback_fails(self):
        row = self.rows[0]
        api = Mock(side_effect=[{}, {'info': row}])
        with self.assertRaises(ValueError):
            grant(api, row)

    def test_only_new_local_non_admin_accounts(self):
        row = dict(name='LiteLLM OpenBot', username='litellm-openbot', is_active=True,
                   group_ids=['system-users'], local_only=True, is_owner=False, system_generated=False)
        check_user(row, 'openbot-agent')
        for change in (dict(group_ids=['system-admin']), dict(is_owner=True), dict(local_only=False),
                       dict(is_active=False), dict(username='different'), dict(system_generated=True)):
            with self.assertRaises(ValueError):
                check_user(dict(row, **change), 'openbot-agent')

    def test_temporary_key_is_removed_on_store_failure(self):
        api = Mock(side_effect=[{'key': 'synthetic'}, TimeoutError(), {}])
        with self.assertRaises(TimeoutError):
            store(api, 'grokbot-mcp', 'server', 'example')
        create, write, delete = api.call_args_list
        self.assertEqual(create.args[1]['allowed_routes'], ['/v1/mcp/server/server/oauth-user-credential'])
        self.assertEqual(create.args[1]['user_id'], 'grokbot-mcp')
        self.assertEqual(create.args[1]['duration'], '2m')
        self.assertEqual(write.args[1]['access_token'], 'example')
        self.assertEqual(delete.args[0], '/key/delete')
        self.assertRegex(delete.args[1]['keys'][0], '^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
