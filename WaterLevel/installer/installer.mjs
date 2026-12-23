import {SerialMonitor,LogBuffer} from './serial-monitor.mjs';
import {ESPLoader,Transport} from './vendor/esptool.js';
import {activationPlan,programVerified,validateFlashSize} from './policy.mjs';
const $=id=>document.getElementById(id),log=s=>{$('log').textContent+=String(s)+'\n';},status=s=>{$('status').textContent=s;};
let release,image,loader,transport,plan,busy=false;
let monitor;const serialBuffer=new LogBuffer();
function monitorAvailability(){const active=!!monitor?.active;$('monitorStart').disabled=busy||active;$('monitorStop').disabled=!active;if(active){$('file').disabled=true;$('connect').disabled=true;$('install').disabled=true;}}
const sha=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),v=>v.toString(16).padStart(2,'0')).join('');
const md5=b=>window.SparkMD5.ArrayBuffer.hash(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
async function cleanup(){if(transport){try{await transport.disconnect();}catch{}transport=null;}loader=null;plan=null;$('install').disabled=true;}
async function failure(e){log(e?.stack||String(e));status('中止しました：'+(e?.message||e));$('status').className='error';busy=false;$('file').disabled=false;await cleanup();$('connect').disabled=!image;monitorAvailability();}
async function init(){
 if(!window.isSecureContext||!navigator.serial){status('Windows・MacのChromeまたはEdgeでHTTPSのページを開いてください。');return;}
 try{const r=await fetch('release.json',{cache:'no-store'});if(!r.ok)throw Error('更新情報を取得できません。');release=await r.json();}catch(e){await failure(e);}
}
$('file').addEventListener('change',async()=>{
 if(busy||monitor?.active)return;await cleanup();image=null;$('connect').disabled=true;
 try{const f=$('file').files[0];if(!f)return;if(!release)throw Error('ページを再読み込みしてください。');
 if(f.size!==release.imageBytes)throw Error('更新ファイルのサイズが違います。');
 const data=new Uint8Array(await f.arrayBuffer());if(data[0]!==0xe9||data[12]!==9||data[13]!==0)throw Error('親機用ファイルではありません。');
 if(await sha(data)!==release.imageSha256)throw Error('更新ファイルが一致しません。受け取ったファイルを確認してください。');
 image=data;$('fileState').textContent='2.4.0 ファイル検証済み';$('connect').disabled=false;status('親機をUSB接続し、「親機に接続」を押してください。');$('status').className='';
 }catch(e){await failure(e);}
});
$('connect').addEventListener('click',async()=>{
 if(busy||monitor?.active||!image)return;busy=true;monitorAvailability();$('file').disabled=true;$('connect').disabled=true;status('親機を確認しています…');
 try{const port=await navigator.serial.requestPort();transport=new Transport(port,true);
 loader=new ESPLoader({transport,baudrate:115200,terminal:{clean(){},writeLine:log,write:log},debugLogging:false});
 const chip=await loader.main();if(!String(chip).includes('ESP32-S3'))throw Error('ESP32-S3ではありません。');
 const mac=(await loader.chip.readMac(loader)).toUpperCase();if(mac!==release.target)throw Error('この親機用ではありません。識別番号：'+mac);
 const flashSize=validateFlashSize(await loader.detectFlashSize());log('Verified flash capacity: '+flashSize+'; preserving the existing 8MB partition layout.');
 for(const [address,name]of [[0x8000,'partitions'],[0,'bootloader']]){
  const b=await loader.readFlash(address,release[name+'Bytes']);
  if(await sha(b)!==release[name+'Sha256'])throw Error('既存の'+name+'が想定と異なります。書き込みは行っていません。');
 }
 plan=activationPlan(await loader.readFlash(0xe000,8192));
 const oldHeader=await loader.readFlash(plan.activeAddress,24);if(oldHeader[0]!==0xe9||oldHeader[12]!==9)throw Error('現在のプログラムを確認できません。');
 $('deviceState').textContent='親機を確認しました：'+mac;log('Preserving active app at 0x'+plan.activeAddress.toString(16));
 status('準備できました。「更新を開始」を押してください。');$('install').disabled=false;busy=false;monitorAvailability();
 }catch(e){await failure(e);}
});
$('install').addEventListener('click',async()=>{
 if(busy||monitor?.active||!loader||!plan||!image)return;busy=true;monitorAvailability();$('install').disabled=true;$('connect').disabled=true;status('更新中です。ケーブルを抜かないでください。');
 try{await programVerified(loader,image,plan,md5,p=>{$('progress').value=p;});
 let resetRequired=false;try{await loader.after('hard_reset');}catch(e){resetRequired=true;log('自動再起動の確認ができません。RESETを1回押してください。');}
 await cleanup();$('progress').value=100;$('complete').hidden=false;status(resetRequired?'書き込みと検証は完了しました。RESETを1回押して5分待ってください。':'USB書き込みと検証が完了しました。5分待ってください。');busy=false;monitorAvailability();
 }catch(e){await failure(e);}
});
monitor=new SerialMonitor({onData(text){serialBuffer.append(text);$('serialLog').textContent=serialBuffer.export();$('serialLog').scrollTop=$('serialLog').scrollHeight;},onState(active,message){$('monitorStatus').textContent=message;$('file').disabled=active||busy;$('connect').disabled=active||busy||!image;monitorAvailability();}});
$('monitorStart').addEventListener('click',async()=>{
 if(busy||monitor.active)return;
 if(!window.isSecureContext||!navigator.serial){$('monitorStatus').textContent='Chrome / EdgeでHTTPSのページを開いてください。';return;}
 busy=true;monitorAvailability();$('file').disabled=true;$('connect').disabled=true;
 try{await cleanup();await monitor.start(navigator.serial);}catch(e){$('monitorStatus').textContent='接続できません：'+(e.message||e);}finally{busy=false;$('file').disabled=monitor.active;$('connect').disabled=monitor.active||!image;monitorAvailability();}
});
$('monitorStop').addEventListener('click',async()=>{await monitor.stop();});
$('monitorClear').addEventListener('click',()=>{serialBuffer.clear();$('serialLog').textContent='ログを消去しました。';});
$('monitorCopy').addEventListener('click',async()=>{try{await navigator.clipboard.writeText(serialBuffer.export());$('monitorStatus').textContent='ログをコピーしました。';}catch{$('monitorStatus').textContent='コピーできません。保存ボタンを使ってください。';}});
$('monitorSave').addEventListener('click',()=>{const url=URL.createObjectURL(new Blob([serialBuffer.export()],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='mizulog-parent-log-'+new Date().toISOString().replace(/[:.]/g,'-')+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
window.addEventListener('beforeunload' ,e=>{if(busy||monitor?.active){e.preventDefault();e.returnValue='';}});
await init();
