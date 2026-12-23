"""Run only after reviewing web change set. Updates authorized app resources."""
import boto3,json,pathlib,time,sys
root=pathlib.Path(__file__).resolve().parents[1]
s=boto3.Session(region_name='ap-northeast-1');cf=s.client('cloudformation')
assert s.client('sts').get_caller_identity()['Account']=='511100781044'
state=json.loads((root/'deploy/state.json').read_text());stack='mizulog-console-web'
if sys.argv[1:]==['web']:
    cf.execute_change_set(StackName=stack,ChangeSetName=state['webChangeSet'])
    print('WEB_EXECUTING');sys.exit()
web=cf.describe_stacks(StackName=stack)['Stacks'][0]
assert web['StackStatus'] in ('CREATE_COMPLETE','UPDATE_COMPLETE'),web['StackStatus']
out={x['OutputKey']:x['OutputValue'] for x in web['Outputs']}
config={'apiUrl':'https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com','authDomain':out['AuthDomain'],'clientId':out['ClientId'],'region':'ap-northeast-1','scope':'openid mizulog/read'}
(root/'dist/config.json').write_text(json.dumps(config))
s3=s.client('s3')
import mimetypes
for p in (root/'dist').rglob('*'):
    if p.is_file():s3.upload_file(str(p),out['Bucket'],str(p.relative_to(root/'dist')),ExtraArgs={'ContentType':mimetypes.guess_type(p.name)[0] or 'application/octet-stream','CacheControl':'no-cache'})
if sys.argv[1:]==['assets']:
    print(json.dumps(out));sys.exit()
current=cf.get_template(StackName='waterlevel',TemplateStage='Original')['TemplateBody']
if isinstance(current,str):current=json.loads(current)
(root/'deploy/waterlevel-before.json').write_text(json.dumps(current,indent=2))
r=current['Resources'];r['Function']['Properties']['Code']['ZipFile']=(root/'deploy/handler-console.py').read_text()
r['Function']['Properties']['Environment']['Variables']['CONSOLE_CLIENT_ID']=out['ClientId']
r['Api']['Properties']['CorsConfiguration']={'AllowOrigins':[out['Url'],'http://127.0.0.1:5178'],'AllowMethods':['GET','POST','OPTIONS'],'AllowHeaders':['authorization','content-type'],'MaxAge':600}
r['Authorizer']={'Type':'AWS::ApiGatewayV2::Authorizer','Properties':{'ApiId':{'Ref':'Api'},'AuthorizerType':'JWT','IdentitySource':['$request.header.Authorization'],'Name':'MizulogAdmin','JwtConfiguration':{'Audience':[out['ClientId']],'Issuer':'https://cognito-idp.ap-northeast-1.amazonaws.com/'+out['UserPoolId']}}}
for name,route,secure in [('Telemetry','POST /telemetry',False),('Console','GET /console/{proxy+}',True)]:
    p={'ApiId':{'Ref':'Api'},'RouteKey':route,'Target':{'Fn::Join':['/',['integrations',{'Ref':'Integration'}]]},'AuthorizationType':'JWT' if secure else 'NONE'}
    if secure:p.update(AuthorizerId={'Ref':'Authorizer'},AuthorizationScopes=['mizulog/read'])
    r[name]={'Type':'AWS::ApiGatewayV2::Route','Properties':p}
# Route-specific throttle limits diagnostic writes; existing measurement routes preserved.
r['Stage']['DependsOn']=['Telemetry','Console']
stage=r['Stage']['Properties'];stage.setdefault('RouteSettings',{})['POST /telemetry']={'ThrottlingBurstLimit':5,'ThrottlingRateLimit':1}
cs='console-api-'+str(int(time.time()))
cf.create_change_set(StackName='waterlevel',ChangeSetName=cs,ChangeSetType='UPDATE',TemplateBody=json.dumps(current),Capabilities=['CAPABILITY_IAM'],Description='Add diagnostic telemetry and JWT-protected console reads; preserve water API and IAM permissions.')
try:cf.get_waiter('change_set_create_complete').wait(StackName='waterlevel',ChangeSetName=cs,WaiterConfig={'Delay':5,'MaxAttempts':60})
except Exception:pass
review=cf.describe_change_set(StackName='waterlevel',ChangeSetName=cs)
(root/'deploy/api-review.json').write_text(json.dumps(review,default=str,indent=2))
state.update(apiChangeSet=cs,outputs=out);(root/'deploy/state.json').write_text(json.dumps(state))
print(json.dumps({'changeSet':cs,'status':review['Status'],'reason':review.get('StatusReason'),'resources':[(x['ResourceChange']['Action'],x['ResourceChange']['LogicalResourceId']) for x in review.get('Changes',[])]}))
