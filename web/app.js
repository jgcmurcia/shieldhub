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
const newClient=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
let client=newClient();
let startBusy=false, sharedCapture=null;
const audioRoute=new ShieldAudio(audio,$('audioHint'),post,m=>window.confirm(m));
let playbackAudio={audio:'off',web_confirmed:false};
let active=false, hls=null, current=null, pendingEpoch=null, timer=null, epoch=0;
async function post(path,body,keepalive=false){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Shield-Control':'1'},body:JSON.stringify(body),credentials:'same-origin',keepalive});if(r.status===401){location.replace('/');throw Error('Sesión finalizada')}if(!r.ok){let msg='Error '+r.status;try{msg=(await r.json()).error||msg}catch{}const error=Error(msg);error.status=r.status;throw error}return r.json()}
function state(s,message){$('status').dataset.state=s;$('statusText').textContent=({idle:'En espera',starting:'Conectando',live:'En directo',retrying:'Reconectando'})[s]||s;if(message)$('notice').textContent=message}
function detach(){if(directPlayer){directPlayer.close();directPlayer=null}canvas.hidden=true;canvas.width=canvas.width;video.hidden=false;if(hls){hls.destroy();hls=null}current=null;video.pause();video.removeAttribute('src');video.load();$('placeholder').hidden=false}
function attach(url){if(current===url)return;detach();current=url;$('placeholder').hidden=true;if(video.canPlayType('application/vnd.apple.mpegurl'))video.src=url;else if(window.Hls&&Hls.isSupported()){hls=new Hls({enableWorker:true,liveSyncDurationCount:2,liveMaxLatencyDurationCount:5});hls.loadSource(url);hls.attachMedia(video);hls.on(Hls.Events.ERROR,(_,d)=>{if(d.fatal&&active){detach();state('retrying','Reintentando reproducción…')}})}else{state('retrying','Este navegador no dispone de HLS ni MSE. Usa Safari o VLC.');detach();return}video.play().catch(()=>{$('notice').textContent='Pulsa ▶ en el reproductor para iniciar vídeo y audio.'})}
async function tick(token=epoch, change=false){if(!active||pendingEpoch===token)return;pendingEpoch=token;const playbackClient=client;try{const s=await post('/api/lease',{client:playbackClient,...(change?{profile:quality.value,...playbackAudio,start:true}:{})});if(!active||token!==epoch){post('/api/stop',{client:playbackClient},true).catch(()=>{});return}quality.value=s.profile;audio.value=s.audio_mode==='aac'?'auto':s.audio_mode;$('viewerCount').textContent=s.viewers+' espectadores · HLS';state(s.state,s.error||(s.state==='live'?(s.audio_actual==='off'?'En directo · solo vídeo':'En directo · AAC solicitado'):'Preparando transmisión…'));$('audioActual').textContent=s.audio_actual==='off'?'Solo vídeo':s.audio_actual==='aac'?'AAC solicitado':'En espera';if(s.stream)attach(s.stream);else if(current)detach();if(s.state!=='live'){$('message').textContent=s.error||'Preparando vídeo y audio…'}}catch(e){if(active&&token===epoch){if(change||e.status===403||e.status===409){stop();accountRefresh()}state('retrying',e.message);$('message').textContent=e.message}}finally{if(pendingEpoch===token)pendingEpoch=null}}
async function start(){
 if(active||startBusy||!window.accountReady)return;
 startBusy=true;$('start').disabled=true;
 try{
  // Use the most recent presence snapshot here: awaiting a network roundtrip
  // before startDirect() may lose the click's audio activation on mobile.
  // The backend still authorizes the join using current permissions.
  if(!viewAllowed)return;
  if(quality.disabled&&!sharedCapture)quality.value='1080-60';
  if(sharedCapture){
   if(sharedCapture.transport==='direct'&&!ShieldDirect.supported()){state('idle','Hay una captura directa activa. Este navegador necesita HLS; espera a que termine.');return}
   transport.value=sharedCapture.transport;quality.value=sharedCapture.profile;
   if(sharedCapture.audio==='off')audio.value='off';
   if(sharedCapture.transport==='hls'){
    if(sharedCapture.audio!=='off'&&!identity.permissions.includes('audio')){state('idle','La captura HLS actual incluye audio y tu cuenta no tiene ese permiso.');return}
    if(sharedCapture.audio!=='off'&&audio.value==='off'){state('idle','Selecciona el audio del directo HLS para unirte.');return}
    audio.value=sharedCapture.audio==='aac'?'auto':sharedCapture.audio;
   }
  }
  const choice=audioRoute.prepare();
  if(!choice)return;
  playbackAudio=choice;
  await startPlayback();
 }catch(e){state('retrying',e.message);accountRefresh()}finally{startBusy=false;if(!active)$('start').disabled=!viewAllowed}
}
async function startPlayback(){if(active||!window.accountReady)return;if(transport.value==='direct'&&ShieldDirect.supported()){startDirect();return}if(transport.value==='direct')$('notice').textContent='WebCodecs no disponible; usando HLS.';usingDirect=false;client=newClient();active=true;epoch++;$('start').disabled=true;$('stop').disabled=false;state('starting');$('message').textContent='Preparando transmisión…';const token=epoch;if(!sharedCapture&&autoWake.checked&&!autoWake.disabled)await wakeBeforeStart();if(!active||token!==epoch)return;await tick(token,true);if(active&&token===epoch&&!timer)timer=setInterval(()=>tick(),3000)}
function stop(){if(!active)return;audioRoute.reset();playbackAudio={audio:'off',web_confirmed:false};sharedCapture=null;$('audioActual').textContent='En espera';const wasDirect=usingDirect;usingDirect=false;active=false;epoch++;clearInterval(timer);timer=null;detach();$('start').disabled=!viewAllowed;$('stop').disabled=true;$('message').textContent='Inicia el directo para ver la Shield.';state('idle');if(!wasDirect)post('/api/stop',{client},true).catch(()=>{})}
$('start').addEventListener('click',start);$('stop').addEventListener('click',stop);async function changeConfig(){if(usingDirect){stop();$('notice').textContent='Configuración cambiada. Pulsa Ver en directo.';return}if(active){const token=epoch;try{const s=await post('/api/lease',{client,profile:quality.value});if(!active||token!==epoch)return;quality.value=s.profile;audio.value=s.audio_mode==='aac'?'auto':s.audio_mode;detach();state('starting')}catch(e){if(token===epoch&&e.status===403){stop();accountRefresh()}$('notice').textContent=e.message}}}quality.addEventListener('change',changeConfig);transport.addEventListener('change',()=>{if(active)stop();$('notice').textContent='Motor cambiado. Pulsa Ver en directo.';});$('fullscreen').addEventListener('click',enterFullscreen);video.addEventListener('error',()=>{if(active&&!usingDirect&&current){detach();state('retrying','El reproductor está reintentando la conexión.')}});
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
  const player=new ShieldDirect(canvas,m=>$('notice').textContent=m,()=>{if(directPlayer!==player)return;$('placeholder').hidden=true;if($('status').dataset.state!=='live')state('live','Vídeo directo · sin HLS');},m=>$('audioActual').textContent=m,m=>{if(directPlayer!==player)return;stop();accountRefresh();state('retrying',m);$('message').textContent=m;});
  directPlayer=player;
  try{player.startAudio(playbackAudio.audio);const token=epoch;if(!sharedCapture&&autoWake.checked&&!autoWake.disabled)await wakeBeforeStart();if(!active||token!==epoch||directPlayer!==player)return;player.run(quality.value,playbackAudio,(profile,mode)=>{quality.value=profile;if(mode==='off')$('audioActual').textContent='Solo vídeo';})}catch(e){player.fail(e.message)}
}
if(!ShieldDirect.supported()){transport.value='hls';$('notice').textContent='WebCodecs no disponible en este navegador; HLS seleccionado.';}
