'use strict';
const form=document.getElementById('loginForm'), message=document.getElementById('loginMessage'), button=document.getElementById('loginButton');
form.addEventListener('submit',async e=>{
 e.preventDefault();button.disabled=true;message.textContent='Comprobando acceso…';
 const password=document.getElementById('loginPassword');
 try{
  const r=await fetch('/api/login',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Shield-Control':'1'},body:JSON.stringify({name:document.getElementById('loginName').value,password:password.value})});
  const data=await r.json();if(!r.ok)throw Error(data.error||'Acceso denegado');
  location.replace('/');
 }catch(e){message.textContent=e.message;password.value='';password.focus()}finally{button.disabled=false}
});
