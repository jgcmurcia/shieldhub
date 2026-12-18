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
$('passwordForm').addEventListener('submit',async e=>{e.preventDefault();try{await post('/api/password',{old:$('oldPassword').value,new:$('newPassword').value,code:$('passwordCode').value.trim()});stop();location.replace('/')}catch(e){message(e.message)}finally{$('oldPassword').value='';$('newPassword').value='';$('passwordCode').value=''}});
$('logout').addEventListener('click',async()=>{try{stop();await post('/api/logout',{});location.replace('/')}catch(e){message(e.message)}});
$('revokeMine').addEventListener('click',async()=>{try{if(!identity)return;stop();await post('/api/users/revoke',{id:identity.id});location.replace('/')}catch(e){message(e.message)}});
accountRefresh();setInterval(accountRefresh,8000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)accountRefresh()});

const auditNames={bootstrap:'Creación del propietario',login:'Inicio de sesión',logout:'Cierre de sesión',
 user_create:'Alta de usuario',user_edit:'Edición de usuario',user_disable:'Desactivación de usuario',
 sessions_revoke:'Revocación de sesiones',password_change:'Cambio de contraseña',privacy_on:'Modo privado activado',
 privacy_off:'Modo privado desactivado',delegate:'Cesión de mando',reclaim:'Fin de cesión de mando',
 viewer_kick:'Desconexión de espectador',direct_start:'Inicio de reproducción directa',direct_stop:'Fin de reproducción directa',
 hls_start:'Inicio de reproducción HLS',hls_stop:'Fin de reproducción HLS',remote:'Uso del mando',wake:'Despertar',power:'Encendido / suspensión',totp_enable:'Activación de 2FA',totp_disable:'Desactivación de 2FA',recovery_rotate:'Renovación de códigos',recovery_use:'Uso de código de recuperación'};
const auditResults={ok:'Correcto',denied:'Denegado',error:'Error'};
let auditCursor=null,auditBusy=false;
for(const [value,name] of Object.entries(auditNames)){
 const option=document.createElement('option');option.value=value;option.textContent=name;$('auditEvent').append(option);
}
async function refreshAudit(append=false){
 if(auditBusy||append&&!auditCursor)return;
 auditBusy=true;
 for(const id of ['auditRefresh','auditEvent','auditOutcome','auditMore'])$(id).disabled=true;
 const status=$('auditStatus'),list=$('auditList');
 if(!append){auditCursor=null;list.replaceChildren();$('auditMore').hidden=true}
 status.textContent='Cargando historial…';
 try{
  const q=new URLSearchParams();
  if($('auditEvent').value)q.set('event',$('auditEvent').value);
  if($('auditOutcome').value)q.set('outcome',$('auditOutcome').value);
  if(append)q.set('before',String(auditCursor));
  const data=await getAccount('/api/audit'+(q.size?'?'+q.toString():''));
  $('auditScope').textContent=(data.scope==='all'?'Actividad de todas las cuentas.':'Solo tu propia actividad.')+' Hasta '+data.days+' días o '+data.max_events.toLocaleString()+' eventos en total.';
  for(const entry of data.events){
   const row=document.createElement('div');row.className='audit-row';
   const label=document.createElement('div'),action=document.createElement('strong'),meta=document.createElement('p');
   action.textContent=auditNames[entry.event]||entry.event;
   meta.className='footnote';meta.textContent=(entry.actor_name||'Sin identificar')+(entry.target?' → '+entry.target:'')+' · '+new Date(entry.created*1000).toLocaleString();
   label.append(action,meta);
   const result=document.createElement('span');result.className='audit-result';result.dataset.outcome=entry.outcome;
   result.textContent=auditResults[entry.outcome]||entry.outcome;row.append(label,result);list.append(row);
  }
  auditCursor=data.next;$('auditMore').hidden=!auditCursor;
  status.textContent=(data.warning?'Aviso: no se han podido guardar algunos eventos del directo. ':'')+(!list.childElementCount?'No hay actividad para estos filtros.':'');
 }catch(e){status.textContent=e.message}finally{
  auditBusy=false;for(const id of ['auditRefresh','auditEvent','auditOutcome','auditMore'])$(id).disabled=false;
 }
}
$('auditRefresh').addEventListener('click',()=>refreshAudit());
$('auditEvent').addEventListener('change',()=>refreshAudit());
$('auditOutcome').addEventListener('change',()=>refreshAudit());
$('auditMore').addEventListener('click',()=>refreshAudit(true));
$('accountToggle').addEventListener('click',()=>refreshAudit());

let totpBusy=false,totpActive=false;
function clearTotpSetup(){
 $('totpSecret').textContent='';$('totpConfirmCode').value='';$('totpConfirm').hidden=true;
}
function clearRecovery(){ $('totpCodes').textContent='';$('totpRecovery').hidden=true; }
function showRecovery(codes){
 $('totpCodes').textContent=codes.join('\n');$('totpRecovery').hidden=false;
}
async function refreshTotp(){
 const data=await getAccount('/api/totp');totpActive=data.enabled;
 $('totpStatus').textContent=data.enabled?'Activado · '+data.recovery_remaining+' códigos de recuperación disponibles':'Desactivado · puedes activar el doble factor.';
 $('totpManage').hidden=false;$('totpBegin').hidden=data.enabled;
 $('totpRotate').hidden=!data.enabled;$('totpDisable').hidden=!data.enabled;
 $('totpManageCodeLabel').hidden=!data.enabled;$('totpManageCode').disabled=!data.enabled;$('totpManageCode').required=data.enabled;
 $('passwordFactor').hidden=!data.enabled;$('passwordCode').disabled=!data.enabled;$('passwordCode').required=data.enabled;
}
async function runTotp(work){
 if(totpBusy)return;totpBusy=true;
 const buttons=$('totpPanel').querySelectorAll('button');buttons.forEach(b=>b.disabled=true);
 try{await work()}catch(e){message(e.message+' · Comprueba la contraseña, el código y la hora del dispositivo. Si has alcanzado el límite, espera cinco minutos.')}
 finally{totpBusy=false;buttons.forEach(b=>b.disabled=false);$('totpPassword').value='';$('totpManageCode').value='';$('totpConfirmCode').value=''}
}
$('totpManage').addEventListener('submit',e=>{e.preventDefault();if(totpActive)return;runTotp(async()=>{
 const data=await post('/api/totp/begin',{password:$('totpPassword').value});clearRecovery();
 $('totpSecret').textContent=data.secret;$('totpConfirm').hidden=false;$('totpConfirmCode').focus();
})});
$('totpConfirm').addEventListener('submit',e=>{e.preventDefault();runTotp(async()=>{
 const data=await post('/api/totp/confirm',{code:$('totpConfirmCode').value.trim()});clearTotpSetup();
 showRecovery(data.recovery_codes);await refreshTotp();message('Doble factor activado. Guarda los códigos.');
})});
$('totpCancel').addEventListener('click',clearTotpSetup);
$('totpDone').addEventListener('click',clearRecovery);
async function manageTotp(disable){
 if(!$('totpManage').reportValidity())return;
 if(!confirm(disable?'¿Desactivar el doble factor?':'¿Renovar los códigos? Los anteriores dejarán de funcionar.'))return;
 return runTotp(async()=>{
  const data=await post(disable?'/api/totp/disable':'/api/totp/recovery',{password:$('totpPassword').value,code:$('totpManageCode').value.trim()});
  clearTotpSetup();clearRecovery();if(!disable)showRecovery(data.recovery_codes);
  await refreshTotp();message(disable?'Doble factor desactivado':'Códigos renovados. Guárdalos.');
 });
}
$('totpDisable').addEventListener('click',()=>manageTotp(true));
$('totpRotate').addEventListener('click',()=>manageTotp(false));
$('accountToggle').addEventListener('click',()=>refreshTotp().catch(e=>message(e.message)));
$('accountClose').addEventListener('click',()=>{clearTotpSetup();clearRecovery();$('totpPassword').value='';$('totpManageCode').value='';$('passwordCode').value=''});
