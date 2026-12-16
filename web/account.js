'use strict';
let identity=null, roleOptions={}, defaults={}, editing=null, accountBusy=false, heartbeatBusy=false, viewAllowed=false, privacyEnabled=false, liveAdminBusy=false, viewersBusy=false;
const roleNames={owner:'Propietario',admin:'Administrador',advanced:'Avanzado',user:'Normal',guest:'Invitado'};
const permissionNames={view:'Ver directo',audio:'Escuchar audio',control:'Mando',wake:'Despertar',power:'Suspender / encender',quality:'Cambiar calidad',manage_users:'Gestionar usuarios',security:'Seguridad'};
const message=m=>$('accountMessage').textContent=m;
async function getAccount(path){
 const r=await fetch(path,{credentials:'same-origin',cache:'no-store'});
 if(r.status===401){stop();location.replace('/');throw Error('Sesión finalizada')}
 if(!r.ok)throw Error('Error '+r.status);return r.json();
}
async function accountRefresh(){
 if(heartbeatBusy)return;heartbeatBusy=true;
 try{
  if(!document.hidden)await post('/api/presence',{});
  const s=await getAccount('/api/me');identity=s.user;window.accountReady=true;
  $('accountToggle').textContent=identity.name+' · '+roleNames[identity.role];
  $('accountIdentity').textContent=identity.name+' · '+roleNames[identity.role]+' · prioridad '+identity.priority;
  $('controllerLabel').textContent=s.controller?'Mando: '+s.controller.name:'Mando disponible';
  viewAllowed=s.view_allowed;privacyEnabled=s.private;
  $('privacyBanner').hidden=!privacyEnabled;
  $('privacyBanner').textContent=viewAllowed?'Modo privado · Solo propietario':'Modo privado · Visualización y mando bloqueados';
  $('privacySection').hidden=!s.can_privacy;
  $('privacyState').textContent=privacyEnabled?'Activado · acceso exclusivo del propietario':'Desactivado · se aplican los permisos habituales';
  $('privacyToggle').textContent=privacyEnabled?'Desactivar modo privado':'Activar modo privado';
  $('privacyToggle').setAttribute('aria-pressed',String(privacyEnabled));
  renderDelegation(s);
  $('usersSection').hidden=!identity.permissions.includes('manage_users');
  for(const b of document.querySelectorAll('[data-key]'))b.disabled=!s.controls[['power','sleep'].includes(b.dataset.key)?'power':'control'];
  $('wake').disabled=!s.controls.wake;autoWake.disabled=!s.controls.wake;
  sharedCapture=s.capture;
  $('viewerCount').textContent=sharedCapture?sharedCapture.viewers+' espectadores · '+(sharedCapture.transport==='direct'?'Directo':'HLS'):'Sin espectadores';
  quality.disabled=!s.controls.quality||!!(sharedCapture&&(!active||sharedCapture.viewers>1));
  if(!active&&sharedCapture)quality.value=sharedCapture.profile;
  else if(!active&&!s.controls.quality)quality.value='1080-60';
  if(!identity.permissions.includes('audio')){audio.value='off';audio.disabled=true}
  else {audio.disabled=!!(active&&sharedCapture&&sharedCapture.transport==='hls'&&sharedCapture.viewers>1)}
  transport.disabled=!!(sharedCapture&&!active);
  if(!active&&sharedCapture)transport.value=sharedCapture.transport;
  else if(!active&&!ShieldDirect.supported())transport.value='hls';
  if(!viewAllowed){if(active)stop();$('start').disabled=true;
   if(privacyEnabled){$('message').textContent='El propietario ha activado el modo privado.';state('idle','Modo privado activo.')}
  }
  else if(!active&&!startBusy){$('start').disabled=false;if($('message').textContent==='El propietario ha activado el modo privado.')$('message').textContent='Inicia la transmisión para ver y escuchar la Shield.'}
  if(!$('accountPanel').hidden)refreshViewers().catch(e=>message(e.message));
 }catch(e){if(!document.hidden)message(e.message)}finally{heartbeatBusy=false}
}
function renderDelegation(s){
 const grant=s.delegation;
 $('delegationState').textContent=grant?grant.from.name+' ha cedido el mando a '+grant.to.name+' · '+Math.ceil(grant.seconds/60)+' min restantes':'Sin cesión activa. Solo se ceden las teclas normales, no encendido, despertar ni calidad.';
 const select=$('delegateTarget'),previous=select.value;
 select.replaceChildren();
 for(const target of s.delegation_targets){const option=document.createElement('option');option.value=String(target.id);option.textContent=target.name;select.append(option)}
 if(Array.from(select.options).some(o=>o.value===previous))select.value=previous;
 $('delegateForm').hidden=!s.delegation_targets.length;
 $('reclaimControl').hidden=!s.can_reclaim;
 $('reclaimControl').textContent=grant?.to.id===identity.id?'Devolver mando':'Recuperar mando';
}
async function refreshViewers(){
 if(viewersBusy)return;viewersBusy=true;
 try{
  const {viewers}=await getAccount('/api/viewers'),list=$('viewerList');list.replaceChildren();
  if(!viewers.length){const empty=document.createElement('p');empty.className='footnote';empty.textContent='No hay reproducciones que puedas gestionar.';list.append(empty);return}
  for(const viewer of viewers){
   const item=document.createElement('div');item.className='account-row';
   const label=document.createElement('div');label.textContent=viewer.name+' · '+roleNames[viewer.role]+' · '+(viewer.transport==='direct'?'Directo':'HLS')+' · '+(viewer.audio?'Audio activado':'Solo vídeo');item.append(label);
   const button=document.createElement('button');button.type='button';button.textContent=viewer.own?'Desconectar':'Expulsar';
   button.addEventListener('click',async()=>{if(!confirm('¿Detener esta reproducción?'))return;button.disabled=true;
    try{await post('/api/viewers/kick',{id:viewer.id});message('Reproducción desconectada');await refreshViewers();accountRefresh()}catch(e){message(e.message)}finally{button.disabled=false}
   });item.append(button);list.append(item);
  }
 }finally{viewersBusy=false}
}
$('refreshViewers').addEventListener('click',()=>refreshViewers().catch(e=>message(e.message)));
$('privacyToggle').addEventListener('click',async()=>{
 if(liveAdminBusy||!confirm((privacyEnabled?'Desactivar':'Activar')+' el modo privado detendrá las reproducciones web actuales. ¿Continuar?'))return;
 liveAdminBusy=true;$('privacyToggle').disabled=true;
 try{const result=await post('/api/privacy',{enabled:!privacyEnabled});privacyEnabled=result.private;stop();await accountRefresh();message(privacyEnabled?'Modo privado activado':'Modo privado desactivado')}
 catch(e){message(e.message)}finally{liveAdminBusy=false;$('privacyToggle').disabled=false}
});
$('delegateForm').addEventListener('submit',async e=>{
 e.preventDefault();if(liveAdminBusy)return;liveAdminBusy=true;$('delegateButton').disabled=true;
 try{await post('/api/control/delegate',{id:Number($('delegateTarget').value),minutes:Number($('delegateMinutes').value)});await accountRefresh();message('Mando cedido temporalmente')}
 catch(e){message(e.message)}finally{liveAdminBusy=false;$('delegateButton').disabled=false}
});
$('reclaimControl').addEventListener('click',async()=>{
 if(liveAdminBusy)return;liveAdminBusy=true;$('reclaimControl').disabled=true;
 try{await post('/api/control/reclaim',{});await accountRefresh();message('Cesión finalizada')}
 catch(e){message(e.message)}finally{liveAdminBusy=false;$('reclaimControl').disabled=false}
});
function drawPermissions(selected){
 const role=$('newRole').value,container=$('permissionList');container.replaceChildren();
 for(const p of roleOptions[role]||[]){
  if(!identity.permissions.includes(p))continue;
  const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.value=p;input.checked=selected.includes(p);
  label.append(input,document.createTextNode(permissionNames[p]||p));container.append(label);
 }
}
function editUser(u){
 editing=u||null;$('userFormTitle').textContent=u?'Editar '+u.name:'Crear usuario';
 $('newName').value=u?u.name:'';$('newName').disabled=!!u;
 $('newPasswordLabel').hidden=!!u;$('newUserPassword').disabled=!!u;$('newUserPassword').value='';
 $('newName').required=!u;$('newUserPassword').required=!u;
 $('newRole').value=u?u.role:Object.keys(roleOptions).includes('user')?'user':Object.keys(roleOptions)[0]||'';
 $('userEnabled').checked=u?u.enabled:true;$('userEnabled').disabled=!u;
 drawPermissions(u?u.permissions:defaults[$('newRole').value]||[]);
}
async function refreshUsers(){
 const data=await getAccount('/api/users');roleOptions=data.roles;defaults=data.defaults;
 $('newRole').replaceChildren();for(const role of Object.keys(roleOptions)){const o=document.createElement('option');o.value=role;o.textContent=roleNames[role];$('newRole').append(o)}
 const list=$('userList');list.replaceChildren();
 for(const u of data.users){
  const item=document.createElement('div');item.className='account-row';
  const label=document.createElement('div');label.textContent=u.name+' · '+roleNames[u.role]+' · '+(u.enabled?'Activa':'Desactivada')+' · '+u.sessions+' sesiones';item.append(label);
  if(u.editable){const edit=document.createElement('button');edit.type='button';edit.textContent='Editar';edit.addEventListener('click',()=>editUser(u));item.append(edit);
   const revoke=document.createElement('button');revoke.type='button';revoke.textContent='Revocar';revoke.addEventListener('click',async()=>{try{await post('/api/users/revoke',{id:u.id});await refreshUsers();message('Sesiones revocadas')}catch(e){message(e.message)}});item.append(revoke)}
  list.append(item);
 }
 editUser(null);
}
async function refreshSessions(){
 const {sessions}=await getAccount('/api/sessions');$('sessionList').replaceChildren();
 for(const s of sessions){const row=document.createElement('p');row.className='footnote';row.textContent=(s.current?'Esta sesión · ':'Otra sesión · ')+new Date(s.created*1000).toLocaleString();$('sessionList').append(row)}
}
$('accountToggle').addEventListener('click',async()=>{$('accountPanel').hidden=false;$('accountPanel').scrollIntoView({behavior:'smooth'});try{await accountRefresh();await refreshViewers();await refreshSessions();if(identity?.permissions.includes('manage_users'))await refreshUsers()}catch(e){message(e.message)}});
$('accountClose').addEventListener('click',()=>{$('accountPanel').hidden=true});
$('newRole').addEventListener('change',()=>drawPermissions(defaults[$('newRole').value]||[]));
$('cancelEdit').addEventListener('click',()=>editUser(null));
$('userForm').addEventListener('submit',async e=>{
 e.preventDefault();if(accountBusy)return;accountBusy=true;$('saveUser').disabled=true;
 try{
  const body={role:$('newRole').value,permissions:Array.from($('permissionList').querySelectorAll('input:checked'),x=>x.value)};
  if(editing)await post('/api/users/edit',{...body,id:editing.id,enabled:$('userEnabled').checked});
  else await post('/api/users/create',{...body,name:$('newName').value,password:$('newUserPassword').value});
  $('newUserPassword').value='';await refreshUsers();message('Usuario guardado');
 }catch(e){message(e.message)}finally{accountBusy=false;$('saveUser').disabled=false}
});
$('passwordForm').addEventListener('submit',async e=>{e.preventDefault();try{await post('/api/password',{old:$('oldPassword').value,new:$('newPassword').value});stop();location.replace('/')}catch(e){message(e.message)}finally{$('oldPassword').value='';$('newPassword').value=''}});
$('logout').addEventListener('click',async()=>{try{stop();await post('/api/logout',{});location.replace('/')}catch(e){message(e.message)}});
$('revokeMine').addEventListener('click',async()=>{try{if(!identity)return;stop();await post('/api/users/revoke',{id:identity.id});location.replace('/')}catch(e){message(e.message)}});
accountRefresh();setInterval(accountRefresh,8000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)accountRefresh()});
