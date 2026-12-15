'use strict';
const $=id=>document.getElementById(id), video=$('video'), quality=$('quality'), audio=$('audio'), transport=$('transport'), canvas=$('directCanvas');
let directPlayer=null, usingDirect=false;
const display=$('display'), fit=$('fit'), autoWake=$('autoWake');
function loadPref(key,fallback){try{return localStorage.getItem('shieldhub.'+key)??fallback}catch{return fallback}}
function savePref(key,value){try{localStorage.setItem('shieldhub.'+key,value)}catch{}}
function setFit(value){fit.value=value==='cover'?'cover':'contain';display.dataset.fit=fit.value;$('fullFit').textContent=fit.value==='contain'?'Ajustar':'Rellenar';savePref('fit',fit.value)}
setFit(loadPref('fit','contain'));autoWake.checked=loadPref('autoWake','true')==='true';
fit.addEventListener('change',()=>setFit(fit.value));$('fullFit').addEventListener('click',()=>setFit(fit.value==='contain'?'cover':'contain'));
autoWake.addEventListener('change',()=>savePref('autoWake',String(autoWake.checked)));
const savedQuality=loadPref('quality','1080-60');if(Array.from(quality.options).some(o=>o.value===savedQuality))quality.value=savedQuality;
quality.addEventListener('change',()=>savePref('quality',quality.value));
function theaterMode(on){document.body.classList.toggle('theater',on);$('theater').setAttribute('aria-pressed',String(on));savePref('theater',String(on))}
theaterMode(loadPref('theater','false')==='true');$('theater').addEventListener('click',()=>theaterMode(!document.body.classList.contains('theater')));
function fallbackFullscreen(on){display.classList.toggle('fullscreen-fallback',on);document.body.classList.toggle('fullscreen-fallback-active',on)}
async function exitFullscreen(){fallbackFullscreen(false);if(document.fullscreenElement)try{await document.exitFullscreen()}catch{}}
async function enterFullscreen(){if(document.fullscreenElement||display.classList.contains('fullscreen-fallback')){await exitFullscreen();return}if(display.requestFullscreen){try{await display.requestFullscreen();return}catch{}}fallbackFullscreen(true)}
$('exitFullscreen').addEventListener('click',exitFullscreen);document.addEventListener('keydown',e=>{if(e.key==='Escape'&&display.classList.contains('fullscreen-fallback'))exitFullscreen()});
const client=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
let active=false, hls=null, current=null, pending=false, timer=null, epoch=0;
async function post(path,body,keepalive=false){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Shield-Control':'1'},body:JSON.stringify(body),credentials:'same-origin',keepalive});if(!r.ok){let msg='Error '+r.status;try{msg=(await r.json()).error||msg}catch{}throw Error(msg)}return r.json()}
function state(s,message){$('status').dataset.state=s;$('statusText').textContent=({idle:'En espera',starting:'Conectando',live:'En directo',retrying:'Reconectando'})[s]||s;if(message)$('notice').textContent=message}
function detach(){if(directPlayer){directPlayer.close();directPlayer=null}canvas.hidden=true;video.hidden=false;if(hls){hls.destroy();hls=null}current=null;video.pause();video.removeAttribute('src');video.load();$('placeholder').hidden=false}
function attach(url){if(current===url)return;detach();current=url;$('placeholder').hidden=true;if(video.canPlayType('application/vnd.apple.mpegurl'))video.src=url;else if(window.Hls&&Hls.isSupported()){hls=new Hls({enableWorker:true,liveSyncDurationCount:2,liveMaxLatencyDurationCount:5});hls.loadSource(url);hls.attachMedia(video);hls.on(Hls.Events.ERROR,(_,d)=>{if(d.fatal&&active){detach();state('retrying','Reintentando reproducción…')}})}else{state('retrying','Este navegador no dispone de HLS ni MSE. Usa Safari o VLC.');detach();return}video.play().catch(()=>{$('notice').textContent='Pulsa ▶ en el reproductor para iniciar vídeo y audio.'})}
async function tick(token=epoch, change=false){if(!active||pending)return;pending=true;try{const s=await post('/api/lease',{client,...(change?{profile:quality.value,audio:audio.value}:{})});if(!active||token!==epoch)return;state(s.state,s.error||(s.state==='live'?(s.audio_actual==='off'?'En directo · solo vídeo':'En directo · AAC solicitado'):'Preparando transmisión…'));$('audioActual').textContent=s.audio_actual==='off'?'Solo vídeo':s.audio_actual==='aac'?'AAC solicitado':'En espera';if(s.stream)attach(s.stream);else if(current)detach();if(s.state!=='live'){$('message').textContent=s.error||'Preparando vídeo y audio…'}}catch(e){if(active&&token===epoch){state('retrying',e.message);$('message').textContent=e.message}}finally{pending=false}}
async function start(){if(active)return;if(transport.value==='direct'&&ShieldDirect.supported()){startDirect();return}if(transport.value==='direct')$('notice').textContent='WebCodecs no disponible; usando HLS.';usingDirect=false;active=true;epoch++;$('start').disabled=true;$('stop').disabled=false;state('starting');$('message').textContent='Preparando transmisión…';const token=epoch;if(autoWake.checked)await wakeBeforeStart();if(!active||token!==epoch)return;await tick(token,true);if(active&&token===epoch&&!timer)timer=setInterval(()=>tick(),3000)}
function stop(){if(!active)return;const wasDirect=usingDirect;usingDirect=false;active=false;epoch++;clearInterval(timer);timer=null;detach();$('start').disabled=false;$('stop').disabled=true;$('message').textContent='Inicia la transmisión para ver y escuchar la Shield.';state('idle');if(!wasDirect)post('/api/stop',{client},true).catch(()=>{})}
$('start').addEventListener('click',start);$('stop').addEventListener('click',stop);async function changeConfig(){if(usingDirect){stop();$('notice').textContent='Configuración cambiada. Pulsa Ver en directo.';return}if(active){try{await post('/api/lease',{client,profile:quality.value,audio:audio.value});detach();state('starting')}catch(e){$('notice').textContent=e.message}}}quality.addEventListener('change',changeConfig);audio.addEventListener('change',changeConfig);transport.addEventListener('change',()=>{if(active)stop();$('notice').textContent='Motor cambiado. Pulsa Ver en directo.';});$('fullscreen').addEventListener('click',enterFullscreen);video.addEventListener('error',()=>{if(active&&!usingDirect&&current){detach();state('retrying','El reproductor está reintentando la conexión.')}});
let keybusy=false;async function key(k,long=false){if(keybusy)return false;keybusy=true;try{await post('/api/key',{key:k,long});$('feedback').textContent=k==='wake'?'Orden de despertar enviada.':'Comando enviado: '+k;if(navigator.vibrate)navigator.vibrate(12);return true}catch(e){$('feedback').textContent=e.message;return false}finally{keybusy=false}}
async function wakeBeforeStart(){ $('notice').textContent='Despertando la Shield…';const ok=await key('wake');if(ok)await new Promise(r=>setTimeout(r,700));else $('notice').textContent='No se confirmó el despertar; intentando conectar.';return ok}
$('wake').addEventListener('click',async()=>{const b=$('wake');b.disabled=true;try{await key('wake')}finally{b.disabled=false}});
for(const b of document.querySelectorAll('[data-key]')){let t=0,long=false,held=false;b.addEventListener('pointerdown',e=>{if(e.button!==0)return;held=true;long=false;t=setTimeout(()=>{if(held){long=true;key(b.dataset.key,true)}},550)});for(const n of ['pointerup','pointercancel','pointerleave'])b.addEventListener(n,()=>{held=false;clearTimeout(t)});b.addEventListener('click',()=>{if(!long)key(b.dataset.key);long=false});b.addEventListener('contextmenu',e=>e.preventDefault())}
window.addEventListener('pagehide',stop);if('serviceWorker'in navigator&&location.protocol==='https:')navigator.serviceWorker.register('/sw.js').catch(()=>{});

async function startDirect(){
  detach();usingDirect=true;active=true;epoch++;
  $('start').disabled=true;$('stop').disabled=false;
  state('starting','Conectando directamente a scrcpy…');$('message').textContent='Esperando primer fotograma…';
  video.hidden=true;canvas.hidden=false;$('audioActual').textContent=audio.value==='off'?'Solo vídeo':'Conectando';
  const player=new ShieldDirect(canvas,m=>$('notice').textContent=m,()=>{if(directPlayer!==player)return;$('placeholder').hidden=true;if($('status').dataset.state!=='live')state('live','Vídeo directo · sin HLS');},m=>$('audioActual').textContent=m,m=>{if(directPlayer!==player)return;stop();state('retrying',m);$('message').textContent=m;});
  directPlayer=player;
  try{player.startAudio(audio.value);const token=epoch;if(autoWake.checked)await wakeBeforeStart();if(!active||token!==epoch||directPlayer!==player)return;player.run(quality.value,audio.value)}catch(e){player.fail(e.message)}
}
if(!ShieldDirect.supported()){transport.value='hls';$('notice').textContent='WebCodecs no disponible en este navegador; HLS seleccionado.';}
