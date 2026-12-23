"""Apply the reviewed runtime update, preserving existing IAM and configuration.
Does not create desired runtime records or alter device operating values.
"""
import importlib.util,json,pathlib,time,mimetypes,hashlib,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('prepare_runtime',ROOT/'deploy/prepare-runtime.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
import boto3
s=boto3.Session(region_name='ap-northeast-1');assert s.client('sts').get_caller_identity()['Account']=='511100781044'
cf=s.client('cloudformation');stack='waterlevel';original=cf.get_template(StackName=stack,TemplateStage='Original')['TemplateBody'];original=json.loads(original) if isinstance(original,str) else original
out=ROOT/'deploy/runtime-prepared';out.mkdir(exist_ok=True)
(out/'before.json').write_text(json.dumps(original,indent=2))
new=m.patch_template(original,(ROOT/'deploy/handler-console.py').read_text(),(ROOT/'deploy/notifications.py').read_text())
assert new['Resources']['Role']==original['Resources']['Role']
assert new['Resources']['Function']['Properties'].get('Environment')==original['Resources']['Function']['Properties'].get('Environment')
(out/'template.json').write_text(json.dumps(new))
name='runtime-settings-'+str(int(time.time()));(out/'change-set.txt').write_text(name)
cf.create_change_set(StackName=stack,ChangeSetName=name,ChangeSetType='UPDATE',TemplateBody=json.dumps(new),Capabilities=['CAPABILITY_IAM'],Description='Remote child runtime settings; preserve IAM/auth/current device values; interval-aware notification freshness.')
cf.get_waiter('change_set_create_complete').wait(StackName=stack,ChangeSetName=name,WaiterConfig={'Delay':3,'MaxAttempts':70})
review=cf.describe_change_set(StackName=stack,ChangeSetName=name);changes=[x['ResourceChange'] for x in review.get('Changes',[])]
assert all(new['Resources'][n]==original['Resources'][n] for n in ['Role','NotificationSchedule','NotificationPermission'])
allowed={'Function','Integration','Stage','NotificationWorker','RuntimeAdminGet','RuntimeAdminSave','RuntimeDeviceGet','NotificationSchedule','NotificationPermission'}
assert changes and all(x['LogicalResourceId'] in allowed and x['Action'] in ('Add','Modify') and x.get('Replacement')!='True' for x in changes),changes
(out/'changes.json').write_text(json.dumps(changes,indent=2))
print('REVIEWED',[(x['Action'],x['LogicalResourceId']) for x in changes],flush=True)
cf.execute_change_set(StackName=stack,ChangeSetName=name)
print('RUNTIME_UPDATE_STARTED',name,flush=True)
cf.get_waiter('stack_update_complete').wait(StackName=stack,WaiterConfig={'Delay':5,'MaxAttempts':100})
# Confirm no automatic desired settings were created and capture actual device reports.
table=s.resource('dynamodb').Table('waterlevel-Table-1VWZYBX09ZAY')
for id in ['water-01','water-02']:
 desired=table.get_item(Key={'pk':'R#'+id,'sk':'DESIRED'},ConsistentRead=True).get('Item');assert desired is None,'Unexpected desired runtime settings'
outputs={x['OutputKey']:x['OutputValue'] for x in cf.describe_stacks(StackName='mizulog-console-web')['Stacks'][0]['Outputs']}
bucket=outputs['Bucket'];assert bucket=='mizulog-console-web-bucket-mootumovm68x'
s3=s.client('s3');back=out/'web-before';back.mkdir(exist_ok=True);assets=[]
# Publish only changed files, keeping unrelated pages and assets intact.
for p in (ROOT/'dist').rglob('*'):
 if not p.is_file():continue
 key=p.relative_to(ROOT/'dist').as_posix();body=p.read_bytes()
 try:
  previous=s3.get_object(Bucket=bucket,Key=key)['Body'].read()
  if previous==body:continue
  old=back/key;old.parent.mkdir(parents=True,exist_ok=True);old.write_bytes(previous)
 except Exception as e:
  if getattr(e,'response',{}).get('Error',{}).get('Code') not in ('NoSuchKey','404'):raise
 s3.put_object(Bucket=bucket,Key=key,Body=body,ContentType=mimetypes.guess_type(p.name)[0] or 'application/octet-stream',CacheControl='no-cache')
 assets.append({'key':key,'sha256':hashlib.sha256(body).hexdigest()})
web=cf.get_template(StackName='mizulog-console-web',TemplateStage='Original')['TemplateBody'];web=json.loads(web) if isinstance(web,str) else web
res=cf.describe_stack_resources(StackName='mizulog-console-web')['StackResources'];distribution=next(x['PhysicalResourceId'] for x in res if x['ResourceType']=='AWS::CloudFront::Distribution')
inv=s.client('cloudfront').create_invalidation(DistributionId=distribution,InvalidationBatch={'Paths':{'Quantity':1,'Items':['/*']},'CallerReference':name})['Invalidation']['Id']
result={'stackStatus':'UPDATE_COMPLETE','changeSet':name,'changes':[(x['Action'],x['LogicalResourceId']) for x in changes],'deviceSettingsChanged':False,'assets':assets,'distribution':distribution,'invalidation':inv,'url':outputs['Url']}
(out/'result.json').write_text(json.dumps(result,indent=2))
print('RUNTIME_DEPLOYED',json.dumps(result),flush=True)
