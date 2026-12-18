#!/usr/bin/env python3
"""Registry proof, complete coverage and durable routine-only deployment gates."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import host_maintenance as host
import host_maintenance_sources as sources

OLD = {'index_digest': 'sha256:' + 'a' * 64, 'platform_digest': 'sha256:' + 'b' * 64,
       'config_digest': 'sha256:' + 'c' * 64}
NEW = {key: 'sha256:' + character * 64 for key, character in
       [('index_digest', 'd'), ('platform_digest', 'e'), ('config_digest', 'f')]}


def inventory():
    return {'containers': [{'container': 'service', 'image': 'docker.io/library/example:1.2.3',
        'image_id': OLD['config_digest'], 'repo_digests': ['docker.io/library/example@' + OLD['index_digest']],
        'os': 'linux', 'architecture': 'amd64'}]}


def policy(lane='registry'):
    return {'schema_version': 1, 'containers': {'service': {'source_lane': lane, 'tracked_tag': 'latest'}}}


class DiscoveryTest(unittest.TestCase):
    def test_core_connector_inventory_uses_the_reviewed_build_or_registry(self):
        rules = json.loads((ROOT / 'config/docker-image-tracking.json').read_text())['hosts']['home-core']['containers']
        for name in ('daythread-mcp', 'grok-mcp-connector-1'):
            self.assertEqual(rules[name], {'source_lane': 'source_pin', 'tracked_tag': None})
        self.assertEqual(rules['homecompute-outlook-outlook-mcp-1'],
                         {'source_lane': 'registry', 'tracked_tag': '3.12-slim-bookworm'})

    def test_spark_whisper_image_tracking_uses_cpp_source_pins_and_keeps_vllm_rollback(self):
        tracking = json.loads((ROOT / 'config/docker-image-tracking.json').read_text())['hosts']['home-spark']['containers']
        self.assertEqual(tracking['gb10-whisper-cpp-primary'], {
            'tracked_tag': '1.9.1-large-v3-f16-cuda121a-hc4', 'source_lane': 'source_pin'})
        self.assertEqual(tracking['gb10-whisper-cpp-http'], {
            'tracked_tag': None, 'source_lane': 'source_pin'})
        self.assertEqual(tracking['gb10-whisper-primary'], {
            'tracked_tag': None, 'source_lane': 'source_pin'})
        self.assertEqual(tracking['gb10-whisper-http'], {
            'tracked_tag': None, 'source_lane': 'source_pin'})

    def discover(self, snapshot=None, tracking=None, tags=None):
        registry = Mock()
        registry.platform.side_effect = lambda ref, tag, *platform: OLD if tag == '1.2.3' else NEW
        with patch.object(sources, 'image_tags', return_value=tags or ['1.2.3']):
            rows = sources.discover('home-core', tracking or policy(), inventory=snapshot or inventory(),
                                    registry_factory=lambda **kwargs: registry)
        return rows, registry

    def test_current_requires_matching_daemon_identity_repository_and_pin(self):
        rows, registry = self.discover()
        self.assertEqual(rows[0]['status'], 'current')
        registry.platform.assert_called_once()
        for mutation in ({'image_id': 'sha256:' + '9' * 64},
                         {'repo_digests': ['docker.io/library/unrelated@' + OLD['index_digest']]},
                         {'image': 'docker.io/library/example:1.2.3@sha256:' + '9' * 64},
                         {'repo_digests': []}):
            snapshot = inventory(); snapshot['containers'][0].update(mutation)
            rows, _ = self.discover(snapshot)
            self.assertEqual(rows[0]['status'], 'review')
            self.assertEqual(rows[0]['reason'], 'image_provenance_unavailable')

    def test_rebuilt_tag_and_source_policy_are_reviewed_before_replacement(self):
        snapshot = inventory()
        snapshot['containers'][0]['repo_digests'] = ['docker.io/library/example@sha256:' + '9' * 64]
        rows, _ = self.discover(snapshot, tags=['1.2.3', '1.3.0'])
        self.assertEqual(rows[0]['status'], 'review')
        for tracking, reason in ((policy('source_pin'), 'source_pin_requires_review'),
                                 ({'schema_version': 1, 'containers': {}}, 'image_tracking_unavailable')):
            rows, registry = self.discover(tracking=tracking, tags=['1.2.3', '1.3.0'])
            self.assertEqual(rows[0]['reason'], reason)
            self.assertEqual(rows[0]['status'], 'review')
            registry.platform.assert_not_called()

    def test_newer_candidates_retain_independent_version_and_manifest_evidence(self):
        rows, registry = self.discover(tags=['1.2.3', '1.9.0', '2.0.0'])
        row = rows[0]
        self.assertEqual((row['candidate'], row['major_candidate']), ('1.9.0', '2.0.0'))
        self.assertTrue(row['candidate_ref'].endswith(':1.9.0@' + NEW['index_digest']))
        self.assertEqual(row['evidence'], {'installed_tag': '1.2.3', 'candidate_tag': '1.9.0'})
        self.assertEqual(registry.platform.call_count, 2)
        public = host.public_item(dict(row, token='PRIVATE_TOKEN', environment={'secret': 'PRIVATE'}))
        self.assertFalse({'candidate_ref', 'evidence', 'token', 'environment'} & public.keys())

    def test_every_actual_container_has_a_result_including_new_and_custom_sources(self):
        snapshot = inventory()
        snapshot['containers'].extend([{'container': 'custom', 'image': 'homecompute/custom:source'},
                                       {'container': 'service-before-' + 'a' * 12}])
        rows, _ = self.discover(snapshot)
        self.assertEqual({row['component'] for row in rows}, {row['container'] for row in snapshot['containers']})
        self.assertEqual([row['status'] for row in rows], ['current', 'review', 'delegated'])

    def test_stable_channel_refuses_numeric_prereleases_and_binds_the_candidate_digest(self):
        tracking = policy()
        tracking['containers']['service']['tracked_tag'] = 'stable'
        registry = Mock()
        registry.platform.side_effect = lambda ref, tag, *platform: NEW if tag == 'stable' else OLD
        registry.manifest.side_effect = lambda *args: ((NEW if args[-1] == '1.2.4' else OLD)['index_digest'], {})
        with patch.object(sources, 'image_tags', return_value=['1.2.4', '1.3.0', '2.0.0']):
            row, = sources.discover('home-core', tracking, inventory=inventory(), registry_factory=lambda **_: registry)
        self.assertEqual(row['candidate'], '1.2.4')
        self.assertTrue(row['candidate_ref'].endswith(':1.2.4@' + NEW['index_digest']))
        self.assertNotIn('major_candidate', row)
        registry.platform.side_effect = None
        registry.platform.return_value = OLD
        with patch.object(sources, 'image_tags') as tags:
            row, = sources.discover('home-core', tracking, inventory=inventory(), registry_factory=lambda **_: registry)
            tags.assert_not_called()
        self.assertEqual(row['status'], 'current')
        registry.platform.return_value = None
        registry.platform.side_effect = lambda ref, tag, *platform: NEW if tag == 'stable' else OLD
        with patch.object(sources, 'image_tags', return_value=['1.3.0']):
            row, = sources.discover('home-core', tracking, inventory=inventory(), registry_factory=lambda **_: registry)
        self.assertEqual((row['status'], row['reason']), ('review', 'stable_channel_version_unproven'))

    def test_selection_preserves_variant_and_separates_unstable_major(self):
        _, routine, major = sources.choose_tags('1.2.3-alpine',
            ['1.2.3-alpine', '1.4.0-alpine', '2.0.0-alpine', '9.0.0-debian', '1.9.0-rc1-alpine'])
        self.assertEqual((routine['tag'], major['tag']), ('1.4.0-alpine', '2.0.0-alpine'))
        _, routine, major = sources.choose_tags('0.2.3', ['0.2.4', '0.3.0'])
        self.assertEqual((routine['version'], major['version']), ('0.2.4', '0.3.0'))
        for installed, tags in [('latest', []), ('1.2.3', ['1.2.3'] * (sources.MAX_TAGS + 1))]:
            with self.assertRaises(ValueError): sources.choose_tags(installed, tags)

    def test_moving_minor_aliases_cannot_prove_installed_or_candidate_patch_version(self):
        for tag in ('3.12', '3.12-slim', '0.11', 'v0.11'):
            self.assertIsNone(sources.version_tag(tag))
            snapshot = inventory()
            snapshot['containers'][0]['image'] = 'docker.io/library/example:' + tag
            rows, registry = self.discover(snapshot, tags=[tag, '3.12.1', '0.11.1'])
            self.assertEqual((rows[0]['status'], rows[0]['reason']), ('review', 'image_version_unproven'))
            registry.platform.assert_not_called()
        _, routine, major = sources.choose_tags('3.11.9', ['3.12', '3.12.0', '3.13'])
        self.assertEqual(routine['tag'], '3.12.0')
        self.assertIsNone(major)
        _, routine, major = sources.choose_tags('3.11.9', ['3.12', '3.13'])
        self.assertIsNone(routine)
        self.assertIsNone(major)

    def test_large_registries_use_verified_releases_and_inactive_services_stay_stopped(self):
        for repo in ('immich-app/immich-server', 'immich-app/immich-machine-learning', 'open-webui/open-webui'):
            snapshot = inventory()
            entry = snapshot['containers'][0]
            entry.update(image='ghcr.io/' + repo + ':1.2.3', repo_digests=['ghcr.io/' + repo + '@' + OLD['index_digest']])
            with patch.object(sources, 'published_tag', return_value='v1.2.4'):
                rows, _ = self.discover(snapshot)
                self.assertEqual(rows[0]['candidate'], '1.2.4')
                self.assertIn(NEW['index_digest'], rows[0]['candidate_ref'])
                entry['running'] = False
                rows, registry = self.discover(snapshot)
                self.assertEqual(rows[0]['reason'], 'inactive_container_preserved')
                registry.platform.assert_not_called()

    def test_database_versions_are_discovered_but_not_automatically_replaced(self):
        snapshot = inventory()
        entry = snapshot['containers'][0]
        entry.update(image='postgres:16.16-alpine', image_id=NEW['config_digest'],
                     repo_digests=['postgres@' + NEW['index_digest']])
        rows, _ = self.discover(snapshot, tags=['16.16-alpine', '16.17-alpine', '17.1-alpine'])
        self.assertEqual(rows[0]['candidate'], '16.17')
        self.assertEqual(rows[0]['status'], 'approval_required')
        self.assertNotIn('candidate_ref', rows[0])

    def test_automatic_service_allowlist_and_major_gate(self):
        image = dict(component='homecompute-control-plane-caddy-1', installed='2.11.8',
                     candidate='2.11.9', candidate_ref='caddy:2.11.9-alpine@' + NEW['index_digest'])
        self.assertTrue(host.eligible_image(image))
        self.assertFalse(host.eligible_image(dict(image, candidate='3.0.0')))
        self.assertFalse(host.eligible_image(dict(image, component='unknown')))
        for name, repo in [('homecompute-automation-n8n-1', 'n8nio/n8n'),
                           ('homecompute-immich-immich-server-1', 'ghcr.io/immich-app/immich-server')]:
            self.assertFalse(host.eligible_image(dict(image, component=name, candidate_ref=repo + ':2.11.9')))

    def test_service_patches_require_complete_migration_free_evidence(self):
        image = dict(component='homecompute-automation-n8n-1', installed='3.6.4', candidate='3.6.5',
                     candidate_ref='docker.io/n8nio/n8n:3.6.5@' + NEW['index_digest'])
        release = dict(draft=False, prerelease=False, body='Fix a bug', tag_name='n8n@3.6.5')
        change = dict(filename='cli/index.ts', changes=1, patch='+return true')
        diff = dict(status='ahead', base_commit=dict(sha='a'), merge_base_commit=dict(sha='a'), files=[change])
        for info, comparison, expected in [
            (release, diff, True), (dict(release, prerelease=True), diff, False),
            (dict(release, body='Requires migration'), diff, False),
            (release, dict(diff, files=[dict(change, filename='db/001.sql')]), False),
            (release, dict(diff, files=[dict(change, patch='+DROP TABLE sensitive')]), False),
            (release, dict(diff, files=[dict(change, changes=2)]), False),
            (release, dict(diff, files=[change] * 300), False),
            (release, dict(diff, status='diverged'), False)]:
            with patch('core_image_policy.release_metadata', side_effect=[info, comparison]):
                self.assertEqual(host.eligible_image(image), expected)
        with patch('core_image_policy.release_metadata', side_effect=OSError):
            self.assertFalse(host.eligible_image(image))

    def test_tag_pagination_is_complete_bounded_and_cannot_select_another_host(self):
        prefix = '/v2/library/example/tags/list'
        registry = Mock(tokens={('docker.io', 'library/example'): 'anonymous-token'})
        def page(tags, link=None):
            return (200, {'link': link} if link else {}, json.dumps({'name': 'library/example', 'tags': tags}).encode())
        registry.request.side_effect = [page(['1.2.3'], '<' + prefix + '?last=1.2.3>; rel="next"'), page(['1.3.0'])]
        self.assertEqual(sources.image_tags(registry, sources.reference('example:1.2.3')), ['1.2.3', '1.3.0'])
        self.assertEqual(registry.request.call_args.args[:2], ('registry-1.docker.io', prefix + '?last=1.2.3'))
        for link in ('<https://private.invalid' + prefix + '>; rel="next"',
                     '<' + prefix + '?n=1000>; rel="next"'):
            registry.request.side_effect = None; registry.request.return_value = page(['1.2.3'], link)
            with self.assertRaises(ValueError): sources.image_tags(registry, sources.reference('example:1.2.3'))
        registry.request.side_effect = None
        registry.request.return_value = page(['1.2.3'] * (sources.MAX_TAGS + 1))
        with self.assertRaises(ValueError): sources.image_tags(registry, sources.reference('example:1.2.3'))
        registry.request.reset_mock()
        registry.request.side_effect = lambda *args: page(['1.2.3'], '<' + prefix + '?last=' + str(registry.request.call_count) + '>; rel="next"')
        with self.assertRaises(ValueError): sources.image_tags(registry, sources.reference('example:1.2.3'))
        self.assertEqual(registry.request.call_count, sources.MAX_PAGES)


class SchedulerTest(unittest.TestCase):
    def controller(self, classification='routine', approval=False, result='succeeded'):
        return SimpleNamespace(register=Mock(return_value={'plan_id': 'p', 'policy': {'updates': []},
            'classification': {'classification': classification, 'approval_required': classification in {'major', 'review'}},
            'requires_approval': approval}), run=Mock(return_value={'status': result}),
            runner=Mock(return_value=subprocess.CompletedProcess([], 0)), clock=lambda: 1000,
            local_target='home-core', status=Mock(return_value={}))

    def test_only_routine_unheld_plan_executes_and_marker_precedes_effect(self):
        for classification, approval, expected in [('major', False, 'approval_required'),
                ('review', False, 'approval_required'), ('unchanged', False, 'review'),
                ('routine', True, 'approval_required'), ('routine', False, 'succeeded')]:
            controller, writes, attempts = self.controller(classification, approval), [], {}
            def write(path, value): writes.append(copy.deepcopy(value))
            def run(plan):
                self.assertEqual(writes[0]['service']['status'], 'executing')
                return {'status': 'succeeded'}
            controller.run.side_effect = run
            with patch.object(host, 'write', side_effect=write):
                row = host.execute(controller, Path('plan'), 'service', 'docker', attempts)
            self.assertEqual(row['status'], expected)
            self.assertEqual(controller.run.call_count, int(expected == 'succeeded'))

    def test_failed_uncertain_and_interrupted_attempts_cannot_execute_again(self):
        for result in ('failed', 'uncertain', 'executing'):
            controller, attempts = self.controller(result=result), {}
            with patch.object(host, 'write'):
                host.execute(controller, Path('plan'), 'service', 'docker', attempts)
                self.assertEqual(host.execute(controller, Path('fresh-plan'), 'service', 'docker', attempts)['status'], 'blocked')
            self.assertEqual(controller.run.call_count, 1)
        with tempfile.TemporaryDirectory() as directory, patch.object(host, 'STATE', Path(directory)), \
             patch.object(host, 'trusted_path'):
            controller = self.controller(); controller.run.side_effect = SystemExit('simulated process loss')
            with self.assertRaises(SystemExit): host.execute(controller, Path('plan'), 'service', 'docker', {})
            attempts = json.loads((Path(directory) / 'attempts.json').read_text())
            self.assertEqual(attempts['service']['status'], 'executing')
            self.assertEqual(host.execute(controller, Path('fresh-plan'), 'service', 'docker', attempts)['status'], 'blocked')
            self.assertEqual(controller.run.call_count, 1)

    def test_fresh_docker_plan_requires_reconciliation_for_the_same_target_and_service(self):
        controller = self.controller()
        attempts = {'service': {'status': 'uncertain', 'plan_id': 'old'}}
        policy = {'operation': 'update', 'target': 'home-core', 'updates': [{'component': 'service'}]}
        controller.status.side_effect = ValueError('missing old receipt')
        self.assertTrue(host.held_attempt(controller, attempts, 'service', 'docker'))
        controller.status.side_effect = None
        for unrelated in (
            dict(policy, target='home-spark'),
            dict(policy, updates=[{'component': 'other-service'}]),
            dict(policy, operation='fix'),
        ):
            controller.status.return_value = {'status': 'reconciled', 'policy': unrelated}
            self.assertTrue(host.held_attempt(controller, attempts, 'service', 'docker'))
        controller.status.return_value = {'status': 'reconciled', 'policy': policy}
        self.assertFalse(host.held_attempt(controller, attempts, 'service', 'docker'))
        with patch.object(host, 'write'):
            row = host.execute(controller, Path('fresh-plan'), 'service', 'docker', attempts)
        self.assertEqual(row['status'], 'succeeded')
        controller.run.assert_called_once_with('p')
        self.assertEqual(attempts['service'], {'status': 'succeeded', 'plan_id': 'p'})

    def test_all_failure_paths_retain_independent_tool_coverage(self):
        core = host.package_rows('home-core', self.controller(), {'nixos': {'status': 'uncertain'}}, False)
        self.assertEqual({row['component'] for row in core}, {'nixos', 'agent-imperative-profile', 'source-pinned-tools'})
        self.assertEqual(core[0]['status'], 'blocked')
        for cause in ('metadata', 'solver', 'module'):
            controller = self.controller()
            helper = SimpleNamespace(prepare=Mock(side_effect=ValueError('PRIVATE solver error')))
            if cause == 'metadata': controller.runner.return_value = subprocess.CompletedProcess([], 1)
            with patch.object(host, 'module', side_effect=OSError('PRIVATE') if cause == 'module' else None, return_value=helper):
                rows = host.package_rows('home-spark', controller, {}, False)
            self.assertEqual({row['component'] for row in rows}, {'packages', 'snap', 'user-python-tools'})
            self.assertEqual(rows[0]['status'], 'failed')
            self.assertNotIn('PRIVATE', json.dumps(rows))

    def test_spark_full_protected_plan_is_registered_and_never_executed(self):
        controller = self.controller()
        helper = SimpleNamespace(prepare=Mock(side_effect=[ValueError('no routine package updates'), ({'protected': True}, ['nvidia-driver'])]),
                                 write_plan=Mock())
        with patch.object(host, 'module', return_value=helper), patch.object(host, 'output_path', return_value=Path('plan')):
            rows = host.package_rows('home-spark', controller, {}, False)
        self.assertEqual(rows[0]['status'], 'approval_required')
        controller.register.assert_called_once(); controller.run.assert_not_called()


if __name__ == '__main__': unittest.main()
