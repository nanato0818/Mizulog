"""Update only existing Lambda code and static assets; no IAM/authentication changes."""
import boto3,json,pathlib,time,mimetypes,sys
root=pathlib.Path(__file__).resolve().parents[1]
s=boto3.Session(region_name='ap-northeast-1')
assert s.client('sts').get_caller_identity()['Account']=='511100781044'
cf=s.client('cloudformation');stack='waterlevel'
current=cf.get_template(StackName=stack,TemplateStage='Original')['TemplateBody']
if isinstance(current,str):current=json.loads(current)
backup=root/'deploy'/'restarts-before.json'
if not backup.exists():backup.write_text(json.dumps(current,ensure_ascii=False,indent=2))
code=(root/'deploy'/'handler-console.py').read_text()
compile(code,'handler-console.py','exec')
current['Resources']['Function']['Properties']['Code']['ZipFile']=code
body=json.dumps(current)
assert len(body.encode())<=51200
name='console-restarts-'+str(int(time.time()))
cf.create_change_set(StackName=stack,ChangeSetName=name,ChangeSetType='UPDATE',TemplateBody=body,Capabilities=['CAPABILITY_IAM'],Description='Signal status and persistent boot journal; existing permissions and routes unchanged.')
cf.get_waiter('change_set_create_complete').wait(StackName=stack,ChangeSetName=name,WaiterConfig={'Delay':3,'MaxAttempts':80})
review=cf.describe_change_set(StackName=stack,ChangeSetName=name)
changes=[(x['ResourceChange']['Action'],x['ResourceChange']['LogicalResourceId']) for x in review.get('Changes',[])]
assert ('Modify','Function') in changes and all(action=='Modify' and name in ('Function','Integration') for action,name in changes),changes
assert all(x['ResourceChange'].get('Replacement') != 'True' for x in review.get('Changes',[])),review
print('REVIEW',changes,flush=True)
cf.execute_change_set(StackName=stack,ChangeSetName=name)
cf.get_waiter('stack_update_complete').wait(StackName=stack,WaiterConfig={'Delay':5,'MaxAttempts':100})
out={x['OutputKey']:x['OutputValue'] for x in cf.describe_stacks(StackName='mizulog-console-web')['Stacks'][0]['Outputs']}
assert out['Bucket']=='mizulog-console-web-bucket-mootumovm68x'
s3=s.client('s3');saved=root/'deploy'/'assets-before';saved.mkdir(exist_ok=True)
for p in (root/'dist').rglob('*'):
 if not p.is_file():continue
 key=str(p.relative_to(root/'dist'))
 old=saved/key;old.parent.mkdir(parents=True,exist_ok=True)
 try:
  if not old.exists():s3.download_file(out['Bucket'],key,str(old))
 except Exception as error:
  if getattr(error,'response',{}).get('Error',{}).get('Code') not in ('404','NoSuchKey'):raise
 s3.upload_file(str(p),out['Bucket'],key,ExtraArgs={'ContentType':mimetypes.guess_type(p.name)[0] or 'application/octet-stream','CacheControl':'no-cache'})
result={'changeSet':name,'status':'UPDATE_COMPLETE','resources':changes,'url':out['Url'],'firmwareWritten':False}
(root/'deploy'/'restarts-result.json').write_text(json.dumps(result))
print('RESTARTS_DEPLOYED',json.dumps(result),flush=True)
