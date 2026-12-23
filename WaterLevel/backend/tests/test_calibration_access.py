from test_calibration import h, CalibrationTable
import unittest,os,hashlib
from unittest.mock import patch
class AccessTests(unittest.TestCase):
 def setUp(self):h._table=CalibrationTable()
 def event(self,code='0000',ip='192.0.2.1'):
  return {'headers':{'x-calibration-passcode':code,'x-forwarded-for':'untrusted-spoof'},'requestContext':{'http':{'sourceIp':ip}}}
 def test_failures_lock_even_valid_code_until_expiry_and_keep_other_addresses_available(self):
  with patch.dict(os.environ,{'CALIBRATION_PASSCODE_SHA256':hashlib.sha256(b'0818').hexdigest()}):
   for i in range(4):self.assertEqual(h.calibration_access(self.event(),1000+i)['statusCode'],401)
   self.assertEqual(h.calibration_access(self.event(),1004)['statusCode'],429)
   self.assertEqual(h.calibration_access(self.event('0818'),1005)['statusCode'],429)
   self.assertIsNone(h.calibration_access(self.event('0818','192.0.2.2'),1005))
   self.assertIsNone(h.calibration_access(self.event('0818'),1900))
   self.assertNotIn('192.0.2.1',str(h._table.items))
   self.assertNotIn('0818',str(h._table.items))
 def test_cas_contention_fails_closed_without_allowing_bruteforce(self):
  with patch.dict(os.environ,{'CALIBRATION_PASSCODE_SHA256':hashlib.sha256(b'0818').hexdigest()}),patch.object(h,'conditional_put',return_value=False):
   self.assertEqual(h.calibration_access(self.event(),1000)['statusCode'],429)
 def test_missing_configuration_cannot_unlock(self):
  with patch.dict(os.environ,{'CALIBRATION_PASSCODE_SHA256':''}):
   self.assertEqual(h.calibration_access(self.event('0818'),1000)['statusCode'],401)
if __name__=='__main__':unittest.main()
