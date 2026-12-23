from test_console import h, Fake, payload, Conditional
import unittest,json,os,hashlib,copy
from unittest.mock import patch
class CalibrationTable(Fake):
 def put_item(self,Item,ConditionExpression='',ExpressionAttributeValues=None,**kwargs):
  key=(Item['pk'],Item['sk']);old=self.items.get(key)
  if ConditionExpression=='revision = :revision' and (not old or old['revision']!=ExpressionAttributeValues[':revision']):raise Conditional()
  return super().put_item(Item,ConditionExpression,ExpressionAttributeValues)
class CalibrationTests(unittest.TestCase):
 def setUp(self):h._table=CalibrationTable()
 def ev(self,method='GET',path='/console/calibration',body=None,admin=True,headers=None):
  return {'rawPath':path,'body':json.dumps(body or {}),'headers':headers or {},'requestContext':{'http':{'method':method},'authorizer':{'jwt':{'claims':{'token_use':'access','client_id':'app','scope':'mizulog/read'} if admin else {}}}}}
 def save(self,revision=None):
  return h.calibration_request(self.ev('POST',body={'tankId':'tank-1','points':[{'mm':200,'percent':100},{'mm':800,'percent':0}],'expectedRevision':revision}),1000,'POST')
 def test_validation_rejects_reversed_nan_duplicates_and_invalid_endpoints(self):
  for points in [[{'mm':800,'percent':100},{'mm':200,'percent':0}],[{'mm':200,'percent':100},{'mm':200,'percent':0}],[{'mm':float('nan'),'percent':100},{'mm':800,'percent':0}],[{'mm':200,'percent':90},{'mm':800,'percent':0}]]:
   with self.assertRaises(ValueError):h.validate_calibration(points)
 def test_revision_compare_and_swap_prevents_silent_overwrite(self):
  first=self.save();self.assertEqual(first['statusCode'],202)
  rev=json.loads(first['body'])['calibration']['revision'];self.assertEqual(self.save()['statusCode'],409)
  self.assertEqual(self.save(rev)['statusCode'],202);self.assertEqual(self.save(rev)['statusCode'],409)
 def test_public_cannot_read_private_config_or_write(self):
  for method in ['GET','POST']:
   self.assertEqual(h.handler(self.ev(method,admin=False),None)['statusCode'],401)
 def test_app_passcode_is_required_for_read_and_save(self):
  with patch.dict(os.environ,{'CALIBRATION_PASSCODE_SHA256':hashlib.sha256(b'0818').hexdigest()}):
   for code in ['', '0000', '08180']:
    for method in ['GET','POST']:
     ev=self.ev(method,'/app/calibration',admin=False,headers={'x-calibration-passcode':code})
     ev['requestContext']['http']['sourceIp']=code+method
     self.assertEqual(h.handler(ev,None)['statusCode'],401)
   headers={'x-calibration-passcode':'0818'}
   self.assertEqual(h.handler(self.ev('GET','/app/calibration',admin=False,headers=headers),None)['statusCode'],200)
   ev=self.ev('POST','/app/calibration',{'tankId':'tank-1','points':[{'mm':200,'percent':100},{'mm':800,'percent':0}],'expectedRevision':None},False,headers)
   self.assertEqual(h.handler(ev,None)['statusCode'],202)
   self.assertEqual(h.handler(ev,None)['statusCode'],409)
   # A passcode never unlocks diagnostic or device credentials.
   self.assertEqual(h.handler(self.ev('GET','/console/overview',admin=False,headers=headers),None)['statusCode'],401)
   self.assertEqual(h.handler(self.ev('GET','/device/calibration',admin=False,headers=headers),None)['statusCode'],401)
 def test_missing_passcode_configuration_fails_closed(self):
  with patch.dict(os.environ,{'CALIBRATION_PASSCODE_SHA256':''}):
   ev=self.ev('GET','/app/calibration',admin=False,headers={'x-calibration-passcode':'0818'})
   self.assertEqual(h.handler(ev,None)['statusCode'],401)
 def test_device_ack_requires_key_and_matching_revision(self):
  first=self.save();rev=json.loads(first['body'])['calibration']['revision']
  with patch.dict(os.environ,{'CALIBRATION_DEVICE_TOKEN_SHA256':hashlib.sha256(b'test-device-key').hexdigest()}):
   bad=self.ev('POST','/device/calibration',{'tankId':'tank-1','revision':rev},False)
   self.assertEqual(h.calibration_device(bad,1001,'POST')['statusCode'],401)
   good=self.ev('POST','/device/calibration',{'tankId':'tank-1','revision':rev},False,{'authorization':'Bearer test-device-key'})
   self.assertEqual(h.calibration_device(good,1001,'POST')['statusCode'],200)
   self.assertEqual(h._table.items[('C#tank-1','DESIRED')]['status'],'applied')
   self.save(rev)
   self.assertEqual(h.calibration_device(good,1002,'POST')['statusCode'],409)
 def test_stale_or_invalid_distances_not_available_for_capture(self):
  p=payload();d=h.validate_telemetry(p,1000);h.store_diagnostics(d,1000)
  self.assertTrue(h.calibration_get(1000)['tanks'][2]['measurement']['fresh'])
  self.assertFalse(h.calibration_get(1200)['tanks'][2]['measurement']['fresh'])
  h._table.items[('D#water-02','LATEST')]['sensors'][0]['valid']=False
  self.assertFalse(h.calibration_get(1000)['tanks'][2]['measurement']['fresh'])
 def test_device_ack_updates_a_real_dynamodb_numeric_record(self):
  from decimal import Decimal
  first=self.save();rev=json.loads(first['body'])['calibration']['revision']
  key=('C#tank-1','DESIRED')
  # DynamoDB returns both integer and fractional numbers as Decimal.
  self.table = h._table
  self.table.items[key]=json.loads(json.dumps(self.table.items[key]),parse_int=Decimal,parse_float=Decimal)
  with patch.dict(os.environ,{'CALIBRATION_DEVICE_TOKEN_SHA256':hashlib.sha256(b'test-device-key').hexdigest()}):
   ev=self.ev('POST','/device/calibration',{'tankId':'tank-1','revision':rev},False,{'authorization':'Bearer test-device-key'})
   self.assertEqual(h.handler(ev,None)['statusCode'],200)
  self.assertEqual(self.table.items[key]['status'],'applied')
  self.assertEqual(self.table.items[key]['points'][0]['mm'],Decimal(200))
if __name__=='__main__':unittest.main()
