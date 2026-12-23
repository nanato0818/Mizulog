"""Run in CloudShell after deployment; output contains no secrets."""
import json
import boto3
from pathlib import Path
stack=boto3.client('cloudformation',region_name='ap-northeast-1').describe_stacks(StackName='waterlevel')['Stacks'][0]
outputs={x['OutputKey']:x['OutputValue'] for x in stack['Outputs']}
config={'WATER_API_URL':outputs['ApiUrl']}
Path('water-cloud.json').write_text(json.dumps(config,indent=2)+'\n')
print('water-cloud.json written; public identifiers only')
