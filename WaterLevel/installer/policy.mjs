// ESP-IDF 4.4.7 OTA select-entry layout: seq + label[20] + state + CRC(seq).
// Keep the active sector and active application intact until verified activation.
export function selectCrc(bytes){let crc=0;for(const b of bytes){crc^=b;for(let j=0;j<8;j++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}return (crc^0xffffffff)>>>0;}
export function otaEntry(seq,state=0){const b=new Uint8Array(32).fill(255),v=new DataView(b.buffer);v.setUint32(0,seq,true);v.setUint32(24,state,true);v.setUint32(28,selectCrc(b.subarray(0,4)),true);return b;}
export function activationPlan(bytes){
 if(!(bytes instanceof Uint8Array)||bytes.length!==8192)throw Error('起動領域を確認できません。');
 const entries=[0,4096].map((offset,index)=>{const b=bytes.subarray(offset,offset+32),v=new DataView(b.buffer,b.byteOffset,b.length),seq=v.getUint32(0,true),state=v.getUint32(24,true),crc=v.getUint32(28,true);return {index,seq,state,valid:seq>0&&seq!==0xffffffff&&![3,4].includes(state)&&crc===selectCrc(b.subarray(0,4))};});
 if(entries.some(e=>e.valid&&[0,1].includes(e.state)))throw Error('前回の更新が確認待ちです。RESET後、5分待ってからやり直してください。');
 const good=entries.filter(e=>e.valid).sort((a,b)=>b.seq-a.seq||a.index-b.index);
 if(good.length===2&&good[0].seq===good[1].seq)throw Error('起動領域が重複しています。作業を止めて連絡してください。');
 if(!good.length&&!bytes.every(b=>b===255))throw Error('起動領域の状態が想定と異なります。作業を止めて連絡してください。');
 const active=good[0],slot=active?(active.seq-1)%2:0,next=(slot+1)%2;
 const seq=active?active.seq+1:2;if(seq>=0x7fffffff)throw Error('起動番号が範囲外です。');
 return {activeAddress:slot===0?0x10000:0x340000,address:next===0?0x10000:0x340000,metadataAddress:0xe000+(active?(1-active.index)*4096:4096),metadata:otaEntry(seq),seq};
}
export async function programVerified(loader,image,plan,md5,progress){
 const write=async(data,address)=>loader.writeFlash({fileArray:[{data,address}],flashMode:'keep',flashFreq:'keep',flashSize:'keep',eraseAll:false,compress:true,calculateMD5Hash:md5,reportProgress:(_,written,total)=>progress(Math.floor(written*100/total))});
 await write(image,plan.address);
 if((await loader.flashMd5sum(plan.address,image.length)).toLowerCase()!==md5(image).toLowerCase())throw Error('書き込み検証に失敗しました。起動先は変更していません。');
 progress(100);
 // Commit only after image MD5 succeeds. Never erase or overwrite the old app.
 await write(plan.metadata,plan.metadataAddress);
 if((await loader.flashMd5sum(plan.metadataAddress,32)).toLowerCase()!==md5(plan.metadata).toLowerCase())throw Error('起動先の検証に失敗しました。電源を切らずに連絡してください。');
}

// Both known capacities cover the unchanged 8 MiB partition map (end 0x7f0000+0x10000).
// Do not infer capacity from PSRAM or bypass an unreadable flash ID.
export function validateFlashSize(size){
 if(!['8MB','16MB'].includes(size))throw Error(size?`フラッシュ容量が対応範囲外です：${size}（8MB / 16MB対応）。`:'フラッシュ容量を読み取れません。操作ログを確認してください。');
 return size;
}
