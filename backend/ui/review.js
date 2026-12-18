(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const draft = el('draft');
  const engine = {nut:'营养',mov:'运动',rec:'恢复'};
  const labels = {
    waiting:'正在撤销旧行动…', editing:'请核对文字后发送。', capturing:'等待设备转写…',
    partial:'转写中，请稍候。', verify:'请核对转写，确认后再发送。', sending:'正在核对本轮输入…',
    pause:'已暂停普通行动，请联系医护人员核对限制。', urgent:'已停止普通行动。',
    refused:'好的，本轮不安排。', clarify:'暂不安排。如愿意，可以说得更具体些。',
    sleep:'已识别睡眠意图。本次验证不写入睡眠记录。', card:'一次只做一件，随时可以跳过。',
    cancelled:'本轮已停止。', confirming:'正在等待入账回执…', credited:'已收到服务端完成回执。',
    closed:'本页已清屏，正在撤销会话。', 'offline-closed':'已清屏，撤销尚未确认。请勿交接此会话。',
    unavailable:'无法核对当前状态，已停用旧操作。可使用紧急求助。'
  };
  function help() {
    el('help').hidden=false;
    el('urgent').focus();
  }
  let control, locked=false, timer, idle, revision=0;
  el('sos').onclick=()=>{ help(); if(control) control.help(); };
  function clearCard() {
    clearTimeout(timer);
    el('card').hidden=true;
    el('done').disabled=true;
    el('done').onclick=null;
    for(const id of ['title','task','intro','engine']) el(id).textContent='';
  }
  function meter(data) {
    if (!Number.isSafeInteger(data.count) || data.count<0 || data.cells!==Math.floor(data.count/3))
      throw Error();
    el('progress').textContent='已完成 '+data.count+' 件 · 点亮 '+data.cells+' 格';
  }
  function paint(view) {
    clearCard();
    revision++;
    const status=view.status;
    el('status').textContent=labels[status] || labels.unavailable;
    if(view.unsynced) el('status').textContent+=' 服务端尚未确认，请勿继续操作。';
    if (status==='closed' || status==='offline-closed') {
      locked=true;
      clearTimeout(idle);
      draft.value='';
      el('space').hidden=true;
      el('progress').textContent='';
      return;
    }
    if (status==='verify') draft.value=view.text;
    if (['pause','urgent','cancelled','credited','sending'].includes(status)) draft.value='';
    if (['urgent','pause'].includes(status)) el('entry').hidden=true;
    if (status==='urgent') help();
    if (status==='credited') meter(view);
    if (status==='card') {
      el('engine').textContent=engine[view.engine]+' · 约 '+view.seconds+' 秒';
      el('title').textContent=view.title;
      el('task').textContent=view.action;
      el('intro').textContent=view.intro+' · '+({static:'固定文案',fallback:'降级文案',substitute:'离线替身'}[view.source]);
      el('card').hidden=false;
      el('done').disabled=false;
      el('done').onclick=()=>control.complete(view.decision);
      timer=setTimeout(()=>control.cancel(),85000);
    }
  }
  window.connectBedside=(token,device)=>{
    if(control || locked || !token || !device) return false;
    async function call(path,body) {
      const response=await fetch(path,{
        method:body?'POST':'GET',cache:'no-store',credentials:'omit',redirect:'error',
        headers:{'Authorization':'Bearer '+token,'X-Device':device,'Content-Type':'application/json'},
        body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(5000),
        keepalive:path==='/logout' || path==='/interrupt'
      });
      if (!response.ok) throw Error();
      return response.status===204 ? null : response.json();
    }
    const eventKeys=new Map();
    const api={
      start:kind=>call('/turn',{kind}),
      decide:(turn,original,edited)=>call('/decision',{turn,original,edited}),
      restrict:(status,text)=>call('/interrupt',{status,text:text.slice(0,1600)}),
      valid:r=>/^[a-f0-9]{32}$/.test(r.decision) && Object.hasOwn(engine,r.engine)
        && Number.isInteger(r.seconds) && r.seconds>=1 && r.seconds<=60
        && [r.title,r.action,r.intro].every(t=>typeof t==='string' && t.trim() && t.length<=120)
        && ['static','substitute','fallback'].includes(r.source)
        && ['按自己的节奏来。','可以随时跳过。','只选这一件。'].includes(r.intro),
      finish:decision=>{
        if(!eventKeys.has(decision)) eventKeys.set(decision,crypto.randomUUID().replaceAll('-',''));
        return call('/finish',{decision,event:eventKeys.get(decision),confirmed:true});
      },
      logout:async()=>{
        try {await call('/logout',{}); el('status').textContent='已清屏，服务端已撤销会话。';}
        finally {token='';eventKeys.clear();}
      }
    };
    control=createController(api,paint,()=>window.speechSynthesis?.cancel());
    window.BedsideDevice=Object.freeze(control.device);
    const leave=()=>control.close();
    function heartbeat(){
      if (locked) return;
      clearTimeout(idle);
      idle=setTimeout(leave, 270000);
    }
    for(const kind of ['pointerdown','keydown']) addEventListener(kind,heartbeat);
    heartbeat();
    document.addEventListener('visibilitychange',()=>{if(document.hidden)leave();});
    for(const name of ['pagehide','offline','freeze']) addEventListener(name,leave);
    draft.oninput=()=>control.edit(draft.value);
    el('send').onclick=()=>control.submit(draft.value);
    el('cancel').onclick=el('skip').onclick=()=>control.cancel();
    el('exit').onclick=leave;
    el('reload').onclick=async()=>{
      const seq=revision;
      try {
        const result=await call('/progress');
        if(!locked && revision===seq) meter(result);
      } catch { if(!locked) leave(); }
    };
    for(const btn of document.querySelectorAll('[data-choice]'))
      btn.onclick=()=>control.submit(btn.dataset.choice,'shortcut');
    el('space').hidden=false;
    el('status').textContent='已连接隔离测试会话。';
    el('reload').click();
    return true;
  };
})();
