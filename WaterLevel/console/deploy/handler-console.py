"""WaterLevel API. Public water telemetry read/write API; HTTPS and input validation remain enabled."""
import base64
import json
import math
import os
import time
from decimal import Decimal

TANKS = ('tank-1', 'tank-2', 'tank-3')
PLACE = {'tank-1': 'A', 'tank-2': 'A', 'tank-3': 'B'}
_table = None


def table():
    global _table
    if _table is None:
        import boto3
        _table = boto3.resource('dynamodb').Table(os.environ['TABLE_NAME'])
    return _table


def reply(code, body):
    return {'statusCode': code, 'headers': {'content-type': 'application/json', 'cache-control': 'no-store'},
            'body': json.dumps(body, default=lambda n: (int(n) if n == n.to_integral_value() else float(n)) if isinstance(n, Decimal) else str(n))}


def number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError('Invalid numeric value')
    return value


def validate(body, now):
    tank = body.get('tankId')
    if tank not in TANKS:
        raise ValueError('Unknown tankId')
    percent = number(body.get('percent'), 0, 100)
    # Timestamp is UTC epoch seconds; reject expired or future samples.
    measured = int(number(body.get('measuredAt'), now - 86400, now + 300))
    source = body.get('source', 'sensor')
    if source not in ('sensor', 'test'):
        raise ValueError('source must be sensor or test')
    sample = {'tankId': tank, 'place': PLACE[tank], 'percent': Decimal(str(percent)),
              'measuredAt': measured, 'receivedAt': now, 'source': source}
    if 'distanceMm' in body:
        sample['distanceMm'] = Decimal(str(number(body['distanceMm'], 0, 10000)))
    return sample


def validate_calibration(points):
    if not isinstance(points, list) or not 2 <= len(points) <= 8:
        raise ValueError('2〜8個の校正点が必要です')
    result = [{'mm': number(p.get('mm'), 30, 4500), 'percent': number(p.get('percent'), 0, 100)} for p in points]
    if result[0]['percent'] != 100 or result[-1]['percent'] != 0:
        raise ValueError('満水100％から空0％の順に指定してください')
    for a, b in zip(result, result[1:]):
        if a['mm'] >= b['mm'] or a['percent'] <= b['percent']:
            raise ValueError('距離が長くなる順・残量が小さくなる順に指定してください')
    return result


def device_authorized(event):
    import hashlib, hmac
    token = (event.get('headers') or {}).get('authorization', '')
    expected = os.environ.get('CALIBRATION_DEVICE_TOKEN_SHA256', '')
    return bool(expected and token.startswith('Bearer ') and hmac.compare_digest(hashlib.sha256(token[7:].encode()).hexdigest(), expected))


def calibration_passcode_authorized(event):
    import hashlib, hmac
    headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
    code = headers.get('x-calibration-passcode', '')
    expected = os.environ.get('CALIBRATION_PASSCODE_SHA256', '')
    return bool(expected and isinstance(code, str) and len(code) == 4
                and hmac.compare_digest(hashlib.sha256(code.encode()).hexdigest(), expected))


def calibration_rows():
    return [table().get_item(Key={'pk': 'C#'+id, 'sk': 'DESIRED'}, ConsistentRead=True).get('Item') for id in TANKS]


def calibration_get(now):
    rows = calibration_rows()
    devices = [table().get_item(Key={'pk':'D#'+id,'sk':'LATEST'}, ConsistentRead=True).get('Item') for id in DEVICES]
    tanks = []
    for id, desired in zip(TANKS, rows):
        report = next((d for d in devices if d and any(x['tankId'] == id for x in d.get('sensors', []))), None)
        sensor = next((x for x in (report or {}).get('sensors', []) if x['tankId'] == id), None)
        at = int(report['lastSeenAt']) - (int((sensor or {}).get('ageMs', 0))+999)//1000 if report else None
        fresh = bool(sensor and sensor.get('valid') and at and 0 <= now-at <= 120)
        current = next((c for d in devices if d and d['deviceId'] == 'gateway-01' for c in d.get('calibration', []) if c['tankId'] == id), None)
        tanks.append({'tankId': id, 'desired': clean(desired), 'current': clean(current),
                      'measurement': {'distanceMm': sensor.get('distanceMm') if sensor else None, 'measuredAt': at, 'fresh': fresh}})
    return {'tanks': tanks, 'serverTime': now}


def calibration_request(event, now, method):
    import uuid
    if method == 'GET':
        return reply(200, calibration_get(now))
    if method != 'POST':
        return reply(405, {'message': 'Method not allowed'})
    raw = event.get('body', '{}')
    if event.get('isBase64Encoded'):
        raw = base64.b64decode(raw, validate=True).decode()
    if len(raw) > 4096:
        raise ValueError('Payload too large')
    body = json.loads(raw);id = body.get('tankId')
    if id not in TANKS:
        raise ValueError('Unknown tank')
    points = validate_calibration(body.get('points'))
    expected = body.get('expectedRevision')
    if expected is not None and (not isinstance(expected, str) or len(expected)>64):
        raise ValueError('Invalid revision')
    item = {'pk': 'C#'+id, 'sk': 'DESIRED', 'tankId': id, 'points': points,
            'revision': uuid.uuid4().hex, 'requestedAt': now, 'status': 'pending'}
    options = {'ConditionExpression':'attribute_not_exists(pk)'} if expected is None else {'ConditionExpression':'revision = :revision', 'ExpressionAttributeValues':{':revision':expected}}
    if not conditional_put(item, **options):
        return reply(409, {'message': '別の画面で校正が変更されました。更新してから保存してください。'})
    return reply(202, {'accepted':True, 'calibration':clean(item)})


def calibration_device(event, now, method):
    if not device_authorized(event):
        return reply(401, {'message':'Device authentication required'})
    if method == 'GET':
        return reply(200, {'calibrations':[clean(x) for x in calibration_rows() if x], 'serverTime':now})
    if method != 'POST':
        return reply(405, {'message':'Method not allowed'})
    raw=event.get('body','{}')
    if len(raw)>2048:raise ValueError('Payload too large')
    body=json.loads(raw);id=body.get('tankId');rev=body.get('revision')
    if id not in TANKS or not isinstance(rev,str) or len(rev)!=32:raise ValueError('Invalid acknowledgement')
    current=table().get_item(Key={'pk':'C#'+id,'sk':'DESIRED'}, ConsistentRead=True).get('Item')
    if not current or current['revision']!=rev:
        return reply(409, {'message':'Superseded revision'})
    if current.get('status')!='applied':
        current.update(status='applied', appliedAt=now)
        if not conditional_put(current, ConditionExpression='revision = :revision', ExpressionAttributeValues={':revision':rev}):
            return reply(409, {'message':'Superseded revision'})
    return reply(200, {'accepted':True})


def handler(event, context):
    try:
        method = event['requestContext']['http']['method']
        path = event.get('rawPath', '')
        now = int(time.time())
        if method == 'POST' and path == '/measurements':
            raw = event.get('body', '{}')
            if event.get('isBase64Encoded'):
                raw = base64.b64decode(raw).decode('utf-8')
            if len(raw) > 4096:
                raise ValueError('Payload too large')
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError('Expected an object')
            sample = validate(body, now)
            pk = sample['tankId']
            # Same tank/timestamp is idempotent. Never replace newer latest data.
            try:
                table().put_item(Item={'pk': pk, 'sk': 'LATEST', **sample},
                                 ConditionExpression='attribute_not_exists(measuredAt) OR measuredAt < :t',
                                 ExpressionAttributeValues={':t': sample['measuredAt']})
            except Exception as error:
                if getattr(error, 'response', {}).get('Error', {}).get('Code') != 'ConditionalCheckFailedException':
                    raise
            table().put_item(Item={'pk': pk, 'sk': f"H#{sample['measuredAt']:010d}",
                                   'expiresAt': sample['measuredAt'] + 90 * 86400, **sample},
                             ConditionExpression='attribute_not_exists(pk)')
            return reply(201, {'accepted': True, 'sample': sample})
        if method == 'GET' and path == '/tanks':
            result = []
            for tank in TANKS:
                item = table().get_item(Key={'pk': tank, 'sk': 'LATEST'}, ConsistentRead=True).get('Item')
                result.append({'tankId': tank, 'place': PLACE[tank], 'latest': clean(item),
                               'stale': item is None or now - int(item['measuredAt']) > runtime_stale_seconds(tank)})
            return reply(200, {'tanks': result, 'serverTime': now})
        if method == 'GET' and path.startswith('/tanks/') and path.endswith('/history'):
            from boto3.dynamodb.conditions import Key
            tank = path.split('/')[2]
            if tank not in TANKS:
                raise ValueError('Unknown tankId')
            query = event.get('queryStringParameters') or {}
            hours = int(query.get('hours', '24'))
            if hours not in (24, 168, 720):
                raise ValueError('hours must be 24, 168 or 720')
            options = {'KeyConditionExpression': Key('pk').eq(tank) & Key('sk').between(
                f'H#{now - hours * 3600:010d}', f'H#{now + 300:010d}'),
                'ScanIndexForward': True, 'Limit': 500, 'ConsistentRead': True}
            cursor = query.get('cursor')
            if cursor:
                # A cursor can only continue the selected tank and history range.
                if not cursor.startswith('H#') or not cursor[2:].isdigit() or len(cursor) != 12:
                    raise ValueError('Invalid cursor')
                options['ExclusiveStartKey'] = {'pk': tank, 'sk': cursor}
            result = table().query(**options)
            return reply(200, {'samples': [clean(x) for x in result.get('Items', [])],
                               'cursor': result.get('LastEvaluatedKey', {}).get('sk')})
        return reply(404, {'message': 'Not found'})
    except (ValueError, TypeError, KeyError, UnicodeDecodeError) as error:
        return reply(400, {'message': str(error)})
    except Exception as error:
        if getattr(error, 'response', {}).get('Error', {}).get('Code') == 'ConditionalCheckFailedException':
            return reply(200, {'accepted': True, 'duplicate': True})
        # Do not log tokens, payloads or private details.
        print(json.dumps({'errorType': type(error).__name__, 'requestId': getattr(context, 'aws_request_id', None)}))
        return reply(500, {'message': 'Service unavailable'})


def clean(item):
    return {k: v for k, v in item.items() if k not in ('pk', 'sk', 'expiresAt')} if item else None

# Diagnostics share the existing table and IAM role; public water API stays compatible.
water_handler = handler
DEVICES = ('gateway-01', 'water-01', 'water-02')
RETENTION = 14 * 86400


def integer(v, low=0, high=2**53-1):
    n = number(v, low, high)
    if int(n) != n:
        raise ValueError('Expected integer')
    return int(n)


def boolean(v):
    if not isinstance(v, bool):
        raise ValueError('Expected boolean')
    return v


def text(v, maximum=80):
    if not isinstance(v, str) or len(v) > maximum:
        raise ValueError('Invalid text')
    return v


def boot_metadata(source, target, now):
    if source.get('bootCount') is not None:
        target['bootCount'] = integer(source['bootCount'], 1, 2**32-1)
    if 'bootJournalPersistent' in source and source['bootJournalPersistent'] is not None:
        target['bootJournalPersistent'] = boolean(source['bootJournalPersistent'])
    entries = source.get('bootEvents') or []
    if not isinstance(entries, list) or len(entries) > 4:
        raise ValueError('Invalid boot journal')
    target['bootEvents'] = []
    seen = set()
    for entry in entries:
        count = integer(entry.get('count'), 1, 2**32-1)
        if count in seen:
            raise ValueError('Duplicate boot counter')
        seen.add(count)
        at = integer(entry.get('at'), 0, now+300)
        quality = entry.get('timeQuality', 'unknown')
        if quality not in ('estimated', 'device', 'unknown') or (not at and quality != 'unknown') or (at and quality == 'unknown'):
            raise ValueError('Invalid boot timestamp')
        reason = integer(entry.get('reason'), 0, 20)
        if reason == 8:  # ESP_RST_DEEPSLEEP is never a restart event.
            continue
        target['bootEvents'].append({'bootId': integer(entry.get('bootId'), 0, 2**32-1),
                                     'count': count, 'reason': reason, 'at': at, 'timeQuality': quality})


def validate_telemetry(b, now):
    if not isinstance(b, dict) or b.get('gatewayId') != 'gateway-01':
        raise ValueError('Unknown gateway')
    g = {'deviceId': 'gateway-01', 'bootId': integer(b.get('bootId'), 0, 2**32-1),
         'seq': integer(b.get('seq'), 0, 2**32-1), 'uptimeMs': integer(b.get('uptimeMs')),
         'firmware': text(b.get('firmware'), 24), 'lastSeenAt': now}
    for name in ('radioOk', 'storageOk', 'ntpSynced'):
        g[name] = boolean(b.get(name))
    for name, low, high in [('wifiRssi', -150, 0), ('queueDepth', 0, 320), ('queueCapacity', 1, 320),
                             ('freeHeap', 0, 16000000), ('minFreeHeap', 0, 16000000),
                             ('lastHttp', -2000, 599), ('telemetryHttp', -2000, 599), ('bootCount', 0, 2**32-1)]:
        if name in b:
            g[name] = integer(b[name], low, high)
    boot_metadata(b, g, now)
    calibration = b.get('calibration', [])
    if not isinstance(calibration, list) or len(calibration) > 3:
        raise ValueError('Invalid calibration')
    g['calibration'] = []
    seen = set()
    for c in calibration:
        if c.get('tankId') not in TANKS or c['tankId'] in seen:
            raise ValueError('Invalid calibration tank')
        seen.add(c['tankId'])
        points = c.get('points', [])
        if not isinstance(points, list) or len(points) > 8:
            raise ValueError('Invalid calibration points')
        g['calibration'].append({'tankId': c['tankId'], 'ready': boolean(c.get('ready')),
                                 'points': [{'mm': number(p.get('mm'), 30, 4500), 'percent': number(p.get('percent'), 0, 100)} for p in points]})
    children = b.get('children', [])
    if not isinstance(children, list) or len(children) > 2:
        raise ValueError('Invalid children')
    result = [g]
    seen = set()
    for c in children:
        id = c.get('deviceId')
        if id not in DEVICES[1:] or id in seen:
            raise ValueError('Unknown or duplicate child')
        seen.add(id)
        age = integer(c.get('seenAgeMs'), 0, RETENTION*1000)
        child = {'deviceId': id, 'bootId': integer(c.get('bootId'), 0, 2**32-1),
                 'seq': integer(c.get('seq'), 0, 2**32-1), 'lastSeenAt': now - (age+999)//1000,
                 'rssi': number(c.get('rssi'), -160, 0), 'snr': number(c.get('snr'), -50, 50)}
        for name, low, high in [('uptimeMs', 0, 2**53-1), ('wakeCount', 0, 2**32-1),
                               ('periodSec', 1, 86400), ('configRevision', 0, 2**32-1), ('awakeSec', 0, 300), ('retryCount', 0, 3)]:
            if name in c:
                child[name] = integer(c[name], low, high)
        if 'firmware' in c:
            child['firmware'] = text(c['firmware'], 24)
        if 'sleepEnabled' in c:
            child['sleepEnabled'] = boolean(c['sleepEnabled'])
        if 'lastAck' in c:
            child['lastAck'] = None if c['lastAck'] is None else boolean(c['lastAck'])
        boot_metadata(c, child, now)
        sensors = c.get('sensors')
        wanted = ('tank-1', 'tank-2') if id == 'water-01' else ('tank-3',)
        if not isinstance(sensors, list) or len(sensors) != len(wanted):
            raise ValueError('Invalid sensors')
        child['sensors'] = []
        sensor_ids = set()
        for s in sensors:
            tank = s.get('tankId')
            if tank not in wanted or tank in sensor_ids:
                raise ValueError('Invalid sensor tank')
            sensor_ids.add(tank)
            ok = boolean(s.get('valid'))
            sensor = {'tankId': tank, 'valid': ok, 'distanceMm': number(s.get('distanceMm'), 30, 4500) if ok else None}
            for name, high in [('samples', 5), ('spreadMm', 4500), ('ageMs', 2**32-1), ('checksumErrors', 2**32-1)]:
                if name in s:
                    sensor[name] = integer(s[name], 0, high)
            child['sensors'].append(sensor)
        result.append(child)
    return result


def decimalize(obj):
    # Preserve Decimal values read from DynamoDB while converting JSON floats.
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError('Invalid numeric value')
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: decimalize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [decimalize(v) for v in obj]
    return obj


def conditional_put(item, **kwargs):
    try:
        table().put_item(Item=decimalize(item), **kwargs)
        return True
    except Exception as error:
        if getattr(error, 'response', {}).get('Error', {}).get('Code') != 'ConditionalCheckFailedException':
            raise
        return False


BOOT_RETENTION = 90 * 86400


def store_boot_events(d, now):
    for entry in d.get('bootEvents', []):
        # Counter + boot ID identifies a boot across all heartbeats and deep sleep wakes.
        identity = f"{entry['count']:010d}#{entry['bootId']:010d}"
        marker_key = {'pk': 'BOOT#'+d['deviceId'], 'sk': 'ID#'+identity}
        conditional_put({**marker_key, 'firstSeenAt': now, 'expiresAt': now+BOOT_RETENTION},
                        ConditionExpression='attribute_not_exists(pk)')
        marker = table().get_item(Key=marker_key, ConsistentRead=True)['Item']
        item = {'pk': marker_key['pk'], 'sk': f"B#{int(marker['firstSeenAt']):010d}#{identity}",
                'deviceId': d['deviceId'], **entry, 'firstSeenAt': int(marker['firstSeenAt']),
                'expiresAt': int(marker['firstSeenAt'])+BOOT_RETENTION}
        # Later clock sync may repair an unknown timestamp, but never erase a known one.
        old = table().get_item(Key={'pk': item['pk'], 'sk': item['sk']}, ConsistentRead=True).get('Item')
        if not old:
            conditional_put(item, ConditionExpression='attribute_not_exists(pk)')
        elif not old.get('at') and item['at']:
            conditional_put(item, ConditionExpression='attribute_exists(pk) AND #at = :zero',
                            ExpressionAttributeNames={'#at': 'at'}, ExpressionAttributeValues={':zero': 0})
        code = 'DEVICE_RESTARTED' if entry['count'] > 1 else 'DEVICE_FIRST_BOOT'
        conditional_put({'pk': 'EVENTS', 'sk': f"E#{int(marker['firstSeenAt']):010d}#BOOT#{d['deviceId']}#{identity}",
                         'id': 'BOOT#'+d['deviceId']+'#'+identity, 'deviceId': d['deviceId'],
                         'at': int(marker['firstSeenAt']), 'level': 'WARN' if entry['reason'] in (4,5,6,7,9) else 'INFO',
                         'code': code, 'message': '再起動記録を受信しました' if entry['count'] > 1 else '初回起動記録を受信しました',
                         'details': item, 'expiresAt': int(marker['firstSeenAt'])+RETENTION},
                        ConditionExpression='attribute_not_exists(pk)')



def read_boot_events(id, now, cursor=None):
    from boto3.dynamodb.conditions import Key
    pk = 'BOOT#'+id
    low, high = f'B#{now-BOOT_RETENTION:010d}', f'B#{now+1:010d}'
    options = {'KeyConditionExpression': Key('pk').eq(pk) & Key('sk').between(low, high),
               'ScanIndexForward': False, 'Limit': 100, 'ConsistentRead': True}
    if cursor:
        try:
            key = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
            if set(key) != {'pk','sk'} or key['pk'] != pk or not low <= key['sk'] <= high:
                raise ValueError('Invalid cursor')
        except Exception:
            raise ValueError('Invalid cursor')
        options['ExclusiveStartKey'] = key
    result = table().query(**options)
    key = result.get('LastEvaluatedKey')
    return [clean(x) for x in result.get('Items', []) if int(x.get('expiresAt', 0)) > now], base64.urlsafe_b64encode(json.dumps(key).encode()).decode() if key else None


def store_diagnostics(devices, now):
    saved = []
    for d in devices:
        store_boot_events(d, now)
        pk = 'D#' + d['deviceId']
        identity = f"{d['bootId']:010d}#{d['seq']:010d}"
        marker_key = {'pk': pk, 'sk': 'P#' + identity}
        # Claim a stable first receive time. Retrying a partially written heartbeat
        # repairs history/latest without making an old child packet look fresh.
        marker = {**marker_key, 'at': d['lastSeenAt'], 'expiresAt': now+RETENTION}
        conditional_put(marker, ConditionExpression='attribute_not_exists(pk)')
        marker = table().get_item(Key=marker_key, ConsistentRead=True)['Item']
        d['lastSeenAt'] = int(marker['at'])
        history_key = f"H#{d['lastSeenAt']:010d}#{identity}"
        conditional_put({'pk': pk, 'sk': history_key, **d, 'expiresAt': now+RETENTION},
                        ConditionExpression='attribute_not_exists(pk)')
        conditional_put({'pk': pk, 'sk': 'LATEST', **d},
                         ConditionExpression='attribute_not_exists(lastSeenAt) OR lastSeenAt < :t OR (lastSeenAt = :t AND bootId = :b AND seq < :q)',
                         ExpressionAttributeValues={':t': d['lastSeenAt'], ':b': d['bootId'], ':q': d['seq']})
        # Stable event key makes retry safe. Event content depends only on packet,
        # so concurrent writes and retries cannot erase a fault with another label.
        faulty = d.get('radioOk') is False or d.get('storageOk') is False or d.get('queueDepth', 0) >= 320 or any(not s['valid'] for s in d.get('sensors', []))
        code = 'DEVICE_FAULT' if faulty else 'DEVICE_STARTED' if d['seq'] == 1 else 'GATEWAY_REPORT' if d['deviceId'] == 'gateway-01' else 'LORA_RECEIVED'
        message = '装置から異常状態の報告がありました' if faulty else '親機の診断情報を保存しました' if d['deviceId'] == 'gateway-01' else '親機で子機の測定データを受信しました'
        event = {'id': d['deviceId']+'#'+identity, 'at': d['lastSeenAt'], 'deviceId': d['deviceId'],
                 'level': 'WARN' if faulty else 'INFO', 'code': code, 'message': message,
                 'bootId': d['bootId'], 'seq': d['seq'], 'details': d}
        conditional_put({'pk': 'EVENTS', 'sk': f"E#{d['lastSeenAt']:010d}#{event['id']}", **event,
                         'expiresAt': now+RETENTION}, ConditionExpression='attribute_not_exists(pk)')
        saved.append(d['deviceId'])
    return saved


def authorized(event):
    claims = event.get('requestContext', {}).get('authorizer', {}).get('jwt', {}).get('claims', {})
    return (claims.get('token_use') == 'access' and claims.get('client_id') == os.environ.get('CONSOLE_CLIENT_ID', '!unconfigured')
            and 'mizulog/read' in claims.get('scope', '').split())


def read_page(pk, prefix, now, query, limit):
    from boto3.dynamodb.conditions import Key
    hours = integer(int(query.get('hours', '24')), 1, 720)
    if hours not in (24, 168, 720):
        raise ValueError('hours must be 24, 168 or 720')
    low, high = f'{prefix}#{now-hours*3600:010d}', f'{prefix}#{now+1:010d}'
    options = {'KeyConditionExpression': Key('pk').eq(pk) & Key('sk').between(low, high),
               'ScanIndexForward': prefix != 'E', 'Limit': limit, 'ConsistentRead': True}
    if query.get('cursor'):
        try:
            cursor = json.loads(base64.urlsafe_b64decode(query['cursor'].encode()).decode())
        except Exception:
            raise ValueError('Invalid cursor')
        if set(cursor) != {'pk','sk'} or cursor['pk'] != pk or not isinstance(cursor['sk'], str) or not low <= cursor['sk'] <= high:
            raise ValueError('Invalid cursor')
        options['ExclusiveStartKey'] = cursor
    result = table().query(**options)
    next_key = result.get('LastEvaluatedKey')
    return [clean(x) for x in result.get('Items', []) if int(x.get('expiresAt', now+1)) > now], base64.urlsafe_b64encode(json.dumps(next_key).encode()).decode() if next_key else None


# Remote runtime settings: only explicit admin saves create a desired record.
RUNTIME_CHILDREN = ('water-01', 'water-02')
def runtime_row(id):
    return table().get_item(Key={'pk':'R#'+id,'sk':'DESIRED'},ConsistentRead=True).get('Item')

def runtime_current(id):
    row = table().get_item(Key={'pk':'D#'+id,'sk':'LATEST'},ConsistentRead=True).get('Item') or {}
    return {k:row[k] for k in ('configRevision','periodSec','sleepEnabled','awakeSec','lastSeenAt','firmware') if k in row}

def runtime_matches(desired, current):
    return bool(desired and all(current.get(k)==desired.get(k) for k in ('periodSec','sleepEnabled','awakeSec')) and current.get('configRevision')==desired['revision'])

def runtime_request(event, now, method, device=False):
    if device and not device_authorized(event):
        return reply(401, {'message':'Device authentication required'})
    if method == 'GET':
        rows=[]
        for id in RUNTIME_CHILDREN:
            desired=runtime_row(id)
            if device:
                if desired: rows.append(clean(desired))
            else:
                current=runtime_current(id)
                rows.append({'deviceId':id,'desired':clean(desired),'current':clean(current),
                    'status':'unchanged' if not desired else 'applied' if runtime_matches(desired,current) else 'waiting' if now-int(current.get('lastSeenAt',0))>max(180,int(current.get('periodSec',30))*3) else 'pending'})
        return reply(200, {'settings':rows,'serverTime':now})
    if device or method != 'POST': return reply(404, {'message':'Not found'})
    raw=event.get('body','{}')
    if event.get('isBase64Encoded'):raw=base64.b64decode(raw,validate=True).decode()
    if len(raw)>1024: raise ValueError('Payload too large')
    body=json.loads(raw); id=body.get('deviceId')
    if id not in RUNTIME_CHILDREN: raise ValueError('Unknown child')
    period=integer(body.get('periodSec'),30,86400)
    awake=integer(body.get('awakeSec'),0,300)
    sleep=boolean(body.get('sleepEnabled'))
    if awake and awake+10>=period: raise ValueError('Awake time too long')
    expected=body.get('expectedRevision')
    if expected is not None: expected=integer(expected,1,2**32-2)
    old=runtime_row(id)
    if (int(old['revision']) if old else None)!=expected:
        return reply(409, {'message':'設定が更新されています。再取得してください。'})
    revision=(int(old['revision']) if old else 0)+1
    item={'pk':'R#'+id,'sk':'DESIRED','deviceId':id,'revision':revision,'periodSec':period,'awakeSec':awake,'sleepEnabled':sleep,'requestedAt':now}
    options={'ConditionExpression':'revision = :revision','ExpressionAttributeValues':{':revision':expected}} if old else {'ConditionExpression':'attribute_not_exists(pk)'}
    if not conditional_put(item,**options): return reply(409,{'message':'設定が更新されています。再取得してください。'})
    return reply(202,{'accepted':True,'setting':clean(item)})

def runtime_stale_seconds(tank):
    id='water-02' if tank=='tank-3' else 'water-01'
    current=runtime_current(id)
    # Use the device-reported interval, never an unacknowledged desired value.
    return max(1800,int(current.get('periodSec',30))*3+120)

def handler(event, context):
    path = event.get('rawPath', '')
    method = event.get('requestContext', {}).get('http', {}).get('method')
    if path != '/telemetry' and path != '/device/calibration' and path != '/device/runtime' and path != '/app/calibration' and not path.startswith('/app/notifications/') and not path.startswith('/console/'):
        return water_handler(event, context)
    try:
        now = int(time.time())
        if path.startswith('/app/notifications/'):
            from notifications import notification_request
            return notification_request(event, context)
        if path == '/app/calibration':
            if not calibration_passcode_authorized(event):
                return reply(401, {'message': 'パスコードを確認してください。'})
            return calibration_request(event, now, method)
        if path == '/device/runtime':
            return runtime_request(event, now, method, device=True)
        if path == '/device/calibration':
            return calibration_device(event, now, method)
        if method == 'POST' and path == '/telemetry':
            raw = event.get('body', '{}')
            if event.get('isBase64Encoded'):
                raw = base64.b64decode(raw, validate=True).decode()
            if len(raw) > 16384:
                raise ValueError('Payload too large')
            devices = validate_telemetry(json.loads(raw), now)
            saved = store_diagnostics(devices, now)
            return reply(201, {'accepted': True, 'devices': saved, 'serverTime': now})
        if not authorized(event):
            return reply(401, {'message': 'Administrator login required'})
        if path == '/console/runtime':
            return runtime_request(event, now, method)
        if path == '/console/calibration':
            return calibration_request(event, now, method)
        if method != 'GET':
            return reply(404, {'message': 'Not found'})
        query = event.get('queryStringParameters') or {}
        if path == '/console/overview':
            devices = [clean(table().get_item(Key={'pk': 'D#'+id, 'sk': 'LATEST'}, ConsistentRead=True).get('Item')) for id in DEVICES]
            tanks = json.loads(water_handler({'rawPath':'/tanks', 'requestContext':{'http':{'method':'GET'}}}, context)['body'])['tanks']
            return reply(200, {'devices': [x for x in devices if x], 'tanks': tanks, 'serverTime': now})
        if path.startswith('/console/tanks'):
            return water_handler({**event, 'rawPath': path.removeprefix('/console')}, context)
        if path == '/console/restarts':
            id = query.get('device')
            if id not in DEVICES:
                raise ValueError('Unknown device')
            events, cursor = read_boot_events(id, now, query.get('cursor'))
            return reply(200, {'events': events, 'cursor': cursor, 'retentionDays': 90})
        if path == '/console/logs':
            events, cursor = read_page('EVENTS', 'E', now, {**query, 'hours':'720'}, 100)
            return reply(200, {'events': events, 'cursor': cursor})
        if path == '/console/history':
            id = query.get('device')
            if id not in DEVICES:
                raise ValueError('Unknown device')
            samples, cursor = read_page('D#'+id, 'H', now, query, 500)
            return reply(200, {'samples': samples, 'cursor': cursor})
        return reply(404, {'message': 'Not found'})
    except (ValueError, TypeError, KeyError, UnicodeDecodeError):
        return reply(400, {'message': 'Invalid diagnostic request'})
    except Exception as error:
        print(json.dumps({'errorType': type(error).__name__, 'requestId': getattr(context, 'aws_request_id', None)}))
        return reply(500, {'message': 'Service unavailable'})
