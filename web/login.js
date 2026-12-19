'use strict';
const form=document.getElementById('loginForm'), message=document.getElementById('loginMessage'), button=document.getElementById('loginButton');
form.addEventListener('submit',async e=>{
 e.preventDefault();button.disabled=true;message.textContent='Comprobando acceso…';
 const password=document.getElementById('loginPassword'), code=document.getElementById('loginCode');
 try{
  const r=await fetch('/api/login',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Shield-Control':'1'},body:JSON.stringify({name:document.getElementById('loginName').value,password:password.value,code:code.disabled?undefined:code.value.trim()})});
  const data=await r.json();if(r.status===428&&data.factor_required){document.getElementById('loginFactor').hidden=false;code.disabled=false;code.required=true;code.focus();message.textContent='Introduce el código de tu aplicación o uno de recuperación.';return}if(!r.ok)throw Error(data.error||'Acceso denegado');
  location.replace('/');
 }catch(e){message.textContent=e.message;code.value='';if(!code.disabled)code.focus();else{password.value='';password.focus()}}finally{button.disabled=false}
});
