import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT=Path(__file__).parents[1]


def test_plugin_registers_actual_script_capability(monkeypatch,tmp_path):
    registered=[];permissions=[]
    class Script:
        def get_config(self):return '{}'
    fake=types.SimpleNamespace(script=types.SimpleNamespace(ScriptPluginCapabilityBase=Script),base=object,plugin=lambda c:c,register_capability=registered.append,request_permissions=lambda **kw:permissions.append(kw),ExecutionResult=types.SimpleNamespace(skipped=lambda m:('skipped',m)))
    monkeypatch.setitem(sys.modules,'orca',fake)
    path=ROOT/'integrations/orca-plugin/ad5x_link.py'
    spec=importlib.util.spec_from_file_location('ad5x_orca_test',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.AD5XLink().register_capabilities()
    assert registered==[module.SendProject] and permissions==[{'threading':True}]
    result=module.SendProject().execute()
    assert result[0]=='skipped'
    # The script has no slicing hook, G-code commands, or physical-start endpoint.
    source=path.read_text()
    assert '/start' not in source and 'SlicingPipelineCapability' not in source


def test_companion_upload_uses_shared_job_and_never_start(monkeypatch,tmp_path):
    path=ROOT/'integrations/orca-plugin/companion.py'
    spec=importlib.util.spec_from_file_location('ad5x_companion_test',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    calls=[]
    def call(server,path,*args,**kwargs):
        calls.append(path)
        if path=='/projects':return {'id':'project','kind':'gcode','plates':[{'id':1}]}
        return {'id':'job'}
    monkeypatch.setattr(module,'request',call)
    artifact=tmp_path/'export.gcode';artifact.write_text('G1 X10 Y10')
    result=module.upload('https://household.example','scoped-token',artifact)
    assert calls==['/projects','/jobs'] and result['url']=='https://household.example/?job=job'
