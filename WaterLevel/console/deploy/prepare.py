"""CloudShell: prepare reviewable change sets. Never executes them here."""
import boto3,json,pathlib,sys,time
root=pathlib.Path(__file__).resolve().parents[1]
region='ap-northeast-1'; account='511100781044'
s=boto3.Session(region_name=region);cf=s.client('cloudformation')
assert s.client('sts').get_caller_identity()['Account']==account,'Wrong AWS account'
R={}
def resource(name,typ,props,**kw): R[name]={'Type':typ,'Properties':props,**kw}
ref=lambda x:{'Ref':x}
att=lambda x,y:{'Fn::GetAtt':[x,y]}
sub=lambda x:{'Fn::Sub':x}
resource('Bucket','AWS::S3::Bucket',{'PublicAccessBlockConfiguration':{'BlockPublicAcls':True,'BlockPublicPolicy':True,'IgnorePublicAcls':True,'RestrictPublicBuckets':True},'BucketEncryption':{'ServerSideEncryptionConfiguration':[{'ServerSideEncryptionByDefault':{'SSEAlgorithm':'AES256'}}]}},DeletionPolicy='Retain',UpdateReplacePolicy='Retain')
resource('OAC','AWS::CloudFront::OriginAccessControl',{'OriginAccessControlConfig':{'Name':sub('${AWS::StackName}-s3'),'OriginAccessControlOriginType':'s3','SigningBehavior':'always','SigningProtocol':'sigv4'}})
resource('Headers','AWS::CloudFront::ResponseHeadersPolicy',{'ResponseHeadersPolicyConfig':{'Name':sub('${AWS::StackName}-headers'),'SecurityHeadersConfig':{'ContentTypeOptions':{'Override':True},'FrameOptions':{'FrameOption':'DENY','Override':True},'ReferrerPolicy':{'ReferrerPolicy':'no-referrer','Override':True},'StrictTransportSecurity':{'AccessControlMaxAgeSec':31536000,'Override':True},'ContentSecurityPolicy':{'Override':True,'ContentSecurityPolicy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com https://*.auth.ap-northeast-1.amazoncognito.com; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"}}}})
resource('Distribution','AWS::CloudFront::Distribution',{'DistributionConfig':{'Enabled':True,'DefaultRootObject':'index.html','HttpVersion':'http2and3','PriceClass':'PriceClass_200','Origins':[{'Id':'s3','DomainName':att('Bucket','RegionalDomainName'),'OriginAccessControlId':ref('OAC'),'S3OriginConfig':{'OriginAccessIdentity':''}}],'DefaultCacheBehavior':{'TargetOriginId':'s3','ViewerProtocolPolicy':'redirect-to-https','AllowedMethods':['GET','HEAD','OPTIONS'],'CachedMethods':['GET','HEAD'],'Compress':True,'CachePolicyId':'4135ea2d-6df8-44a3-9df3-4b5a84be39ad','ResponseHeadersPolicyId':ref('Headers')}}})
resource('BucketPolicy','AWS::S3::BucketPolicy',{'Bucket':ref('Bucket'),'PolicyDocument':{'Version':'2012-10-17','Statement':[{'Effect':'Allow','Principal':{'Service':'cloudfront.amazonaws.com'},'Action':'s3:GetObject','Resource':sub('${Bucket.Arn}/*'),'Condition':{'StringEquals':{'AWS:SourceArn':sub('arn:aws:cloudfront::${AWS::AccountId}:distribution/${Distribution}')}}}]}})
resource('UserPool','AWS::Cognito::UserPool',{'UserPoolName':'mizulog-console-admin','AdminCreateUserConfig':{'AllowAdminCreateUserOnly':True},'Policies':{'PasswordPolicy':{'MinimumLength':12,'RequireLowercase':True,'RequireUppercase':True,'RequireNumbers':True,'RequireSymbols':True,'TemporaryPasswordValidityDays':7}},'AccountRecoverySetting':{'RecoveryMechanisms':[{'Name':'admin_only','Priority':1}]}})
resource('ResourceServer','AWS::Cognito::UserPoolResourceServer',{'UserPoolId':ref('UserPool'),'Identifier':'mizulog','Name':'Mizulog Console','Scopes':[{'ScopeName':'read','ScopeDescription':'Read device diagnostics'}]})
resource('Client','AWS::Cognito::UserPoolClient',{'UserPoolId':ref('UserPool'),'ClientName':'mizulog-console-web','GenerateSecret':False,'AllowedOAuthFlowsUserPoolClient':True,'AllowedOAuthFlows':['code'],'AllowedOAuthScopes':['openid','mizulog/read'],'SupportedIdentityProviders':['COGNITO'],'CallbackURLs':[sub('https://${Distribution.DomainName}/')],'LogoutURLs':[sub('https://${Distribution.DomainName}/')],'PreventUserExistenceErrors':'ENABLED','EnableTokenRevocation':True,'AccessTokenValidity':60,'IdTokenValidity':60,'TokenValidityUnits':{'AccessToken':'minutes','IdToken':'minutes'}},DependsOn='ResourceServer')
resource('Domain','AWS::Cognito::UserPoolDomain',{'UserPoolId':ref('UserPool'),'Domain':sub('mizulog-${AWS::AccountId}-console')})
web={'AWSTemplateFormatVersion':'2010-09-09','Description':'Mizulog private diagnostics console static hosting and administrator authentication','Resources':R,'Outputs':{'Bucket':{'Value':ref('Bucket')},'DistributionId':{'Value':ref('Distribution')},'Url':{'Value':sub('https://${Distribution.DomainName}')},'UserPoolId':{'Value':ref('UserPool')},'ClientId':{'Value':ref('Client')},'AuthDomain':{'Value':sub('https://${Domain}.auth.${AWS::Region}.amazoncognito.com')}}}
(root/'deploy/web-template.json').write_text(json.dumps(web,indent=2))
name='mizulog-console-web'
try:cf.describe_stacks(StackName=name);kind='UPDATE'
except cf.exceptions.ClientError as ex:
    if 'does not exist' not in str(ex):raise
    kind='CREATE'
cs='console-'+str(int(time.time()))
cf.create_change_set(StackName=name,ChangeSetName=cs,ChangeSetType=kind,TemplateBody=json.dumps(web),Description='Private S3 + CloudFront HTTPS; Cognito admin code/PKCE authentication. No existing IAM role expansion.')
try:cf.get_waiter('change_set_create_complete').wait(StackName=name,ChangeSetName=cs,WaiterConfig={'Delay':5,'MaxAttempts':60})
except Exception:pass
result=cf.describe_change_set(StackName=name,ChangeSetName=cs)
(root/'deploy/web-review.json').write_text(json.dumps(result,default=str,indent=2))
print(json.dumps({'stack':name,'changeSet':cs,'status':result['Status'],'reason':result.get('StatusReason'),'resources':[(x['ResourceChange']['Action'],x['ResourceChange']['LogicalResourceId']) for x in result.get('Changes',[])]},ensure_ascii=False))
(root/'deploy/state.json').write_text(json.dumps({'webChangeSet':cs}))
