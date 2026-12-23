import importlib.util,unittest,copy
from pathlib import Path
spec=importlib.util.spec_from_file_location('diagnostic_deploy',Path(__file__).parents[1]/'tools/ota/prepare_diagnostics.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Tests(unittest.TestCase):
 def test_only_validator_code_changes(self):
  source='def validate_telemetry(b,now):\n return []\n\ndef handler(e,c):\n return "preserved"\n'
  old={'Resources':{'Function':{'Properties':{'Code':{'ZipFile':source},'Environment':{'Variables':{'ESTIMATED_FULL_ENABLED':'true','APNS_KEY_REF':'secret-reference'}}}},'IAM':{'x':1}},'Outputs':{'x':2}}
  frozen=copy.deepcopy(old);new=m.prepare(old,'def validate_telemetry(b,now):\n return [b]\n');self.assertEqual(old,frozen)
  self.assertEqual(new['Resources']['IAM'],old['Resources']['IAM']);self.assertEqual(new['Resources']['Function']['Properties']['Environment'],old['Resources']['Function']['Properties']['Environment'])
  ns={};exec(m.unpack(new['Resources']['Function']['Properties']['Code']['ZipFile']),ns);self.assertEqual(ns['handler']({},None),'preserved');self.assertEqual(ns['validate_telemetry'](1,0),[1])
if __name__=='__main__':unittest.main()
