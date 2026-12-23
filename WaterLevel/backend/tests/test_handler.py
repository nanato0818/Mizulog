import importlib.util
import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch
spec = importlib.util.spec_from_file_location('handler', Path(__file__).parents[1] / 'handler.py')
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)

class ConditionalError(Exception):
    response = {'Error': {'Code': 'ConditionalCheckFailedException'}}
class FakeTable:
    def __init__(self): self.items = {}
    def get_item(self, Key, **kwargs): return {'Item': self.items.get((Key['pk'],Key['sk']))} if (Key['pk'],Key['sk']) in self.items else {}
    def put_item(self, Item, ConditionExpression, **kwargs):
        key = (Item['pk'],Item['sk']); old = self.items.get(key)
        if old and ('attribute_not_exists(pk)' == ConditionExpression or old['measuredAt'] >= Item['measuredAt']): raise ConditionalError()
        self.items[key] = dict(Item)

def event(method='GET', path='/tanks', auth=None, body=None):
    return {'requestContext': {'http': {'method':method}, 'authorizer':auth or {}}, 'rawPath':path, 'body':json.dumps(body or {})}
JWT={'jwt':{'claims':{'token_use':'access'}}}
IAM={'iam':{'userArn':'arn:aws:sts::123:assumed-role/test/owner'}}
class Tests(unittest.TestCase):
    def setUp(self): api._table = FakeTable(); self.now=int(time.time())
    def post(self, **change):
        body={'tankId':'tank-1','percent':45,'measuredAt':self.now,'source':'test'};body.update(change)
        return api.handler(event('POST','/measurements',IAM,body),None)
    def test_read_does_not_require_login(self):
        self.assertEqual(api.handler(event(),None)['statusCode'],200)
    def test_app_cannot_write(self):
        self.assertEqual(api.handler(event('POST','/measurements',body={}),None)['statusCode'],403)
        self.assertEqual(api.handler(event('POST','/measurements',JWT,{}),None)['statusCode'],403)
    def test_empty_is_unknown_not_zero(self):
        response=json.loads(api.handler(event(auth=JWT),None)['body'])
        self.assertEqual(len(response['tanks']),3)
        self.assertTrue(all(x['latest'] is None and x['stale'] for x in response['tanks']))
    def test_ingest_and_read(self):
        self.assertEqual(self.post()['statusCode'],201)
        data=json.loads(api.handler(event(auth=JWT),None)['body'])['tanks'][0]
        self.assertEqual(data['latest']['percent'],45)
        self.assertEqual(data['latest']['source'],'test')
        self.assertFalse(data['stale'])
    def test_old_event_does_not_replace_latest(self):
        self.post();self.post(percent=10,measuredAt=self.now-100)
        self.assertEqual(api._table.items[('tank-1','LATEST')]['percent'],45)
        self.assertEqual(len(api._table.items),3)
    def test_duplicate_is_idempotent(self):
        self.post();self.assertEqual(self.post()['statusCode'],200)
        self.assertEqual(len(api._table.items),2)
    def test_invalid_values_are_rejected(self):
        for value in [-1,101,float('nan'),float('inf'),True,'45',None]:
            with self.subTest(value=value):self.assertEqual(self.post(percent=value)['statusCode'],400)
        for change in [{'tankId':'tank-4'},{'source':'demo'},{'measuredAt':self.now+1000},{'measuredAt':self.now-90000},{'distanceMm':-5}]:
            self.assertEqual(self.post(**change)['statusCode'],400)
    def test_expired_latest_marked_stale(self):
        self.post(measuredAt=self.now-1900)
        data=json.loads(api.handler(event(auth=JWT),None)['body'])
        self.assertTrue(data['tanks'][0]['stale'])
    def test_retry_repairs_history_after_write_failure(self):
        original=api._table.put_item
        def fail_history(**kwargs):
            if kwargs['Item']['sk'].startswith('H#'):raise RuntimeError('network')
            original(**kwargs)
        with patch.object(api._table,'put_item',side_effect=fail_history):self.assertEqual(self.post()['statusCode'],500)
        self.assertEqual(self.post()['statusCode'],201)
        self.assertEqual(len(api._table.items),2)
if __name__ == '__main__': unittest.main()
