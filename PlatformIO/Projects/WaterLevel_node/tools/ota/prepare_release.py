#!/usr/bin/env python3
"""Sign a manually authorized, single-parent OTA release. Never uploads anything."""
import argparse, base64, hashlib, json, os, re, subprocess, tempfile, time
from pathlib import Path
MODEL='mizulog-parent-xiao-esp32s3-8mb-v1'
ORIGIN='https://d2zawdpnxdsds2.cloudfront.net'
DEFAULT_KEY=Path.home()/'Library/Application Support/Mizulog/ota-signing/parent-signing.pem'

def canonical(d):
    return ''.join(str(d[k])+'\n' for k in ('model','target','build','size','sha256','url','expires')).encode()

def image_build(data):
    if not data or data[0]!=0xe9 or int.from_bytes(data[12:14],'little')!=9:
        raise ValueError('Not an ESP32-S3 application image')
    markers=set(re.findall(rb'MIZULOG_PARENT:(\d+):'+MODEL.encode(),data))
    if len(markers)!=1:raise ValueError('Missing/ambiguous parent build marker')
    if not 100000<len(data)<=0x330000:raise ValueError('Image does not fit existing OTA slot')
    return int(markers.pop())

def main():
    a=argparse.ArgumentParser();a.add_argument('image',type=Path);a.add_argument('--target',required=True);a.add_argument('--image-url',required=True);a.add_argument('--key',type=Path,default=DEFAULT_KEY);a.add_argument('--out',type=Path,required=True);a.add_argument('--expires-hours',type=int,default=1);args=a.parse_args()
    if not re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}',args.target):a.error('Target must be the parent MAC in uppercase')
    if not 1<=args.expires_hours<=168:a.error('Expiry must be 1..168 hours')
    data=args.image.read_bytes();build=image_build(data);digest=hashlib.sha256(data).hexdigest();filename=f'parent-{build}-{digest[:12]}.bin'
    from urllib.parse import urlsplit, parse_qs
    u=urlsplit(args.image_url)
    if u.scheme!='https' or u.netloc!='mizulog-parent-ota-511100781044-ap-northeast-1.s3.ap-northeast-1.amazonaws.com' or u.path!='/firmware/parent/'+filename or 'X-Amz-Signature' not in parse_qs(u.query):
        a.error('Use the presigned URL for this image in the dedicated PRIVATE S3 bucket')
    from datetime import datetime, timezone
    query=parse_qs(u.query)
    try:
        url_expiry=int(datetime.strptime(query['X-Amz-Date'][0],'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc).timestamp())+int(query['X-Amz-Expires'][0])
    except (KeyError, ValueError):a.error('Missing/invalid presigned URL expiry')
    if int(time.time())+args.expires_hours*3600>url_expiry:a.error('Manifest must expire before the signed download URL; generate a longer-lived URL')
    d=dict(model=MODEL,target=args.target,build=build,size=len(data),sha256=digest,url=args.image_url,expires=int(time.time())+args.expires_hours*3600)
    args.out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        plain=Path(temp)/'manifest.txt';sig=Path(temp)/'signature';pub=Path(temp)/'public.pem';plain.write_bytes(canonical(d))
        subprocess.run(['openssl','dgst','-sha256','-sign',str(args.key),'-out',str(sig),str(plain)],check=True)
        pub.write_bytes(subprocess.check_output(['openssl','pkey','-in',str(args.key),'-pubout']))
        subprocess.run(['openssl','dgst','-sha256','-verify',str(pub),'-signature',str(sig),str(plain)],check=True)
        # Refuse the wrong signing key: it would strand updates behind a valid-looking manifest.
        header=Path(__file__).resolve().parents[2]/'include/ota_public_key.h'
        if pub.read_text().strip() not in header.read_text():raise ValueError('Signing key does not match firmware trust anchor')
        d['signature']=base64.b64encode(sig.read_bytes()).decode()
    (args.out/filename).write_bytes(data);(args.out/'manifest.json').write_text(json.dumps(d,indent=2)+'\n')
    print(f'Prepared build {build} for {args.target}. Nothing uploaded. Publish image first, manifest last.')
    print('Same/older builds are ignored by the device. This bootstrap build is for USB installation.')
if __name__=='__main__':main()
