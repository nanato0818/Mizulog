import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validatePoints,preview} from '../src/calibration.js';
test('calibration maps 200mm full, 800mm empty and interpolates intermediate points',()=>{
 const p=[{mm:200,percent:100},{mm:500,percent:60},{mm:800,percent:0}];
 assert.equal(validatePoints(p),'');assert.equal(preview(p,650),30);assert.equal(preview(p,900),null);
});
test('calibration rejects reversed, duplicate, out-of-range, missing, non-finite, non-monotonic and oversized input',()=>{
 for(const p of [[],[{mm:800,percent:100},{mm:200,percent:0}],[{mm:200,percent:100},{mm:200,percent:0}],[{mm:20,percent:100},{mm:800,percent:0}],[{mm:NaN,percent:100},{mm:800,percent:0}],[{mm:200,percent:100},{mm:500,percent:0},{mm:800,percent:0}],Array.from({length:9},(_,i)=>({mm:200+i*50,percent:100-i*12.5}))])assert.ok(validatePoints(p));
});
