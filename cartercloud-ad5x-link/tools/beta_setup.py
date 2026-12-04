#!/usr/bin/env python3
"""Create local beta credentials without overwriting an existing deployment."""
import argparse
import ipaddress
import os
import secrets
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--bind',default='127.0.0.1',help='Loopback or a private LAN IP on this host')
a=p.parse_args()
address=ipaddress.ip_address(a.bind)
if address.version!=4 or not (address.is_private or address.is_loopback) or address.is_unspecified:
    p.error('Choose an explicit private IPv4 address on this host, or 127.0.0.1.')
root=Path(__file__).resolve().parents[1]
path=root/'.beta.env'
try:
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
except FileExistsError:
    p.exit(message='Existing .beta.env preserved. Use it to retain access to this deployment.\n')
with os.fdopen(fd,'w') as f:
    f.write('AD5X_BIND_ADDRESS='+str(address)+'\n')
    f.write('AD5X_BOOTSTRAP_SECRET='+secrets.token_urlsafe(32)+'\n')
    f.write('AD5X_WORKER_SECRET='+secrets.token_urlsafe(32)+'\n')
print('Created private .beta.env. Open it locally for your setup password; keep it out of Git and support reports.')
print('Start: docker compose --env-file .beta.env -f deploy/beta.yml up -d --pull always')
print('Open: http://'+str(address)+':8393')
