"""The retired office installer cannot restore its route or Homepage card."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location('office_ingress', ROOT / 'scripts/setup-agent-office-ingress.py')
m = importlib.util.module_from_spec(s)
s.loader.exec_module(m)


class RetiredIngressTest(unittest.TestCase):
    def test_hermes_route_remains_without_openclaw_observer_proxy(self):
        caddy = (ROOT / 'deploy/control-plane/Caddyfile').read_text()
        homepage = (ROOT / 'deploy/homepage/config/services.yaml').read_text()

        self.assertIn('agents.home.arpa {', caddy)
        self.assertIn('handle_path /hermes/*', caddy)
        self.assertIn('respond "Not found" 404', caddy)
        self.assertNotIn('reverse_proxy 172.28.200.1:18802', caddy)
        self.assertNotIn('homecore-agent-office', homepage)
        self.assertNotIn('    - Agent office:', homepage)
        self.assertIn('href: https://agents.home.arpa/hermes/', homepage)

    def test_old_installer_fails_closed_after_retirement(self):
        caddy = (ROOT / 'deploy/control-plane/Caddyfile').read_text()
        homepage = (ROOT / 'deploy/homepage/config/services.yaml').read_text()
        with self.assertRaisesRegex(ValueError, 'canonical-office-source-shape'):
            m.office_patch('', '', caddy, homepage)

    def test_retired_dashboard_has_no_host_proxy_or_firewall_rule(self):
        host = (ROOT / 'hosts/home-core/default.nix').read_text()
        caddy = (ROOT / 'deploy/control-plane/Caddyfile').read_text()
        self.assertNotIn('homecompute-openclaw-dashboard-', host)
        self.assertNotRegex(host, r'iptables -w -(A|I) INPUT[^\n]*\\\n[^\n]*--dport 18792\b')
        self.assertNotIn('reverse_proxy 172.28.200.1:18792', caddy)


if __name__ == '__main__':
    unittest.main()
