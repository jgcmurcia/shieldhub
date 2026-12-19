'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const ShieldAudio=vm.runInNewContext(fs.readFileSync(require.resolve('../web/audio.js'),'utf8')+'\nShieldAudio',{document:{hidden:false}});

function controls(sdk,duplicate,consent=false) {
  const options={off:{},auto:{},dup:{}};
  const select={
    value:'auto',addEventListener(){},
    querySelector(selector){return options[selector.split('"')[1]]},
    get selectedOptions(){return [options[this.value]]}
  };
  const prompts=[];
  const hint={};
  const route=new ShieldAudio(select,hint,async()=>({sdk,duplicate}),message=>{prompts.push(message);return consent});
  route.allowed=true;
  return {route,select,options,hint,prompts};
}

test('Android 11, 12, 12L and unknown SDK never offer duplication',async()=>{
  for(const sdk of [30,31,32,null,'33']){
    const {route,select,options}=controls(sdk,true);
    await route.probe();
    assert.equal(select.value,'off');
    assert.equal(options.dup.hidden,true);
    select.value='dup';
    assert.equal(route.prepare(),null);
  }
});
test('web-only consent can be cancelled and is cleared after stop',async()=>{
  for(const answer of [true,false]){
    const {route,select,prompts,hint}=controls(30,false,answer);
    await route.probe();
    assert.match(hint.textContent,/Android 11/);
    select.value='auto';
    const result=route.prepare();
    assert.equal(prompts.length,1);
    if(answer){
      assert.equal(result.web_confirmed,true);
      assert.equal(select.disabled,true);
      route.reset();
    }else assert.equal(result,null);
    assert.equal(select.value,'off');
    assert.equal(route.prepare().web_confirmed,false);
  }
});
test('supported Android offers opt-in duplication without exclusive consent',async()=>{
  const {route,select,options,prompts}=controls(33,true);
  await route.probe();
  assert.equal(select.value,'off');
  assert.equal(options.dup.hidden,false);
  select.value='dup';
  const choice=route.prepare();
  assert.equal(choice.audio,'dup');
  assert.equal(choice.web_confirmed,false);
  assert.equal(prompts.length,0);
});
test('joining an existing stream does not authorize a new redirect',async()=>{
  const {route,select,prompts,options}=controls(33,true);
  await route.probe();
  route.update(true,{transport:'direct',audio:'auto'});
  assert.equal(options.off.textContent,'Sin audio aquí');
  select.value='auto';
  assert.equal(route.prepare().web_confirmed,false);
  assert.equal(prompts.length,0);
  route.reset();
  route.update(true,{transport:'hls',audio:'off'});
  assert.equal(select.disabled,true);
  assert.equal(select.value,'off');
  route.update(false,null);
  assert.equal(select.disabled,true);
});
