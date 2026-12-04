# /// script
# [tool.orcaslicer.plugin]
# name = "AD5X Link"
# description = "Explicitly send a copy of the current project to your household AD5X Link server. Never starts a printer."
# author = "Carter Cloud"
# version = "0.1.0"
# ///
"""Source-qualified against OrcaSlicer v2.5.3 (40c05129f566f3aef354ef4f9a6b3761fc678365).
Install through Orca's Plugins dialog. Configure server and scoped token in Config.
The standalone companion is the stable fallback for explicitly exported sliced plates.
"""
import json
import threading
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
import orca


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


class SendProject(orca.script.ScriptPluginCapabilityBase):
    def get_name(self):return 'Send project to AD5X Link'
    def get_default_config(self):return {'server':'','token':''}
    def execute(self):
        config=json.loads(self.get_config())
        server=config.get('server','').rstrip('/');token=config.get('token','')
        url=urlsplit(server)
        if url.scheme not in ['http','https'] or not url.hostname or url.username or url.password or url.query or url.fragment or url.path not in ['','/']:
            return orca.ExecutionResult.skipped('Set one HTTP(S) server origin and a paired monitor/import token in Config.')
        if not token:return orca.ExecutionResult.skipped('Pair with the companion and copy its scoped token into plugin Config.')
        version=orca.host.app_info().get('version','')
        if not version.startswith('2.5.3'):
            return orca.ExecutionResult.skipped('This preview is source-qualified for 2.5.3 only. Use the companion for this Orca release.')
        path=Path(orca.host.plugin.storage())/('project-'+uuid.uuid4().hex+'.3mf')
        try: orca.host.plater().export_3mf_copy(str(path))
        except RuntimeError:
            return orca.ExecutionResult.skipped('Save or export the project and use the companion uploader.')
        # Capture the host project on the UI thread; networking is done in a worker.
        def transfer():
            try:
                content=path.read_bytes()
                if len(content)>100*1024*1024:raise ValueError('Project exceeds 100 MiB')
                boundary=uuid.uuid4().hex
                data=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="orca-project.3mf"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+content+f'\r\n--{boundary}--\r\n'.encode()
                req=Request(server+'/api/v1/projects',data=data,headers={'Authorization':'Bearer '+token,'Content-Type':'multipart/form-data; boundary='+boundary})
                with build_opener(NoRedirect).open(req,timeout=120) as response:project=json.load(response)
                orca.host.ui.message('Project stored as '+project['id']+'. Open '+server+'/?project='+project['id']+' to select a profile, slice and confirm mapping. No printer action was requested.','AD5X Link')
            except Exception:
                orca.host.ui.message('Upload failed. Check server access, pairing and the 100 MiB limit. No printer action was requested.','AD5X Link',icon='error')
            finally:
                path.unlink(missing_ok=True)
        threading.Thread(target=transfer,daemon=True).start()
        return orca.ExecutionResult.success('Uploading a project copy in the background. No physical print is started.')


@orca.plugin
class AD5XLink(orca.base):
    def register_capabilities(self):
        # No process execution, printer connection or broad filesystem grant.
        # Orca prompts for the exact configured HTTP destination at first use.
        orca.request_permissions(threading=True)
        orca.register_capability(SendProject)
