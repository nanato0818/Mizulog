"""Run in AWS CloudShell after the user creates and uploads their APNs key."""
import boto3,json,pathlib,sys
if len(sys.argv) not in (4,5):raise SystemExit('Usage: python3 configure-apns.py /path/AuthKey_KEYID.p8 KEY_ID TEAM_ID [production|sandbox|both]')
path,key_id,team_id=sys.argv[1:4]
mode=sys.argv[4] if len(sys.argv)==5 else 'production'
assert mode in ('production','sandbox','both')
key=pathlib.Path(path).read_text()
assert 'BEGIN PRIVATE KEY' in key and len(key)<8192
s=boto3.Session(region_name='ap-northeast-1');assert s.client('sts').get_caller_identity()['Account']=='511100781044'
sns=s.client('sns');out={}
root=pathlib.Path(__file__).parent
config_path=root/'apns-platforms.json'
if config_path.exists():out=json.loads(config_path.read_text())
for platform,name,env in [('APNS','Mizulog','APNS_PLATFORM_APPLICATION_ARN'),('APNS_SANDBOX','MizulogSandbox','APNS_SANDBOX_PLATFORM_APPLICATION_ARN')]:
 if mode=='production' and platform!='APNS':continue
 if mode=='sandbox' and platform!='APNS_SANDBOX':continue
 attrs={'ApplePlatformTeamID':team_id,'ApplePlatformBundleID':'jp.ac.yuge.waterLevel','PlatformPrincipal':key_id,'PlatformCredential':key}
 out[env]=sns.create_platform_application(Name=name,Platform=platform,Attributes=attrs)['PlatformApplicationArn']
config_path.write_text(json.dumps(out,indent=2)+'\n')
print('APNS_PLATFORMS_CONFIGURED',json.dumps(out))
# The signing key is never put into Lambda environment variables, code or logs.
