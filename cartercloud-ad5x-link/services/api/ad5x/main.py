import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
import httpx
from fastapi import FastAPI, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .auth import Auth
from .core import Fault, Store, uid, digest
from .files import classify, selected_gcode, gcode_info, preview, MAX_FILE, assign_objects
from .jobs import Jobs
from .printer import MoonrakerPrinter, MockPrinter

VERSION='0.1.0-beta.1'


class PrinterSettings(BaseModel):
    mode: Literal['mock','live']
    url: str=''
    api_key: str=''

class Login(BaseModel):
    secret: str
class Pair(BaseModel):
    name: str = Field(max_length=60,default='New device')
class Approval(BaseModel):
    code: str
    scopes: list[Literal['monitor','import','control']] = ['monitor','import']
class Mapping(BaseModel):
    mapping: dict[str,int]
    expected_revision: str
class Start(BaseModel):
    confirmation_token: str
    idempotency_key: str
class NewJob(BaseModel):
    project_id: str
    plate: int=Field(default=1,ge=1)
    profile_id: str|None=None
class ObjectAssignments(BaseModel):
    expected_hash: str
    assignments: dict[str,int]

class SliceRequest(BaseModel):
    profile_id: str
    plate: int=Field(default=1,ge=1)
    quality: Literal['draft','standard','fine']='standard'
    strength: Literal['light','standard','strong']='standard'
    supports: bool=False
    scale: float=Field(default=1,gt=0,le=10)
    rotation: float=Field(default=0,ge=-360,le=360)
    copies: int=Field(default=1,ge=1,le=20)
class Profile(BaseModel):
    name: str=Field(max_length=100)
    printer_model: Literal['AD5X']
    nozzle: float=Field(gt=0,le=1)
    verified: bool=False
    source: str=Field(max_length=200)
    printer: dict
    process: dict
    filaments: list[dict]=Field(min_length=1,max_length=16)


def create_app(data=None,printer=None,bootstrap=None):
    store=Store(data or os.environ.get('AD5X_DATA','/data'))
    saved=next(iter(store.all('printer_settings')), {})
    if saved.get('mode')=='live' and not os.environ.get('AD5X_PRINTER_URL'):
        printer=printer or MoonrakerPrinter(saved['url'],saved.get('api_key',''))
    printer=printer or (MoonrakerPrinter(os.environ['AD5X_PRINTER_URL'],os.environ.get('AD5X_PRINTER_KEY',''),os.environ.get('AD5X_LIVE_UPLOAD')=='1',os.environ.get('AD5X_ENABLE_CONTROL')=='1') if os.environ.get('AD5X_PRINTER_URL') else MockPrinter())
    auth=Auth(store,bootstrap or os.environ.get('AD5X_BOOTSTRAP_SECRET',''))
    jobs=Jobs(store,printer)
    tasks=set()
    @asynccontextmanager
    async def lifespan(app):
        yield
        for task in tasks: task.cancel()
        if hasattr(printer,'client'): await printer.client.aclose()
    app=FastAPI(title='AD5X Link',version=VERSION,lifespan=lifespan)
    app.state.store,app.state.printer,app.state.jobs=store,printer,jobs

    @app.exception_handler(Fault)
    async def fault(request,exc):
        return JSONResponse({'error':{'code':exc.code,'message':exc.message}},status_code=exc.status)
    @app.exception_handler(Exception)
    async def unexpected(request,exc):
        return JSONResponse({'error':{'code':'internal_error','message':'The operation failed. No automatic printer retry will occur.'}},status_code=500)
    @app.middleware('http')
    async def protections(request,call_next):
        if request.method not in ['GET','HEAD','OPTIONS']:
            size=int(request.headers.get('content-length','0'))
            if size>MAX_FILE+131072 or request.headers.get('transfer-encoding'):
                return JSONResponse({'error':{'code':'file_limit','message':'Request exceeds the bounded upload policy.'}},status_code=413)
            if request.headers.get('content-type') and 'content-length' not in request.headers:
                return JSONResponse({'error':{'code':'length_required','message':'Send a bounded Content-Length.'}},status_code=411)
            origin=request.headers.get('origin')
            allowed_origins={str(request.base_url).rstrip('/')}
            if os.environ.get('AD5X_PUBLIC_ORIGIN'): allowed_origins.add(os.environ['AD5X_PUBLIC_ORIGIN'].rstrip('/'))
            if origin and origin not in allowed_origins:
                return JSONResponse({'error':{'code':'origin_rejected','message':'Use the same origin for API requests.'}},status_code=403)
        response=await call_next(request)
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'self'"
        if request.url.path.startswith('/api'): response.headers['Cache-Control']='no-store'
        return response
    @app.get('/health/live')
    async def live(): return {'ok':True,'version':VERSION}
    @app.get('/health/ready')
    async def ready():
        with store.db() as db: db.execute('SELECT version FROM migrations')
        return {'ok':True,'mode':printer.mode,'version':VERSION}
    @app.post('/api/v1/auth/login')
    async def login(body:Login,request:Request):
        token=auth.login(request,body.secret)
        response=JSONResponse({'ok':True})
        response.set_cookie('ad5x_session',token,httponly=True,samesite='strict',secure=request.url.scheme=='https' or os.environ.get('AD5X_PUBLIC_ORIGIN','').startswith('https://'),max_age=86400)
        return response
    @app.get('/api/v1/auth/session')
    async def session(request:Request):
        s=auth.session(request)
        return {'name':s['name'],'scopes':json.loads(s['scopes']),'version':VERSION}
    @app.post('/api/v1/auth/logout')
    async def logout(request:Request):
        s=auth.session(request)
        with store.db() as db: db.execute('UPDATE tokens SET revoked=1 WHERE hash=?',(s['hash'],))
        r=JSONResponse({'ok':True});r.delete_cookie('ad5x_session');return r
    @app.get('/api/v1/clients')
    async def clients(request:Request):
        auth.session(request,'owner')
        with store.db() as db: return [dict(r) for r in db.execute('SELECT hash AS id,name,scopes,expires,revoked FROM tokens')]
    @app.delete('/api/v1/clients/{ident}')
    async def revoke(ident:str,request:Request):
        auth.session(request,'owner')
        with store.db() as db: db.execute('UPDATE tokens SET revoked=1 WHERE hash=?',(ident,))
        return {'ok':True}
    @app.post('/api/v1/pairing')
    async def pairing(body:Pair,request:Request): return auth.pair(request,body.name)
    @app.post('/api/v1/pairing/approve')
    async def approve(body:Approval,request:Request):
        auth.session(request,'owner');auth.rate(request,'approve',6)
        pair=next((p for p in store.all('pairing') if p['code']==body.code and p['expires']>time.time() and not p['approved']),None)
        if not pair: raise Fault('pairing_invalid','Pairing code expired or unavailable.',404)
        pair.update(approved=True,scopes=body.scopes)
        store.put('pairing',pair)
        return {'approved':True,'name':pair['name']}
    @app.post('/api/v1/pairing/{ident}/claim')
    async def claim(ident:str,body:dict,request:Request):
        auth.rate(request,'claim',30)
        pair=store.get('pairing',ident)
        if pair['expires']<time.time() or digest(str(body.get('poll_secret','')).encode())!=pair['poll_hash']: raise Fault('pairing_invalid','Pairing expired or invalid.',403)
        if not pair['approved']: return {'pending':True}
        if pair.get('claimed'): raise Fault('pairing_used','Pairing was already claimed.',410)
        # Claim and token creation share a single transaction to prevent concurrent claims.
        import secrets
        token=secrets.token_urlsafe(36)
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=json.loads(db.execute("SELECT data FROM records WHERE kind='pairing' AND id=?",(ident,)).fetchone()[0])
            if current.get('claimed'): raise Fault('pairing_used','Pairing was already claimed.',410)
            current['claimed']=True
            db.execute("UPDATE records SET data=? WHERE kind='pairing' AND id=?",(json.dumps(current),ident))
            db.execute('INSERT INTO tokens(hash,name,scopes,expires) VALUES(?,?,?,?)',(digest(token.encode()),pair['name'],json.dumps(pair['scopes']),time.time()+30*86400))
        return {'token':token,'scopes':pair['scopes'],'api_version':1}
    @app.get('/api/v1/settings/printer')
    async def printer_settings(request:Request):
        auth.session(request,'owner')
        return {'mode':printer.mode,'url':getattr(printer,'base',''),'credential_set':bool(next(iter(store.all('printer_settings')),{}).get('api_key'))}
    @app.put('/api/v1/settings/printer')
    async def configure_printer(body:PrinterSettings,request:Request):
        nonlocal printer
        auth.session(request,'owner')
        if any(j['state'] in ['UPLOADING','STARTING','PRINTING','PAUSED','START_UNKNOWN'] for j in store.all('job')):
            raise Fault('operation_busy','Resolve active or ambiguous app jobs before changing the printer.')
        if os.environ.get('AD5X_PRINTER_URL'): raise Fault('managed_setting','Printer connection is managed by the deployment environment.')
        if body.mode=='live':
            import ipaddress
            from urllib.parse import urlsplit
            parsed=urlsplit(body.url)
            try: address=ipaddress.ip_address(parsed.hostname or '')
            except ValueError: raise Fault('invalid_host','Use an explicit private LAN or private VPN printer IP address.',422)
            if not address.is_private or address.is_loopback or address.is_link_local or address.is_unspecified or address.is_multicast:
                raise Fault('invalid_host','Use an explicit private LAN or private VPN printer IP address.',422)
            try: replacement=MoonrakerPrinter(body.url,body.api_key)
            except RuntimeError: raise Fault('invalid_host','Enter a single Moonraker HTTP(S) origin without a path.',422)
            try: await replacement.status()
            except Fault:
                await replacement.client.aclose();raise
        else: replacement=MockPrinter()
        async with jobs.lock:
            old=printer;printer=replacement;jobs.printer=printer;app.state.printer=printer
            store.put('printer_settings',{'id':'primary','mode':body.mode,'url':body.url if body.mode=='live' else '', 'api_key':body.api_key if body.mode=='live' else ''})
            if hasattr(old,'client'): await old.client.aclose()
        return {'mode':printer.mode,'read_only':printer.mode=='live'}
    @app.get('/api/v1/capabilities')
    async def capabilities(request:Request):
        auth.session(request)
        s=await printer.status()
        return {'api_version':1,'version':VERSION,'mode':printer.mode,'features':s['capabilities'],'slicer_configured':bool(os.environ.get('AD5X_WORKER_URL')),'android_wrapper':False,'background_notifications':False}
    @app.get('/api/v1/printers/{ident}/status')
    async def status(ident:str,request:Request):
        auth.session(request)
        if ident!='ad5x': raise Fault('not_found','Printer is unavailable.',404)
        return await printer.status()
    @app.get('/api/v1/printers/{ident}/filaments')
    async def filaments(ident:str,request:Request):
        auth.session(request)
        s=await printer.status();return {'slots':s['slots'],'revision':s['revision'],'mode':s['mode']}
    @app.patch('/api/v1/printers/{ident}/filaments/{slot}')
    async def filament_patch(ident:str,slot:int,body:dict,request:Request):
        auth.session(request,'control')
        if printer.mode!='mock': raise Fault('unsupported_capability','Live slot editing is not qualified for this installed display mode.')
        if slot not in [1,2,3,4]: raise Fault('invalid_slot','Choose slot 1–4.',422)
        import re
        if body.get('material') not in ['PLA','PETG','ABS','TPU']: raise Fault('invalid_material','Choose a supported material.',422)
        if not re.fullmatch('#[0-9a-fA-F]{6}',body.get('color','')): raise Fault('invalid_color','Use a six-digit hex color.',422)
        printer.slots[slot-1].update(material=body['material'],color=body['color'])
        return {'simulated':True}
    @app.post('/api/v1/printers/{ident}/filament-actions')
    async def filament_action(ident:str,request:Request):
        auth.session(request,'control')
        raise Fault('unsupported_capability','Load/unload macros require installed-contract and supervised hardware qualification.')
    @app.get('/api/v1/printers/{ident}/camera/{index}')
    async def camera(ident:str,index:int,request:Request):
        auth.session(request)
        if not hasattr(printer,'snapshot'): raise Fault('camera_unavailable','Simulator has no camera.',404)
        data,mime=await printer.snapshot(index);return Response(data,media_type=mime,headers={'Cache-Control':'no-store'})
    @app.get('/api/v1/projects')
    async def projects(request:Request): auth.session(request);return store.all('project')
    @app.post('/api/v1/projects')
    async def upload(file:UploadFile,request:Request):
        auth.session(request,'import')
        data=await file.read(MAX_FILE+1)
        try: project=classify(data,file.filename or 'model')
        except Exception as exc:
            if isinstance(exc,Fault): raise
            raise Fault('invalid_file','The file contains malformed or unsafe metadata.',422)
        store.blob(data);project.update(id=uid(),created=time.time())
        return store.put('project',project)
    @app.get('/api/v1/projects/{ident}')
    async def project(ident:str,request:Request): auth.session(request);return store.get('project',ident)
    @app.put('/api/v1/projects/{ident}/objects')
    async def object_assignments(ident:str,body:ObjectAssignments,request:Request):
        auth.session(request,'import')
        p=store.get('project',ident)
        if body.expected_hash!=p.get('prepared_hash',p['hash']): raise Fault('stale_project','This project was edited elsewhere. Refresh it first.')
        if any(t<0 or t>15 for t in body.assignments.values()): raise Fault('invalid_tool','Choose a logical tool T0–T15.',422)
        if p['kind']=='project_3mf':
            derived=assign_objects(store.read(p.get('prepared_hash',p['hash'])),body.assignments)
            p['prepared_hash']=store.blob(derived)
        elif p['kind']=='stl' and set(body.assignments)=={'model'}:
            p['object_tools']=body.assignments
        else: raise Fault('assignment_unsupported','Assign materials before slicing a supported model or Orca project.',422)
        for obj in p['objects']:
            if obj['id'] in body.assignments:obj['tool']=body.assignments[obj['id']]
        return store.put('project',p)
    @app.delete('/api/v1/projects/{ident}')
    async def delete_project(ident:str,request:Request):
        auth.session(request,'import')
        if any(j['project_id']==ident and j['state'] in ['UPLOADING','STARTING','PRINTING','PAUSED','START_UNKNOWN'] for j in store.all('job')): raise Fault('job_busy','Project belongs to an active or unresolved print.')
        p=store.get('project',ident);p['deleted']=True;store.put('project',p);return {'ok':True,'recoverable':True}
    @app.get('/api/v1/profiles')
    async def profiles(request:Request): auth.session(request);return store.all('profile')
    @app.post('/api/v1/profiles')
    async def profile(body:Profile,request:Request):
        auth.session(request,'owner')
        raw=body.model_dump()
        forbidden={'post_process','post_process_script','host_type','print_host','printhost_apikey','printhost_password','printhost_user','printer_agent','printer_agent_config'}
        for section in [raw['printer'],raw['process'],*raw['filaments']]:
            if section.get('inherits'): raise Fault('unresolved_profile','Resolve all inherited settings before importing a snapshot.',422)
            if any(section.get(key) for key in forbidden): raise Fault('unsafe_profile','Remove host credentials, plugin settings and executable post-processing from the export.',422)
        raw['normalizations']=[]
        for filament in raw['filaments']:
            if 'filament_is_support' not in filament:
                filament['filament_is_support']=['0']
                raw['normalizations'].append('Absent filament_is_support resolved to engine default false')
        raw.update(id=uid(),version=digest(raw),created=time.time())
        return store.put('profile',raw)
    @app.get('/api/v1/profiles/{ident}/export')
    async def profile_export(ident:str,request:Request): auth.session(request,'owner');return store.get('profile',ident)
    @app.post('/api/v1/jobs')
    async def job_create(body:NewJob,request:Request):
        auth.session(request,'import')
        p=store.get('project',body.project_id)
        if body.plate not in [x['id'] for x in p['plates']]: raise Fault('invalid_plate','Select a plate listed in this project.',422)
        profile=store.get('profile',body.profile_id) if body.profile_id else None
        j=jobs.create(p,body.plate,profile)
        if p['kind'] in ['gcode','sliced_3mf']:
            artifact=selected_gcode(p,store.read(p['hash']),body.plate)
            info=gcode_info(artifact)
            colors=info['config'].get('filament_colour',info['config'].get('filament_color','')).split(';')
            mats=info['config'].get('filament_type','').split(';')
            ts=[{'tool':t,'material':mats[t] if t<len(mats) and mats[t] else None,'color':colors[t] if t<len(colors) and colors[t] else None} for t in info['tools']]
            jobs.update(j,state='READY',artifact_hash=store.blob(artifact),gcode_info=info,tools=ts,engine={'name':'imported G-code','version':'source artifact'})
        return j
    @app.get('/api/v1/jobs')
    async def job_list(request:Request): auth.session(request);return store.all('job')
    @app.get('/api/v1/jobs/{ident}')
    async def job_get(ident:str,request:Request): auth.session(request);return await jobs.reconcile(ident)
    @app.post('/api/v1/jobs/{ident}/preflight')
    async def preflight(ident:str,request:Request): auth.session(request,'control');return await jobs.preflight(ident)
    @app.put('/api/v1/jobs/{ident}/mapping')
    async def mapping(ident:str,body:Mapping,request:Request): auth.session(request,'control');return await jobs.mapping(ident,body.mapping,body.expected_revision)
    @app.post('/api/v1/jobs/{ident}/start')
    async def start(ident:str,body:Start,request:Request): auth.session(request,'control');return await jobs.start(ident,body.confirmation_token,body.idempotency_key)
    @app.post('/api/v1/jobs/{ident}/upload')
    async def upload_only(ident:str,request:Request): auth.session(request,'control');return await jobs.upload_only(ident)
    @app.get('/api/v1/jobs/{ident}/preview')
    async def job_preview(ident:str,request:Request):
        auth.session(request)
        j=store.get('job',ident)
        if not j.get('artifact_hash'): raise Fault('slice_required','This job has no sliced artifact.')
        return preview(store.read(j['artifact_hash']))
    @app.get('/api/v1/artifacts/{sha}')
    async def artifact(sha:str,request:Request):
        auth.session(request);return Response(store.read(sha),media_type='application/octet-stream',headers={'Content-Disposition':'attachment; filename="ad5x-link-artifact.gcode"'})
    @app.post('/api/v1/jobs/{ident}/{action}')
    async def control(ident:str,action:Literal['pause','resume','cancel'],request:Request):
        auth.session(request,'control')
        async with jobs.lock:
            j=store.get('job',ident);s=await printer.status()
            if s['filename']!=j.get('destination'): raise Fault('job_mismatch','The observed printer job differs from this app job.')
            expected={'pause':'printing','resume':'paused','cancel':None}[action]
            if expected and s['state']!=expected: raise Fault('printer_state','This control is unavailable in the current state.')
            if action=='cancel' and s['state'] not in ['printing','paused']: raise Fault('printer_state','There is no active job to cancel.')
            await printer.control(action)
            return await jobs.reconcile(ident)
    @app.post('/api/v1/projects/{ident}/slices')
    async def slice_project(ident:str,body:SliceRequest,request:Request):
        auth.session(request,'import')
        if not os.environ.get('AD5X_WORKER_URL'): raise Fault('slicer_unavailable','The isolated slicer worker is not configured.',503)
        p=store.get('project',ident);profile=store.get('profile',body.profile_id)
        for obj in p.get('objects',[]):
            if obj.get('tool') is not None and obj['tool']>=len(profile['filaments']): raise Fault('missing_filament_profile','This object tool needs a matching filament profile snapshot.',422)
        for raw in p.get('metadata',{}).values():
            try:
                embedded=json.loads(raw)
                target=embedded.get('printer_model') or embedded.get('printer_settings_id')
                if target and 'AD5X' not in str(target).upper(): raise Fault('foreign_project','Imported project targets another printer. Export geometry or an AD5X project from Orca before slicing.',422)
            except (ValueError,AttributeError): pass
        if p['kind'] not in ['stl','project_3mf']: raise Fault('already_sliced','This file already contains sliced G-code.')
        if not profile.get('verified'): raise Fault('profile_unverified','Verify the imported profile before slicing.')
        if any(x['state']=='SLICING' for x in store.all('job')): raise Fault('slicer_busy','One slice is already running. Wait or cancel it.')
        j=jobs.create(p,body.plate,profile);jobs.update(j,state='SLICING',settings=body.model_dump())
        async def run():
            try:
                async with httpx.AsyncClient(timeout=650,trust_env=False,follow_redirects=False) as client:
                    r=await client.post(os.environ['AD5X_WORKER_URL'].rstrip('/')+'/slice',json={'job_id':j['id'],'project':p,'profile':profile,'settings':body.model_dump()},headers={'Authorization':'Bearer '+os.environ.get('AD5X_WORKER_SECRET','')})
                    if r.status_code!=200: raise Fault('slice_failed','The slicing engine rejected this model or profile.')
                    artifact=r.content
                    info=gcode_info(artifact)
                    colors=info['config'].get('filament_colour','').split(';')
                    ts=[{'tool':t,'material':(profile['filaments'][t].get('filament_type',[None])[0] if t<len(profile['filaments']) else None),'color':colors[t] if t<len(colors) and colors[t] else None} for t in info['tools']]
                    current=store.get('job',j['id'])
                    if current['state']=='SLICING': jobs.update(current,state='READY',artifact_hash=store.blob(artifact),gcode_info=info,tools=ts,engine={'name':'Trident / headless Orca','version':r.headers.get('X-Engine-Version','unknown')})
            except asyncio.CancelledError: raise
            except Exception as exc:
                current=store.get('job',j['id'])
                if current['state']=='SLICING': jobs.update(current,state='ERROR',error=exc.message if isinstance(exc,Fault) else 'Slicing failed or timed out. Check the selected model and profile.')
        task=asyncio.create_task(run());tasks.add(task);task.add_done_callback(tasks.discard)
        return j
    @app.get('/api/v1/slices/{ident}')
    async def slice_get(ident:str,request:Request): auth.session(request);return store.get('job',ident)
    @app.post('/api/v1/slices/{ident}/cancel')
    async def slice_cancel(ident:str,request:Request):
        auth.session(request,'import');j=store.get('job',ident)
        if j['state']!='SLICING': raise Fault('job_state','This slice is not running.')
        async with httpx.AsyncClient(timeout=10,trust_env=False) as client:
            r=await client.post(os.environ['AD5X_WORKER_URL'].rstrip('/')+'/cancel/'+ident,headers={'Authorization':'Bearer '+os.environ.get('AD5X_WORKER_SECRET','')})
            r.raise_for_status()
        return jobs.update(j,state='CANCELLED')
    @app.get('/api/v1/events')
    async def events(request:Request):
        auth.session(request)
        async def stream():
            while not await request.is_disconnected():
                auth.session(request)
                try: data={'printer':await printer.status(),'jobs':store.all('job')[:20]}
                except Fault as exc: data={'error':{'code':exc.code,'message':exc.message}}
                yield 'data: '+json.dumps(data)+'\n\n'
                await asyncio.sleep(5)
        return StreamingResponse(stream(),media_type='text/event-stream')
    static=Path(os.environ.get('AD5X_STATIC') or (Path(__file__).parents[3]/'apps/web/dist' if len(Path(__file__).parents)>3 else '/app/static'))
    if static.exists(): app.mount('/',StaticFiles(directory=static,html=True),name='web')
    return app
