"""Private, single-flight headless Orca worker. No printer credentials or API routes."""
import asyncio
import hmac
import json
import os
import re
import signal
import tempfile
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse

app=FastAPI(title='AD5X Link private slicer',docs_url=None,openapi_url=None)
lock=asyncio.Lock()
running={}
ROOT=Path(os.environ.get('AD5X_BLOBS','/inputs'))
ENGINE=os.environ.get('AD5X_ENGINE','/opt/orcaslicer/orca-slicer')
VERSION='trident-0.9.0@64c17bd5161ed425a6f3c07fb0beb83913131ca4d8efa8efc3f899a050dec764'


def authorize(request):
    secret=os.environ.get('AD5X_WORKER_SECRET','')
    return len(secret)>=20 and hmac.compare_digest(request.headers.get('authorization',''),'Bearer '+secret)


def unsafe(value):
    if isinstance(value,dict):
        return any((k.startswith('post_process') or k in ['printer_agent','printer_agent_config']) and bool(v) or unsafe(v) for k,v in value.items())
    if isinstance(value,list): return any(unsafe(x) for x in value)
    return False


async def terminate(process):
    if process.returncode is None:
        os.killpg(process.pid,signal.SIGTERM)
        try: await asyncio.wait_for(process.wait(),5)
        except TimeoutError:
            os.killpg(process.pid,signal.SIGKILL);await process.wait()


@app.get('/health')
async def health(): return {'ok':Path(ENGINE).is_file(),'busy':lock.locked(),'engine':VERSION}


@app.post('/cancel/{ident}')
async def cancel(ident:str,request:Request):
    if not authorize(request): return JSONResponse({'error':'unauthorized'},401)
    process=running.get(ident)
    if process: await terminate(process)
    return {'cancelled':bool(process)}


@app.post('/slice')
async def slice_model(request:Request):
    if not authorize(request): return JSONResponse({'error':'unauthorized'},401)
    if lock.locked(): return JSONResponse({'error':'slicer_busy'},409)
    body=await request.json()
    ident=body.get('job_id','');project=body.get('project',{});profile=body.get('profile',{});settings=body.get('settings',{})
    if not re.fullmatch('[a-f0-9]{32}',ident) or not re.fullmatch('[a-f0-9]{64}',project.get('hash','')): return JSONResponse({'error':'invalid_id'},422)
    if unsafe(profile): return JSONResponse({'error':'executable_profile'},422)
    async with lock:
        process=None
        try:
            with tempfile.TemporaryDirectory(prefix='ad5x-slice-') as temp:
                work=Path(temp);output=work/'out';output.mkdir();datadir=work/'orca';datadir.mkdir()
                model=work/('model.3mf' if project['kind']=='project_3mf' else 'model.stl')
                source_hash=project.get('prepared_hash',project['hash'])
                if not re.fullmatch('[a-f0-9]{64}',source_hash): return JSONResponse({'error':'invalid_hash'},422)
                data=(ROOT/source_hash).read_bytes()
                # Embedded project JSON may include post-processing commands; never execute it.
                if project['kind']=='project_3mf':
                    from zipfile import ZipFile
                    import io
                    with ZipFile(io.BytesIO(data)) as archive:
                        if 'Metadata/project_settings.config' in archive.namelist():
                            if unsafe(json.loads(archive.read('Metadata/project_settings.config'))): return JSONResponse({'error':'executable_project'},422)
                model.write_bytes(data)
                paths=[]
                for name,config in [('printer',profile['printer']),('process',profile['process']),*[(f'filament{i}',f) for i,f in enumerate(profile['filaments'])]]:
                    target=work/(name+'.json');target.write_text(json.dumps(config));paths.append(target)
                # Only explicitly supported, bounded UI settings become CLI arguments.
                layer={'draft':.28,'standard':.2,'fine':.12}[settings['quality']]
                density={'light':10,'standard':15,'strong':30}[settings['strength']]
                cmd=[ENGINE,'--logfile',str(work/'engine.log'),'--slice',str(settings['plate']),'--datadir',str(datadir),'--outputdir',str(output),'--load-settings',str(paths[0])+';'+str(paths[1]),'--load-filaments',';'.join(str(p) for p in paths[2:]),'--arrange=1','--ensure-on-bed=1',f'--layer-height={layer}',f'--sparse-infill-density={density}%',f'--enable-support={int(settings["supports"])}',f'--scale={settings["scale"]}',f'--rotate={settings["rotation"]}',f'--repetitions={settings["copies"]}',str(model)]
                if len(profile['filaments'])>1:
                    cmd[-1:-1]=['--filament-map='+','.join('1' for _ in profile['filaments']),'--filament-map-mode=Manual','--allow-multicolor-oneplate=1']
                if project.get('object_tools'):
                    cmd[-1:-1]=['--load-filament-ids',str(project['object_tools']['model']+1)]
                process=await asyncio.create_subprocess_exec(*cmd,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,start_new_session=True,cwd=work,env={**os.environ,'HOME':str(work),'TMPDIR':str(work)})
                running[ident]=process
                log=bytearray()
                async def drain():
                    while chunk:=await process.stdout.read(4096):
                        log.extend(chunk)
                        if len(log)>65536: del log[:-65536]
                reader=asyncio.create_task(drain())
                try: await asyncio.wait_for(process.wait(),600)
                except TimeoutError:
                    await terminate(process);return JSONResponse({'error':'slice_timeout'},408)
                finally: await reader
                if process.returncode: return JSONResponse({'error':'slice_failed','exit_code':process.returncode},422)
                outputs=list(output.glob('*.gcode'))
                selected=next((p for p in outputs if p.stem.endswith('_'+str(settings['plate']))),None)
                if selected is None and len(outputs)==1: selected=outputs[0]
                if selected is None or selected.stat().st_size>100*1024*1024: return JSONResponse({'error':'artifact_unavailable'},422)
                return Response(selected.read_bytes(),media_type='application/octet-stream',headers={'X-Engine-Version':VERSION})
        finally:
            if process: await terminate(process)
            running.pop(ident,None)
