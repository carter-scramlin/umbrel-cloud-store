#!/usr/bin/env python3
"""Resolve explicit Orca preset names into a private, versioned AD5X profile snapshot.
Usage: python export_profiles.py CONFIG_DIR --machine NAME --process NAME --filament NAME --out snapshot.json
No original configuration is modified. Inspect the export before marking it verified.
"""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('config',type=Path)
parser.add_argument('--machine',required=True)
parser.add_argument('--process',required=True)
parser.add_argument('--filament',required=True,action='append')
parser.add_argument('--catalog',type=Path,help='Matching plain JSON profile catalog, when the installed system cache is binary OPC')
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
BLOCKED={'host_type','print_host','print_host_webui','print_host_webui_port','printhost_apikey','printhost_user','printhost_password','printer_agent','printer_agent_config'}
index={}
if args.catalog:
    for file in sorted(args.catalog.rglob('*.json')):
        try:
            data=json.loads(file.read_text())
            if data.get('name'):index[data['name']]=data
        except (ValueError,OSError):pass
for source in ['system','user']:
    for file in sorted((args.config/source).rglob('*.json')):
        try:
            data=json.loads(file.read_text())
            if data.get('name'):index[data['name']]=data
        except (ValueError,OSError):pass

def resolve(name,trail=()):
    if name in trail:raise ValueError('Profile inheritance cycle: '+name)
    if name not in index:raise ValueError('Missing profile dependency: '+name)
    child=index[name]
    parent=resolve(child['inherits'],(*trail,name)) if child.get('inherits') else {}
    return {**parent,**{k:v for k,v in child.items() if k not in BLOCKED and k!='inherits'}}

machine=resolve(args.machine)
if 'AD5X' not in str(machine.get('printer_model',''))+' '+args.machine:raise ValueError('Target is not an AD5X')
nozzle=machine['nozzle_diameter'];nozzle=float(nozzle[0] if isinstance(nozzle,list) else nozzle)
result={'name':args.machine+' / '+args.process,'printer_model':'AD5X','nozzle':nozzle,'verified':False,'source':'Explicit resolved export from local Orca configuration','printer':machine,'process':resolve(args.process),'filaments':[resolve(f) for f in args.filament]}
result['version']=hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()
args.out.parent.mkdir(parents=True,exist_ok=True)
with args.out.open('x') as file:json.dump(result,file,indent=2)
args.out.chmod(0o600)
print('Exported private snapshot. Review settings, then set verified=true only for a proven profile.')
