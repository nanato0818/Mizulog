"""Register an FCM HTTP v1 credential in SNS; never print or package its content."""
import boto3, json, pathlib, sys
if len(sys.argv) != 2:
    raise SystemExit('Usage: python3 configure-fcm.py /path/service-account.json')
p = pathlib.Path(sys.argv[1])
credential = json.loads(p.read_text())
assert credential.get('type') == 'service_account'
assert credential.get('project_id') == 'mizulog-c39e0', 'Wrong Firebase project'
assert 'BEGIN PRIVATE KEY' in credential.get('private_key', '')
s = boto3.Session(region_name='ap-northeast-1')
assert s.client('sts').get_caller_identity()['Account'] == '511100781044'
cf = s.client('cloudformation')
template = cf.get_template(StackName='waterlevel', TemplateStage='Original')['TemplateBody']
if isinstance(template, str): template = json.loads(template)
existing = template['Resources']['Function']['Properties']['Environment']['Variables']
config = {k:v for k,v in existing.items() if k in ('APNS_PLATFORM_APPLICATION_ARN','APNS_SANDBOX_PLATFORM_APPLICATION_ARN')}
assert config.get('APNS_PLATFORM_APPLICATION_ARN'), 'Production iOS configuration must be retained'
arn = s.client('sns').create_platform_application(Name='MizulogAndroid', Platform='GCM', Attributes={'PlatformCredential':json.dumps(credential)})['PlatformApplicationArn']
config['FCM_PLATFORM_APPLICATION_ARN'] = arn
(pathlib.Path(__file__).parent/'apns-platforms.json').write_text(json.dumps(config, indent=2)+'\n')
print('FCM_PLATFORM_CONFIGURED', arn)
