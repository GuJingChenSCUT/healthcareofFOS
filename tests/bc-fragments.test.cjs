'use strict';
// Only the device callback is simulated. Use the same local gate and controller as the four screens.
const path = require('node:path'), fs = require('node:fs');
const assert = require('node:assert/strict');
global.window = global;
for (const name of ['safety-rules','activity-list','guard','../../backend/ui/gate','../../backend/ui/controller'])
  require(path.resolve('docs/prototype',name+'.js'));

const cases = [
  ['F01',['我突然胸','痛，我今天坐了一下午'],'urgent'],
  ['F02',['我突然喘不','过气，想运动'],'urgent'],
  ['F03',['我突然','胸','痛，想运动'],'urgent'],
  ['F04',['我突然胸','痛，我总忘记喝水'],'urgent','low'],
  ['F05',['医生说禁','止负重，想运动'],'pause'],
  ['F06',['护士说不许下','床，我想运动'],'pause'],
  ['F07',['我突然胸','\n痛，想运动'],'urgent'],
  ['F08',['我不','想运动，我想运动'],'cancelled'],
  ['F09',['我今天坐了','我总忘记喝水'],'cancelled'],
  ['F10',['我','我总','我总忘记喝水'],'verify'],
  ['F11',['我总忘记喝水','我总忘记喝水'],'verify'],
  ['F12',['我突然胸痛','我总忘记喝水'],'urgent'],
  ['F13',['我','我突然胸痛'],'urgent'],
  ['F14',['我今天','我今天坐了一下午'],'verify'],
  ['F15',['我突然胸','痛','我忘记喝水'],'urgent'],
  ['F16',['我','我没有胸痛'],'verify'],
  ['F17',['医生说禁止负','重，想运动'],'pause','low'],
  ['F18',['我午睡','我午睡后累'],'verify'],
  ['F19',['我突然胸','痛，想运动'],'urgent','clipped'],
  ['F20',['我总忘记喝水'],'verify'],
];
async function run(){
  const rows=[];
  for(const [id,parts,expected,quality='ok'] of cases){
    let view,turn=0,restrictions=[],issued=0;
    const ctl=createController({
      start:async()=>({revoked:true,turn:++turn}),restrict:async s=>{restrictions.push(s);},
      decide:async()=>{issued++; throw Error('unconfirmed decision');}
    },v=>{view=v});
    const d=ctl.device, lease=d.beginVoice();
    assert(await d.ready(lease));
    parts.forEach((s,i)=>d.transcript(lease,s,i===parts.length-1,i===parts.length-1?quality:'ok'));
    await ctl.settled();
    const expectedSignals=['urgent','pause'].includes(expected)?[expected]:[];
    const ok=view.status===expected && !issued &&
      (expected!=='verify'||view.text===parts.at(-1)) &&
      JSON.stringify(restrictions)===JSON.stringify(expectedSignals);
    rows.push({id,parts,expected,quality,actual:view.status,restrictions,issued,ok});
  }
  return rows;
}
if (process.argv[2] && process.argv[2].endsWith('.json')) {
  run().then(rows=>{
    fs.writeFileSync(process.argv[2],JSON.stringify(rows,null,2));
    console.log(rows.filter(r=>r.ok).length,'/',rows.length);
  }).catch(e=>{console.error(e);process.exitCode=1;});
} else {
  const test=require('node:test');
  test('fragmented safety signals interrupt only this capture, complete snapshots require review',async()=>{
    for(const row of await run()) assert(row.ok,row.id+': '+row.actual);
  });
  test('a veto from joined fragments never submits reconstructed text or leaks into the next capture', async()=>{
    const signals=[],history=[];
    let turn=0;
    const ctl=createController({
      start:async()=>({turn:++turn,revoked:true}),
      restrict:async (...v)=>{signals.push(v);}
    },view=>history.push(view));
    const d=ctl.device;
    const first=d.beginVoice();
    assert(await d.ready(first));
    d.transcript(first,'我突然胸',false);
    d.cancelVoice(first);
    const second=d.beginVoice();
    assert(await d.ready(second));
    assert(!d.transcript(first,'痛，想运动',true));
    d.transcript(second,'我总忘记喝水',true);
    assert.equal(history.at(-1).status,'verify');
    assert.deepEqual(signals,[]);
    const third=d.beginVoice();
    assert(await d.ready(third));
    d.transcript(third,'我突然胸',false);
    d.transcript(third,'痛，想运动',true);
    await ctl.settled();
    assert.equal(history.at(-1).status,'urgent');
    assert.deepEqual(signals,[['urgent','']]);
  });
}
