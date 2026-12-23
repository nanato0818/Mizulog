"""Deploy Mizulog push notifications while retaining existing calibration and data."""
import boto3,json,pathlib,time,mimetypes
root=pathlib.Path(__file__).resolve().parents[1]
s=boto3.Session(region_name='ap-northeast-1')
assert s.client('sts').get_caller_identity()['Account']=='511100781044'
cf=s.client('cloudformation')
def template(stack):
 t=cf.get_template(StackName=stack,TemplateStage='Original')['TemplateBody'];return json.loads(t) if isinstance(t,str) else t

def apply(stack,t,allowed):
 name='notifications-'+str(int(time.time()))
 body=json.dumps(t,ensure_ascii=False);assert len(body.encode())<=51200,len(body.encode())
 cf.create_change_set(StackName=stack,ChangeSetName=name,ChangeSetType='UPDATE',TemplateBody=body,Capabilities=['CAPABILITY_IAM'],Description='Mizulog remote notifications and minute scheduler; existing data retained.')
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

import base64,zlib
config=json.loads((root/'deploy/apns-platforms.json').read_text())
platforms={'APNS_PLATFORM_APPLICATION_ARN':'APNS','APNS_SANDBOX_PLATFORM_APPLICATION_ARN':'APNS_SANDBOX','FCM_PLATFORM_APPLICATION_ARN':'GCM'}
assert config and set(config)<=set(platforms), 'Unexpected APNs environment configuration'
assert 'APNS_PLATFORM_APPLICATION_ARN' in config, 'Production APNs application is required'
for env,arn in config.items():
 platform=platforms[env]
 assert arn.startswith('arn:aws:sns:ap-northeast-1:511100781044:app/'+platform+'/'), 'Wrong SNS platform application'
source=(root/'deploy/notifications.py').read_bytes()
packed=base64.b64encode(zlib.compress(source,9)).decode()
loader="import sys,types,zlib,base64\n_push=types.ModuleType('notifications')\nsys.modules['notifications']=_push\nexec(zlib.decompress(base64.b64decode('"+packed+"')),_push.__dict__)\n"
t=template('waterlevel');(root/'deploy/notifications-api-before.json').write_text(json.dumps(t))
r=t['Resources'];props=r['Function']['Properties']
props['Code']={'ZipFile':loader+(root/'deploy/handler-console.py').read_text()}
props['Environment']['Variables'].update(config)
for name,path in [('NotificationRegister','POST /app/notifications/register'),('NotificationTest','POST /app/notifications/test')]:
 r[name]={'Type':'AWS::ApiGatewayV2::Route','Properties':{'ApiId':{'Ref':'Api'},'RouteKey':path,'AuthorizationType':'NONE','Target':{'Fn::Join':['/',['integrations',{'Ref':'Integration'}]]}}}
 stage=r['Stage'];stage['Properties'].setdefault('RouteSettings',{})[path]={'ThrottlingBurstLimit':5,'ThrottlingRateLimit':1}
deps=r['Stage'].get('DependsOn',[])
if isinstance(deps,str):deps=[deps]
r['Stage']['DependsOn']=list(dict.fromkeys(deps+['NotificationRegister','NotificationTest']))
policies=r['Role']['Properties'].setdefault('Policies',[])
policies[:]=[p for p in policies if p['PolicyName']!='MizulogPush']
policies.append({'PolicyName':'MizulogPush','PolicyDocument':{'Version':'2012-10-17','Statement':[
 # SNS mobile endpoint management does not support resource-level IAM scopes.
 {'Effect':'Allow','Action':['sns:CreatePlatformEndpoint','sns:SetEndpointAttributes'],'Resource':'*','Condition':{'StringEquals':{'aws:RequestedRegion':'ap-northeast-1'}}},
 # SNS direct mobile Publish authorizes against the platform application ARN.
 {'Effect':'Allow','Action':['sns:Publish'],'Resource':list(config.values())},
 {'Effect':'Allow','Action':['logs:CreateLogStream','logs:PutLogEvents'],'Resource':{'Fn::GetAtt':['NotificationLogs','Arn']}}
]}})
r['NotificationLogs']={'Type':'AWS::Logs::LogGroup','Properties':{'LogGroupName':'/aws/lambda/waterlevel-notifications','RetentionInDays':14}}
r['NotificationWorker']={'Type':'AWS::Lambda::Function','DependsOn':'NotificationLogs','Properties':{
 'FunctionName':'waterlevel-notifications','Runtime':'python3.12','Handler':'index.handler','Role':{'Fn::GetAtt':['Role','Arn']},'Timeout':60,'MemorySize':128,
 'Environment':{'Variables':{'TABLE_NAME':{'Ref':'Table'}}},'Code':{'ZipFile':loader+'def handler(event,context): return _push.dispatcher(event,context)\n'}}}
r['NotificationSchedule']={'Type':'AWS::Events::Rule','Properties':{'ScheduleExpression':'rate(1 minute)','State':'ENABLED','Targets':[{'Id':'MizulogPushWorker','Arn':{'Fn::GetAtt':['NotificationWorker','Arn']},'RetryPolicy':{'MaximumEventAgeInSeconds':120,'MaximumRetryAttempts':1}}]}}
r['NotificationPermission']={'Type':'AWS::Lambda::Permission','Properties':{'FunctionName':{'Ref':'NotificationWorker'},'Action':'lambda:InvokeFunction','Principal':'events.amazonaws.com','SourceArn':{'Fn::GetAtt':['NotificationSchedule','Arn']}}}
change=apply('waterlevel',t,{'Function','Integration','Role','Stage','NotificationRegister','NotificationTest','NotificationLogs','NotificationWorker','NotificationSchedule','NotificationPermission'})
print('MIZULOG_NOTIFICATIONS_DEPLOYED',json.dumps({'changeSet':change,'apnsConfigured':True,'schedule':'1 minute','hardwareVerified':False}),flush=True)
