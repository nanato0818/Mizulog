// Read-only serial capture. No flash commands or writes to the device.
export class LogBuffer {
 constructor(limit=1000000){this.limit=limit;this.text='';this.truncated=false;}
 append(text){this.text+=text;if(this.text.length>this.limit){this.text=this.text.slice(-this.limit);this.truncated=true;}}
 clear(){this.text='';this.truncated=false;}
 export(){return (this.truncated?'[古いログは容量上限のため省略]\n':'')+this.text;}
}
export class SerialMonitor {
 constructor({onData=()=>{},onState=()=>{}}={}){this.onData=onData;this.onState=onState;this.port=null;this.reader=null;this.task=null;this.active=false;this.stopping=false;}
 async start(serial){
  if(this.active||this.task)throw Error('ログの読み取りは開始済みです。');
  const port=await serial.requestPort();await port.open({baudRate:115200,bufferSize:8192,flowControl:'none'});
  this.port=port;this.active=true;this.stopping=false;this.onState(true,'接続済み・受信待ち');
  // Assert CDC DTR so firmware Serial can output; do not pulse reset/RTS.
  try{if(port.setSignals)await port.setSignals({dataTerminalReady:true,requestToSend:false});}catch{}
  this.task=this.readLoop(port);
 }
 async readLoop(port){
  const decoder=new TextDecoder();let error=null;
  try{
   if(!port.readable)throw Error('USBの読み取り口を開けません。');
   this.reader=port.readable.getReader();
   while(!this.stopping){const {value,done}=await this.reader.read();if(done)break;if(value){const text=decoder.decode(value,{stream:true});if(text)this.onData(text);}}
  }catch(e){if(!this.stopping)error=e;}
  finally{
   const tail=decoder.decode();if(tail)this.onData(tail);
   try{this.reader?.releaseLock();}catch{}this.reader=null;
   try{await port.close();}catch{}
   this.port=null;this.active=false;this.task=null;
   this.onState(false,error?'切断：'+(error.message||error):'停止しました（ログは残っています）');
  }
 }
 async stop(){this.stopping=true;try{await this.reader?.cancel();}catch{}if(this.task)await this.task;}
}
