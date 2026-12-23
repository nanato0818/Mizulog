import importlib.util,json,tempfile,unittest,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,file):
 spec=importlib.util.spec_from_file_location(name,ROOT/file);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
release=load('ota_release','tools/ota/prepare_release.py');aws=load('ota_aws','tools/ota/prepare_aws.py')
class OtaReleaseTests(unittest.TestCase):
 def test_reject_wrong_image_model_or_chip(self):
  with self.assertRaises(ValueError):release.image_build(b'not a firmware')
  d=bytearray(120000);d[0]=0xe9;d[12]=9
  with self.assertRaises(ValueError):release.image_build(d)
  d[200:200]=b'MIZULOG_PARENT:2026110101:'+release.MODEL.encode();self.assertEqual(release.image_build(d),2026110101)
  d[12]=0
  with self.assertRaises(ValueError):release.image_build(d)
 def test_modified_signature_fails(self):
  with tempfile.TemporaryDirectory() as tmp:
   t=Path(tmp);key=release.DEFAULT_KEY
   data=b'model\ntarget\nbuild\n';(t/'data').write_bytes(data)
   subprocess.run(['openssl','dgst','-sha256','-sign',str(key),'-out',str(t/'sig'),str(t/'data')],check=True)
   (t/'pub').write_bytes(subprocess.check_output(['openssl','pkey','-in',str(key),'-pubout']))
   def verify():return subprocess.run(['openssl','dgst','-sha256','-verify',str(t/'pub'),'-signature',str(t/'sig'),str(t/'data')],capture_output=True).returncode
   self.assertEqual(verify(),0);(t/'data').write_bytes(data+b'changed');self.assertNotEqual(verify(),0)
 def test_aws_patch_preserves_iam_and_keeps_estimation_disabled(self):
  backend=Path.home()/'Documents/WaterLevel/backend/handler-console.py';source=backend.read_text()
  # Build a prior-release fixture from current source without new OTA route;
  # routing and preservation are tested without AWS network access.
  old=source.replace("path == '/device/ota'","path == '/old-ota-fixture'")
  original={'Resources':{'Function':{'Properties':{'Code':{'ZipFile':aws.pack(old)},'Environment':{'Variables':{'APNS_KEY':'unchanged'}}}},'RuntimeDeviceGet':{'Properties':{'RouteKey':'GET /device/runtime','AuthorizationType':'NONE','Target':'integration'}},'Stage':{'DependsOn':['RuntimeDeviceGet'],'Properties':{}},'Role':{'Properties':{'Policies':['preserve']}}}}
  changed=aws.patch(original,source)
  self.assertEqual(changed['Resources']['Role'],original['Resources']['Role'])
  self.assertEqual(changed['Resources']['Function']['Properties']['Environment']['Variables']['APNS_KEY'],'unchanged')
  self.assertEqual(changed['Resources']['Function']['Properties']['Environment']['Variables']['ESTIMATED_FULL_ENABLED'],'false')
  self.assertIn('ParentOtaGet',changed['Resources']['Stage']['DependsOn'])
  self.assertTrue(changed['Resources']['ParentOtaBucket']['Properties']['PublicAccessBlockConfiguration']['BlockPublicPolicy'])
  source=aws.unpack(changed['Resources']['Function']['Properties']['Code']['ZipFile'])
  compile(source,'index.py','exec')
  namespace={};exec(source,namespace);namespace['device_authorized']=lambda _:False
  result=namespace['handler']({'rawPath':'/device/ota','requestContext':{'http':{'method':'GET'}}},None)
  self.assertEqual(result['statusCode'],401)
if __name__=='__main__':unittest.main()
