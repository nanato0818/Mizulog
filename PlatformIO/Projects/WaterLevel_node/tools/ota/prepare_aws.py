#!/usr/bin/env python3
"""PREPARE ONLY. Read live CF, patch specific functions/routes, save template for review.
No stack update, IAM mutation, upload or manifest publication occurs here.
"""
import argparse,ast,base64,copy,json,zlib
from pathlib import Path

def pack(s):
 compile(s,'index.py','exec')
 return 'import zlib,base64\nexec(zlib.decompress(base64.b64decode('+repr(base64.b64encode(zlib.compress(s.encode(),9)).decode())+')))\n'
def unpack(s):
 if 'def validate(' in s:return s
 tree=ast.parse(s)
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='b64decode' and n.args:
   value=ast.literal_eval(n.args[0]);return zlib.decompress(base64.b64decode(value)).decode()
 raise ValueError('Unknown Lambda source encoding; inspect manually')
def fn(s,name,last=False):
 matches=[n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==name];n=matches[-1] if last else matches[0]
 return n,'\n'.join(s.splitlines()[n.lineno-1:n.end_lineno])
def replace(s,name,new,last=False):
 n,_=fn(s,name,last);lines=s.splitlines(True);return ''.join(lines[:n.lineno-1])+new+'\n'+''.join(lines[n.end_lineno:])
def patch(template,reference):
 t=copy.deepcopy(template);r=t['Resources'];p=r['Function']['Properties'];live=unpack(p['Code']['ZipFile'])
 if "path == '/device/ota'" in live:raise ValueError('OTA route already implemented: compare versions rather than overwrite')
 for name in ('validate','validate_telemetry','calibration_device'):
  live=replace(live,name,fn(reference,name)[1])
 live=replace(live,'handler',fn(reference,'handler',last=True)[1],last=True)
 # Public handler freshness: preserve all other live source, including APNs loader.
 live=live.replace("now - int(item['measuredAt']) > runtime_stale_seconds(tank)","now - int(item['measuredAt']) > runtime_stale_seconds(tank) or (item.get('measurementStatus') == 'estimated_full' and now >= int(item.get('inferredUntil', 0)))",1)
 p['Code']['ZipFile']=pack(live)
 p.setdefault('Environment',{}).setdefault('Variables',{})['ESTIMATED_FULL_ENABLED']='false'
 route=copy.deepcopy(r['RuntimeDeviceGet']);route['Properties']['RouteKey']='GET /device/ota';r['ParentOtaGet']=route
 assert route['Properties']['AuthorizationType']=='NONE' # Lambda checks device bearer
 r['Stage']['Properties'].setdefault('RouteSettings',{})['GET /device/ota']={'ThrottlingBurstLimit':3,'ThrottlingRateLimit':1}
 deps=r['Stage'].get('DependsOn',[]);deps=[deps] if isinstance(deps,str) else deps
 r['Stage']['DependsOn']=list(dict.fromkeys(deps+['ParentOtaGet']))
 r['ParentOtaBucket']={'Type':'AWS::S3::Bucket','DeletionPolicy':'Retain','UpdateReplacePolicy':'Retain','Properties':{
  'BucketName':'mizulog-parent-ota-511100781044-ap-northeast-1','PublicAccessBlockConfiguration':{'BlockPublicAcls':True,'IgnorePublicAcls':True,'BlockPublicPolicy':True,'RestrictPublicBuckets':True},
  'BucketEncryption':{'ServerSideEncryptionConfiguration':[{'ServerSideEncryptionByDefault':{'SSEAlgorithm':'AES256'}}]},'VersioningConfiguration':{'Status':'Enabled'}}}
 r['ParentOtaBucketPolicy']={'Type':'AWS::S3::BucketPolicy','Properties':{'Bucket':{'Ref':'ParentOtaBucket'},'PolicyDocument':{'Version':'2012-10-17','Statement':[{'Effect':'Deny','Principal':'*','Action':'s3:*','Resource':[{'Fn::GetAtt':['ParentOtaBucket','Arn']},{'Fn::Sub':'${ParentOtaBucket.Arn}/*'}],'Condition':{'Bool':{'aws:SecureTransport':'false'}}}]}}}
 return t

def main():
 a=argparse.ArgumentParser();a.add_argument('--backend',type=Path,required=True);a.add_argument('--out',type=Path,required=True);args=a.parse_args()
 import boto3
 s=boto3.Session(region_name='ap-northeast-1');assert s.client('sts').get_caller_identity()['Account']=='511100781044'
 t=s.client('cloudformation').get_template(StackName='waterlevel',TemplateStage='Original')['TemplateBody'];t=json.loads(t) if isinstance(t,str) else t
 args.out.mkdir(parents=True,exist_ok=True);(args.out/'before.json').write_text(json.dumps(t,indent=2));new=patch(t,args.backend.read_text());(args.out/'template.json').write_text(json.dumps(new))
 print('PREPARED ONLY. No cloud changes. Review the change set before execution.')
 print('Template bytes:',len(json.dumps(new).encode()),'; use private S3 TemplateURL if over 51200 bytes.')
if __name__=='__main__':main()
