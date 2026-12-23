import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import * as model from '../src/model.js';

test('Overview renders and refreshes after real restart records arrive',()=>{
 const source=readFileSync(new URL('../src/app.js',import.meta.url),'utf8');
 const bindings=source.match(/import \{([^}]+)\} from '\.\/model.js';/)[1].replace(/(\w+) as (\w+)/g,'$1:$2');
 const elements=new Map(),element=id=>{if(!elements.has(id))elements.set(id,{innerHTML:'',textContent:'',className:'',classList:{toggle(){},add(){},remove(){}},addEventListener(){}});return elements.get(id);};
 const context=vm.createContext({model,auth:{token:()=>true},localStorage:{getItem:()=>null},location:{hash:'#overview'},document:{querySelector:element,querySelectorAll:()=>[],addEventListener(){}},window:{addEventListener(){}},setInterval(){},setTimeout(){},Date,URLSearchParams});
 const script=`const {${bindings}}=model;\n`+source.replace(/^import .*;\n/gm,'').split("try{config=await fetch('./config.json'")[0];
 vm.runInContext(script,context);
 const now=Math.floor(Date.now()/1000);
 const render=(queue,count)=>vm.runInContext(`data=${JSON.stringify({serverTime:now,devices:[{deviceId:'gateway-01',lastSeenAt:now,uptimeMs:60000,queueDepth:queue}],tanks:[],logs:[]})};bootRows=${JSON.stringify([{deviceId:'gateway-01',count,bootId:count,reason:3,at:now-10}])};render();`,context);
 render(7,2);
 assert.match(element('#main').innerHTML,/通信トポロジー/);
 assert.match(element('#main').innerHTML,/1 回/);
 assert.match(element('#main').innerHTML,/7<small> PACKETS/);
 render(8,3);
 assert.match(element('#main').innerHTML,/8<small> PACKETS/);
 assert.equal(element('#live-state').textContent,'LIVE');
});
