import test from 'node:test';import assert from 'node:assert/strict';import {diagnosticView} from '../src/sensor-diagnostics.js';
test('old telemetry has no invented raw distance',()=>assert.equal(diagnosticView({valid:false}),null));
test('zero and under-range raw values remain visibly diagnostic',()=>{for(const rawDistanceMm of [0,10]){const d=diagnosticView({sensorStatus:'below_range',rawDistanceMm,diagnosticAgeMs:2500});assert.equal(d.raw,rawDistanceMm);assert.equal(d.ageSeconds,3);assert.match(d.label,/残量計算には使用しません/);}});
test('missing raw distance stays unknown',()=>assert.equal(diagnosticView({sensorStatus:'no_bytes',rawDistanceMm:null}).raw,null));
