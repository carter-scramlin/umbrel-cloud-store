#!/usr/bin/env python3
"""Package a checked-out beta with exact images and simulator evidence."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from zipfile import ZipFile, ZIP_DEFLATED
import yaml

root=Path(__file__).resolve().parents[1]
repo=root.parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--smoke',type=Path,required=True)
p.add_argument('--fixture',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
release=json.loads((root/'release.json').read_text())
version=release['version'];tag=release['tag']
assert re.fullmatch(r'0\.1\.0-beta\.[1-9][0-9]*',version)
assert tag=='ad5x-link-v'+version
manifest=yaml.safe_load((root/'umbrel-app.yml').read_text())
assert manifest['version']==version
compose=yaml.safe_load((root/'docker-compose.yml').read_text())
beta=yaml.safe_load((root/'deploy/beta.yml').read_text())
for service,image in [('server','api'),('worker','worker')]:
    expected=release['images'][image]
    assert re.fullmatch(r'ghcr\.io/carter-scramlin/ad5x-link(?:-worker)?:sha-[a-f0-9]{40}@sha256:[a-f0-9]{64}',expected)
    assert compose['services'][service]['image']==expected
    assert beta['services']['api' if image=='api' else 'worker']['image']==expected
assert beta['name']=='ad5x-link-beta'
assert not any(s.get('build') for s in beta['services'].values())
assert not any('AD5X_ENABLE_CONTROL' in k or 'AD5X_LIVE_UPLOAD' in k for s in beta['services'].values() for k in s.get('environment',{}))
smoke=json.loads(a.smoke.read_text())
assert smoke['printer_actions']=='simulated only' and smoke['layers']==50
fixture=a.fixture.read_bytes()
assert hashlib.sha256(fixture).hexdigest()==smoke['artifact_hash']
release.update(releaseCommit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),qualification={'tests':20,'containerSliceLayers':50,'printerActions':'simulated only','hardware':'read-only status, slots and camera previously observed; physical actuation untested'},fixtureSha256=smoke['artifact_hash'])
out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
assert not list(out.iterdir()),'Choose an empty output directory.'
tracked=subprocess.check_output(['git','ls-files','-z',root.name],cwd=repo).decode().split('\0')
files={str(Path(f).relative_to(root.name)):(repo/f).read_bytes() for f in tracked if f}
assert not any('.env' in Path(name).name or name.startswith(('node_modules/','dist/','.data/')) for name in files)
files['fixtures/simulator-only.gcode']=fixture
files['release-manifest.json']=(json.dumps(release,indent=2)+'\n').encode()
with ZipFile(out/f'ad5x-link-{version}.zip','w',ZIP_DEFLATED) as z:
    for name,data in sorted(files.items()):z.writestr(f'ad5x-link-{version}/'+name,data)
with tarfile.open(out/f'ad5x-link-umbrel-{version}.tar.gz','w:gz') as t:
    for name,data in sorted(files.items()):
        info=tarfile.TarInfo(root.name+'/'+name);info.size=len(data);info.mode=0o644
        t.addfile(info,io.BytesIO(data))
subprocess.run(['python','tools/package_desktop.py'],cwd=root,check=True)
shutil.copyfile(root/'dist'/f'ad5x-link-desktop-{version}.zip',out/f'ad5x-link-desktop-{version}.zip')
for src,dest in [('docs/BETA_TESTING.md','BETA_TESTING.md'),('docs/IMPLEMENTATION_STATUS.md','IMPLEMENTATION_STATUS.md')]:shutil.copyfile(root/src,out/dest)
(out/'release-manifest.json').write_text(json.dumps(release,indent=2)+'\n')
(out/'container-smoke.json').write_text(json.dumps(smoke,indent=2)+'\n')
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(out.iterdir()) if f.is_file()))
print('Packaged',version,'from',release['releaseCommit'],'with checked image digests.')
