from test_console import h, Fake, payload
import unittest,copy
class BootTests(unittest.TestCase):
 def setUp(self):h._table=Fake()
 def boot(self,count=2,at=900,reason=3):return {'bootId':count,'count':count,'reason':reason,'at':at,'timeQuality':'estimated' if at else 'unknown'}
 def test_heartbeat_and_sleep_do_not_duplicate_boots(self):
  p=payload();p['bootEvents']=[self.boot()];p['bootCount']=2
  h.store_diagnostics(h.validate_telemetry(p,1000),1000)
  p['seq']=2;p['uptimeMs']+=60000
  h.store_diagnostics(h.validate_telemetry(p,1060),1060)
  rows=[x for x in h._table.items.values() if x['pk']=='BOOT#gateway-01' and x['sk'].startswith('B#')]
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['at'],900)
 def test_offline_unknown_boots_keep_counts_without_invented_times(self):
  p=payload();p['children'][0]['bootEvents']=[self.boot(2,0),self.boot(3,990)];p['children'][0]['bootCount']=3
  d=h.validate_telemetry(p,1000);h.store_diagnostics(d,1000)
  rows=[x for x in h._table.items.values() if x['pk']=='BOOT#water-02' and x['sk'].startswith('B#')]
  self.assertEqual(len(rows),2);self.assertEqual(sorted(x['at'] for x in rows),[0,990])
 def test_deep_sleep_is_excluded_and_bad_journals_rejected(self):
  p=payload();p['bootEvents']=[self.boot(reason=8)];self.assertEqual(h.validate_telemetry(p,1000)[0]['bootEvents'],[])
  for events in [[self.boot()]*5,[self.boot(),self.boot()],[self.boot(at=2000)]]:
   p['bootEvents']=events
   with self.assertRaises(ValueError):h.validate_telemetry(p,1000)
 def test_unknown_time_can_be_repaired_but_known_time_not_erased(self):
  # Model DynamoDB's guarded time repair, including retries after a partial write.
  table=h._table
  original=table.put_item
  def put(Item,ConditionExpression='',ExpressionAttributeValues=None,**kwargs):
   key=(Item['pk'],Item['sk']);old=table.items.get(key)
   if ConditionExpression.startswith('attribute_exists'):
    if not old or old['at']!=0:raise RuntimeError('unexpected repair')
    table.items[key]=copy.deepcopy(Item);return
   return original(Item,ConditionExpression,ExpressionAttributeValues)
  table.put_item=put
  d={'deviceId':'water-01','bootEvents':[self.boot(at=0)]};h.store_boot_events(d,1000)
  d['bootEvents']=[self.boot(at=900)];h.store_boot_events(d,1060)
  d['bootEvents']=[self.boot(at=0)];h.store_boot_events(d,1120)
  rows=[x for x in table.items.values() if x['sk'].startswith('B#')];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['at'],900);self.assertEqual(rows[0]['firstSeenAt'],1000)
if __name__=='__main__':unittest.main()
