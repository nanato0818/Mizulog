import unittest,copy
from test_console import h,payload
class SensorDiagnosticsTests(unittest.TestCase):
 def test_raw_near_value_is_diagnostic_only(self):
  p=payload();s=p['children'][0]['sensors'][0];s.update(valid=False,distanceMm=None,sensorStatus='below_range',rawDistanceMm=10,rawFrameAgeMs=5,lastValidAgeMs=3000,serialByteAgeMs=1,rangeErrors=33,validFrames=100,diagnosticAgeMs=10,diagnosticMeasurementSeq=7)
  d=h.validate_telemetry(p,1800000000)[1]['sensors'][0];self.assertIsNone(d['distanceMm']);self.assertEqual(d['rawDistanceMm'],10)
 def test_raw_never_authorizes_a_valid_distance_below_30(self):
  p=payload();p['children'][0]['sensors'][0].update(valid=True,distanceMm=10,rawDistanceMm=10)
  with self.assertRaises(ValueError):h.validate_telemetry(p,1800000000)
 def test_bad_diagnostic_values_rejected(self):
  for kw in [dict(rawDistanceMm=65536),dict(rawFrameAgeMs=-1),dict(sensorStatus='full'),dict(rangeErrors=-1)]:
   p=payload();p['children'][0]['sensors'][0].update(kw)
   with self.assertRaises(ValueError):h.validate_telemetry(p,1800000000)
 def test_old_packet_and_new_counters(self):
  p=payload();self.assertEqual(len(h.validate_telemetry(p,1800000000)),2)
  p.update(queueRemoved=100,queueInserted=30,uploadFailures=2,networkStackFreeBytes=1234,resetReason=1)
  p['children'][0].update(txAttempts=15,ackCycles=4,txCycles=5)
  d=h.validate_telemetry(p,1800000000);self.assertEqual(d[0]['queueRemoved'],100);self.assertEqual(d[1]['txCycles'],5)
if __name__=='__main__':unittest.main()
