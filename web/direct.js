'use strict';
// H.264 Annex B and AAC access units, decoded without HLS or a recording.
class ShieldDirect {
  constructor(canvas, notice, frame, audioStatus, failed) {
    this.canvas=canvas; this.ctx=canvas.getContext('2d',{alpha:false});
    this.notice=notice; this.frame=frame; this.audioStatus=audioStatus; this.failed=failed;
    this.abort=new AbortController(); this.closed=false; this.config=null; this.v=null; this.a=null;
    this.audioContext=null; this.sources=new Set(); this.nextAudio=0; this.keyNeeded=true;
  }
  static supported(){return window.isSecureContext && typeof VideoDecoder==='function' && typeof EncodedVideoChunk==='function' && typeof ReadableStream==='function'}
  startAudio(mode){
    if(mode==='off')return;
    if(typeof AudioDecoder!=='function'||typeof AudioContext!=='function'){
      if(mode==='aac')throw Error('Brave no ofrece decodificación AAC por WebCodecs en este dispositivo.');
      this.notice('Audio directo no disponible en este navegador.');return;
    }
    this.audioContext=new AudioContext({latencyHint:'interactive'});
    this.audioContext.resume().catch(()=>this.notice('El navegador ha bloqueado el audio.'));
  }
  close(){
    if(this.closed)return;this.closed=true;this.abort.abort();
    for(const d of [this.v,this.a])if(d&&d.state!=='closed')d.close();
    for(const s of this.sources)try{s.stop()}catch{}
    this.sources.clear();if(this.audioContext)this.audioContext.close().catch(()=>{});
  }
  codec(data){
    for(let i=0;i+7<data.length;i++){
      let p=-1;
      if(data[i]===0&&data[i+1]===0&&data[i+2]===1)p=i+3;
      else if(data[i]===0&&data[i+1]===0&&data[i+2]===0&&data[i+3]===1)p=i+4;
      if(p>=0&&p+3<data.length&&(data[p]&31)===7)return 'avc1.'+Array.from(data.subarray(p+1,p+4),x=>x.toString(16).padStart(2,'0')).join('');
    }
    throw Error('Configuración H.264 sin SPS Annex B');
  }
  async videoConfig(data){
    this.config=data.slice();const cfg={codec:this.codec(data),optimizeForLatency:true,hardwareAcceleration:'no-preference'};
    const support=await VideoDecoder.isConfigSupported(cfg);
    if(this.closed)return;if(!support.supported)throw Error('H.264 WebCodecs no disponible. Selecciona HLS.');
    if(this.v&&this.v.state!=='closed')this.v.close();
    this.v=new VideoDecoder({output:f=>{try{
      if(this.closed)return;
      if(this.canvas.width!==f.displayWidth||this.canvas.height!==f.displayHeight){this.canvas.width=f.displayWidth;this.canvas.height=f.displayHeight}
      this.ctx.drawImage(f,0,0,this.canvas.width,this.canvas.height);this.frame();
    }finally{f.close()}},error:e=>this.fail('Decodificador de vídeo: '+e.message)});
    this.v.configure(cfg);this.videoCfg=cfg;this.keyNeeded=true;
  }
  async audioConfig(data){
    if(!this.audioContext)return;
    const cfg={codec:'mp4a.40.2',sampleRate:48000,numberOfChannels:2,description:data.slice()};
    const support=await AudioDecoder.isConfigSupported(cfg);
    if(this.closed)return;
    if(!support.supported){this.notice('AAC no compatible con este navegador.');this.audioStatus('No compatible');return}
    if(this.a&&this.a.state!=='closed')this.a.close();
    this.a=new AudioDecoder({output:f=>{try{
      const ctx=this.audioContext;if(this.closed||ctx.state!=='running')return;
      if(this.nextAudio>ctx.currentTime+.25)return; // cap scheduled backlog
      const b=ctx.createBuffer(f.numberOfChannels,f.numberOfFrames,f.sampleRate);
      for(let i=0;i<f.numberOfChannels;i++)f.copyTo(b.getChannelData(i),{planeIndex:i,format:'f32-planar'});
      const s=ctx.createBufferSource();s.buffer=b;s.connect(ctx.destination);
      this.sources.add(s);s.onended=()=>{this.sources.delete(s);s.disconnect()};
      const t=Math.max(ctx.currentTime+.04,this.nextAudio);s.start(t);this.nextAudio=t+b.duration;this.audioStatus('AAC');
    }finally{f.close()}},error:e=>{this.audioStatus('Error AAC');this.notice('Audio: '+e.message)}});
    this.a.configure(cfg);
  }
  fail(message){if(!this.closed){this.close();this.failed(message)}}
  async packet(kind,ts,data){
    if(this.closed)return;
    if(kind===1){await this.videoConfig(data);return}
    if(kind===2||kind===3){
      if(!this.v||this.v.state!=='configured')return;
      if(this.v.decodeQueueSize>6){this.v.reset();this.v.configure(this.videoCfg);this.keyNeeded=true}
      if(this.keyNeeded&&kind!==2)return;
      let payload=data;
      if(kind===2){payload=new Uint8Array(this.config.length+data.length);payload.set(this.config);payload.set(data,this.config.length);this.keyNeeded=false}
      this.v.decode(new EncodedVideoChunk({type:kind===2?'key':'delta',timestamp:ts,data:payload}));return;
    }
    if(kind===4){await this.audioConfig(data);return}
    if(kind===5&&this.a&&this.a.state==='configured'&&this.a.decodeQueueSize<12){this.a.decode(new EncodedAudioChunk({type:'key',timestamp:ts,data}));return}
    if(kind===6){this.audioStatus('Solo vídeo');this.notice(new TextDecoder().decode(data));return}
    if(kind===9)throw Error(new TextDecoder().decode(data));
  }
  async run(profile,audio,joined){
    try{
      const r=await fetch('/api/direct',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Shield-Control':'1'},body:JSON.stringify({profile,audio}),signal:this.abort.signal});
      if(!r.ok){let msg='Error '+r.status;try{msg=(await r.json()).error||msg}catch{}throw Error(msg)}
      if(joined)joined(r.headers.get('X-Shield-Profile')||profile,r.headers.get('X-Shield-Audio')||audio);
      const reader=r.body.getReader();let header=new Uint8Array(13), hp=0, payload=null, pp=0, kind=0, ts=0;
      try{
        while(!this.closed){
          const {value,done}=await reader.read();if(done)break;
          let pos=0;
          while(pos<value.length&&!this.closed){
            if(payload===null){
              const n=Math.min(13-hp,value.length-pos);header.set(value.subarray(pos,pos+n),hp);hp+=n;pos+=n;
              if(hp!==13)continue;
              const dv=new DataView(header.buffer);kind=dv.getUint8(0);ts=Number(dv.getBigUint64(1));const size=dv.getUint32(9);
              if(size>4*1024*1024||kind<1||kind>9)throw Error('Paquete directo inválido');
              payload=new Uint8Array(size);pp=0;
            }
            const n=Math.min(payload.length-pp,value.length-pos);payload.set(value.subarray(pos,pos+n),pp);pp+=n;pos+=n;
            if(pp===payload.length){await this.packet(kind,ts,payload);payload=null;hp=0}
          }
        }
      }finally{reader.cancel().catch(()=>{});reader.releaseLock()}
      if(!this.closed)throw Error('Transmisión directa finalizada. Pulsa Ver en directo para reconectar.');
    }catch(e){if(!this.closed)this.fail(e.message)}
  }
}
