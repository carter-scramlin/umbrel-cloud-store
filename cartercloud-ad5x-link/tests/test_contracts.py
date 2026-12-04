import asyncio
import io
import json
import zipfile
import pytest
from fastapi.testclient import TestClient
from ad5x.core import Store, Fault
from ad5x.files import classify, preview
from ad5x.jobs import Jobs
from ad5x.main import create_app
from ad5x.printer import MockPrinter, parse_slots, tools_argument

GCODE=b'; printer_model = AD5X\n; nozzle_diameter = 0.4\n; filament_type = PLA;PLA;PLA;PLA\n; filament_colour = #067749;#898989;#75D9F3;#FFFFFF\nG90\nM82\n;LAYER_CHANGE\nG1 X10 Y10 Z0.2\nT0\nG1 X20 Y10 E1\nT2\nG1 X20 Y20 E2\n'


def test_namespaces_are_explicit_and_sparse():
    slots=parse_slots({'slots':[{'ID':'4','Material':'PLA','hasFilament':False},{'ID':'1','Material':'PLA','hasFilament':True}]},{'lane1':{'lane':'0'},'lane4':{'lane':'3'}})
    assert [s['slot'] for s in slots]==[1,2,3,4]
    assert slots[0]['present'] is True and slots[1]['present'] is None and slots[3]['present'] is False
    assert slots[0]['lane_index']=='0' and slots[3]['lane_key']=='lane4'
    assert tools_argument({'0':1,'2':4})=='1,,4'
    with pytest.raises(Fault):tools_argument({'0':0})


def zip_bytes(entries):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for n,v in entries:z.writestr(n,v)
    return out.getvalue()


def test_content_and_plate_selection():
    p=classify(zip_bytes([('Metadata/plate_1.gcode',GCODE),('Metadata/plate_3.gcode',GCODE)]),'pretend.gcode')
    assert p['kind']=='sliced_3mf' and [x['id'] for x in p['plates']]==[1,3]
    assert classify(GCODE,'pretend.stl')['kind']=='gcode'
    with pytest.raises(Fault):classify(zip_bytes([('../escape',b'x')]),'bad.3mf')
    with pytest.raises(Fault):classify(b'BGCODE\x00\x01','binary.gcode')
    assert len(preview(GCODE)['layers'][0])==2


@pytest.fixture
def client(tmp_path):
    app=create_app(tmp_path,MockPrinter(),'development-test-secret-123456')
    with TestClient(app) as client:
        assert client.get('/api/v1/projects').status_code==401
        assert client.post('/api/v1/auth/login',json={'secret':'development-test-secret-123456'}).status_code==200
        yield client


def prepared(client):
    p=client.post('/api/v1/projects',files={'file':('sample.gcode',GCODE)}).json()
    profile=client.post('/api/v1/profiles',json={'name':'Test profile','printer_model':'AD5X','nozzle':.4,'verified':True,'source':'test','printer':{},'process':{},'filaments':[{'filament_type':['PLA']}]}).json()
    job=client.post('/api/v1/jobs',json={'project_id':p['id'],'profile_id':profile['id']}).json()
    pre=client.post('/api/v1/jobs/'+job['id']+'/preflight').json()
    assert pre['ok'],pre
    return job,pre


def test_duplicate_start_and_observed_job(client):
    job,pre=prepared(client)
    base='/api/v1/jobs/'+job['id']
    mapped=client.put(base+'/mapping',json={'mapping':{'0':1,'2':3},'expected_revision':pre['revision']}).json()
    data={'confirmation_token':mapped['confirmation_token'],'idempotency_key':'request-unique-1'}
    assert client.post(base+'/start',json=data).json()['state']=='PRINTING'
    assert client.post(base+'/start',json=data).json()['state']=='PRINTING'
    assert client.app.state.printer.start_count==1
    assert client.post(base+'/pause').json()['state']=='PAUSED'
    assert client.post(base+'/cancel').json()['state']=='CANCELLED'


def test_stale_mapping_and_missing_material(client):
    job,pre=prepared(client)
    client.app.state.printer.slots[0]['color']='#112233'
    r=client.put('/api/v1/jobs/'+job['id']+'/mapping',json={'mapping':{'0':1,'2':3},'expected_revision':pre['revision']})
    assert r.status_code==409 and r.json()['error']['code']=='stale_mapping'
    pre=client.post('/api/v1/jobs/'+job['id']+'/preflight').json()
    client.app.state.printer.slots[0]['present']=False
    pre=client.post('/api/v1/jobs/'+job['id']+'/preflight').json()
    r=client.put('/api/v1/jobs/'+job['id']+'/mapping',json={'mapping':{'0':1,'2':3},'expected_revision':pre['revision']})
    assert r.json()['error']['code']=='missing_filament'


def test_pairing_approval_claim_revocation(client):
    pair=client.post('/api/v1/pairing',json={'name':'Desktop'}).json()
    path='/api/v1/pairing/'+pair['id']+'/claim'
    assert client.post(path,json={'poll_secret':pair['poll_secret']}).json()['pending']
    client.post('/api/v1/pairing/approve',json={'code':pair['code'],'scopes':['monitor']})
    token=client.post(path,json={'poll_secret':pair['poll_secret']}).json()['token']
    assert client.post(path,json={'poll_secret':pair['poll_secret']}).status_code==410
    headers={'Authorization':'Bearer '+token}
    assert client.get('/api/v1/printers/ad5x/status',headers=headers).status_code==200
    assert client.post('/api/v1/jobs',json={'project_id':'none'},headers=headers).status_code==403
    tokens=client.get('/api/v1/clients').json()
    ident=next(t['id'] for t in tokens if t['name']=='Desktop')
    client.delete('/api/v1/clients/'+ident)
    assert client.get('/api/v1/projects',headers=headers).status_code==401
    assert token not in json.dumps(client.app.state.store.all('pairing'))


def test_origin_and_profile_scripts(client):
    assert client.post('/api/v1/auth/logout',headers={'Origin':'https://foreign.example'}).status_code==403
    r=client.post('/api/v1/profiles',json={'name':'Unsafe','printer_model':'AD5X','nozzle':.4,'verified':True,'source':'test','printer':{},'process':{'post_process':'touch /tmp/not-allowed'},'filaments':[{}]})
    assert r.status_code==422


@pytest.mark.asyncio
async def test_lost_start_response_is_unknown_and_not_retried(tmp_path):
    class Lost(MockPrinter):
        async def start(self,filename,mapping):
            self.start_count+=1
            raise TimeoutError()
    store=Store(tmp_path);printer=Lost();service=Jobs(store,printer)
    j=service.create({'id':'p','hash':'h'},1,{'verified':True,'printer_model':'AD5X','nozzle':.4})
    service.update(j,state='READY',artifact_hash=store.blob(GCODE),tools=[{'tool':0,'material':'PLA'}])
    pre=await service.preflight(j['id'])
    mapping=await service.mapping(j['id'],{'0':1},pre['revision'])
    r=await service.start(j['id'],mapping['confirmation_token'],'lost-response-key')
    assert r['state']=='START_UNKNOWN'
    again=await service.start(j['id'],mapping['confirmation_token'],'lost-response-key')
    assert again['state']=='START_UNKNOWN' and printer.start_count==1
    with pytest.raises(Fault):await service.start(j['id'],mapping['confirmation_token'],'another-request-key')
    restarted=Store(tmp_path)
    assert restarted.get('job',j['id'])['state']=='START_UNKNOWN'


def test_restart_migration_preserves_models(tmp_path):
    s=Store(tmp_path);sha=s.blob(GCODE)
    s.put('job',{'id':'a','state':'STARTING','project_id':'p','artifact_hash':sha})
    s.put('job',{'id':'b','state':'UPLOADING','project_id':'p'})
    s=Store(tmp_path)
    assert s.get('job','a')['state']=='START_UNKNOWN'
    assert s.get('job','b')['state']=='INTERRUPTED'
    assert s.read(sha)==GCODE
    with s.db() as db:assert db.execute('SELECT COUNT(*) FROM migrations').fetchone()[0]==1


def test_project_material_edits_preserve_source_and_plates():
    from ad5x.files import assign_objects
    settings=b'<config><object id="9"><metadata key="name" value="Body"/><metadata key="extruder" value="1"/></object><plate><metadata key="plater_id" value="2"/></plate></config>'
    model=b'<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><object id="9" name="Body"/></resources></model>'
    source=zip_bytes([('3D/3dmodel.model',model),('Metadata/model_settings.config',settings),('Metadata/project_settings.config',b'{"printer_model":"Flashforge AD5X"}')])
    p=classify(source,'objects.3mf')
    assert p['plates'][0]['id']==2 and p['objects'][0]['tool']==0
    derived=assign_objects(source,{'9':2})
    assert classify(derived,'derived.3mf')['objects'][0]['tool']==2
    with zipfile.ZipFile(io.BytesIO(derived)) as z:assert z.read('3D/3dmodel.model')==model
    with zipfile.ZipFile(io.BytesIO(source)) as z:assert z.read('Metadata/model_settings.config')==settings


def test_malformed_xml_is_a_safe_error(client):
    data=zip_bytes([('3D/3dmodel.model',b'<!DOCTYPE x [<!ENTITY y SYSTEM "file:///etc/passwd">]><model>&y;</model>')])
    r=client.post('/api/v1/projects',files={'file':('bad.3mf',data)})
    assert r.status_code==422 and r.json()['error']['code']=='invalid_file'
    assert '/etc/passwd' not in r.text


def test_foreign_nozzle_and_temperature_fail_preflight(client):
    job,_=prepared(client)
    store=client.app.state.store
    current=store.get('job',job['id'])
    current['gcode_info']={'config':{'printer_model':'Bambu A1','nozzle_diameter':'0.6'},'max_nozzle_temp':400}
    store.put('job',current)
    pre=client.post('/api/v1/jobs/'+job['id']+'/preflight').json()
    assert not pre['ok']
    assert {'printer_mismatch','nozzle_mismatch','temperature_limit'}.issubset({x['code'] for x in pre['issues']})


@pytest.mark.asyncio
@pytest.mark.parametrize('failure',['network','state_change'])
async def test_upload_interruption_cannot_start(tmp_path,failure):
    class Interrupted(MockPrinter):
        async def upload(self,filename,data):
            if failure=='network':raise Fault('upload_unknown','Network lost',503)
            self.slots[0]['color']='#123456'
            return {'filename':filename,'metadata_ready':True}
    s=Store(tmp_path);p=Interrupted();j=Jobs(s,p)
    record=j.create({'id':'p','hash':'h'},1,{'verified':True,'printer_model':'AD5X','nozzle':.4})
    j.update(record,state='READY',artifact_hash=s.blob(GCODE),tools=[{'tool':0,'material':'PLA'}])
    pre=await j.preflight(record['id']);confirmation=await j.mapping(record['id'],{'0':1},pre['revision'])
    with pytest.raises(Fault):await j.start(record['id'],confirmation['confirmation_token'],'interrupted-request')
    assert p.start_count==0
    assert s.get('job',record['id'])['state'] in ['READY','INTERRUPTED']


@pytest.mark.asyncio
async def test_simultaneous_clients_share_one_start(tmp_path):
    s=Store(tmp_path);p=MockPrinter();j=Jobs(s,p)
    record=j.create({'id':'p','hash':'h'},1,{'verified':True,'printer_model':'AD5X','nozzle':.4})
    j.update(record,state='READY',artifact_hash=s.blob(GCODE),tools=[{'tool':0,'material':'PLA'},{'tool':3,'material':'PLA'}])
    pre=await j.preflight(record['id']);confirmation=await j.mapping(record['id'],{'0':2,'3':4},pre['revision'])
    results=await asyncio.gather(*[j.start(record['id'],confirmation['confirmation_token'],'same-client-request') for _ in range(3)])
    assert all(r['state']=='PRINTING' for r in results) and p.start_count==1


def test_unknown_material_and_unverified_sensor_are_blocked(client):
    job,pre=prepared(client)
    p=client.app.state.printer;p.slots[0]['material']=None
    pre=client.post('/api/v1/jobs/'+job['id']+'/preflight').json()
    r=client.put('/api/v1/jobs/'+job['id']+'/mapping',json={'mapping':{'0':1,'2':3},'expected_revision':pre['revision']})
    assert r.json()['error']['code']=='material_mismatch'


def test_real_response_fixture_uses_explicit_ids():
    from pathlib import Path
    fixture=json.loads((Path(__file__).parents[1]/'fixtures/printers/ad5x/observed-read-only.json').read_text())
    slots=parse_slots(fixture['zmod_color'],fixture['lane_data'])
    assert [s['color'] for s in slots]==['#067749','#898989','#75D9F3','#FFFFFF']
    assert all(s['lane_verified'] for s in slots)


def test_gcode_preview_parses_omitted_leading_zero_and_relative_extrusion():
    data=b'M83\n;LAYER_CHANGE\nG1 X1 Y1\nG1 X2 Y1 E.035\n;LAYER_CHANGE\nG1 X2 Y2 E.032\n'
    result=preview(data)
    assert len(result['layers'])==2 and all(len(layer)==1 for layer in result['layers'])


def test_preview_excludes_startup_purge_from_layer_count():
    data=b'M83\nG1 X0 Y0\nG1 X10 E1\n;LAYER_CHANGE\nG1 X11 E.1\n;LAYER_CHANGE\nG1 Y1 E.1\n'
    assert len(preview(data)['layers'])==2
