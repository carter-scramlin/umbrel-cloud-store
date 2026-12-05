#!/usr/bin/env python3
"""Static validation only; does not pull an image or contact Umbrel/printers."""
from pathlib import Path
import re
import yaml

root = Path(__file__).resolve().parents[1]
manifest = yaml.safe_load((root / 'umbrel-app.yml').read_text())
compose = yaml.safe_load((root / 'docker-compose.yml').read_text())
services = compose['services']
assert manifest['id'] == root.name and manifest['port'] == 8394
assert manifest['version'] == '0.1.0-dev.3'
assert manifest['storage'] == {'dataRoot': 'data'}
assert manifest['dependencies'] == ['cartercloud-pancakeslicer']
assert manifest['deterministicPassword'] is True
assert manifest['defaultUsername'] == manifest['defaultPassword'] == ''
assert set(services) == {'app_proxy', 'permissions', 'server'}
assert services['app_proxy']['environment'] == {
    'APP_HOST': 'cartercloud-ad5x-link-preview_server_1', 'APP_PORT': 8080}
server = services['server']
assert server['user'] == '10001:10001'
assert server['environment']['AD5X_DATA_DIR'] == '/data'
assert server['environment']['AD5X_ADMIN_TOKEN'] == '${APP_PASSWORD:?Umbrel-generated private app password required}'
assert server['environment']['AD5X_PANCAKE_URL'] == 'http://cartercloud-pancakeslicer_server_1:6868'
assert server['read_only'] and server['cap_drop'] == ['ALL']
assert server['security_opt'] == ['no-new-privileges:true']
assert server['mem_limit'] and server['cpus'] and server['pids_limit']
assert server['depends_on']['permissions']['condition'] == 'service_completed_successfully'
assert services['permissions']['network_mode'] == 'none'
assert 'chown 10001:10001 /data' in services['permissions']['command'][-1]
for service in services.values():
    assert not service.get('ports') and not service.get('privileged')
    assert 'PROXY_AUTH_ADD' not in service.get('environment', {})
    for mount in service.get('volumes', []):
        assert mount == '${APP_DATA_DIR}/data:/data'
image = server['image']
if image.startswith('${AD5X_LINK_PREVIEW_IMAGE:?BLOCKED'):
    assert manifest['disabled'] is True
    print('Static package contracts validated. BLOCKED: verified preview image digest required; not installable or runtime-qualified.')
else:
    assert re.fullmatch(r'ghcr\.io/carter-scramlin/ad5x-link-preview:0\.1\.0-dev\.2-[0-9a-f]{40}@sha256:[0-9a-f]{64}', image)
    print('Static package contracts validated. Runtime image and Umbrel lifecycle qualification still required.')
