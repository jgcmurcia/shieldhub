'use strict';
let identity=null, roleOptions={}, defaults={}, editing=null, accountBusy=false, heartbeatBusy=false;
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
  if(!identity.permissions.includes('view')){if(active)stop();$('start').disabled=true}
  else if(!active&&!startBusy)$('start').disabled=false;
 }catch(e){if(!document.hidden)message(e.message)}finally{heartbeatBusy=false}
}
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
$('accountToggle').addEventListener('click',async()=>{$('accountPanel').hidden=false;$('accountPanel').scrollIntoView({behavior:'smooth'});try{await accountRefresh();await refreshSessions();if(identity?.permissions.includes('manage_users'))await refreshUsers()}catch(e){message(e.message)}});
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
