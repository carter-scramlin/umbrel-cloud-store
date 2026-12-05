#!/usr/bin/env python3
"""Static packaging contracts; never contacts Umbrel, the engine, or a printer."""
from pathlib import Path
import unittest
import subprocess
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'cartercloud-ad5x-link-preview'


class PackagingTests(unittest.TestCase):
    def test_preview_contains_only_packaging_and_preserves_original_beta(self):
        expected = {'README.md', 'umbrel-app.yml', 'docker-compose.yml', 'icon.svg',
                    'tools/validate_package.py', 'docs/DEVELOPMENT_PACKAGING.md'}
        actual = {str(p.relative_to(APP)) for p in APP.rglob('*') if p.is_file()
                  and '__pycache__' not in p.parts}
        self.assertEqual(actual, expected)
        self.assertNotIn('AD5X_BOOTSTRAP_SECRET', (APP / 'README.md').read_text())
        result = subprocess.run(['git', 'diff', '--exit-code', 'origin/main', '--',
                                 'cartercloud-ad5x-link', '.github'], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_validation_entrypoint_reports_current_release_gate(self):
        result = subprocess.run([sys.executable, str(APP / 'tools/validate_package.py')],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        image = yaml.safe_load((APP / 'docker-compose.yml').read_text())['services']['server']['image']
        if image.startswith('${AD5X_LINK_PREVIEW_IMAGE:?BLOCKED'):
            self.assertIn('BLOCKED', result.stdout)
        else:
            self.assertIn('Runtime image and Umbrel lifecycle qualification still required', result.stdout)

    def test_validator_accepts_commit_pinned_candidate_as_static_only(self):
        # Syntax-only fixture: these identifiers are NOT real image provenance.
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as temporary:
            candidate = Path(temporary) / APP.name
            shutil.copytree(APP, candidate)
            compose_path = candidate / 'docker-compose.yml'
            compose = yaml.safe_load(compose_path.read_text())
            compose['services']['server']['image'] = (
                'ghcr.io/carter-scramlin/ad5x-link-preview:0.1.0-dev.2-'
                + 'a' * 40 + '@sha256:' + 'b' * 64)
            compose_path.write_text(yaml.safe_dump(compose))
            result = subprocess.run([sys.executable, str(candidate / 'tools/validate_package.py')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('Runtime image and Umbrel lifecycle qualification still required', result.stdout)
            self.assertNotIn('BLOCKED', result.stdout)

    def test_release_gate_is_obvious_and_not_a_fabricated_digest(self):
        manifest = yaml.safe_load((APP / 'umbrel-app.yml').read_text())
        compose = yaml.safe_load((APP / 'docker-compose.yml').read_text())
        image = compose['services']['server']['image']
        if image.startswith('${AD5X_LINK_PREVIEW_IMAGE:?BLOCKED'):
            self.assertTrue(manifest['disabled'])
            self.assertIn('digest required', image)
        else:
            self.assertRegex(image, r'^ghcr\.io/carter-scramlin/ad5x-link-preview:0\.1\.0-dev\.2-[0-9a-f]{40}@sha256:[0-9a-f]{64}$')
        for service in compose['services'].values():
            self.assertNotIn('PROXY_AUTH_ADD', service.get('environment', {}))
        import xml.etree.ElementTree as ET
        self.assertEqual(ET.parse(APP / 'icon.svg').getroot().tag, '{http://www.w3.org/2000/svg}svg')

    def test_manifest_credentials_settings_and_dependency(self):
        manifest = yaml.safe_load((APP / 'umbrel-app.yml').read_text())
        self.assertEqual(manifest['version'], '0.1.0-dev.2')
        self.assertEqual(manifest['id'], APP.name)
        self.assertEqual(manifest['name'], 'AD5X Link Preview')
        self.assertEqual(manifest['port'], 8394)
        self.assertEqual(manifest['storage'], {'dataRoot': 'data'})
        self.assertEqual(manifest['dependencies'], ['cartercloud-pancakeslicer'])
        self.assertTrue(manifest['deterministicPassword'])
        self.assertEqual(manifest['defaultUsername'], '')
        self.assertEqual(manifest['defaultPassword'], '')
        env = {entry['name']: entry for entry in manifest['environment']}
        self.assertEqual(set(env), {'AD5X_MODE', 'AD5X_PRINTER_URL'})
        self.assertEqual(env['AD5X_MODE']['options'], ['mock', 'live'])
        self.assertEqual(env['AD5X_MODE']['default'], 'mock')
        for entry in env.values():
            self.assertEqual(entry['services'], ['server'])
        server = yaml.safe_load((APP / 'docker-compose.yml').read_text())['services']['server']
        self.assertEqual(server['environment']['AD5X_ADMIN_TOKEN'],
                         '${APP_PASSWORD:?Umbrel-generated private app password required}')
        self.assertEqual(server['environment']['AD5X_MODE'], 'mock')
        self.assertEqual(server['environment']['AD5X_PRINTER_URL'], '')
        for path in ROOT.glob('*/umbrel-app.yml'):
            if path.parent != APP:
                self.assertNotEqual(yaml.safe_load(path.read_text()).get('port'), 8394, str(path))

    def test_parent_runtime_contract_and_ownership(self):
        compose = yaml.safe_load((APP / 'docker-compose.yml').read_text())
        services = compose['services']
        self.assertEqual(set(services), {'app_proxy', 'permissions', 'server'})
        server = services['server']
        self.assertEqual(server['user'], '10001:10001')
        self.assertEqual(server['environment']['AD5X_DATA_DIR'], '/data')
        self.assertEqual(server['volumes'], ['${APP_DATA_DIR}/data:/data'])
        self.assertEqual(services['app_proxy']['environment'], {
            'APP_HOST': 'cartercloud-ad5x-link-preview_server_1', 'APP_PORT': 8080})
        self.assertEqual(server['depends_on']['permissions']['condition'], 'service_completed_successfully')
        helper = services['permissions']
        self.assertEqual(helper['user'], '0:0')
        self.assertEqual(helper['network_mode'], 'none')
        self.assertEqual(helper['volumes'], server['volumes'])
        self.assertIn('chown 10001:10001 /data', helper['command'][-1])
        self.assertNotIn('chown -R', helper['command'][-1])
        self.assertIn('chmod 700 /data', helper['command'][-1])
        self.assertEqual(server['tmpfs'], ['/tmp:size=128m,mode=1777'])
        self.assertEqual(server['environment']['AD5X_PANCAKE_URL'],
                         'http://cartercloud-pancakeslicer_server_1:6868')
        for service in services.values():
            self.assertFalse(service.get('ports'))
            self.assertFalse(service.get('privileged'))
            self.assertNotEqual(service.get('network_mode'), 'host')
            for mount in service.get('volumes', []):
                self.assertTrue(mount.startswith('${APP_DATA_DIR}/data:'))
        self.assertEqual(server['cap_drop'], ['ALL'])
        self.assertEqual(server['security_opt'], ['no-new-privileges:true'])
        self.assertTrue(server['read_only'])


if __name__ == '__main__':
    unittest.main()
