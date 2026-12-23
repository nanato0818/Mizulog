import unittest
from test_console import h,payload

class RadioDiagnostics(unittest.TestCase):
    def test_old_firmware_remains_accepted(self):
        self.assertNotIn('radioBoosted',h.validate_telemetry(payload(),1800000000)[0])
    def test_counters_and_signed_error_preserved(self):
        p=payload();p.update(radioBoosted=True,radioLastError=-7,radioRxPackets=50,radioCrcErrors=3,radioAckSent=47,radioAckErrors=0,radioAckMaxMs=85,radioRecoveries=1)
        g=h.validate_telemetry(p,1800000000)[0]
        for k,v in p.items():
            if k.startswith('radio') and k!='radioOk':self.assertEqual(g[k],v)
    def test_invalid_radio_values_rejected(self):
        for changes in ({'radioBoosted':1},{'radioAckSent':-1},{'radioAckMaxMs':2**32},{'radioLastError':-32769},{'radioRxPackets':True}):
            p=payload();p.update(changes)
            with self.assertRaises(ValueError):h.validate_telemetry(p,1800000000)
