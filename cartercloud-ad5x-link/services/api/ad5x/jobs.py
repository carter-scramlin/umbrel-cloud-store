import asyncio
import json
import secrets
import sqlite3
import time
from .core import Fault, uid, digest
from .printer import tools_argument

TERMINAL = ['COMPLETED','CANCELLED','ERROR','INTERRUPTED']
BUSY = ['printing','paused']


class Jobs:
    def __init__(self,store,printer):
        self.store,self.printer=store,printer
        self.lock=asyncio.Lock()
    def create(self,project,plate,profile=None):
        return self.store.put('job',{'id':uid(),'printer_id':'ad5x','printer_identity':self.printer.identity,'project_id':project['id'],'project_hash':project['hash'],'plate':plate,'profile':profile,'state':'DRAFT','mapping':{},'created':time.time(),'mode':self.printer.mode})
    def update(self,job,**changes):
        job.update(changes,updated=time.time())
        self.store.put('job',job)
        return job
    async def preflight(self,ident):
        job=self.store.get('job',ident)
        if job['state'] not in ['READY','PREFLIGHT']:
            raise Fault('job_state','Prepare a sliced artifact before preflight.')
        status=await self.printer.status()
        issues=[]
        if status['state'] in BUSY: issues.append({'code':'printer_busy','message':'Printer is busy.'})
        if status['state'] not in ['standby','complete','cancelled','ready']: issues.append({'code':'printer_not_ready','message':'Printer is not idle and ready.'})
        profile=job.get('profile') or {}
        if not profile.get('verified') or profile.get('printer_model')!='AD5X': issues.append({'code':'profile_unverified','message':'Import and explicitly verify a proven AD5X profile snapshot.'})
        if profile.get('nozzle')!=status['nozzle']: issues.append({'code':'nozzle_mismatch','message':'Profile nozzle differs from the printer.'})
        if job.get('printer_identity')!=status.get('identity') or job.get('mode')!=status['mode']: issues.append({'code':'mode_mismatch','message':'This job belongs to another adapter mode. Prepare it again.'})
        for item in self.store.all('job'):
            if item['id']!=ident and item['state'] in ['START_UNKNOWN','STARTING','UPLOADING']:
                issues.append({'code':'start_unknown','message':'Another start requires reconciliation before proceeding.'})
        info=job.get('gcode_info',{})
        config=info.get('config',{})
        target=config.get('printer_model') or config.get('printer_settings_id')
        if target and 'AD5X' not in target.upper(): issues.append({'code':'printer_mismatch','message':'The artifact targets a different printer. Re-slice with the AD5X profile.'})
        nozzle=config.get('nozzle_diameter')
        if nozzle:
            try:
                if any(float(n.strip())!=status['nozzle'] for n in nozzle.split(';')): issues.append({'code':'nozzle_mismatch','message':'Artifact nozzle differs from the printer.'})
            except ValueError: issues.append({'code':'nozzle_unknown','message':'Artifact nozzle cannot be verified.'})
        nozzle_max=status.get('limits',{}).get('nozzle_max',300)
        bed_max=status.get('limits',{}).get('bed_max',110)
        for key,limit in [('max_nozzle_temp',nozzle_max),('max_bed_temp',bed_max)]:
            if info.get(key) is not None and info[key]>limit: issues.append({'code':'temperature_limit','message':'G-code exceeds a configured temperature limit.'})
        result={'ok':not issues,'issues':issues,'revision':status['revision'],'at':time.time()}
        self.update(job,state='PREFLIGHT',preflight=result,confirmation=None)
        return {**result,'slots':status['slots'],'requested_tools':job.get('tools',[])}
    async def mapping(self,ident,mapping,expected_revision):
        job=self.store.get('job',ident)
        if job['state']!='PREFLIGHT': raise Fault('job_state','Run preflight first.')
        status=await self.printer.status()
        if status['revision']!=expected_revision: raise Fault('stale_mapping','Slot state changed. Refresh preflight and confirm again.')
        tools_argument(mapping)
        if set(mapping)!=set(str(t['tool']) for t in job['tools']): raise Fault('incomplete_mapping','Assign every requested logical tool exactly once.',422)
        for tool in job['tools']:
            slot=next(s for s in status['slots'] if s['slot']==mapping[str(tool['tool'])])
            if slot['present'] is not True: raise Fault('missing_filament','Mapped slot has absent or unknown filament.')
            if not slot['lane_verified']: raise Fault('lane_unverified','Printer lane identity is not verified.')
            if not slot['material'] or not tool.get('material') or slot['material'].upper()!=tool['material'].upper(): raise Fault('material_mismatch','Mapped slot material is incompatible or unknown.')
        if not job.get('preflight',{}).get('ok'): raise Fault('preflight_failed','Resolve preflight issues first.')
        token=secrets.token_urlsafe(32)
        self.update(job,mapping=mapping,revision=status['revision'],confirmation={'hash':digest(token.encode()),'expires':time.time()+120})
        return {'confirmation_token':token,'expires_in':120,'mapping':mapping,'mode':status['mode']}
    async def upload_only(self,ident):
        async with self.lock:
            job=self.store.get('job',ident)
            if job['state'] not in ['READY','PREFLIGHT']: raise Fault('job_state','This job cannot be uploaded now.')
            status=await self.printer.status()
            if not status['capabilities']['upload']: raise Fault('read_only','Live upload-only qualification is pending; no file was sent.')
            filename='ad5x-link-'+job['id']+'-'+job['artifact_hash'][:12]+'.gcode'
            self.update(job,state='UPLOADING',destination=filename,confirmation=None)
            try:
                receipt=await self.printer.upload(filename,self.store.read(job['artifact_hash']))
                return self.update(job,state='READY',upload=receipt)
            except Exception:
                self.update(job,state='INTERRUPTED',error='Upload failed or is unverified. No automatic retry.')
                raise
    async def start(self,ident,confirmation,key):
        if len(key)<8 or len(key)>128: raise Fault('invalid_idempotency_key','Use a unique request ID of 8–128 characters.',422)
        async with self.lock:
            job=self.store.get('job',ident)
            fingerprint=digest({'job':ident,'confirmation':confirmation})
            with self.store.db() as db:
                existing=db.execute('SELECT job,fingerprint FROM starts WHERE key=?',(key,)).fetchone()
            if existing:
                if existing['job']!=ident or existing['fingerprint']!=fingerprint: raise Fault('idempotency_conflict','This request ID belongs to a different operation.')
                return self.store.get('job',ident)
            if job['state']!='PREFLIGHT' or not job.get('confirmation'): raise Fault('confirmation_required','Review mapping and explicitly confirm this print.')
            c=job['confirmation']
            if time.time()>c['expires'] or not secrets.compare_digest(c['hash'],digest(confirmation.encode())): raise Fault('confirmation_expired','Confirmation expired. Refresh preflight.')
            status=await self.printer.status()
            if status['state'] not in ['standby','complete','cancelled','ready']: raise Fault('printer_busy','The printer is not idle and ready.')
            if job.get('printer_identity')!=status.get('identity'): raise Fault('printer_mismatch','This job belongs to a different printer connection.')
            if status['revision']!=job['revision']: raise Fault('stale_mapping','Slot state changed. Refresh preflight.')
            if not status['capabilities']['start']: raise Fault('read_only','Live physical printing is disabled pending supervised qualification.')
            # Durable intent and per-printer exclusion, atomic across API processes.
            try:
                with self.store.db() as db:
                    db.execute('INSERT INTO operations VALUES(?,?)',('ad5x',ident))
                    db.execute('INSERT INTO starts VALUES(?,?,?)',(key,ident,fingerprint))
            except sqlite3.IntegrityError:
                raise Fault('operation_busy','Another printer operation owns this transaction.')
            try:
                self.update(job,state='UPLOADING',request_id=key,confirmation=None)
                filename='ad5x-link-'+ident+'-'+job['artifact_hash'][:12]+'.gcode'
                receipt=await self.printer.upload(filename,self.store.read(job['artifact_hash']))
                latest=await self.printer.status()
                if latest['state'] not in ['standby','complete','cancelled','ready'] or latest['revision']!=job['revision']:
                    self.update(job,state='READY',preflight=None)
                    raise Fault('stale_mapping','Printer state changed during upload. Confirmation is invalid.')
                self.update(job,state='STARTING',destination=filename,upload=receipt,start_requested=time.time())
                self.store.event('start_requested',ident,{'request_id':key,'mode':self.printer.mode})
                try:
                    await self.printer.start(filename,job['mapping'])
                    for _ in range(10):
                        observed=await self.printer.status()
                        if observed['filename']==filename and observed['state'] in BUSY:
                            return self.update(job,state='PRINTING' if observed['state']=='printing' else 'PAUSED',observed_filename=filename,observed_at=time.time())
                        await asyncio.sleep(.5)
                except Exception:
                    pass
                return self.update(job,state='START_UNKNOWN',error='Start outcome is ambiguous. Inspect the printer; automatic retry is blocked.')
            except Fault:
                if job['state']=='UPLOADING': self.update(job,state='INTERRUPTED',error='Upload failed. No start sent.')
                raise
            except Exception:
                self.update(job,state='START_UNKNOWN' if job['state']=='STARTING' else 'INTERRUPTED',error='Operation interrupted. Inspect the printer before retrying.')
                raise Fault('operation_interrupted','Operation interrupted. Automatic retry is blocked.',503)
            finally:
                with self.store.db() as db: db.execute('DELETE FROM operations WHERE printer=? AND owner=?',('ad5x',ident))
    async def reconcile(self,ident):
        job=self.store.get('job',ident)
        if job['state'] not in ['PRINTING','PAUSED','START_UNKNOWN']: return job
        status=await self.printer.status()
        if status['filename']==job.get('destination'):
            state={'printing':'PRINTING','paused':'PAUSED','complete':'COMPLETED','cancelled':'CANCELLED','error':'ERROR'}.get(status['state'])
            if state: return self.update(job,state=state,observed_filename=status['filename'],observed_at=time.time())
        return job
