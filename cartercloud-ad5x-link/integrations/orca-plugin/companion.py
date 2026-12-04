#!/usr/bin/env python3
"""Explicit exported-artifact uploader. Never starts a physical print.
python companion.py --server URL pair
python companion.py --server URL upload exported.gcode [--profile PROFILE_ID]
"""
import argparse
import json
import os
import time
import uuid
import webbrowser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None


def request(server,path,token=None,data=None,content_type='application/json',method=None):
    headers={'Content-Type':content_type,'X-AD5X-Client':'companion/1'}
    if token:headers['Authorization']='Bearer '+token
    raw=json.dumps(data).encode() if isinstance(data,dict) else data
    req=Request(server+ '/api/v1'+path,data=raw,headers=headers,method=method)
    try:
        with build_opener(NoRedirect).open(req,timeout=120) as response:return json.load(response)
    except HTTPError as exc:
        try: message=json.load(exc).get('error',{}).get('message','Request refused')
        except ValueError: message='Request refused; check the configured URL and app-proxy access.'
        raise RuntimeError(message) from None


def upload(server,token,file,profile=None):
    content=file.read_bytes()
    if len(content)>100*1024*1024:raise ValueError('File exceeds 100 MiB')
    boundary=uuid.uuid4().hex
    # Generated safe multipart filename, original bytes retained. No shell or hooks.
    name='export'+''.join(file.suffixes)[-30:]
    data=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+content+f'\r\n--{boundary}--\r\n'.encode()
    p=request(server,'/projects',token,data,'multipart/form-data; boundary='+boundary)
    if p['kind'] in ['gcode','sliced_3mf']:
        if len(p['plates'])!=1:return {'project':p,'url':server+'/?project='+p['id']}
        job=request(server,'/jobs',token,{'project_id':p['id'],'plate':p['plates'][0]['id'],'profile_id':profile})
        return {'project':p,'job':job,'url':server+'/?job='+job['id']}
    return {'project':p,'url':server+'/?project='+p['id']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server',required=True)
    parser.add_argument('--config',type=Path,default=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'ad5x-link'/'device.json')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('pair')
    p=sub.add_parser('upload');p.add_argument('file',type=Path);p.add_argument('--profile');p.add_argument('--open',action='store_true')
    args=parser.parse_args();server=args.server.rstrip('/')
    parsed=urlsplit(server)
    if parsed.scheme not in ['http','https'] or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ['','/']:parser.error('Server must be a single configured HTTP(S) origin')
    if args.command=='pair':
        pair=request(server,'/pairing',data={'name':'Orca companion'})
        print('Approve code '+pair['code']+' in AD5X Link → Printer → Connected devices. Expires in five minutes.')
        while True:
            result=request(server,'/pairing/'+pair['id']+'/claim',data={'poll_secret':pair['poll_secret']})
            if not result.get('pending'):break
            time.sleep(2)
        if result.get('api_version')!=1:raise RuntimeError('Incompatible server API')
        args.config.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        args.config.write_text(json.dumps({'server':server,'token':result['token']}));args.config.chmod(0o600)
        print('Paired with monitor/import scope. Revoke this device from the server to remove access.')
    else:
        config=json.loads(args.config.read_text())
        if config['server']!=server:raise RuntimeError('Pair this server separately; tokens cannot be reused for another destination')
        result=upload(server,config['token'],args.file,args.profile)
        print('Stored on server. Review at '+result['url'])
        if args.open:webbrowser.open(result['url'])

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError) as exc:raise SystemExit(str(exc))
