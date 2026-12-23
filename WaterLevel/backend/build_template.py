"""Build a self-contained CloudFormation template; no credentials included."""
import json
from pathlib import Path
p = Path(__file__).parent
R = {}
def resource(name, kind, props, **extra):
    R[name] = {'Type': kind, 'Properties': props, **extra}
def ref(name): return {'Ref': name}
def sub(text): return {'Fn::Sub': text}
def arn(name): return {'Fn::GetAtt': [name, 'Arn']}
resource('Table', 'AWS::DynamoDB::Table', {
    'BillingMode': 'PAY_PER_REQUEST', 'AttributeDefinitions': [{'AttributeName': k, 'AttributeType': 'S'} for k in ['pk','sk']],
    'KeySchema': [{'AttributeName':'pk','KeyType':'HASH'}, {'AttributeName':'sk','KeyType':'RANGE'}],
    'TimeToLiveSpecification': {'AttributeName':'expiresAt','Enabled':True},
    'SSESpecification': {'SSEEnabled':True},
    'PointInTimeRecoverySpecification': {'PointInTimeRecoveryEnabled':True}},
    DeletionPolicy='Retain', UpdateReplacePolicy='Retain')
resource('Logs', 'AWS::Logs::LogGroup', {'LogGroupName':sub('/aws/lambda/${AWS::StackName}-api'), 'RetentionInDays':14})
resource('Role', 'AWS::IAM::Role', {
    'AssumeRolePolicyDocument':{'Version':'2012-10-17','Statement':[{'Effect':'Allow','Principal':{'Service':'lambda.amazonaws.com'},'Action':'sts:AssumeRole'}]},
    'Policies':[{'PolicyName':'OnlyWaterLevelTableAndLogs','PolicyDocument':{'Version':'2012-10-17','Statement':[
        {'Effect':'Allow','Action':['dynamodb:GetItem','dynamodb:PutItem','dynamodb:Query'],'Resource':arn('Table')},
        {'Effect':'Allow','Action':['logs:CreateLogStream','logs:PutLogEvents'],'Resource':arn('Logs')}]}}]})
resource('Function', 'AWS::Lambda::Function', {
    'FunctionName':sub('${AWS::StackName}-api'),'Runtime':'python3.13','Handler':'index.handler',
    'Role':arn('Role'),'Timeout':10,'MemorySize':128,
    'Environment':{'Variables':{'TABLE_NAME':ref('Table')}},
    'Code':{'ZipFile':(p/'handler.py').read_text()}}, DependsOn='Logs')
resource('Api', 'AWS::ApiGatewayV2::Api', {'Name':sub('${AWS::StackName}-api'), 'ProtocolType':'HTTP'})
resource('Integration', 'AWS::ApiGatewayV2::Integration', {'ApiId':ref('Api'),'IntegrationType':'AWS_PROXY', 'IntegrationUri':arn('Function'),'PayloadFormatVersion':'2.0'})
for name,path in [('Latest','GET /tanks'),('History','GET /tanks/{tankId}/history'),('Ingest','POST /measurements')]:
    props={'ApiId':ref('Api'),'RouteKey':path,'Target':sub('integrations/${Integration}'),'AuthorizationType':'AWS_IAM' if name=='Ingest' else 'NONE'}
    resource(name,'AWS::ApiGatewayV2::Route',props)
resource('Stage','AWS::ApiGatewayV2::Stage',{'ApiId':ref('Api'),'StageName':'$default','AutoDeploy':True,
    'DefaultRouteSettings':{'ThrottlingBurstLimit':10,'ThrottlingRateLimit':5}})
resource('Invoke','AWS::Lambda::Permission', {'FunctionName':ref('Function'),'Action':'lambda:InvokeFunction','Principal':'apigateway.amazonaws.com',
    'SourceArn':sub('arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${Api}/*')})
template={'AWSTemplateFormatVersion':'2010-09-09','Description':'WaterLevel login-free read-only dashboard; IAM-authenticated ingestion', 'Resources':R,
    'Outputs':{'ApiUrl':{'Value':sub('https://${Api}.execute-api.${AWS::Region}.amazonaws.com')},'Region':{'Value':ref('AWS::Region')},'TableName':{'Value':ref('Table')},'FunctionName':{'Value':ref('Function')}}}
(p/'template.json').write_text(json.dumps(template,indent=2)+'\n')
print('template.json generated')
