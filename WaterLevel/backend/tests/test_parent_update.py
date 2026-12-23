import importlib.util, os, unittest
from pathlib import Path
from unittest.mock import patch
import json
from decimal import Decimal
spec=importlib.util.spec_from_file_location('parent_update_api',Path(__file__).parents[1]/'handler-console.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
class ParentUpdateTests(unittest.TestCase):
 def sample(self,**kw):return dict(tankId='tank-3',percent=0,measuredAt=1800000000,source='sensor',distanceMm=473,measurementStatus='empty_clamped',**kw)
 def test_empty_keeps_raw_distance_and_status(self):
  row=api.validate(self.sample(),1800000000);self.assertEqual(row['percent'],0);self.assertEqual(row['distanceMm'],473);self.assertEqual(row['measurementStatus'],'empty_clamped')
 def test_estimate_requires_explicit_enable_no_fake_distance(self):
  d=self.sample();d.update(percent=100,measurementStatus='estimated_full',inferredUntil=1800007200);d.pop('distanceMm')
  with patch.dict(os.environ,{'ESTIMATED_FULL_ENABLED':'false'}):
   with self.assertRaises(ValueError):api.validate(d,1800000000)
  with patch.dict(os.environ,{'ESTIMATED_FULL_ENABLED':'true'}):
   self.assertNotIn('distanceMm',api.validate(d,1800000000))
   with self.assertRaises(ValueError):api.validate(dict(d,distanceMm=30),1800000000)
   with self.assertRaises(ValueError):api.validate(dict(d,inferredUntil=1800007201),1800000000)
 def event(self):return {'rawPath':'/device/ota','requestContext':{'http':{'method':'GET'}}}
 def test_ota_requires_device_auth(self):
  with patch.object(api,'device_authorized',return_value=False):self.assertEqual(api.handler(self.event(),None)['statusCode'],401)
 def test_ota_device_token_does_not_require_admin_jwt(self):
  class Table:
   def get_item(self,**kw):return {'Item':dict(model='m',target='t',build=Decimal(2),size=Decimal(100),sha256='h',url='u',expires=Decimal(1800000100),signature='s')}
  with patch.object(api,'device_authorized',return_value=True),patch.object(api,'authorized',side_effect=AssertionError('must not use admin auth')),patch.object(api,'table',return_value=Table()),patch.object(api.time,'time',return_value=1800000000):
   r=api.handler(self.event(),None);self.assertEqual(r['statusCode'],200);self.assertNotIn('pk',json.loads(r['body']));self.assertIsInstance(json.loads(r['body'])['build'],int)
 def test_expired_release_is_not_offered(self):
  class Table:
   def get_item(self,**kw):return {'Item':{'expires':1}}
  with patch.object(api,'device_authorized',return_value=True),patch.object(api,'table',return_value=Table()):self.assertEqual(api.handler(self.event(),None)['statusCode'],404)
if __name__=='__main__':unittest.main()

class EstimateNotificationTests(unittest.TestCase):
 def test_expired_full_estimate_does_not_hide_missing_measurement(self):
  import sys
  sys.path.insert(0,str(Path(__file__).parents[1]))
  from notifications import classify
  now=1800000000
  pref={'threshold':20,'disconnected':True,'createdAt':now-86400}
  fresh={'source':'sensor','percent':100,'measuredAt':now,'measurementStatus':'estimated_full','inferredUntil':now+60}
  self.assertIsNone(classify(fresh,pref,now))
  self.assertEqual(classify(dict(fresh,inferredUntil=now-1),pref,now),'offline')
  self.assertEqual(classify(dict(fresh,percent=0,measurementStatus='empty_clamped'),pref,now),'low')
