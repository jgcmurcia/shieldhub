'use strict';
// Route selection is per playback. Never remember consent across sessions.
class ShieldAudio {
  constructor(select,hint,request,ask){
    this.select=select;this.hint=hint;this.request=request;this.ask=ask;
    this.tv=select.querySelector('[value="off"]');
    this.web=select.querySelector('[value="auto"]');
    this.both=select.querySelector('[value="dup"]');
    this.allowed=false;this.shared=null;this.playing=false;
    this.sdk=null;this.canDuplicate=false;this.probing=false;this.nextProbe=0;
    this.select.value='off';
    select.addEventListener('change',()=>this.render());
    this.render();
  }
  async probe(){
    if(!this.allowed||this.probing||Date.now()<this.nextProbe)return;
    this.probing=true;
    try{
      const data=await this.request('/api/audio/capabilities',{});
      this.sdk=Number.isInteger(data.sdk)?data.sdk:null;
      this.canDuplicate=this.sdk>=33&&data.duplicate===true;
    }catch{this.sdk=null;this.canDuplicate=false}
    finally{
      this.nextProbe=Date.now()+(this.sdk===null?30000:240000);
      this.probing=false;this.render();
    }
  }
  update(allowed,shared){
    this.allowed=allowed;this.shared=shared;
    this.render();
    if(allowed&&!document.hidden)this.probe();
  }
  render(){
    const shared=this.shared;
    const route=shared?.audio==='aac'?'auto':shared?.audio;
    const sharingAudio=!!shared&&route!=='off';
    this.tv.textContent=sharingAudio?'Sin audio aquí':'Solo TV';
    this.web.disabled=shared?route!=='auto':this.sdk!==null&&this.sdk<30;
    this.both.disabled=shared?route!=='dup':!this.canDuplicate;
    this.both.hidden=this.both.disabled&&this.select.value!=='dup';
    this.web.textContent=sharingAudio&&route==='auto'?'Escuchar aquí':'Solo web';
    this.select.disabled=!this.allowed||this.playing||route==='off';
    if(!this.playing&&(!this.allowed||this.select.selectedOptions[0]?.disabled))this.select.value='off';
    const mode=this.select.value;
    let hint;
    if(!this.allowed)hint='Tu cuenta no tiene acceso al audio web.';
    else if(this.playing)hint='Para cambiar el destino del audio, detén tu reproducción primero.';
    else if(shared){
      if(route==='off')hint='El directo deja el sonido en la TV. El destino se podrá cambiar cuando salga el último espectador.';
      else if(shared.transport==='hls')hint='El directo HLS ya tiene audio. Para unirte selecciona «'+(route==='dup'?'TV + web':'Escuchar aquí')+'».';
      else hint=route==='dup'?'El directo ya comparte el audio con la TV.':'El directo ya ha desviado el sonido de la TV a la web.';
    }else if(mode==='auto')hint='Solo web silenciará la TV mientras dure la captura.';
    else if(mode==='dup')hint='Algunas aplicaciones impiden compartir el sonido. La TV seguirá sonando.';
    else if(this.sdk!==null&&this.sdk<30)hint='Este dispositivo solo admite el sonido en la TV.';
    else if(this.sdk!==null&&this.sdk<33)hint='El sonido se queda en la TV. Para duplicarlo se necesita Android 13 o superior.';
    else if(this.sdk===null&&!this.probing)hint='El sonido se queda en la TV. Duplicación pendiente de comprobar la versión de Android.';
    else hint='El sonido se queda en la TV.';
    const version=({30:'11',31:'12',32:'12L',33:'13',34:'14',35:'15',36:'16'})[this.sdk];
    this.hint.textContent=(version?'Android '+version+' · ':'')+hint;
  }
  prepare(){
    const mode=this.select.value;
    if(!this.allowed&&mode!=='off')return null;
    if(mode==='dup'&&!this.canDuplicate&&this.shared?.audio!=='dup')return null;
    const redirect=mode==='auto'&&!this.shared;
    if(redirect&&!this.ask('El sonido dejará de oírse en la televisión mientras dure la captura compartida. ¿Enviar el audio solo a la web?')){
      this.select.value='off';this.render();return null;
    }
    this.playing=true;this.render();
    return {audio:mode,web_confirmed:redirect};
  }
  reset(){
    this.playing=false;this.select.value='off';this.shared=null;this.render();
  }
}
