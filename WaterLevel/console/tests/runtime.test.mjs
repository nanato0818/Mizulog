import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validateRuntime,runtimeLabel,runtimeStatus} from '../src/runtime.js';
test('runtime preserves awake defaults and validates boundaries',()=>{
 assert.equal(validateRuntime({periodSec:30,awakeSec:0,sleepEnabled:false}),'');
 assert.equal(validateRuntime({periodSec:86400,awakeSec:300,sleepEnabled:true}),'');
 for(const c of [{periodSec:29,awakeSec:0,sleepEnabled:false},{periodSec:86401,awakeSec:0,sleepEnabled:true},{periodSec:60,awakeSec:50,sleepEnabled:true},{periodSec:30,awakeSec:0,sleepEnabled:1},{periodSec:30,awakeSec:NaN,sleepEnabled:false}])assert.notEqual(validateRuntime(c),'');
 assert.equal(runtimeStatus('pending'),'反映待ち');assert.equal(runtimeStatus('waiting'),'通信待ち');
 assert.equal(runtimeLabel({sleepEnabled:false,periodSec:30}),'省電力 OFF / 30秒ごと');
});
