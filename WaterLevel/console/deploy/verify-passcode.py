"""Verify deployed auth and persistence without changing the three real tanks."""
import base64, boto3, getpass, hashlib, hmac, importlib.util, io, json, os, pathlib, tempfile, time, urllib.request, urllib.error, uuid, zipfile
s=boto3.Session(region_name='ap-northeast-1')
assert s.client('sts').get_caller_identity()['Account']=='511100781044'
cf=s.client('cloudformation');lam=s.client('lambda')
name=cf.describe_stack_resource(StackName='waterlevel',LogicalResourceId='Function')['StackResourceDetail']['PhysicalResourceId']
f=lam.get_function(FunctionName=name)
env=f['Configuration']['Environment']['Variables']
code=getpass.getpass('Calibration passcode: ')
assert hmac.compare_digest(hashlib.sha256(code.encode()).hexdigest(),env['CALIBRATION_PASSCODE_SHA256']), 'Passcode mismatch'
api='https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com'
def request(path,passcode=None,body=None):
 headers={'content-type':'application/json'}
 if passcode is not None:headers['x-calibration-passcode']=passcode
 req=urllib.request.Request(api+path,headers=headers,data=json.dumps(body).encode() if body is not None else None)
 try:
  with urllib.request.urlopen(req,timeout=20) as r:return r.status,json.load(r)
 except urllib.error.HTTPError as e:return e.code,json.load(e)
checks={}
for label,pin in [('missing',None),('wrong','xxxx'),('valid',code)]:
 status,data=request('/app/calibration',pin);assert status==(200 if label=='valid' else 401),(label,status)
 checks['public_get_'+label]=status
 if label=='valid':before_public=data['tanks']
status,_=request('/app/calibration',code,{'tankId':'verification-only','points':[]})
assert status==400,status;checks['public_invalid_save_rejected']=status
status,_=request('/console/overview',code);assert status==401,status;checks['diagnostics_remain_private']=status
# Import exactly the code deployed in Lambda. Only its table adapter differs:
# C#tank-* keys are remapped to a unique V# namespace inaccessible to devices.
raw=urllib.request.urlopen(f['Code']['Location'],timeout=30).read()
with zipfile.ZipFile(io.BytesIO(raw)) as z:source=z.read('index.py')
local=(pathlib.Path(__file__).parent/'handler-console.py').read_bytes()
assert source==local,'Deployed source differs from package'
os.environ.update(env)
module={};exec(compile(source,'deployed-index.py','exec'),module)
table=s.resource('dynamodb').Table(env['TABLE_NAME'])
before=[table.get_item(Key={'pk':'C#'+tank,'sk':'DESIRED'},ConsistentRead=True).get('Item') for tank in module['TANKS']]
prefix='V#PASSCODE_VERIFY#'+uuid.uuid4().hex
keys=[]
class IsolatedTable:
 def key(self,key):
  assert key['pk'].startswith('C#tank-'),key
  return {'pk':prefix+key['pk'],'sk':key['sk']}
 def get_item(self,Key,**kwargs):
  if not Key['pk'].startswith('C#tank-'):return {}
  return table.get_item(Key=self.key(Key),**kwargs)
 def put_item(self,Item,**kwargs):
  item=dict(Item);item.update(self.key(item));keys.append({'pk':item['pk'],'sk':item['sk']})
  return table.put_item(Item=item,**kwargs)
module['_table']=IsolatedTable()
def event(method,body=None):
 return {'rawPath':'/app/calibration','headers':{'x-calibration-passcode':code},'body':json.dumps(body or {}),'requestContext':{'http':{'method':method}}}
try:
 body={'tankId':'tank-1','points':[{'mm':200,'percent':100},{'mm':800,'percent':0}],'expectedRevision':None}
 result=module['handler'](event('POST',body),None);assert result['statusCode']==202,result['statusCode'];checks['isolated_save']=202
 saved=json.loads(result['body'])['calibration']
 rows=json.loads(module['handler'](event('GET'),None)['body'])['tanks']
 assert rows[0]['desired']['revision']==saved['revision']
 assert rows[0]['desired']['points']==body['points'];checks['isolated_readback']=True
 result=module['handler'](event('POST',body),None);assert result['statusCode']==409;checks['stale_revision_rejected']=409
finally:
 for key in keys:table.delete_item(Key=key)
 after=[table.get_item(Key={'pk':'C#'+tank,'sk':'DESIRED'},ConsistentRead=True).get('Item') for tank in module['TANKS']]
 assert before==after,'Production calibration changed during verification'
 checks['production_calibration_unchanged']=True
 checks['test_data_removed']=all('Item' not in table.get_item(Key=key,ConsistentRead=True) for key in keys)
print('PASSCODE_SAVE_VERIFIED',json.dumps(checks),flush=True)
