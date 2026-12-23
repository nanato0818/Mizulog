import importlib.util,unittest,copy,os,json
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('notifications',Path(__file__).parents[1]/'notifications.py')
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
class Conditional(Exception):response={'Error':{'Code':'ConditionalCheckFailedException'}}
class Table:
 def __init__(self):self.items={}
 def get_item(self,Key,**kw):
  item=self.items.get((Key['pk'],Key['sk']));return {'Item':copy.deepcopy(item)} if item else {}
 def put_item(self,Item,ConditionExpression='',ExpressionAttributeValues=None):
  key=(Item['pk'],Item['sk']);old=self.items.get(key);values=ExpressionAttributeValues or {}
  if ConditionExpression=='attribute_not_exists(pk)' and old:raise Conditional()
  for field in ['revision','version']:
   if ConditionExpression==f'{field} = :{field}' and (not old or old.get(field)!=values[':'+field]):raise Conditional()
  if 'lastSentAt < :before' in ConditionExpression and old and old['lastSentAt']>=values[':before']:raise Conditional()
  self.items[key]=copy.deepcopy(Item)
class Rejected(Exception):response={'ResponseMetadata':{'HTTPStatusCode':429}}
class SNS:
 def __init__(self):self.sent=[];self.fail=False
 def create_platform_endpoint(self,**kw):return {'EndpointArn':'arn:test:endpoint'}
 def set_endpoint_attributes(self,**kw):pass
 def publish(self,**kw):
  if self.fail:raise Rejected()
  self.sent.append(kw);return {'MessageId':'message'}
class Tests(unittest.TestCase):
 def setUp(self):self.table=Table();self.sns=SNS()
 def body(self,**kw):return {'installationId':'a'*32,'enabled':True,'repeat':True,'disconnected':True,'debugMode':False,'threshold':30,'names':['A','B','C'],'deviceToken':'d'*64,'platform':'APNS_SANDBOX',**kw}
 def request(self,body=None,secret='b'*64,path='/app/notifications/register',now=100):
  ev={'rawPath':path,'headers':{'x-installation-secret':secret},'requestContext':{'http':{'method':'POST'}},'body':json.dumps(body or self.body())}
  with patch.dict(os.environ,{'APNS_SANDBOX_PLATFORM_APPLICATION_ARN':'arn:test:app'}):return n.notification_request(ev,table=self.table,sns=self.sns,now=now)
 def pref(self,**kw):return {'pk':'N#SUBSCRIPTIONS','sk':'a'*32,'enabled':True,'debugMode':False,'repeat':True,'disconnected':True,'threshold':30,'names':['A','B','C'],'createdAt':0,'activatedAt':0,'expiresAt':999999,'revision':'pref1','endpointArn':'arn:endpoint','platform':'APNS_SANDBOX',**kw}
 def run_once(self,pref,sample,now):
  self.table.items[(pref['pk'],pref['sk'])]=copy.deepcopy(pref)
  return n.evaluate(self.table,self.sns,pref,{'tank-1':sample,'tank-2':{'percent':90,'measuredAt':now},'tank-3':{'percent':90,'measuredAt':now}},now)
 def sample(self,percent,now):return {'percent':percent,'measuredAt':now,'source':'sensor'}
 def test_registration_auth_optout_and_no_plain_secret(self):
  self.assertEqual(self.request()['statusCode'],200)
  pref=self.table.items[('N#SUBSCRIPTIONS','a'*32)];self.assertNotIn('secret',pref)
  self.assertNotIn('b'*64,json.dumps(pref))
  self.assertEqual(self.request(secret='c'*64)['statusCode'],401)
  body=self.body(enabled=False);body.pop('deviceToken');self.assertEqual(self.request(body)['statusCode'],200)
  self.assertFalse(self.table.items[('N#SUBSCRIPTIONS','a'*32)]['enabled'])
 def test_missing_apns_config_fails_honestly(self):
  ev={'rawPath':'/app/notifications/register','headers':{'x-installation-secret':'b'*64},'requestContext':{'http':{'method':'POST'}},'body':json.dumps(self.body())}
  with patch.dict(os.environ,{'APNS_SANDBOX_PLATFORM_APPLICATION_ARN':''}):self.assertEqual(n.notification_request(ev,table=self.table,sns=self.sns,now=100)['statusCode'],503)
 def test_low_repeat_recovery_and_new_episode(self):
  p=self.pref();self.assertEqual(self.run_once(p,self.sample(20,2000),2000),1)
  self.assertEqual(self.run_once(p,self.sample(20,2060),2060),0)
  self.assertEqual(self.run_once(p,self.sample(20,9200),9200),1)
  self.assertEqual(self.run_once(p,self.sample(80,9260),9260),0)
  self.assertEqual(self.run_once(p,self.sample(20,9320),9320),0)
  for t in (9400,9460,9520):
   self.assertEqual(self.run_once(p,self.sample(80,t),t),0)
  self.assertEqual(self.run_once(p,self.sample(20,9580),9580),1)
 def test_tank_three_fluctuation_and_duplicate_recovery_samples(self):
  p=self.pref(threshold=10,repeat=False)
  for i,value in enumerate([0,18.9,0,35.2,18.9,0]):
   t=2000+300*i
   self.assertEqual(self.run_once(p,self.sample(value,t),t),int(i==0))
  for t in [3900,3960,4020]:
   self.assertEqual(self.run_once(p,self.sample(19,3900),t),0)
  self.assertEqual(self.run_once(p,self.sample(0,4100),4100),0)
 def test_outage_and_estimate_do_not_rearm_low_alert(self):
  p=self.pref(repeat=False)
  for t,value in [(2000,0),(2300,90),(2600,90)]:
   self.assertEqual(self.run_once(p,self.sample(value,t),t),int(t==2000))
  self.assertEqual(self.run_once(p,None,5000),1)
  for t in [5010,5040,5070]:
   sample=dict(self.sample(100,t),measurementStatus='estimated_full',inferredUntil=5200)
   self.assertEqual(self.run_once(p,sample,t),0)
  self.assertEqual(self.run_once(p,self.sample(0,5100),5100),0)
 def test_repeat_disabled_and_outage_once_until_recovery(self):
  p=self.pref(repeat=False)
  self.assertEqual(self.run_once(p,self.sample(20,2000),2000),1)
  self.assertEqual(self.run_once(p,self.sample(20,10000),10000),0)
  self.assertEqual(self.run_once(p,None,12000),1)
  self.assertEqual(self.run_once(p,None,20000),0)
  self.assertEqual(self.run_once(p,self.sample(80,20001),20001),0)
  self.assertEqual(self.run_once(p,None,22000),1)
 def test_no_first_install_false_alarm_or_fake_low(self):
  p=self.pref(activatedAt=1000)
  self.assertEqual(self.run_once(p,None,1001),0)
  self.assertEqual(self.run_once(p,{'percent':2,'source':'test','measuredAt':2000},2000),0)
  self.assertEqual(self.run_once(p,None,2801),1)
 def test_debug_disabled_and_expired_subscriptions_never_send(self):
  for kw in [{'debugMode':True},{'enabled':False},{'expiresAt':100}]:
   self.assertEqual(self.run_once(self.pref(**kw),self.sample(1,2000),2000),0)
  self.assertFalse(self.sns.sent)
 def test_final_write_fails_after_sns_acceptance(self):
  pref=self.pref(repeat=False);sample=self.sample(0,2000)
  original=self.table.put_item
  def fail_final(Item,**kw):
   if self.sns.sent and Item['leaseUntil']==0:raise IOError('final write failed')
   original(Item=Item,**kw)
  with patch.object(self.table,'put_item',side_effect=fail_final):
   with self.assertRaises(IOError):self.run_once(pref,sample,2000)
  self.assertEqual(self.run_once(pref,sample,2121),0)
  self.assertEqual(len(self.sns.sent),1)
 def test_failed_send_backoff_then_retries_without_marking_success(self):
  p=self.pref();self.sns.fail=True
  self.assertEqual(self.run_once(p,self.sample(20,2000),2000),0)
  self.assertEqual(self.table.items[('N#ALERTS#'+'a'*32,'tank-1')]['lastSentAt'],0)
  self.sns.fail=False
  self.assertEqual(self.run_once(p,self.sample(20,2060),2060),0)
  self.assertEqual(self.run_once(p,self.sample(20,2301),2301),1)
 def test_token_cannot_be_taken_over_by_new_secret(self):
  self.assertEqual(self.request()['statusCode'],200)
  self.assertEqual(self.request(self.body(installationId='e'*32),secret='f'*64)['statusCode'],409)
 def test_test_push_is_rate_limited(self):
  self.request()
  self.assertEqual(self.request(path='/app/notifications/test',now=100)['statusCode'],202)
  self.assertEqual(self.request(path='/app/notifications/test',now=101)['statusCode'],429)
 def test_android_fcm_v1_and_case_sensitive_tokens(self):
  token='MixedCaseToken_1234567890:ABC'
  with patch.dict(os.environ,{'FCM_PLATFORM_APPLICATION_ARN':'arn:test:fcm'}):
   self.assertEqual(self.request(self.body(platform='GCM',deviceToken=token))['statusCode'],200)
   result=self.request(path='/app/notifications/test',now=200)
   self.assertEqual(result['statusCode'],202)
  message=json.loads(self.sns.sent[-1]['Message'])
  android=json.loads(message['GCM'])['fcmV1Message']['message']
  self.assertEqual(android['data']['mizulog'],'1')
  self.assertEqual(android['android'],{'priority':'high','ttl':'300s'})
  self.assertNotIn('notification',android)
  self.assertNotIn('MessageAttributes',self.sns.sent[-1])
  with patch.dict(os.environ,{'FCM_PLATFORM_APPLICATION_ARN':'arn:test:fcm'}):
   self.assertEqual(self.request(self.body(platform='GCM',deviceToken=token.lower(),installationId='e'*32),secret='f'*64)['statusCode'],200)
if __name__=='__main__':unittest.main()
