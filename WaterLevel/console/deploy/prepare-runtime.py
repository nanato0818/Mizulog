"""Prepare a reviewed runtime-settings CloudFormation update. Never executes it.
Reads the current stack; preserves existing IAM, auth, APNs and calibration settings.
Run in CloudShell only when deployment is requested, with this directory and source files.
"""
import ast,base64,copy,json,pathlib,zlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
def function(source,name,last=False):
 nodes=[n for n in ast.parse(source).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
 node=nodes[-1] if last else nodes[0]
 return node, '\n'.join(source.splitlines()[node.lineno-1:node.end_lineno])
def replace_function(source,name,replacement,last=False):
 node,_=function(source,name,last);lines=source.splitlines(keepends=True)
 return ''.join(lines[:node.lineno-1])+replacement+'\n'+''.join(lines[node.end_lineno:])
def pack(source):
 compile(source,'index.py','exec')
 return "import zlib,base64\nexec(zlib.decompress(base64.b64decode("+repr(base64.b64encode(zlib.compress(source.encode(),9)).decode())+")))\n"
def patch_template(template,source,notifications):
 t=copy.deepcopy(template);r=t['Resources'];props=r['Function']['Properties'];live=props['Code']['ZipFile']
 # The current source must expose its handlers; don't silently overwrite an unknown release.
 if 'def runtime_request(' in live:raise ValueError('Runtime settings already exist; compare revisions manually')
 _,validator=function(source,'validate_telemetry');live=replace_function(live,'validate_telemetry',validator)
 # Patch only routing, preserving any newer unrelated handler changes.
 assert "        if path == '/device/calibration':" in live
 live=live.replace("path != '/device/calibration' and", "path != '/device/calibration' and path != '/device/runtime' and",1)
 live=live.replace("        if path == '/device/calibration':", "        if path == '/device/runtime':\n            return runtime_request(event, now, method, device=True)\n        if path == '/device/calibration':",1)
 live=live.replace("        if path == '/console/calibration':", "        if path == '/console/runtime':\n            return runtime_request(event, now, method)\n        if path == '/console/calibration':",1)
 assert "now - int(item['measuredAt']) > 1800" in live
 live=live.replace("now - int(item['measuredAt']) > 1800", "now - int(item['measuredAt']) > runtime_stale_seconds(tank)",1)
 names=['runtime_row','runtime_current','runtime_matches','runtime_request','runtime_stale_seconds']
 live+='\nRUNTIME_CHILDREN = (\'water-01\', \'water-02\')\n'+'\n\n'.join(function(source,n)[1] for n in names)+'\n'
 props['Code']['ZipFile']=pack(live)
 loader="import sys,types,zlib,base64\n_push=types.ModuleType('notifications')\nsys.modules['notifications']=_push\nexec(zlib.decompress(base64.b64decode("+repr(base64.b64encode(zlib.compress(notifications.encode(),9)).decode())+")),_push.__dict__)\n"
 r['NotificationWorker']['Properties']['Code']['ZipFile']=loader+'def handler(event,context): return _push.dispatcher(event,context)\n'
 for name,route,source_name in [('RuntimeAdminGet','GET /console/runtime','CalibrationAdmin'),('RuntimeAdminSave','POST /console/runtime','CalibrationAdmin'),('RuntimeDeviceGet','GET /device/runtime','CalibrationGet')]:
  r[name]=copy.deepcopy(r[source_name]);r[name]['Properties']['RouteKey']=route
  r['Stage']['Properties'].setdefault('RouteSettings',{})[route]={'ThrottlingBurstLimit':5,'ThrottlingRateLimit':1}
 dependencies=r['Stage'].get('DependsOn',[])
 if isinstance(dependencies,str): dependencies=[dependencies]
 r['Stage']['DependsOn']=list(dict.fromkeys(dependencies+['RuntimeAdminGet','RuntimeAdminSave','RuntimeDeviceGet']))
 assert r['RuntimeAdminGet']['Properties']['AuthorizationType']=='JWT'
 assert r['RuntimeAdminSave']['Properties']['AuthorizationType']=='JWT'
 assert r['RuntimeDeviceGet']['Properties']['AuthorizationType']=='NONE' # bearer checked by Lambda
 assert len(json.dumps(t).encode())<=51200
 return t
if __name__=='__main__':
 import boto3
 s=boto3.Session(region_name='ap-northeast-1');assert s.client('sts').get_caller_identity()['Account']=='511100781044'
 cf=s.client('cloudformation');t=cf.get_template(StackName='waterlevel',TemplateStage='Original')['TemplateBody'];t=json.loads(t) if isinstance(t,str) else t
 output=ROOT/'deploy/runtime-prepared';output.mkdir(exist_ok=True)
 (output/'before.json').write_text(json.dumps(t,indent=2))
 result=patch_template(t,(ROOT/'deploy/handler-console.py').read_text(),(ROOT/'deploy/notifications.py').read_text())
 (output/'template.json').write_text(json.dumps(result))
 print('PREPARED_ONLY: runtime-prepared/template.json; no AWS changes, no device settings written.')
