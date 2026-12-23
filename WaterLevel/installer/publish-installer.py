# Run in AWS CloudShell after unpacking assets. No firmware/private key is published.
import pathlib,mimetypes,boto3,json
root=pathlib.Path(__file__).parent
session=boto3.Session(region_name='ap-northeast-1')
assert session.client('sts').get_caller_identity()['Account']=='511100781044'
s3=session.client('s3');bucket='mizulog-console-web-bucket-mootumovm68x';prefix='installer/parent-2.4.0/'
allowed={'.html','.css','.js','.mjs','.json','.txt'};published=[]
for p in sorted(root.rglob('*')):
 if not p.is_file() or p.suffix not in allowed or 'tests' in p.parts:continue
 if p.name=='release.json':
  data=json.loads(p.read_text());assert set(data)=={'version','target','imageBytes','imageSha256','partitionsBytes','partitionsSha256','bootloaderBytes','bootloaderSha256'}
 rel=str(p.relative_to(root));content='text/javascript' if p.suffix in ('.js','.mjs') else mimetypes.guess_type(p.name)[0] or 'text/plain'
 s3.put_object(Bucket=bucket,Key=prefix+rel,Body=p.read_bytes(),ContentType=content,CacheControl='no-cache' if p.suffix in ('.html','.json','.mjs') else 'public,max-age=86400')
 published.append(rel)
print(json.dumps({'url':'https://d2zawdpnxdsds2.cloudfront.net/'+prefix+'index.html','files':published,'firmwarePublished':False}))
