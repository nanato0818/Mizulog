import importlib.util,json,os,unittest
from pathlib import Path
from unittest.mock import patch
source=Path.home()/'Documents/WaterLevel/backend/handler-console.py'
spec=importlib.util.spec_from_file_location('failure_full_api',source)
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
class Table:
 def __init__(self,item):self.item=item
 def get_item(self,Key,**kwargs):return {'Item':self.item} if Key['pk']=='tank-1' else {}
class Tests(unittest.TestCase):
 def test_explicit_failure_estimate_expires_on_radio_silence(self):
  t=1800000000
  body=dict(tankId='tank-1',percent=100,measuredAt=t,source='sensor',measurementStatus='estimated_full',inferredUntil=t+180)
  with patch.dict(os.environ,{'ESTIMATED_FULL_ENABLED':'true'}):sample=api.validate(body,t)
  old=api._table;api._table=Table(sample)
  try:
   event={'rawPath':'/tanks','requestContext':{'http':{'method':'GET'}}}
   for now,expected in [(t,False),(t+179,False),(t+180,True),(t+3600,True)]:
    with patch.object(api.time,'time',return_value=now),patch.object(api,'runtime_stale_seconds',return_value=1800):
     response=api.water_handler(event,None)
    self.assertEqual(response['statusCode'],200)
    tank=json.loads(response['body'])['tanks'][0]
    self.assertEqual(tank['stale'],expected)
    self.assertEqual(tank['latest']['measuredAt'],t) # silence never refreshes it
  finally:api._table=old
 def test_estimate_does_not_invent_distance(self):
  with patch.dict(os.environ,{'ESTIMATED_FULL_ENABLED':'true'}):
   with self.assertRaises(ValueError):api.validate(dict(tankId='tank-1',percent=100,measuredAt=1800000000,measurementStatus='estimated_full',inferredUntil=1800000180,distanceMm=10),1800000000)
if __name__=='__main__':unittest.main()
