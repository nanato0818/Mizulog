export const DEVICE_IDS=['gateway-01','water-01','water-02'];
export const DEVICE_NAMES={'gateway-01':'親機 / GATEWAY','water-01':'子機 01 / DUAL SENSOR','water-02':'子機 02 / SINGLE SENSOR'};
export const TANK_NAMES={'tank-1':'水槽 01','tank-2':'水槽 02','tank-3':'水槽 03'};
export const epoch=()=>Date.now()/1000;
export function finite(value){return typeof value==='number'&&Number.isFinite(value);}
export function duration(ms){if(!finite(ms)||ms<0)return '未取得';let n=Math.floor(ms/1000);const d=Math.floor(n/86400),h=Math.floor(n%86400/3600),m=Math.floor(n%3600/60),s=n%60;return d?`${d}日 ${h}時間 ${m}分`:h?`${h}時間 ${m}分`:m?`${m}分 ${s}秒`:`${s}秒`;}
export function age(at,now=epoch()){if(!finite(at)||at<=0)return '未受信';return `${duration(Math.max(0,now-at)*1000)}前`;}
export function timestamp(at){return finite(at)&&at>0?new Intl.DateTimeFormat('ja-JP',{timeZone:'Asia/Tokyo',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(at*1000):'—';}
export function health(d,now=epoch()){
 if(!d||!finite(d.lastSeenAt))return {key:'unknown',label:'未受信',tone:'muted'};
 const period=d.deviceId==='gateway-01'?60:finite(d.periodSec)?d.periodSec:600;
 const elapsed=Math.max(0,now-d.lastSeenAt);
 if(elapsed>Math.max(180,period*2.5))return {key:'offline',label:'報告停止',tone:'red'};
 if(elapsed>Math.max(90,period*1.5))return {key:'late',label:'受信遅延',tone:'amber'};
 if(d.radioOk===false||d.storageOk===false||(d.sensors||[]).some(s=>!s.valid))return {key:'warning',label:'要確認',tone:'amber'};
 return {key:'online',label:d.sleepEnabled?'周期動作中':'通信あり',tone:'lime'};
}
export function alerts(devices=[],tanks=[],now=epoch()){
 const result=[];
 for(const id of DEVICE_IDS){const d=devices.find(x=>x.deviceId===id),h=health(d,now);if(h.key!=='online')result.push({deviceId:id,tone:h.tone,title:`${DEVICE_NAMES[id].split(' / ')[0]}：${h.label}`,message:h.key==='unknown'?'新しい診断情報がまだ届いていません。':h.key==='offline'?'電源・電波・回線を現地で確認してください。原因は未確定です。':h.key==='late'?'予定した送信間隔より受信が遅れています。':'センサー・無線・保存領域の詳細を確認してください。'});}
 const g=devices.find(x=>x.deviceId==='gateway-01');
 if(g&&finite(g.queueDepth)&&g.queueDepth>0)result.push({deviceId:g.deviceId,tone:'amber',title:`保存・送信待ち ${g.queueDepth}件`,message:'通信失敗や未校正の測定を含みます。直近の保存結果と校正状態を確認してください。'});
 for(const c of g?.calibration||[])if(!c.ready)result.push({deviceId:g.deviceId,tone:'amber',title:`${TANK_NAMES[c.tankId]}：未校正`,message:'距離は確認できますが、残量％への変換は保留しています。'});
 return result;
}
export function csv(rows,keys){const cell=v=>{let s=v==null?'':typeof v==='object'?JSON.stringify(v):String(v);if(/^[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};return '\ufeff'+[keys.map(cell).join(','),...rows.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\r\n');}
export function chartPoints(values,width=800,height=180){const good=values.filter(x=>finite(x.t)&&finite(x.v));if(!good.length)return {path:'',min:0,max:0,points:[]};let min=Math.min(...good.map(x=>x.v)),max=Math.max(...good.map(x=>x.v));const span=max-min||Math.max(1,Math.abs(max)*.05),t0=Math.min(...good.map(x=>x.t)),t1=Math.max(...good.map(x=>x.t));const points=good.map(p=>({x:12+(p.t-t0)/(t1-t0||1)*(width-24),y:12+(max-p.v)/span*(height-24),...p}));return {min,max,points,path:points.map((p,i)=>`${i?'L':'M'}${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(' ')};}
export function escapeHtml(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
export function filterLogs(logs,{device='',level='',query=''}={}){const q=query.toLowerCase();return logs.filter(x=>(!device||x.deviceId===device)&&(!level||x.level===level)&&(!q||[x.code,x.message,x.deviceId].join(' ').toLowerCase().includes(q)));}

// Display thresholds are operational guides, not guarantees of packet delivery.
export function signal(d,now=epoch()){
 const wifi=d?.deviceId==='gateway-01',r=wifi?d?.wifiRssi:d?.rssi,s=d?.snr;
 if(!finite(r))return {label:'未取得',tone:'muted',bars:0,rssi:null,snr:null,stale:true};
 const stale=['unknown','late','offline'].includes(health(d,now).key);
 let bars=wifi?(r>=-60?3:r>=-75?2:1):(r>=-90?3:r>=-110?2:1);
 if(!wifi&&finite(s))bars=Math.min(bars,s>=5?3:s>=0?2:1);
 return {label:stale?'古い受信値':['','弱い','普通','良好'][bars],tone:stale?'muted':bars===1?'amber':bars===2?'cyan':'lime',bars,rssi:r,snr:wifi?null:s,stale};
}
export const resetReasons={0:'不明',1:'電源投入・電源復旧',2:'外部リセット',3:'ソフトウェア再起動',4:'例外・異常停止',5:'割り込み監視タイマー',6:'タスク監視タイマー',7:'監視タイマー',8:'Deep sleep復帰',9:'電圧低下',10:'SDIOリセット'};
export function restartStats(rows=[],now=epoch()){
 const unique=[...new Map(rows.filter(x=>x.reason!==8).map(x=>[`${x.deviceId}:${x.count}:${x.bootId}`,x])).values()];
 const today=Math.floor((now+9*3600)/86400)*86400-9*3600;
 const restarts=unique.filter(x=>x.count>1);
 return {today:restarts.filter(x=>finite(x.at)&&x.at>=today&&x.at<=now).length,week:restarts.filter(x=>finite(x.at)&&x.at>=now-7*86400&&x.at<=now).length,unknown:restarts.filter(x=>!x.at).length,rows:unique.sort((a,b)=>b.count-a.count)};
}
