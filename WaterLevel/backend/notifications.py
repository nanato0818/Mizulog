"""Mizulog APNs via SNS. The scheduler works without a running phone app."""
import base64, hashlib, hmac, json, math, os, re, time, uuid
from decimal import Decimal
TANK_IDS=('tank-1','tank-2','tank-3')
STALE_SECONDS=1800
REPEAT_SECONDS=7200
RECOVERY_SAMPLES=3

def response(status,body):
 return {'statusCode':status,'headers':{'content-type':'application/json','cache-control':'no-store'},'body':json.dumps(body)}

def clients():
 import boto3
 from botocore.config import Config
 return boto3.resource('dynamodb').Table(os.environ['TABLE_NAME']),boto3.client('sns',config=Config(retries={'total_max_attempts':1}))

def conditional_error(error):
 return getattr(error,'response',{}).get('Error',{}).get('Code')=='ConditionalCheckFailedException'

def auth_matches(row,secret):
 return bool(row and isinstance(secret,str) and re.fullmatch(r'[0-9a-f]{64}',secret) and hmac.compare_digest(row.get('secretHash',''),hashlib.sha256(secret.encode()).hexdigest()))

def read_body(event):
 raw=event.get('body') or '{}'
 if event.get('isBase64Encoded'):raw=base64.b64decode(raw,validate=True).decode()
 if len(raw)>4096:raise ValueError('Payload too large')
 body=json.loads(raw)
 if not isinstance(body,dict):raise ValueError('Expected object')
 return body

def preferences(body):
 for flag in ['enabled','repeat','disconnected','debugMode']:
  if not isinstance(body.get(flag),bool):raise ValueError('Invalid setting')
 n=body.get('threshold')
 if isinstance(n,bool) or not isinstance(n,int) or not 0<=n<=100:raise ValueError('Invalid threshold')
 names=body.get('names')
 if not isinstance(names,list) or len(names)!=3 or any(not isinstance(v,str) or not v.strip() or len(v)>20 for v in names):raise ValueError('Invalid names')
 return {k:body[k] for k in ['enabled','repeat','disconnected','debugMode','threshold','names']}

def publish(sns,subscription,title,body,tank=None):
 payload={'aps':{'alert':{'title':title,'body':body},'sound':'default'},'mizulog':{'tankId':tank}}
 platform=subscription['platform']
 if platform=='GCM':
  payload={'fcmV1Message':{'message':{'data':{'mizulog':'1','title':title,'body':body,'tankId':tank or ''},'android':{'priority':'high','ttl':'300s'}}}}
  return sns.publish(TargetArn=subscription['endpointArn'],MessageStructure='json',Message=json.dumps({'default':body,'GCM':json.dumps(payload,ensure_ascii=False)},ensure_ascii=False))
 return sns.publish(TargetArn=subscription['endpointArn'],MessageStructure='json',
  Message=json.dumps({'default':body,platform:json.dumps(payload,ensure_ascii=False)},ensure_ascii=False),
  MessageAttributes={'AWS.SNS.MOBILE.APNS.PUSH_TYPE':{'DataType':'String','StringValue':'alert'},'AWS.SNS.MOBILE.APNS.PRIORITY':{'DataType':'String','StringValue':'10'},'AWS.SNS.MOBILE.APNS.TTL':{'DataType':'String','StringValue':'300'}})

def notification_request(event,context=None,*,table=None,sns=None,now=None):
 try:
  if table is None:table,sns=clients()
  now=int(time.time()) if now is None else now
  if event.get('requestContext',{}).get('http',{}).get('method')!='POST':return response(405,{'message':'Method not allowed'})
  body=read_body(event);installation=body.get('installationId','')
  if not isinstance(installation,str) or not re.fullmatch(r'[0-9a-f]{32}',installation):raise ValueError('Invalid installation')
  secret=(event.get('headers') or {}).get('x-installation-secret','')
  if not isinstance(secret,str) or not re.fullmatch(r'[0-9a-f]{64}',secret):return response(401,{'message':'Registration required'})
  key={'pk':'N#SUBSCRIPTIONS','sk':installation};old=table.get_item(Key=key,ConsistentRead=True).get('Item')
  if old and not auth_matches(old,secret):return response(401,{'message':'Registration required'})
  path=event.get('rawPath','')
  if path=='/app/notifications/test':
   if not old or not old.get('endpointArn'):return response(409,{'message':'通知を有効にしてください。'})
   # An atomic claim prevents repeated test requests from flooding APNs.
   claim={'pk':'N#ALERTS#'+installation,'sk':'TEST','lastSentAt':now,'expiresAt':now+86400}
   try:table.put_item(Item=claim,ConditionExpression='attribute_not_exists(lastSentAt) OR lastSentAt < :before',ExpressionAttributeValues={':before':now-60})
   except Exception as e:
    if conditional_error(e):return response(429,{'message':'1分後にお試しください。'})
    raise
   publish(sns,old,'Mizulog','テスト通知です。')
   return response(202,{'accepted':True})
  if path!='/app/notifications/register':return response(404,{'message':'Not found'})
  pref=preferences(body)
  # Opt-out must work without a fresh APNs token or an SNS platform application.
  if not pref['enabled'] or pref['debugMode']:
   if old:
    item={**old,**pref,'updatedAt':now,'revision':uuid.uuid4().hex,'expiresAt':now+365*86400}
    table.put_item(Item=item,ConditionExpression='revision = :revision',ExpressionAttributeValues={':revision':old['revision']})
   return response(200,{'registered':bool(old),'active':False})
  platform=body.get('platform')
  env={'APNS':'APNS_PLATFORM_APPLICATION_ARN','APNS_SANDBOX':'APNS_SANDBOX_PLATFORM_APPLICATION_ARN','GCM':'FCM_PLATFORM_APPLICATION_ARN'}.get(platform)
  app=os.environ.get(env or '', '')
  if not app:return response(503,{'message':'通知の配信設定がまだ完了していません。'})
  token=body.get('deviceToken','')
  token_pattern=r'[A-Za-z0-9_:.-]{20,2048}' if platform=='GCM' else r'[0-9a-fA-F]{32,512}'
  if not isinstance(token,str) or not re.fullmatch(token_pattern,token):raise ValueError('Invalid device token')
  # A token identifies one installation; another secret must never take it over.
  normalized_token=token if platform=='GCM' else token.lower()
  token_hash=hashlib.sha256((platform+normalized_token).encode()).hexdigest()
  owner_key={'pk':'N#TOKEN','sk':token_hash}
  owner=table.get_item(Key=owner_key,ConsistentRead=True).get('Item')
  if owner and owner.get('installationId')!=installation:return response(409,{'message':'通知の登録情報を確認してください。'})
  if not owner:
   try:table.put_item(Item={**owner_key,'installationId':installation,'expiresAt':now+365*86400},ConditionExpression='attribute_not_exists(pk)')
   except Exception as e:
    if conditional_error(e):return response(409,{'message':'再度お試しください。'})
    raise
  endpoint=sns.create_platform_endpoint(PlatformApplicationArn=app,Token=token)['EndpointArn']
  sns.set_endpoint_attributes(EndpointArn=endpoint,Attributes={'Enabled':'true'})
  item={**key,**pref,'secretHash':hashlib.sha256(secret.encode()).hexdigest(),'endpointArn':endpoint,'platform':platform,
    'createdAt':old.get('createdAt',now) if old else now,'activatedAt':old.get('activatedAt',now) if old and old.get('enabled') and not old.get('debugMode') else now,
    'updatedAt':now,'revision':uuid.uuid4().hex,'expiresAt':now+365*86400}
  opts={'ConditionExpression':'revision = :revision','ExpressionAttributeValues':{':revision':old['revision']}} if old else {'ConditionExpression':'attribute_not_exists(pk)'}
  table.put_item(Item=item,**opts)
  return response(200,{'registered':True,'active':True})
 except (ValueError,TypeError,KeyError,UnicodeDecodeError):return response(400,{'message':'通知設定を確認してください。'})
 except Exception as e:
  if conditional_error(e):return response(409,{'message':'再度お試しください。'})
  print(json.dumps({'notificationError':type(e).__name__}))
  return response(503,{'message':'通知を登録できませんでした。'})

def valid_measurement(sample,now,stale_seconds):
 valid=bool(sample and sample.get('source','sensor')=='sensor' and isinstance(sample.get('percent'),(int,float,Decimal)) and not isinstance(sample.get('percent'),bool) and math.isfinite(float(sample['percent'])) and 0<=sample['percent']<=100 and 0<=now-int(sample.get('measuredAt',0))<=stale_seconds)
 if valid and sample.get('measurementStatus')=='estimated_full' and now>=int(sample.get('inferredUntil',0)):valid=False
 return valid

def classify(sample,pref,now,stale_seconds=STALE_SECONDS):
 if valid_measurement(sample,now,stale_seconds):return 'low' if sample['percent']<=pref['threshold'] else None
 # No immediate outage alert on first registration with no live data.
 if pref['disconnected'] and now-int(pref.get('activatedAt',pref['createdAt']))>=stale_seconds:return 'offline'
 return None

def evaluate(table,sns,pref,samples,now,thresholds=None):
 if not pref.get('enabled') or pref.get('debugMode') or int(pref.get('expiresAt',0))<=now:return 0
 sent=0
 for i,tank in enumerate(TANK_IDS):
  sample=samples.get(tank);kind=classify(sample,pref,now,(thresholds or {}).get(tank,STALE_SECONDS))
  key={'pk':'N#ALERTS#'+pref['sk'],'sk':tank}
  old=table.get_item(Key=key,ConsistentRead=True).get('Item') or {}
  if int(old.get('leaseUntil',0))>now:continue
  # Track the low-water episode independently of communication alerts.
  active=old.get('lowActive',old.get('kind')=='low')
  low_sent=old.get('lowSentAt',old.get('lastSentAt',0) if active else 0)
  count=old.get('recoveryCount',0)
  last=old.get('lastLevelAt',0)
  if valid_measurement(sample,now,(thresholds or {}).get(tank,STALE_SECONDS)):
   stamp=int(sample['measuredAt'])
   if stamp<last:continue
   if kind=='low':
    active=True
    count=0
   elif active and stamp>last:
    count=count+1 if sample.get('measurementStatus')!='estimated_full' else 0
    if count>=RECOVERY_SAMPLES:
     active=False
     low_sent=count=0
   if active or old.get('lowActive'):last=stamp
  else:
   count=0
  state={'lowActive':active,'lowSentAt':low_sent,'recoveryCount':count,'lastLevelAt':last}
  changed=old.get('kind')!=kind
  due=kind is not None and (changed or not old.get('lastSentAt') or (kind=='low' and pref['repeat'] and now-int(old['lastSentAt'])>=REPEAT_SECONDS))
  if kind=='low':due=not low_sent or (pref['repeat'] and now-low_sent>=REPEAT_SECONDS)
  tracking_changed=(active or old.get('lowActive')) and any(old.get(k)!=v for k,v in state.items())
  if not changed and not due and not tracking_changed:continue
  claim={**key,**state,'kind':kind,'lastSentAt':0 if changed else old.get('lastSentAt',0),'version':uuid.uuid4().hex,'leaseUntil':now+120,'expiresAt':now+90*86400}
  opts={'ConditionExpression':'version = :version','ExpressionAttributeValues':{':version':old['version']}} if old else {'ConditionExpression':'attribute_not_exists(pk)'}
  try:table.put_item(Item=claim,**opts)
  except Exception as e:
   if conditional_error(e):continue
   raise
  match={'ConditionExpression':'version = :version','ExpressionAttributeValues':{':version':claim['version']}}
  current=table.get_item(Key={'pk':'N#SUBSCRIPTIONS','sk':pref['sk']},ConsistentRead=True).get('Item') if due else None
  if current and current.get('revision')==pref['revision'] and current.get('enabled') and not current.get('debugMode'):
   previous=claim.copy()
   claim['lastSentAt']=now
   if kind=='low':claim['lowSentAt']=now
   # SNS has no idempotency key for a mobile endpoint. Reserve this episode
   # durably before publish, including against workers with expired leases.
   claim['version']=uuid.uuid4().hex
   table.put_item(Item=claim,**match)
   match['ExpressionAttributeValues']={':version':claim['version']}
   title='水が少なくなっています' if kind=='low' else '測定が途切れています'
   body=f"{pref['names'][i]}：残量 {round(float(sample['percent']))}%" if kind=='low' else f"{pref['names'][i]}の測定データが届いていません。"
   try:
    publish(sns,pref,title,body,tank)
    sent+=1
   except Exception as error:
    status=getattr(error,'response',{}).get('ResponseMetadata',{}).get('HTTPStatusCode',0)
    if 400<=status<500 and status!=408:
     claim['lastSentAt']=previous['lastSentAt']
     claim['lowSentAt']=previous['lowSentAt']
    print(json.dumps({'pushError':type(error).__name__}))
    claim['leaseUntil']=now+300
    table.put_item(Item=claim,**match)
    continue
  claim['leaseUntil']=0
  table.put_item(Item=claim,**match)
 return sent

def dispatcher(event,context,*,table=None,sns=None,now=None):
 if table is None:table,sns=clients()
 now=int(time.time()) if now is None else now
 samples={tank:table.get_item(Key={'pk':tank,'sk':'LATEST'},ConsistentRead=True).get('Item') for tank in TANK_IDS}
 thresholds={}
 for tank in TANK_IDS:
  child="water-02" if tank=="tank-3" else "water-01"
  d=table.get_item(Key={"pk":"D#"+child,"sk":"LATEST"},ConsistentRead=True).get("Item") or {}
  thresholds[tank]=max(STALE_SECONDS,int(d.get("periodSec",30))*3+120)
 count=0;cursor=None
 while True:
  options={'KeyConditionExpression':'pk = :pk','ExpressionAttributeValues':{':pk':'N#SUBSCRIPTIONS'},'ConsistentRead':True,'Limit':100}
  if cursor:options['ExclusiveStartKey']=cursor
  result=table.query(**options)
  for pref in result.get('Items',[]):count+=evaluate(table,sns,pref,samples,now,thresholds)
  cursor=result.get('LastEvaluatedKey')
  if not cursor:break
 return {'sent':count}
