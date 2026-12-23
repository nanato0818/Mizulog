"""WaterLevel API. Read: public water telemetry only; write: API Gateway AWS_IAM only."""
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
            'body': json.dumps(body, default=lambda n: float(n) if isinstance(n, Decimal) else str(n))}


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


def handler(event, context):
    try:
        method = event['requestContext']['http']['method']
        path = event.get('rawPath', '')
        auth = event['requestContext'].get('authorizer', {})
        now = int(time.time())
        if method == 'POST' and path == '/measurements':
            if not auth.get('iam', {}).get('userArn'):
                return reply(403, {'message': 'AWS IAM authentication required'})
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
                               'stale': item is None or now - int(item['measuredAt']) > 1800})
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
