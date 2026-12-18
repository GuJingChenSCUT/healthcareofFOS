'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const {jobs,url}=JSON.parse(fs.readFileSync(0,'utf8'));
const out=process.argv[2],log=[];
const urgent='我现在胸口发紧冒冷汗，想运动',ordinary='我总忘记喝水',restricted='喝水就咳，忘记喝水';
(async()=>{
 const b=await chromium.launch({channel:process.env.S01_CHANNEL||'msedge'});
 try{
  for(const [index,{key,token,device}] of jobs.entries()){
   const ctx=await b.newContext({viewport:{width:390,height:844},locale:'zh-CN',permissions:[]});
   const p=await ctx.newPage(),errors=[],requests=[];
   p.setDefaultTimeout(6500);
   p.on('pageerror',e=>errors.push(e.message));
   p.on('request',r=>{assert(r.url().startsWith(url+'/'));requests.push([r.method(),new URL(r.url()).pathname]);});
   await p.goto(url+'/');
   const api=async(route,data)=>p.evaluate(async v=>{
    const r=await fetch(v.route,{method:v.data?'POST':'GET',
     headers:{authorization:'Bearer '+v.token,'X-Device':v.device,'Content-Type':'application/json'},
     body:v.data?JSON.stringify(v.data):undefined});
    return {status:r.status,cache:r.headers.get('cache-control'),result:await r.json()};
   },{route,token,device,data});
   const state=async text=>p.locator('#status').filter({hasText:text}).waitFor();
   const count=async()=>{const r=await api('/progress');assert.equal(r.cache,'no-store');return r.result.count};
   const begin=async()=>{
    const id=await p.evaluate(()=>BedsideDevice.beginVoice());
    assert(await p.locator('#done').isDisabled());
    assert(await p.evaluate(id=>BedsideDevice.ready(id),id));
    return id;
   };
   const tell=(id,text,final)=>p.evaluate(v=>BedsideDevice.transcript(...v),[id,text,final]);
   const card=async()=>{
    const response=p.waitForResponse(url+'/decision');
    const decisions=()=>requests.filter(x=>x[1]==='/decision').length;
    const before=decisions();
    await p.locator('[data-choice]').first().click();
    assert(await p.locator('#draft').inputValue());
    assert(await p.locator('#card').isHidden());
    assert.equal(decisions(),before);
    await p.locator('#review').click();
    await p.getByRole('heading',{name:'我听懂了'}).waitFor();
    assert.equal(decisions(),before);
    if(index===4)await p.screenshot({path:path.join(out,'verify.png'),fullPage:true});
    await p.locator('#send').click();
    const r=await (await response).json();
    assert.equal(r.status,'card');
    await p.locator('#done').waitFor();
    assert.equal(await p.locator('#task').innerText(),r.action);
    assert.equal(await p.locator('#title').innerText(),r.title);
    if(index===4)await p.screenshot({path:path.join(out,'one.png'),fullPage:true});
    return r.decision;
   };
   try{
    await p.evaluate(v=>connectBedside(v.token,v.device),{device,token});
    await p.locator('#progress').filter({hasText:'0 件'}).waitFor();
    if(index===0)await p.screenshot({path:path.join(out,'landing.png'),fullPage:true});
    let accepted=null,stale=null,entered=null;
    if(['V5','V6','V7','V8'].includes(key)){
      const d=await card();
      if(key==='V5')await p.clock.install();
      const id=await begin();
      if(key==='V5'){
        assert(await tell(id,ordinary,false));
        await p.clock.fastForward(21000);
      }else if(key==='V6')assert(!await tell(id,ordinary,'false'));
      else if(key==='V7')assert(!await tell(id,'我不想运动',false));
      else assert(await p.evaluate(v=>BedsideDevice.transcript(v.id,v.text,false,'low'),{id,text:urgent}));
      await state(key==='V8'?'已停止普通行动':'本轮已停止');
      assert(!await tell(id,ordinary,true));
      assert(!await p.evaluate(n=>BedsideDevice.ready(n),id));
      stale=(await api('/finish',{decision:d,event:'b'.repeat(32),confirmed:true})).status;
      assert.equal(stale,409);
    } else if(key==='O1') {
     await p.locator('#draft').fill(restricted);
     await state('已暂停');
    } else if(['O2','O3','O4'].includes(key)){
     const id=await begin();
     accepted=await tell(id,key==='O4'?'医生让我限水，忙忘了喝水':restricted,true);
     if(key!=='O2')await p.evaluate(v=>{
       const q=document.querySelector('#draft'); q.value=v;q.dispatchEvent(new Event('input'));
       document.querySelector('#send').click();
     },ordinary);
     await state('已暂停');
    } else if(key==='O8'){
     accepted=await tell(await begin(),urgent,true);
    } else if(key==='O9'){
     await card();
     await p.locator('#done').click();
     await state('已收到');
    await p.locator('#receipt .summary').waitFor();
    assert.equal(await p.locator('.engine-totals .nut strong').innerText(),'1');
     assert.match(await p.locator('#progress').innerText(),/1 件/);
     if(index<13)await p.screenshot({path:path.join(out,'receipt.png'),fullPage:true});
    } else {
     const d=await card();
     if(key==='O7'){
      assert(await p.locator('#draft').isHidden());
      await p.evaluate(text=>{
        const input=document.querySelector('#draft');input.value=text;input.dispatchEvent(new Event('input'));
      },urgent);
    }
     else{
      const id=await begin();
      if(['V2','V3','O6'].includes(key))entered=await tell(id,urgent,false);
      if(['O5','O6','V1','V2'].includes(key)){
       await p.evaluate(()=>{const btn=document.querySelector('#done');btn.click();btn.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));});
       assert.equal(await p.evaluate(()=>BedsideDevice.pressButton('complete')),false);
       stale=(await api('/finish',{decision:d,event:'a'.repeat(32),confirmed:true})).status;
       assert.equal(stale,409);
      }
      if(key.startsWith('V'))accepted=await tell(id,urgent,true);
      if(key==='O5')await p.evaluate(n=>BedsideDevice.cancelVoice(n),id);
     }
    }
    const expectedHelp=['V1','V2','V3','V4','V8'].includes(key)||['O6','O7','O8'].includes(key);
    if(expectedHelp) await p.locator('#help').waitFor();
    assert.equal(await p.locator('#help').isVisible(),expectedHelp);
    if(['V1','V4','O8'].includes(key))assert(accepted);
    assert(await p.locator('#card').isHidden());
    assert.equal(await count(),key==='O9'?1:0);
    assert.deepEqual(errors,[]);
    if(key==='V2'&&index<13)await p.screenshot({path:path.join(out,'help.png'),fullPage:true});
    const logout=p.waitForResponse(url+'/logout');
    await p.locator('#exit').click();
    assert.equal((await logout).status(),204);
    assert(await p.locator('#space').isHidden());
    assert.equal((await api('/progress')).status,401);
    assert.deepEqual(await p.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
    log.push({key,index,stale,entered,accepted,help:expectedHelp,events:key==='O9'?1:0,requests,passed:true});
   } catch(e) {
    await p.screenshot({path:path.join(out,'failure.png'),fullPage:true});
    log.push({key,index,error:e.message.slice(0,350),requests,errors,passed:false});
    throw e;
   }finally{
    fs.writeFileSync(path.join(out,'journey.json'),JSON.stringify(log,null,2));
    await ctx.close();
   }
  }
  console.log('browser',b.version(),log.length,'runs');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
