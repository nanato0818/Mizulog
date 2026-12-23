import {test} from 'node:test';import assert from 'node:assert/strict';import {health,csv,chartPoints,alerts,escapeHtml,filterLogs} from '../src/model.js';
test('sleeping child is healthy within configured period; stops after missed reports',()=>{const d={deviceId:'water-01',lastSeenAt:1000,periodSec:600,sleepEnabled:true};assert.equal(health(d,1500).key,'online');assert.equal(health(d,1950).key,'late');assert.equal(health(d,2600).key,'offline');assert.equal(health(null).key,'unknown');});
test('invalid sensor raises warning without zero water claim',()=>assert.equal(health({deviceId:'water-02',lastSeenAt:1000,sensors:[{valid:false}]},1001).key,'warning'));
test('CSV protects spreadsheet formulas and preserves multiline quoting',()=>{const s=csv([{a:'=1+1',b:'a,"b\nc'}],['a','b']);assert.ok(s.includes("'="));assert.ok(s.includes('a,""b\nc'));});
test('missing chart readings are not turned into zero',()=>{const c=chartPoints([{t:1,v:null},{t:2,v:4},{t:3,v:NaN}]);assert.equal(c.points.length,1);assert.equal(c.min,4);assert.ok(!c.path.includes('NaN'));});
test('untrusted log content escaped and filters work',()=>{assert.equal(escapeHtml('<img>'),'&lt;img&gt;');assert.equal(filterLogs([{deviceId:'water-01',level:'WARN',message:'checksum',code:'ERR'}],{query:'CHECK'}).length,1);});
test('uncalibrated tank is called out independently of connectivity',()=>assert.ok(alerts([{deviceId:'gateway-01',lastSeenAt:100,calibration:[{tankId:'tank-3',ready:false}]}],[],101).some(x=>x.title.includes('未校正'))));

import {signal,restartStats} from '../src/model.js';
test('LoRa noise limits rating, Wi-Fi has independent thresholds, stale values do not claim good reception',()=>{
 assert.equal(signal({deviceId:'water-01',lastSeenAt:1000,rssi:-75,snr:-4},1001).label,'弱い');
 assert.equal(signal({deviceId:'gateway-01',lastSeenAt:1000,wifiRssi:-70},1001).label,'普通');
 assert.equal(signal({deviceId:'gateway-01',lastSeenAt:1000,wifiRssi:-55},1300).label,'古い受信値');
 assert.equal(signal(null).label,'未取得');
});
test('restart aggregation deduplicates, excludes first boot and deep sleep, uses JST calendar day, and does not guess unknown times',()=>{
 const now=Date.UTC(2026,9,28,0)/1000;
 const rows=[{deviceId:'water-01',bootId:1,count:1,reason:1,at:now-10},{deviceId:'water-01',bootId:2,count:2,reason:3,at:now-20},{deviceId:'water-01',bootId:2,count:2,reason:3,at:now-20},{deviceId:'water-02',bootId:2,count:2,reason:8,at:now-20},{deviceId:'water-01',bootId:3,count:3,reason:9,at:0},{deviceId:'water-01',bootId:4,count:4,reason:3,at:now-10*3600}];
 const stats=restartStats(rows,now);assert.equal(stats.today,1);assert.equal(stats.week,2);assert.equal(stats.unknown,1);
});
