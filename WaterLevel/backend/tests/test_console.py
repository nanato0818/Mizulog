import importlib.util, unittest, copy, os, sys
from unittest.mock import patch
from pathlib import Path
spec=importlib.util.spec_from_file_location('console_handler',Path(__file__).parents[1]/'handler-console.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
class Conditional(Exception):
    response={'Error':{'Code':'ConditionalCheckFailedException'}}
class Fake:
    def __init__(self): self.items={}
    def get_item(self,Key,**kw):
        x=self.items.get((Key['pk'],Key['sk']));return {'Item':copy.deepcopy(x)} if x else {}
    def put_item(self,Item,ConditionExpression='',ExpressionAttributeValues=None):
        key=(Item['pk'],Item['sk']);old=self.items.get(key)
        if old:
            if ConditionExpression=='attribute_not_exists(pk)':raise Conditional()
            if 'lastSeenAt' in ConditionExpression:
                new=(Item['lastSeenAt'],Item['seq']); prev=(old['lastSeenAt'],old['seq'])
                if Item['lastSeenAt']<old['lastSeenAt'] or Item['lastSeenAt']==old['lastSeenAt'] and not (Item['bootId']==old['bootId'] and Item['seq']>old['seq']): raise Conditional()
        self.items[key]=copy.deepcopy(Item)
def payload():
    return {'gatewayId':'gateway-01','bootId':1,'seq':1,'uptimeMs':5000,'firmware':'2.1.0','radioOk':True,'storageOk':True,'ntpSynced':True,'calibration':[{'tankId':'tank-3','ready':False}], 'children':[{'deviceId':'water-02','bootId':2,'seq':3,'seenAgeMs':12000,'rssi':-80,'snr':7.5,'sensors':[{'tankId':'tank-3','valid':True,'distanceMm':722}]}]}
class Tests(unittest.TestCase):
    def setUp(self): h._table=Fake()
    def test_private_routes_reject_unsigned_request(self):
        r=h.handler({'rawPath':'/console/overview','requestContext':{'http':{'method':'GET'}}},None);self.assertEqual(r['statusCode'],401)
    def test_scope_and_token_type(self):
        with patch.dict(os.environ,{'CONSOLE_CLIENT_ID':'app'}):
            def ev(c):return {'requestContext':{'authorizer':{'jwt':{'claims':c}}}}
            self.assertFalse(h.authorized(ev({'token_use':'id','client_id':'app','scope':'mizulog/read'})))
            self.assertFalse(h.authorized(ev({'token_use':'access','client_id':'app','scope':'openid'})))
            self.assertTrue(h.authorized(ev({'token_use':'access','client_id':'app','scope':'mizulog/read'})))
    def test_uncalibrated_raw_measurement_accepted(self):
        d=h.validate_telemetry(payload(),1000);self.assertEqual(d[1]['sensors'][0]['distanceMm'],722);h.store_diagnostics(d,1000);self.assertFalse(h._table.items[('D#gateway-01','LATEST')]['calibration'][0]['ready'])
    def test_heartbeat_does_not_refresh_child_last_seen(self):
        p=payload();h.store_diagnostics(h.validate_telemetry(p,1000),1000)
        p['seq']=2;p['children'][0]['seenAgeMs']=72000
        h.store_diagnostics(h.validate_telemetry(p,1060),1060)
        self.assertEqual(h._table.items[('D#water-02','LATEST')]['lastSeenAt'],988)
        self.assertEqual(len([x for x in h._table.items if x[0]=='D#water-02' and x[1].startswith('H#')]),1)
    def test_partial_write_retry_repairs_and_keeps_canonical_time(self):
        d=h.validate_telemetry(payload(),1000);h.store_diagnostics(d,1000)
        del h._table.items[('D#water-02','LATEST')]
        h.store_diagnostics(h.validate_telemetry(payload(),1060),1060)
        self.assertEqual(h._table.items[('D#water-02','LATEST')]['lastSeenAt'],988)
    def test_old_packet_does_not_replace_latest(self):
        p=payload();h.store_diagnostics(h.validate_telemetry(p,1000),1000)
        p['children'][0]['seq']=2;p['children'][0]['seenAgeMs']=120000
        h.store_diagnostics(h.validate_telemetry(p,1010),1010)
        self.assertEqual(h._table.items[('D#water-02','LATEST')]['seq'],3)
    def test_invalid_types_and_wrong_tank_rejected(self):
        for mutate in [lambda p:p.update(uptimeMs=True),lambda p:p['children'][0]['sensors'][0].update(tankId='tank-1'),lambda p:p['children'][0].update(rssi=float('nan')),lambda p:p.update(radioOk=1)]:
            p=payload();mutate(p)
            with self.assertRaises(ValueError):h.validate_telemetry(p,1000)
    def test_unknown_fields_not_persisted(self):
        p=payload();p['password']='secret';d=h.validate_telemetry(p,1000);self.assertNotIn('password',d[0])
if __name__=='__main__':unittest.main()
