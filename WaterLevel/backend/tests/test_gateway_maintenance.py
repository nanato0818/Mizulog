import unittest
from unittest.mock import patch
from test_console import h
from test_runtime import RuntimeTests as _RuntimeTests

event = _RuntimeTests.ev
del _RuntimeTests

class GatewayMaintenance(unittest.TestCase):
    ev = event

    def setUp(self):
        self.now = 1800000000
        self.body = dict(deviceId='gateway-01', boot=10, confirmedAt=self.now, action='radio')
        self.latest = dict(bootId=10, otaStatus='unified', otaBuild=13, maintDone=0,
                           lastSeenAt=self.now, uptimeMs=70000)
        self.db = self.enterContext(patch.object(h, 'table')).return_value
        self.db.get_item.return_value = {'Item':self.latest}

    def submit(self, **changes):
        return h.runtime_request(self.ev('POST',dict(self.body,**changes)), self.now,'POST')['statusCode']

    def test_invalid_boot_stale_unsupported(self):
        self.assertEqual(self.submit(boot=11),409)
        self.assertEqual(self.submit(confirmedAt=self.now-61),409)
        for key,value in [('uptimeMs',59999),('lastSeenAt',self.now-151),('otaBuild',12)]:
            with patch.dict(self.latest,{key:value}):
                self.assertEqual(self.submit(),409)
        self.db.put_item.assert_not_called()

    def test_control(self):
        for action in ('radio','reboot'):
            self.assertEqual(self.submit(action=action),202)
            args=self.db.put_item.call_args.kwargs
            self.assertEqual(args['Item']['action'],action)
            self.assertEqual(args['ExpressionAttributeValues'][':limit'],self.now-180)
        with patch.object(h,'conditional_put',return_value=False):
            self.assertEqual(self.submit(),409)

    def test_no_anonymous_or_device_command(self):
        self.assertEqual(h.handler(self.ev('POST',self.body,admin=False),None)['statusCode'],401)
        self.assertIn(h.handler(self.ev('POST',self.body,device=True),None)['statusCode'],[401,404])
        self.db.put_item.assert_not_called()
