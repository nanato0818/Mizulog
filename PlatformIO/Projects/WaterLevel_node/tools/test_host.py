#!/usr/bin/env python3
"""Host tests + local AWS contract checks. No network, no device access."""
from pathlib import Path
import importlib.util
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
inc=Path.home()/'Library/Caches/WaterLevel/production-build/.pio/libdeps/water_parent/ArduinoJson/src'
if not inc.is_dir(): raise SystemExit('Run tools/build_cached.py first to install pinned libraries.')
with tempfile.TemporaryDirectory() as temp:
    for test in ['distance_reader_test','production_test','upload_schedule_test','runtime_config_test','level_policy_test','ota_policy_test','queue_policy_test','diagnostic_protocol_test','radio_health_test']:
        exe=Path(temp)/test
        subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I'+str(root/'include'),'-I'+str(inc),str(root/'test'/f'{test}.cpp'),'-o',str(exe)],check=True)
        output=subprocess.run([str(exe)],capture_output=True,text=True,check=True)
        print(test+': PASS')
        if test=='production_test': samples=[json.loads(line) for line in output.stdout.splitlines()]

backend=root.parents[2]/'WaterLevel/backend'
spec=importlib.util.spec_from_file_location('public_api',backend/'handler-console.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
class ConditionalError(Exception):
    response={'Error':{'Code':'ConditionalCheckFailedException'}}
class Table:
    def __init__(self): self.items={};self.fail_history=False
    def put_item(self,Item,ConditionExpression,**kw):
        if self.fail_history and Item['sk'].startswith('H#'): raise RuntimeError('simulated history failure')
        key=(Item['pk'],Item['sk']);old=self.items.get(key)
        if old and (ConditionExpression=='attribute_not_exists(pk)' or old['measuredAt']>=Item['measuredAt']): raise ConditionalError()
        self.items[key]=dict(Item)
    def get_item(self,Key,**kw):
        item=self.items.get((Key['pk'],Key['sk']));return {'Item':item} if item else {}
def post(body):
    return api.handler({'requestContext':{'http':{'method':'POST'}},'rawPath':'/measurements','body':json.dumps(body)},None)
class Contract(unittest.TestCase):
    def setUp(self): api._table=Table();self.now=1800000000;self.clock=patch.object(api.time,'time',return_value=self.now);self.clock.start()
    def tearDown(self): self.clock.stop()
    def test_three_real_sensor_samples_and_duplicate(self):
        for body in samples:
            self.assertEqual(post(body)['statusCode'],201)
            self.assertEqual(post(body)['statusCode'],200)
        self.assertEqual(len(api._table.items),6)
    def test_failed_history_repaired_by_identical_retry(self):
        api._table.fail_history=True;self.assertEqual(post(samples[0])['statusCode'],500)
        api._table.fail_history=False;self.assertEqual(post(samples[0])['statusCode'],201)
        self.assertEqual(len(api._table.items),2)
    def test_delayed_upload_does_not_replace_newer_latest(self):
        post(samples[0]);old=dict(samples[0],measuredAt=self.now-600,percent=25)
        self.assertEqual(post(old)['statusCode'],201)
        self.assertEqual(api._table.items[('tank-1','LATEST')]['percent'],50)
    def test_invalid_or_untimed_sample_rejected(self):
        for change in [dict(measuredAt=0),dict(measuredAt=self.now-86401),dict(percent=None),dict(tankId='tank-4')]:
            self.assertEqual(post(dict(samples[0],**change))['statusCode'],400)
unittest.main(verbosity=2)
