from test_calibration import CalibrationTable
from test_console import h,payload
import unittest,json,os,hashlib,copy
from unittest.mock import patch
class RuntimeTests(unittest.TestCase):
 def setUp(self):
  h._table=CalibrationTable();p=patch.dict(os.environ,{"CONSOLE_CLIENT_ID":"app"});p.start();self.addCleanup(p.stop)
 def ev(self,method='GET',body=None,device=False,admin=True):
  return {'rawPath':'/device/runtime' if device else '/console/runtime','body':json.dumps(body or {}),'headers':{'authorization':'Bearer test-key'} if device else {},'requestContext':{'http':{'method':method},'authorizer':{'jwt':{'claims':{'token_use':'access','client_id':'app','scope':'mizulog/read'} if admin else {}}}}}
 def save(self,**kw):
  b={'deviceId':'water-01','periodSec':600,'sleepEnabled':True,'awakeSec':0,'expectedRevision':None};b.update(kw)
  return h.handler(self.ev('POST',b),None)
 def test_unified_power(self):
  p=payload();c=p['children'][0]
  c.update(txPowerDbm=22,debugActive=False,maxPowerDbm=22)
  self.assertEqual(h.validate_telemetry(p,1800000000)[1]['txPowerDbm'],22)
  c['txPowerDbm']=23
  with self.assertRaises(ValueError): h.validate_telemetry(p,1800000000)
  h._table.items[('D#water-01','LATEST')]={'txPowerDbm':4,'maxPowerDbm':22}
  for invalid in (-1,23,22.5,True):self.assertEqual(self.save(txPowerDbm=invalid)['statusCode'],400)
  self.assertEqual(self.save(txPowerDbm=22)['statusCode'],202)
  self.assertEqual(h.runtime_row('water-01')['txPowerDbm'],22)
 def test_minimum_distance_per_tank(self):
  for invalid in ([0,30],[30],[True,30],[25,4501]):
   self.assertEqual(self.save(minimumMm=invalid)['statusCode'],400)
  self.assertEqual(self.save(minimumMm=[25,45])['statusCode'],202)
  self.assertEqual(self.save(expectedRevision=1)['statusCode'],202)
  self.assertEqual(h.runtime_row('water-01')['minimumMm'],[25,45])
  p=payload();p['children'][0]['minimumMm']=[25]
  p['children'][0]['sensors'][0].update(valid=True,distanceMm=25)
  self.assertEqual(h.validate_telemetry(p,1800000000)[1]['sensors'][0]['distanceMm'],25)
 def test_get_never_creates_or_changes_defaults(self):
  r=h.handler(self.ev(),None);self.assertEqual(r['statusCode'],200)
  self.assertFalse(h._table.items);self.assertTrue(all(x['desired'] is None and x['status']=='unchanged' for x in json.loads(r['body'])['settings']))
 def test_admin_and_device_auth_are_separate(self):
  self.assertEqual(h.handler(self.ev(admin=False),None)['statusCode'],401)
  self.assertEqual(h.handler(self.ev(device=True,admin=False),None)['statusCode'],401)
  with patch.dict(os.environ,{'CALIBRATION_DEVICE_TOKEN_SHA256':hashlib.sha256(b'test-key').hexdigest()}):
   self.assertEqual(json.loads(h.handler(self.ev(device=True,admin=False),None)['body'])['settings'],[])
   self.assertEqual(h.handler(self.ev('POST',device=True,admin=False),None)['statusCode'],404)
 def test_revision_cas_and_pending_until_device_reports(self):
  self.assertEqual(self.save()['statusCode'],202);self.assertEqual(self.save()['statusCode'],409)
  self.assertEqual(self.save(expectedRevision=1,periodSec=300)['statusCode'],202)
  self.assertEqual(self.save(expectedRevision=1)['statusCode'],409)
  desired=h.runtime_row('water-01');current={'configRevision':2,'periodSec':300,'sleepEnabled':True,'awakeSec':0}
  self.assertTrue(h.runtime_matches(desired,current));current['configRevision']=1;self.assertFalse(h.runtime_matches(desired,current))
  current['configRevision']=2;current['periodSec']=600;self.assertFalse(h.runtime_matches(desired,current))
 def test_device_runtime_serializes_dynamodb_integer_settings_as_json_integers(self):
  from decimal import Decimal
  row={'pk':'R#water-02','sk':'DESIRED','deviceId':'water-02','revision':Decimal('1'),'periodSec':Decimal('300'),'awakeSec':Decimal('0'),'sleepEnabled':True}
  h._table.items[('R#water-02','DESIRED')]=row
  with patch.dict(os.environ,{'CALIBRATION_DEVICE_TOKEN_SHA256':hashlib.sha256(b'test-key').hexdigest()}):
   response=h.handler(self.ev(device=True,admin=False),None)
  self.assertEqual(response['statusCode'],200)
  wire=json.loads(response['body'])['settings'][0]
  for key in ('revision','periodSec','awakeSec'):
   self.assertIs(type(wire[key]),int,key)
  self.assertIs(wire['sleepEnabled'],True)
  self.assertEqual(json.loads(h.reply(200,{'snr':Decimal('-3.75'),'large':Decimal('9007199254740993')})['body']),{'snr':-3.75,'large':9007199254740993})
 def test_invalid_values_and_parent_changes_rejected(self):
  for change in [{'periodSec':29},{'periodSec':86401},{'periodSec':True},{'periodSec':30.5},{'sleepEnabled':1},{'awakeSec':301},{'periodSec':60,'awakeSec':50},{'deviceId':'gateway-01'}]:self.assertEqual(self.save(**change)['statusCode'],400,change)
  self.assertFalse(h._table.items)
 def test_reported_config_survives_telemetry(self):
  p=payload();p['children'][0].update(configRevision=12,awakeSec=5,periodSec=3600,sleepEnabled=True)
  d=h.validate_telemetry(p,1000);h.store_diagnostics(d,1000)
  self.assertEqual(h.runtime_current('water-02')['configRevision'],12)
  self.assertEqual(h.runtime_stale_seconds('tank-3'),10920)
 def test_maintenance_capability_expiry_and_rollback_reporting(self):
  self.assertEqual(self.save(txPowerDbm=4)['statusCode'],400)
  h._table.items[('D#water-01','LATEST')]={'txPowerDbm':10,'debugActive':False,'fastDebug':True}
  with patch.object(h.time,'time',return_value=1800000000):
   for changes in ({'txPowerDbm':11},{'debugMinutes':16},{'estimateFull':1}):
    self.assertEqual(self.save(**changes)['statusCode'],400)
   self.assertEqual(self.save(txPowerDbm=4,debugMinutes=15)['statusCode'],202)
   desired=h.runtime_row('water-01')
   self.assertFalse(desired['estimateFull'])
   self.assertEqual(desired['debugUntil'],1800000900)
   current=dict(desired,configRevision=1,debugActive=True)
   self.assertTrue(h.runtime_matches(desired,current))
   self.assertFalse(h.runtime_matches(desired,dict(current,txPowerDbm=10)))
  with patch.object(h.time,'time',return_value=1800000900):
   self.assertTrue(h.runtime_matches(desired,dict(current,debugActive=False)))
 def test_debug_wait_start_duplicates_stop_and_expiry(self):
  now=1800000000;device='water-02';desired={'debugId':7,'debugSeconds':900,'debugWaitUntil':now+900}
  self.assertEqual(h.live_debug(device,desired,now)['state'],'waiting')
  self.assertIsNone(h.live_debug(device,desired,now+900))
  sample={'session':7,'left':900,'seq':9,'at':now+800,'sensors':{'tank-3':{'mm':12,'state':1}}}
  h._table.items[('DBG#'+device,'LATEST')]=sample
  # Wake near the end of the pending window still allows the entire session.
  self.assertEqual(h.live_debug(device,desired,now+901)['until'],now+1700)
  self.assertIsNone(h.live_debug(device,desired,now+1700))
  desired['debugSeconds']=0
  self.assertEqual(h.live_debug(device,desired,now+901)['state'],'stopping')
  sample['left']=0
  self.assertIsNone(h.live_debug(device,desired,now+901))
 def test_public_live_sample_contains_only_target_and_no_percent_for_invalid(self):
  now=1800000000
  h._table.items[('R#water-02','DESIRED')]={'debugId':7,'debugSeconds':900,'debugWaitUntil':now+900}
  frame={'kind':'debugSample','node':2,'session':7,'seq':3,'at':now,'left':880,
         's':[{'i':1,'t':1,'u':12,'pct':100}]}
  ev=self.ev('POST',frame,device=True);ev['rawPath']='/telemetry'
  captured={}
  def write(item,**kwargs):
   captured.update(kwargs)
   h._table.items[(item['pk'],item['sk'])]=item
   return True
  with patch.dict(os.environ,{'CALIBRATION_DEVICE_TOKEN_SHA256':hashlib.sha256(b'test-key').hexdigest()}),patch.object(h.time,'time',return_value=now),patch.object(h,'conditional_put',side_effect=write):
   self.assertEqual(h.handler(ev,None)['statusCode'],201)
   public=self.ev(admin=False);public['rawPath']='/tanks'
   state=json.loads(h.handler(public,None)['body'])['debug']
   self.assertEqual(set(state),{'water-02'})
   self.assertEqual(state['water-02']['sensors']['tank-3'],{'mm':12,'state':1,'percent':None})
   self.assertEqual(state['water-02']['until'],now+880)
   self.assertIn('ConditionExpression',captured)
 def test_fast_frame_requires_gateway_credential(self):
  self.assertEqual(h.save_debug_sample({}, {}, 1000)['statusCode'],401)
 def test_desired_does_not_extend_offline_threshold(self):
  self.save(periodSec=86400);self.assertEqual(h.runtime_stale_seconds('tank-1'),1800)
 def test_notification_respects_actual_long_interval(self):
  import importlib.util
  from pathlib import Path
  spec=importlib.util.spec_from_file_location('runtime_notifications',Path(__file__).parents[1]/'notifications.py');n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
  pref={'threshold':20,'disconnected':True,'createdAt':0}
  sample={'source':'sensor','percent':50,'measuredAt':100}
  self.assertEqual(n.classify(sample,pref,4000),'offline')
  self.assertIsNone(n.classify(sample,pref,4000,10920))
  self.assertEqual(n.classify(sample,pref,12000,10920),'offline')
 def test_deployment_plan_preserves_existing_permissions_and_credentials(self):
  import importlib.util,copy
  from pathlib import Path
  path=Path(__file__).parents[2]/'console/deploy/prepare-runtime.py'
  spec=importlib.util.spec_from_file_location('prepare_runtime',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  source=(Path(__file__).parents[1]/'handler-console.py').read_text()
  # Reconstruct the pre-feature API for a deterministic offline migration test.
  live=source[:source.index('# Remote runtime settings:')]+source[source.index('def handler(event, context):',source.index('# Remote runtime settings:')):]
  live=live.replace(" and path != '/device/runtime'",'').replace("        if path == '/device/runtime':\n            return runtime_request(event, now, method, device=True)\n",'').replace("        if path == '/console/runtime':\n            return runtime_request(event, now, method)\n",'').replace('> runtime_stale_seconds(tank)','> 1800')
  base={'Resources':{'Function':{'Properties':{'Code':{'ZipFile':live},'Role':'original-role','Environment':{'Variables':{'secret':'unchanged'}}}},'NotificationWorker':{'Properties':{'Code':{'ZipFile':'old'},'Role':'original-role'}},'Stage':{'Properties':{}},'CalibrationAdmin':{'Properties':{'AuthorizationType':'JWT','AuthorizerId':'admin','AuthorizationScopes':['mizulog/read'],'RouteKey':'POST /console/calibration'}},'CalibrationGet':{'Properties':{'AuthorizationType':'NONE','RouteKey':'GET /device/calibration'}},'Role':{'Policy':'unchanged'}}}
  out=m.patch_template(base,source,(Path(__file__).parents[1]/'notifications.py').read_text())
  self.assertEqual(out['Resources']['Role'],base['Resources']['Role']);self.assertEqual(out['Resources']['Function']['Properties']['Environment'],base['Resources']['Function']['Properties']['Environment'])
  self.assertEqual(out['Resources']['RuntimeAdminSave']['Properties']['AuthorizerId'],'admin')
  self.assertEqual(out['Resources']['RuntimeDeviceGet']['Properties']['AuthorizationType'],'NONE')
  self.assertTrue(set(['RuntimeAdminGet','RuntimeAdminSave','RuntimeDeviceGet']).issubset(out['Resources']['Stage']['DependsOn']))
  compile(out['Resources']['Function']['Properties']['Code']['ZipFile'],'index.py','exec')
if __name__=='__main__':unittest.main()
