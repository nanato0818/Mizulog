"""CloudShell test publisher: existing session only; no permanent AWS keys."""
import json
import time
import urllib.request
import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
session=boto3.Session(region_name='ap-northeast-1')
stack=session.client('cloudformation').describe_stacks(StackName='waterlevel')['Stacks'][0]
outputs={x['OutputKey']:x['OutputValue'] for x in stack['Outputs']}
for i,percent in enumerate([78,45,18],1):
    payload=json.dumps({'tankId':f'tank-{i}','percent':percent,'measuredAt':int(time.time()),'source':'test'}).encode()
    url=outputs['ApiUrl']+'/measurements'
    request=AWSRequest(method='POST',url=url,data=payload,headers={'Content-Type':'application/json'})
    SigV4Auth(session.get_credentials().get_frozen_credentials(),'execute-api','ap-northeast-1').add_auth(request)
    with urllib.request.urlopen(urllib.request.Request(url,data=payload,headers=dict(request.headers),method='POST'),timeout=15) as response:
        data=json.loads(response.read())
        assert response.status in (200,201) and data['accepted']
        print(f'tank-{i}: test data accepted')
with urllib.request.urlopen(outputs['ApiUrl']+'/tanks',timeout=15) as response:
    data=json.loads(response.read())
    assert response.status == 200 and len(data['tanks']) == 3
    print('Login-free read works')
try:
    urllib.request.urlopen(urllib.request.Request(outputs['ApiUrl']+'/measurements',data=b'{}',headers={'Content-Type':'application/json'},method='POST'),timeout=15)
    raise RuntimeError('Unsigned write unexpectedly allowed')
except urllib.error.HTTPError as error:
    assert error.code in (401,403)
    print('Unsigned write correctly denied')
