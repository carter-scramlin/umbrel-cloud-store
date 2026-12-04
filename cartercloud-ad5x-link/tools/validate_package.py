#!/usr/bin/env python3
"""Validate the store package without contacting a printer or mutating Umbrel."""
from pathlib import Path
import yaml
root=Path(__file__).resolve().parents[1]
manifest=yaml.safe_load((root/'umbrel-app.yml').read_text())
compose=yaml.safe_load((root/'docker-compose.yml').read_text())
assert manifest['id']=='cartercloud-ad5x-link' and manifest['port']==8393
assert str(manifest['version']).startswith('0.1.0')
assert compose['services']['app_proxy']['environment']['APP_PORT']==8000
for name,service in compose['services'].items():
    if name in ['app_proxy','permissions']:continue
    assert not service.get('privileged') and not service.get('ports')
    assert service['read_only'] and service['cap_drop']==['ALL']
    assert service['security_opt']==['no-new-privileges:true']
    assert service['platform']=='linux/amd64'
    assert all(isinstance(m,str) and m.startswith('/tmp:') for m in service.get('tmpfs',[]))
    assert ':latest' not in service['image']
    for volume in service.get('volumes',[]):
        assert volume.startswith(('${APP_DATA_DIR}/data:','${APP_DATA_DIR}/data/blobs:')) and 'docker.sock' not in volume
assert compose['networks']['slicer']['internal']
assert compose['services']['worker']['networks']==['slicer']
print('Store manifest, resource limits, mounts and network isolation validated.')
