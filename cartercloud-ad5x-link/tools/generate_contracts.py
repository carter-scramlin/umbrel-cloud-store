#!/usr/bin/env python3
"""Generate OpenAPI without networking, using a disposable store and mock adapter."""
import json
import tempfile
from pathlib import Path
from ad5x.main import create_app
from ad5x.printer import MockPrinter
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    app=create_app(temp,MockPrinter(),'contract-generation-disposable-secret')
    (root/'packages/contracts/openapi.json').write_text(json.dumps(app.openapi(),indent=2)+'\n')
