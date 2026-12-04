#!/usr/bin/env python3
"""Real API→worker slice and simulated transaction, never a live printer.
Usage: python tools/smoke_containers.py --server http://127.0.0.1:8393 --env-file private.env --profile resolved.json --model cube.stl --result smoke.json
Repeat with --check-only after restarting the API to verify persistence/no automatic start.
"""
import argparse
import json
import time
from pathlib import Path
import httpx

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--server',required=True);p.add_argument('--env-file',type=Path,required=True)
p.add_argument('--profile',type=Path);p.add_argument('--model',type=Path)
p.add_argument('--result',type=Path,required=True);p.add_argument('--check-only',action='store_true')
a=p.parse_args()
settings=dict(line.split('=',1) for line in a.env_file.read_text().splitlines() if '=' in line)
with httpx.Client(base_url=a.server,timeout=30,trust_env=False,follow_redirects=False) as client:
    for _ in range(30):
        try:
            if client.get('/health/ready').status_code==200:break
        except httpx.HTTPError:pass
        time.sleep(1)
    client.post('/api/v1/auth/login',json={'secret':settings['AD5X_BOOTSTRAP_SECRET']}).raise_for_status()
    status=client.get('/api/v1/printers/ad5x/status').json()
    assert status['mode']=='mock','Smoke tests refuse a live printer'
    if a.check_only:
        saved=json.loads(a.result.read_text());job=client.get('/api/v1/jobs/'+saved['job']).json()
        assert job['artifact_hash']==saved['artifact_hash'] and job['state']=='CANCELLED'
        assert status['state']=='standby' and status['filename']==''
        print('Restart persistence passed; no automatic simulated action.')
    else:
        profile=json.loads(a.profile.read_text())
        profile.update(name='QA engine fixture (not hardware proven)',source='Generated engine qualification, simulator only',verified=True)
        r=client.post('/api/v1/profiles',json=profile);r.raise_for_status();profile=r.json()
        r=client.post('/api/v1/projects',files={'file':(a.model.name,a.model.read_bytes())});r.raise_for_status();project=r.json()
        r=client.post('/api/v1/projects/'+project['id']+'/slices',json={'profile_id':profile['id'],'quality':'standard','strength':'standard','supports':False});r.raise_for_status();job=r.json()
        for _ in range(120):
            job=client.get('/api/v1/jobs/'+job['id']).json()
            if job['state']!='SLICING':break
            time.sleep(1)
        assert job['state']=='READY',job
        base='/api/v1/jobs/'+job['id']
        preview=client.get(base+'/preview');preview.raise_for_status()
        layer_count=len(preview.json()['layers']);assert layer_count==job['gcode_info']['layers']
        assert layer_count>10 and any(preview.json()['layers'])
        pre=client.post(base+'/preflight').json();assert pre['ok'],pre
        mapping={str(t['tool']):1 for t in job['tools']}
        mapped=client.put(base+'/mapping',json={'mapping':mapping,'expected_revision':pre['revision']}).json()
        body={'confirmation_token':mapped['confirmation_token'],'idempotency_key':'smoke-'+job['id']}
        started=client.post(base+'/start',json=body);started.raise_for_status();assert started.json()['state']=='PRINTING'
        assert client.post(base+'/start',json=body).json()['state']=='PRINTING'
        for action,state in [('pause','PAUSED'),('resume','PRINTING'),('cancel','CANCELLED')]:
            r=client.post(base+'/'+action);r.raise_for_status();assert r.json()['state']==state
        result={'job':job['id'],'project':project['id'],'artifact_hash':job['artifact_hash'],'layers':layer_count,'engine':job['engine'],'printer_actions':'simulated only','profile':'generated QA, not hardware-proven user tuning'}
        a.result.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
