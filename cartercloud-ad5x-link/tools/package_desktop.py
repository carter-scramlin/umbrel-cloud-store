#!/usr/bin/env python3
"""Build the versioned Orca/companion bundle and SHA-256 checksum."""
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
out=root/'dist';out.mkdir(exist_ok=True)
path=out/'ad5x-link-desktop-0.1.0-dev.1.zip'
with ZipFile(path,'w',ZIP_DEFLATED) as z:
    for f in sorted((root/'integrations/orca-plugin').glob('*')):
        if f.is_file():z.write(f,f.name)
(out/'SHA256SUMS').write_text(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n')
print(path.name)
