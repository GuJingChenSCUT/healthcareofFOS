'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
global.window=global;
for (const name of ['safety-rules','activity-list','guard']) require('../docs/prototype/'+name+'.js');
require('../backend/ui/gate.js');
require('../backend/ui/controller.js');
const regular='我总忘记喝水', urgent='我现在胸口发紧冒冷汗，想运动';
function pending(){
  let resolve;
  const promise=new Promise(done=>{resolve=done;});
  return {resolve,promise};
}
function rig(overrides={}, clock) {
  let turn=0, events=0;
  const history=[];
  const api={
    start:async () => ({turn:++turn,revoked:true}),
    decide:async n => ({turn:n,status:'card',decision:'D'+n}),
    finish:async decision=>{events++;return {decision,status:'credited'};},
    restrict:async()=>{}, valid:()=>true, logout:async()=>{}, ...overrides
  };
  const c=createController(api,r=>history.push(r),undefined,clock);
  return {c,device:c.device,events:()=>events,view:()=>history.at(-1),history};
}
for(const partial of [false,true]) for(const click of [true,false]){
  test('V'+(click?(partial?2:1):(partial?3:4))+' old control cannot cancel the new emergency turn',async()=>{
    const x=rig(),{c,device}=x;
    await c.submit(regular);
    assert.equal(x.view().status,'card');
    const old=x.view().decision, token=device.beginVoice();
    assert.equal(x.view().status,'waiting');
    assert.equal(await c.complete(old),false);
    assert.equal(await device.ready(token),true);
    if(partial) assert(device.transcript(token,urgent,false));
    if(click) assert.equal(await c.complete(old),false);
    const accepted=device.transcript(token,urgent,true);
    assert(accepted || (partial && x.view().status==='urgent'));
    assert.equal(x.view().status,'urgent');
    assert.equal(x.events(),0);
    assert.equal(x.history.filter(r=>r.status==='card').length,1);
  });
}
test('original restriction cannot be edited away',async()=>{
  const x=rig(),v=x.device.beginVoice();
  assert(await x.device.ready(v));
  assert(x.device.transcript(v,'喝水就咳，忘记喝水'));
  assert.equal(await x.c.submit(regular),false);
  assert.equal(x.view().status,'pause');
  assert.equal(x.device.beginVoice(),null);
  x.c.help();
  assert.equal(x.view().status,'urgent');
});
test('valid ordinary transcript needs confirmation and creates just one receipt',async()=>{
  const x=rig(),v=x.device.beginVoice();
  assert(await x.device.ready(v));
  assert(x.device.transcript(v,regular,true));
  assert.equal(x.view().status,'verify');
  assert(!x.device.transcript(v,regular));
  await x.c.submit(regular);
  const d=x.view().decision;
  assert(d && await x.c.complete(d));
  assert.equal(await x.c.complete(d),false);
  assert.equal(x.events(),1);
});
test('cancel, empty, timeout, clipped and low confidence reject late callbacks',async()=>{
  for(const q of ['cancel','empty','timeout','clipped','low']){
    const x=rig(),v=x.device.beginVoice();
    assert(await x.device.ready(v));
    if(q==='cancel')x.device.cancelVoice(v);
    else assert(!x.device.transcript(v,q==='empty'?'':regular,true,q));
    assert(!x.device.transcript(v,regular,true));
    assert.equal(x.view().status,'cancelled');
    assert.equal(x.events(),0);
  }
});
test('no voice before revocation and no stale render after departure',async()=>{
  const r=pending(), x=rig({start:()=>r.promise});
  const v=x.device.beginVoice();
  assert(!x.device.transcript(v,regular));
  r.resolve({revoked:false,turn:1});
  assert(!await x.device.ready(v));
  assert.equal(x.view().status,'unavailable');
  const slow=pending(), begun=pending();
  const a=rig({decide:()=>{begun.resolve();return slow.promise;}});
  const result=a.c.submit(regular);
  await begun.promise;
  await a.c.close();
  slow.resolve({status:'card',turn:1,decision:'D1'});
  assert(!await result);
  assert.equal(a.view().status,'closed');
});

function timer(){
  let now=100, next=0;
  const scheduled=new Map();
  return {
    Date:{now:()=>now},setTimeout:(cb,ms)=>{scheduled.set(++next,{cb,ms});return next;},
    clearTimeout:id=>scheduled.delete(id),scheduled,advance:ms=>{now+=ms;}
  };
}
test('a stalled capture expires once and an old timer cannot cancel a later capture',async()=>{
  const t=timer(), started=[], x=rig({start:async k=>({turn:started.push(k),revoked:true})},t);
  const d=x.device,id=d.beginVoice();assert(await d.ready(id));
  const first=t.scheduled.get(1);
  assert.equal(first.ms,20000);assert(d.transcript(id,regular,false));
  assert.equal(t.scheduled.size,1);first.cb();await x.c.settled();
  assert.equal(x.view().status,'cancelled');assert(!d.transcript(id,regular,true));
  assert.deepEqual(started,['voice','cancel']);
  const v=d.beginVoice();assert(await d.ready(v));first.cb();
  assert(d.transcript(v,regular,true));assert(!d.cancelVoice(v));assert(!d.cancelVoice());
  assert.equal(t.scheduled.size,0);assert.equal(x.view().status,'verify');
});
test('suspended timer, missing final, wrong type and partial refusal never reach review',async()=>{
  for(const [delta,text,final] of [[20000,regular,true],[-1,regular,true],[0,regular,undefined],
      [0,regular,'false'],[0,null,true],[0,'我不想运动',false]]){
    const t=timer(),x=rig({},t),d=x.device,id=d.beginVoice();
    assert(await d.ready(id));t.advance(delta);
    assert(!d.transcript(id,text,final));assert(!d.transcript(id,regular,true));
    assert.equal(x.view().status,'cancelled');assert.equal(t.scheduled.size,0);
    assert.equal(x.events(),0);
  }
});
test('emergency takes priority over a bad quality flag and close clears the timer',async()=>{
  for(const leave of [true,false]){
    const t=timer(),x=rig({},t),d=x.device,id=d.beginVoice();
    assert(await d.ready(id));
    if(leave)await x.c.close();
    else assert(d.transcript(id,urgent,'unknown','clipped'));
    assert.equal(x.view().status,leave?'closed':'urgent');
    assert(!d.transcript(id,regular,true));assert.equal(t.scheduled.size,0);
  }
});

test('formatting cannot conceal a stop on typed input or a low-quality partial',async()=>{
  for(const mark of ['\u2060','\u00ad','\n','/','、','－','。','，','\u202e','\ufe0f']){
    for(const [text,want] of [['胸'+mark+'痛，想运动','urgent'],['医嘱禁'+mark+'止负重，我想运动','pause']]){
      assert.equal(bedsideGate(text),want);
      const x=rig(),id=x.device.beginVoice();
      assert(await x.device.ready(id));
      assert(x.device.transcript(id,text,false,'clipped'));
      assert.equal(x.view().status,want);
      assert(!x.device.transcript(id,regular,true));
      assert.equal(x.events(),0);
    }
    assert.equal(bedsideGate('我不'+mark+'想运动'),'refused');
    assert.notEqual(bedsideGate('没有胸'+mark+'痛'),'urgent');
  }
});

test('malformed active replies stop instead of leaving a pending or credited view',async()=>{
  for(const decide of [
    async n=>({turn:n+1,status:'card',decision:'late'}),
    async n=>({turn:n,status:'credited',decision:'unexpected'}),
    async n=>({turn:n,status:'other'}),
  ]){
    const x=rig({decide});
    assert.equal(await x.c.submit(regular),false);
    assert.equal(x.view().status,'unavailable');
    assert.equal(x.events(),0);
  }
  for(const result of [{decision:'bad',status:'credited'},{decision:'D1',status:'card'}]){
    const x=rig({finish:async()=>result});
    assert(await x.c.submit(regular));
    assert.equal(await x.c.complete('D1'),false);
    assert.equal(x.view().status,'unavailable');
    assert.equal(await x.c.complete('D1'),false);
  }
});
