"""Seed an empty backend for app review using administrator table access.
This is NOT an end-to-end test of IAM-authenticated sensor ingestion.
"""
import time
from decimal import Decimal
import boto3
session = boto3.Session(region_name='ap-northeast-1')
stack = session.client('cloudformation').describe_stacks(StackName='waterlevel')['Stacks'][0]
outputs = {x['OutputKey']:x['OutputValue'] for x in stack['Outputs']}
table = session.resource('dynamodb').Table(outputs['TableName'])
for i in range(1,4):
    if table.get_item(Key={'pk':f'tank-{i}','sk':'LATEST'},ConsistentRead=True).get('Item'):
        raise RuntimeError('Data already exists; seed cancelled without overwriting it')
now = int(time.time())
for i,values in enumerate([[92,89,85,82,78],[65,60,55,50,45],[38,33,28,23,18]],1):
    for age,value in zip([3600,2700,1800,900,0],values):
        sample = {'tankId':f'tank-{i}', 'place':'A' if i<3 else 'B', 'percent':Decimal(value),
                  'measuredAt':now-age,'receivedAt':now,'source':'test'}
        table.put_item(Item={'pk':f'tank-{i}','sk':f'H#{now-age:010d}',
                            'expiresAt':now-age+90*86400,**sample},ConditionExpression='attribute_not_exists(pk)')
    table.put_item(Item={'pk':f'tank-{i}','sk':'LATEST',**sample},ConditionExpression='attribute_not_exists(pk)')
    print(f'tank-{i}: 5 test samples saved; latest {values[-1]}%')
print('Preview seed completed. Sensor-ingestion permission remains unchanged.')
