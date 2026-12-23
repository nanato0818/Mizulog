import unittest
from test_console import h

class RainTests(unittest.TestCase):
    def reports(self):
        return [{'bootId':1,'seq':seq,'lastSeenAt':at,'periodSec':300,
                 'sensors':[{'tankId':'tank-1','valid':False},{'tankId':'tank-2','valid':True}]}
                for seq,at in [(2,1700),(1,1400)]]

    def test_only_affected_tank_in_matching_rain(self):
        self.assertEqual(h.rain_hints_for_reports(self.reports(),[1800],1800,{}),{'tank-1':2700})

    def test_no_rain_stale_duplicate_recovery_and_newer_measurements(self):
        rows=self.reports()
        for records,wet,now,latest in [(rows,[],1800,{}),(rows,[900],1800,{}),(rows,[1800],4000,{}),
             ([rows[0],rows[0]],[1800],1800,{}),(rows[:1],[1800],1800,{}),
             (rows,[1800],1800,{'tank-1':1750})]:
            self.assertFalse(h.rain_hints_for_reports(records,wet,now,latest))
        rows[0]['sensors'][0]['valid']=True
        self.assertFalse(h.rain_hints_for_reports(rows,[1800],1800,{}))
