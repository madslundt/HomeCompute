"""OpenBot desired roster keeps local effort and cloud boundaries explicit."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OpenBotAgentRosterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = json.loads((ROOT / 'config/openbot-agent-roster.json').read_text())
        cls.agents = {agent['id']: agent for agent in cls.roster['agents']}

    def test_hermes_local_assignments_require_xhigh(self):
        self.assertEqual(self.roster['default_reasoning_effort'], 'xhigh')
        self.assertEqual(self.roster['default_provider'], 'Hermes')
        assignments = []
        for agent in self.roster['agents']:
            assignments.append((agent['id'], agent['model']))
            assignments.extend((agent['id'], model) for model in agent.get('backup_models', []))
        assignments.append(('hermes-provider', {
            'provider': 'Hermes',
            'model': self.roster['hermes_provider']['model'],
            'reasoning_effort': self.roster['hermes_provider']['reasoning_effort'],
        }))
        for owner, assignment in assignments:
            if (assignment.get('model') == 'automation-moe'
                    and (owner, assignment.get('provider')) != ('atlas', 'Home AI (local)')):
                with self.subTest(owner=owner):
                    self.assertEqual(assignment.get('provider'), 'Hermes')
                    self.assertEqual(assignment.get('reasoning_effort'), 'xhigh')

    def test_engineer_rename_preserves_existing_openbot_identity(self):
        engineer = self.agents['engineer']
        self.assertEqual(engineer['name'], 'Engineer')
        self.assertEqual(engineer['server_id'], 'agent-844df777-3ee6-4dcd-a12d-28711b575b2e')

    def test_personalization_preserves_host_and_agent_identity(self):
        self.assertEqual(self.roster['server'], 'home-core')
        self.assertEqual(self.roster['server_display_name'], 'Mads home-core')
        hermes = self.agents['hermes-pilot']
        self.assertEqual(hermes['name'], 'Hermes')
        self.assertEqual(hermes['server_id'], 'agent-f1f9627d-4479-4c4e-8b26-927e11f1c740')
        self.assertEqual(hermes['model'], {
            'provider': 'HomeCompute ChatGPT subscription',
            'model': 'chatgpt-sol-latest',
            'reasoning_effort': 'high',
        })

    def test_default_channels_use_distinct_members_and_include_their_lead(self):
        channels = self.roster['channels']
        self.assertEqual([channel['name'] for channel in channels], ['Household Projects', 'Engineering'])
        for channel in channels:
            with self.subTest(channel=channel['name']):
                members = channel['members']
                self.assertIn(channel['lead'], members)
                self.assertEqual(len(set(members)), len(members))
                self.assertIs(channel['isolated_memory'], True)
                if channel.get('archived'):
                    self.assertTrue(set(members) <= self.agents.keys())
                    continue
                for member in members:
                    agent = self.agents[member]
                    if member == 'hermes-pilot':
                        self.assertIn('approved for ChatGPT', channel['instructions'])
                        continue
                    for model in [agent['model'], *agent['backup_models']]:
                        self.assertEqual(model['model'], self.roster['default_model'])

    def test_engineering_is_archived_and_atlas_stays_available(self):
        active_channels = [channel['name'] for channel in self.roster['channels'] if not channel.get('archived')]
        self.assertEqual(active_channels, ['Household Projects'])
        hidden_agents = {agent['id'] for agent in self.roster['agents'] if agent.get('hidden')}
        self.assertEqual(hidden_agents, {'engineer', 'lead-engineer', 'qa', 'ux-designer'})

    def test_atlas_uses_litellm_for_primary_and_backup(self):
        atlas = self.agents['atlas']
        self.assertEqual(atlas['model'], {
            'provider': 'HomeCompute ChatGPT subscription',
            'model': 'chatgpt-sol-latest',
            'reasoning_effort': 'high',
        })
        self.assertEqual(atlas['backup_models'], [
            {'provider': 'Home AI (local)', 'model': 'automation-moe'},
        ])
        self.assertEqual(atlas['backup_policy'], 'ask-first')

    def test_lead_engineer_is_cloud_only_and_matches_live_ui_identity(self):
        lead = self.agents['lead-engineer']
        self.assertEqual(lead['server_id'], 'agent-efe56fb2-ca0e-44e3-9acd-db6813c91d5a')
        self.assertEqual(lead['lifecycle'], 'active')
        self.assertEqual(lead['model'], {
            'provider': 'ChatGPT', 'model': 'GPT-6-Luna', 'reasoning_effort': 'high'
        })
        self.assertEqual(lead['permissions'], {
            'access': 'workspace-only', 'computer_use': False,
            'local_scripts': False, 'automatic_routines': False
        })

    def test_designer_is_the_visible_interface_and_graphics_role(self):
        ux = self.agents['ux-designer']
        visual = self.agents['visual-designer']
        self.assertEqual(ux['name'], 'UX Designer')
        self.assertEqual(ux['server_id'], 'agent-ba10d7e7-d092-4aeb-80bb-b9bda3f0d463')
        self.assertEqual(ux['skills'], ['interface-design'])
        self.assertEqual(visual['name'], 'Designer')
        self.assertEqual(visual['title'], 'UI, mockups, and graphics')
        self.assertEqual(visual['lifecycle'], 'active')
        self.assertEqual(visual['server_id'], 'agent-3f9a902a-2a2a-4fe3-9819-6165a83df748')
        self.assertEqual(visual['model'], {
            'provider': 'ChatGPT', 'model': 'gpt-6.2-sol', 'reasoning_effort': 'high',
        })
        self.assertIn('image generation and editing', visual['purpose'])

    def test_chatgpt_subscription_provider_is_scoped_to_three_litellm_aliases(self):
        provider = self.roster['chatgpt_subscription_provider']
        self.assertEqual(provider['provider_id'], 'homecompute-chatgpt')
        self.assertEqual(provider['base_url'], 'https://llm.home.arpa/v1')
        self.assertEqual(
            [model['id'] for model in provider['models']],
            ['chatgpt-sol-latest', 'chatgpt-terra-latest', 'chatgpt-luna-latest'],
        )
        self.assertEqual(provider['api_key_scope'], 'these three ChatGPT aliases only; MCP access denied')

    def test_researcher_uses_litellm_sol_and_keeps_its_local_backup(self):
        researcher = self.agents['researcher']
        self.assertEqual(researcher['model'], {
            'provider': 'HomeCompute ChatGPT subscription',
            'model': 'chatgpt-sol-latest',
            'reasoning_effort': 'high',
        })
        self.assertEqual(researcher['backup_models'][0]['provider'], 'Hermes')
        self.assertEqual(researcher['backup_models'][0]['model'], 'automation-moe')


if __name__ == '__main__':
    unittest.main()
