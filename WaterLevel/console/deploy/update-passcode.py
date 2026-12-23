"""Deploy calibration through existing roles and application passcode authentication."""
import boto3,json,pathlib,time,mimetypes
root=pathlib.Path(__file__).resolve().parents[1]
s=boto3.Session(region_name='ap-northeast-1')
assert s.client('sts').get_caller_identity()['Account']=='511100781044'
cf=s.client('cloudformation')
def template(stack):
 t=cf.get_template(StackName=stack,TemplateStage='Original')['TemplateBody'];return json.loads(t) if isinstance(t,str) else t

def apply(stack,t,allowed):
 name='calibration-pin-'+str(int(time.time()))
 body=json.dumps(t,ensure_ascii=False);assert len(body.encode())<=51200,len(body.encode())
 cf.create_change_set(StackName=stack,ChangeSetName=name,ChangeSetType='UPDATE',TemplateBody=body,Capabilities=['CAPABILITY_IAM'],Description='Water tank app passcode editing; admin diagnostics and device credentials unchanged.')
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
t=template('waterlevel');(root/'deploy/calibration-api-before.json').write_text(json.dumps(t))
r=t['Resources'];r['Function']['Properties']['Code']['ZipFile']=(root/'deploy/handler-console.py').read_text()
r['Function']['Properties']['Environment']['Variables']['CALIBRATION_DEVICE_TOKEN_SHA256']=json.loads((root/'deploy/calibration-device-hash.json').read_text())['sha256']
r['Function']['Properties']['Environment']['Variables']['CALIBRATION_PASSCODE_SHA256']=json.loads((root/'deploy/calibration-passcode-hash.json').read_text())['sha256']
for name,route,admin in [('CalibrationAppGet','GET /app/calibration',False),('CalibrationAppSave','POST /app/calibration',False),('CalibrationAdmin','POST /console/calibration',True),('CalibrationGet','GET /device/calibration',False),('CalibrationAck','POST /device/calibration',False)]:
 p={'ApiId':{'Ref':'Api'},'RouteKey':route,'Target':{'Fn::Join':['/',['integrations',{'Ref':'Integration'}]]},'AuthorizationType':'JWT' if admin else 'NONE'}
 if admin:p.update(AuthorizerId={'Ref':'Authorizer'},AuthorizationScopes=['mizulog/read'])
 r[name]={'Type':'AWS::ApiGatewayV2::Route','Properties':p}
stage=r['Stage'];deps=stage.get('DependsOn',[])
if isinstance(deps,str):deps=[deps]
stage['DependsOn']=list(dict.fromkeys(deps+['CalibrationAdmin','CalibrationGet','CalibrationAck','CalibrationAppGet','CalibrationAppSave']))
stage['Properties'].setdefault('RouteSettings',{}).update({route:{'ThrottlingBurstLimit':5,'ThrottlingRateLimit':1} for route in ['POST /console/calibration','GET /device/calibration','POST /device/calibration','GET /app/calibration','POST /app/calibration']})
apiChange=apply('waterlevel',t,{'Function','Integration','Stage','CalibrationAdmin','CalibrationGet','CalibrationAck','CalibrationAppGet','CalibrationAppSave'})
print('CALIBRATION_PASSCODE_DEPLOYED',json.dumps({'api':apiChange,'firmwareWritten':False}),flush=True)
