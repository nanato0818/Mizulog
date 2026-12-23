#!/usr/bin/env python3
"""Verify an already-signed release. Dry-run unless --publish is explicitly supplied.
Firmware is private; the signed offer is read only through authenticated /device/ota.
"""
import argparse,base64,hashlib,importlib.util,json,subprocess,tempfile,time
from pathlib import Path
spec=importlib.util.spec_from_file_location('prepare_release',Path(__file__).with_name('prepare_release.py'));release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)
a=argparse.ArgumentParser();a.add_argument('manifest',type=Path);a.add_argument('--publish',action='store_true');args=a.parse_args()
d=json.loads(args.manifest.read_text());name=d['url'].split('/firmware/parent/',1)[1].split('?',1)[0]
if '/' in name or '..' in name:raise SystemExit('Invalid image filename')
image=args.manifest.parent/name;data=image.read_bytes()
assert d['model']==release.MODEL and d['build']==release.image_build(data)
assert d['sha256']==hashlib.sha256(data).hexdigest() and d['size']==len(data)
assert int(time.time())<d['expires']<=int(time.time())+7*86400
header=Path(__file__).resolve().parents[2]/'include/ota_public_key.h'
public=header.read_text().split('R"KEY(',1)[1].split(')KEY"',1)[0]
with tempfile.TemporaryDirectory() as temp:
 p=Path(temp);(p/'public').write_text(public);(p/'canonical').write_bytes(release.canonical(d));(p/'signature').write_bytes(base64.b64decode(d['signature'],validate=True))
 subprocess.run(['openssl','dgst','-sha256','-verify',str(p/'public'),'-signature',str(p/'signature'),str(p/'canonical')],check=True,stdout=subprocess.DEVNULL)
if not args.publish:
 print('VALIDATED ONLY. No upload, no device update.');raise SystemExit(0)
import boto3
s=boto3.Session(region_name='ap-northeast-1');assert s.client('sts').get_caller_identity()['Account']=='511100781044'
bucket='mizulog-parent-ota-511100781044-ap-northeast-1';s.client('s3').upload_file(str(image),bucket,'firmware/parent/'+name,ExtraArgs={'ContentType':'application/octet-stream','ServerSideEncryption':'AES256'})
s.resource('dynamodb').Table('waterlevel-Table-1VWZYBX09ZAY').put_item(Item={'pk':'OTA#gateway-01','sk':'DESIRED',**d},ConditionExpression='attribute_not_exists(build) OR build < :b OR (build = :b AND sha256 = :h)',ExpressionAttributeValues={':b':d['build'],':h':d['sha256']})
print('Published private image and signed offer. Watch diagnostics for build/confirmation; do not publish another release until verified.')
