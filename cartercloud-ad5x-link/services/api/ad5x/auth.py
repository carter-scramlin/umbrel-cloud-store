import json
import secrets
import time
from fastapi import Request
from .core import Fault, digest, uid


class Auth:
    def __init__(self,store,bootstrap):
        if len(bootstrap)<20: raise RuntimeError('Set AD5X_BOOTSTRAP_SECRET to at least 20 characters')
        self.store,self.bootstrap=store,bootstrap
        self.attempts={}
    def rate(self,request,bucket,limit=12):
        now=time.time(); key=(request.client.host if request.client else 'local',bucket)
        self.attempts={k:v for k,v in self.attempts.items() if v[-1]>now-300}
        values=[t for t in self.attempts.get(key,[]) if t>now-60]
        if len(values)>=limit: raise Fault('rate_limited','Too many attempts. Try again in a minute.',429)
        self.attempts[key]=values+[now]
    def issue(self,name,scopes,lifetime=30*86400):
        raw=secrets.token_urlsafe(36)
        with self.store.db() as db:
            db.execute('INSERT INTO tokens(hash,name,scopes,expires) VALUES(?,?,?,?)',(digest(raw.encode()),name,json.dumps(scopes),time.time()+lifetime))
        return raw
    def session(self,request,scope='monitor'):
        header=request.headers.get('authorization','')
        token=header[7:] if header.startswith('Bearer ') else request.cookies.get('ad5x_session','')
        with self.store.db() as db:
            row=db.execute('SELECT * FROM tokens WHERE hash=?',(digest(token.encode()),)).fetchone()
        if not row or row['revoked'] or row['expires']<time.time(): raise Fault('unauthorized','Sign in or pair this device.',401)
        if scope not in json.loads(row['scopes']) and 'owner' not in json.loads(row['scopes']): raise Fault('forbidden','This device does not have permission for that action.',403)
        return dict(row)
    def login(self,request,secret):
        self.rate(request,'login',6)
        if not secrets.compare_digest(secret,self.bootstrap): raise Fault('unauthorized','The setup secret is incorrect.',401)
        return self.issue('Owner browser',['owner'],86400)
    def pair(self,request,name):
        self.rate(request,'pair',6)
        item={'id':uid(),'code':str(secrets.randbelow(900000)+100000),'poll_hash':None,'name':name[:60],'expires':time.time()+300,'approved':False}
        poll=secrets.token_urlsafe(32);item['poll_hash']=digest(poll.encode())
        self.store.put('pairing',item)
        return {'id':item['id'],'code':item['code'],'poll_secret':poll,'expires_in':300}
