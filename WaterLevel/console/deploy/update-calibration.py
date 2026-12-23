"""Deploy calibration through existing roles and administrator authentication."""
import boto3,json,pathlib,time,mimetypes
root=pathlib.Path(__file__).resolve().parents[1]
s=boto3.Session(region_name='ap-northeast-1')
assert s.client('sts').get_caller_identity()['Account']=='511100781044'
cf=s.client('cloudformation')
def template(stack):
 t=cf.get_template(StackName=stack,TemplateStage='Original')['TemplateBody'];return json.loads(t) if isinstance(t,str) else t

def apply(stack,t,allowed):
 name='calibration-'+str(int(time.time()))
 body=json.dumps(t,ensure_ascii=False);assert len(body.encode())<=51200,len(body.encode())
 cf.create_change_set(StackName=stack,ChangeSetName=name,ChangeSetType='UPDATE',TemplateBody=body,Capabilities=['CAPABILITY_IAM'],Description='Water tank calibration UI, admin save, authenticated device polling; existing IAM unchanged.')
 try:cf.get_waiter('change_set_create_complete').wait(StackName=stack,ChangeSetName=name,WaiterConfig={'Delay':3,'MaxAttempts':80})
 except Exception:
  review=cf.describe_change_set(StackName=stack,ChangeSetName=name)
  if "didn't contain changes" in review.get('StatusReason',''):return None
  raise
 review=cf.describe_change_set(StackName=stack,ChangeSetName=name)
 changes=[(x['ResourceChange']['Action'],x['ResourceChange']['LogicalResourceId']) for x in review.get('Changes',[])]
 assert all(action in ('Modify','Add') and id in allowed for action,id in changes),changes
 assert all(x['ResourceChange'].get('Replacement')!='True' for x in review.get('Changes',[])),review
 print('REVIEW',stack,changes,flush=True)
 cf.execute_change_set(StackName=stack,ChangeSetName=name)
 cf.get_waiter('stack_update_complete').wait(StackName=stack,WaiterConfig={'Delay':5,'MaxAttempts':100})
 return name
web=template('mizulog-console-web');(root/'deploy/calibration-web-before.json').write_text(json.dumps(web))
client=web['Resources']['Client']['Properties']
if 'mizulog://auth/callback' not in client['CallbackURLs']:client['CallbackURLs'].append('mizulog://auth/callback')
webChange=apply('mizulog-console-web',web,{'Client'})
t=template('waterlevel');(root/'deploy/calibration-api-before.json').write_text(json.dumps(t))
r=t['Resources'];r['Function']['Properties']['Code']['ZipFile']=(root/'deploy/handler-console.py').read_text()
r['Function']['Properties']['Environment']['Variables']['CALIBRATION_DEVICE_TOKEN_SHA256']=json.loads((root/'deploy/calibration-device-hash.json').read_text())['sha256']
for name,route,admin in [('CalibrationAdmin','POST /console/calibration',True),('CalibrationGet','GET /device/calibration',False),('CalibrationAck','POST /device/calibration',False)]:
 p={'ApiId':{'Ref':'Api'},'RouteKey':route,'Target':{'Fn::Join':['/',['integrations',{'Ref':'Integration'}]]},'AuthorizationType':'JWT' if admin else 'NONE'}
 if admin:p.update(AuthorizerId={'Ref':'Authorizer'},AuthorizationScopes=['mizulog/read'])
 r[name]={'Type':'AWS::ApiGatewayV2::Route','Properties':p}
stage=r['Stage'];deps=stage.get('DependsOn',[])
if isinstance(deps,str):deps=[deps]
stage['DependsOn']=list(dict.fromkeys(deps+['CalibrationAdmin','CalibrationGet','CalibrationAck']))
stage['Properties'].setdefault('RouteSettings',{}).update({route:{'ThrottlingBurstLimit':5,'ThrottlingRateLimit':1} for route in ['POST /console/calibration','GET /device/calibration','POST /device/calibration']})
apiChange=apply('waterlevel',t,{'Function','Integration','Stage','CalibrationAdmin','CalibrationGet','CalibrationAck'})
out={x['OutputKey']:x['OutputValue'] for x in cf.describe_stacks(StackName='mizulog-console-web')['Stacks'][0]['Outputs']}
assert out['Bucket']=='mizulog-console-web-bucket-mootumovm68x'
s3=s.client('s3');backup=root/'deploy/calibration-assets-before'
for p in (root/'dist').rglob('*'):
 if not p.is_file():continue
 key=str(p.relative_to(root/'dist'));old=backup/key;old.parent.mkdir(parents=True,exist_ok=True)
 try:
  if not old.exists():s3.download_file(out['Bucket'],key,str(old))
 except Exception as e:
  if getattr(e,'response',{}).get('Error',{}).get('Code') not in ('404','NoSuchKey'):raise
 s3.upload_file(str(p),out['Bucket'],key,ExtraArgs={'ContentType':mimetypes.guess_type(p.name)[0] or 'application/octet-stream','CacheControl':'no-cache'})
print('CALIBRATION_DEPLOYED',json.dumps({'api':apiChange,'web':webChange,'url':out['Url'],'firmwareWritten':False}),flush=True)
