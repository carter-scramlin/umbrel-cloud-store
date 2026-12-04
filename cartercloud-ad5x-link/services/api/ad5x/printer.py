import asyncio
import os
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit, quote
import httpx
from .core import Fault, digest

# User-facing slots, Moonraker database keys, and database lane indices are distinct.
SLOT_LANES = {1: ('lane1', '0'), 2: ('lane2', '1'), 3: ('lane3', '2'), 4: ('lane4', '3')}


def parse_slots(color, lane_data):
    reports = {str(s.get('ID')):s for s in color.get('slots', [])}
    output = []
    for slot, (key, lane_index) in SLOT_LANES.items():
        raw, saved = reports.get(str(slot), {}), lane_data.get(key, {})
        lane_verified = str(saved.get('lane')) == lane_index
        output.append({'slot':slot, 'lane_key':key, 'lane_index':lane_index, 'lane_verified':lane_verified,
            'material':raw.get('Material') or saved.get('material'),
            'color':('#' + raw['HEX'].lstrip('#')) if raw.get('HEX') else saved.get('color'),
            'color_name':raw.get('Color'), 'present':raw.get('hasFilament'),
            'presence_source':'zmod_color' if 'hasFilament' in raw else 'unknown',
            'active':None, 'loading':None})
    return output


def tools_argument(mapping):
    # Empty CSV positions preserve sparse tools: T0=slot, T2=slot cannot become T1.
    tools = [int(t) for t in mapping]
    if not tools or min(tools) < 0 or max(tools) > 15 or any(s not in SLOT_LANES for s in mapping.values()):
        raise Fault('invalid_mapping', 'Map logical tools to numbered IFS slots 1–4.', 422)
    return ','.join(str(mapping[str(t)]) if str(t) in mapping else '' for t in range(max(tools)+1))


class PrinterAdapter(Protocol):
    version: str
    mode: str
    async def status(self) -> dict: ...
    async def upload(self, filename: str, data: bytes) -> dict: ...
    async def start(self, filename: str, mapping: dict) -> None: ...
    async def control(self, action: str) -> None: ...


class MockPrinter:
    version, mode = '1', 'mock'
    identity = 'simulated-ad5x'
    def __init__(self):
        self.state, self.filename, self.start_count = 'standby', '', 0
        self.uploads = {}
        self.slots = parse_slots({'slots':[{'ID':str(i), 'Material':'PLA', 'HEX':c, 'Color':n, 'hasFilament':True} for i,c,n in [(1,'067749','dark green'),(2,'898989','gray'),(3,'75D9F3','light blue'),(4,'FFFFFF','white')]]}, {k:{'lane':v} for k,v in SLOT_LANES.values()})
    async def status(self):
        return {'id':'ad5x', 'identity':self.identity, 'mode':'mock', 'adapter_version':self.version, 'online':True, 'model':'AD5X simulator', 'state':self.state, 'filename':self.filename, 'progress':0,
            'extruder':{'temperature':21, 'target':0}, 'bed':{'temperature':20, 'target':0}, 'nozzle':0.4, 'slots':self.slots,
            'revision':digest({'slots':self.slots,'nozzle':0.4}), 'camera':[], 'capabilities':{'upload':True,'start':True,'controls':True,'filament_actions':False,'filament_metadata':True}, 'sensor_note':'Deterministic simulation; no hardware connection.', 'layer':None}
    async def upload(self, filename, data):
        self.uploads[filename]=data
        return {'filename':filename,'metadata_ready':True,'simulated':True}
    async def start(self, filename, mapping):
        tools_argument(mapping)
        self.start_count += 1
        self.filename, self.state = filename, 'printing'
    async def control(self, action):
        self.state={'pause':'paused','resume':'printing','cancel':'cancelled'}[action]


class MoonrakerPrinter:
    version, mode = '1', 'live'
    def __init__(self, base, key='', uploads=False, controls=False):
        url=urlsplit(base)
        if url.scheme not in ['http','https'] or not url.hostname or url.username or url.password or url.query or url.fragment or url.path not in ['', '/']:
            raise RuntimeError('AD5X_PRINTER_URL must be one configured Moonraker origin')
        self.base=base.rstrip('/')
        self.identity=digest(self.base.encode())
        self.web=f'{url.scheme}://{url.hostname}'
        self.uploads, self.controls=uploads, controls
        self.client=httpx.AsyncClient(base_url=self.base,headers={'X-Api-Key':key} if key else {},timeout=10,follow_redirects=False,trust_env=False)
    async def get(self,path):
        try:
            r=await self.client.get(path);r.raise_for_status();return r.json()['result']
        except (httpx.HTTPError,ValueError,KeyError):
            raise Fault('printer_offline','Printer is offline or refused this request.',503)
    async def status(self):
        objects=(await self.get('/printer/objects/list'))['objects']
        requested=[o for o in ['print_stats','display_status','extruder','heater_bed','virtual_sdcard','zmod_color','pause_resume'] if o in objects]
        query='&'.join(quote(o,safe='') for o in requested)
        state=(await self.get('/printer/objects/query?'+query))['status']
        info=await self.get('/server/info')
        try: lanes=(await self.get('/server/database/item?namespace=lane_data'))['value']
        except Fault: lanes={}
        try: cameras=(await self.get('/server/webcams/list')).get('webcams',[])
        except Fault: cameras=[]
        config=(await self.get('/printer/objects/query?configfile'))['status']['configfile'].get('config',{})
        slots=parse_slots(state.get('zmod_color',{}),lanes)
        nozzle=float(config.get('extruder',{}).get('nozzle_diameter',0)) or None
        stats=state.get('print_stats',{})
        start_feature='print_start_tools' in info.get('zmod',{}).get('features',[])
        return {'id':'ad5x','identity':self.identity,'mode':'live','adapter_version':self.version,'online':True,'model':'Flashforge AD5X / ZMod',
            'state':stats.get('state','unknown'),'filename':stats.get('filename'),'progress':state.get('display_status',{}).get('progress'),
            'extruder':state.get('extruder',{}),'bed':state.get('heater_bed',{}),'slots':slots,'nozzle':nozzle,
            'revision':digest({'identity':self.identity,'slots':slots,'nozzle':nozzle,'zmod':info.get('zmod'), 'display':state.get('zmod_color',{}).get('display')}),
            'layer':stats.get('info',{}).get('current_layer'),'camera':[{'name':c['name'],'snapshot':bool(c.get('snapshot_url'))} for c in cameras if c.get('enabled')],
            'capabilities':{'upload':self.uploads,'start':self.controls and self.uploads and start_feature,'controls':self.controls,'filament_actions':False,'filament_metadata':False},
            'sensor_note':'Printer-reported slot presence; physically unverified. Native display/AFC mode preserved.',
            'troubleshooting_url':self.web,'limits':{'nozzle_max':float(config.get('extruder',{}).get('max_temp',0)), 'bed_max':float(config.get('heater_bed',{}).get('max_temp',0))}}
    async def upload(self,filename,data):
        if not self.uploads: raise Fault('read_only','Live upload is disabled until upload-only qualification.')
        try:
            r=await self.client.post('/server/files/upload',data={'root':'gcodes','print':'false'},files={'file':(filename,data,'application/octet-stream')},timeout=120)
            r.raise_for_status()
            result=r.json()['result']; item=result.get('item',{})
            if result.get('print_started'): raise Fault('unexpected_start','Printer unexpectedly started an upload. Stop using this pathway.')
            if item.get('path')!=filename: raise Fault('upload_unverified','Printer did not confirm the expected destination.')
            for _ in range(30):
                md=await self.get('/server/files/metadata?filename='+quote(filename,safe=''))
                if md.get('size')==len(data): return {'filename':filename,'metadata_ready':True,'metadata':md}
                await asyncio.sleep(1)
            raise Fault('metadata_pending','Uploaded file metadata is not ready.')
        except httpx.HTTPError:
            raise Fault('upload_unknown','Upload response was lost. No print was started by this app.',503)
    async def start(self,filename,mapping):
        if not self.controls: raise Fault('read_only','Live physical controls are disabled.')
        r=await self.client.post('/printer/print/start',json={'filename':filename,'tools':tools_argument(mapping)},timeout=30)
        r.raise_for_status()
    async def control(self,action):
        if not self.controls: raise Fault('read_only','Live physical controls are disabled.')
        r=await self.client.post('/printer/print/'+action);r.raise_for_status()
    async def snapshot(self,index):
        cameras=(await self.get('/server/webcams/list')).get('webcams',[])
        cameras=[c for c in cameras if c.get('enabled')]
        if index<0 or index>=len(cameras): raise Fault('camera_unavailable','No camera is available.',404)
        path=cameras[index].get('snapshot_url','')
        # Only same configured printer host. Never forward keys to an external camera.
        url=urlsplit(path)
        if url.scheme or url.netloc or not path.startswith('/') or path.startswith('//'):
            raise Fault('camera_destination','External camera destinations are disabled.')
        async with httpx.AsyncClient(timeout=5,follow_redirects=False,trust_env=False) as client:
            async with client.stream('GET',self.web+path) as r:
                if r.status_code!=200 or not r.headers.get('content-type','').startswith('image/'):
                    raise Fault('camera_unavailable','Camera did not return an image.',503)
                data=bytearray()
                async for chunk in r.aiter_bytes():
                    data.extend(chunk)
                    if len(data)>8*1024*1024: raise Fault('camera_limit','Camera frame is too large.',413)
                return bytes(data),r.headers['content-type']
