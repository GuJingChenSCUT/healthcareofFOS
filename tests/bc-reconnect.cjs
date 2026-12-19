'use strict';
const {chromium}=require('playwright-core'),assert=require('node:assert/strict');
const {url,jobs,before}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
(async()=>{
 const b=await chromium.launch({channel:process.env.S01_CHANNEL||'msedge'}),checks=[];
 try{
  for(const {token,device,kind} of jobs){
   const ctx=await b.newContext({viewport:{width:390,height:844},permissions:[]});
   const p=await ctx.newPage(),requests=[],errors=[];
   p.setDefaultTimeout(9000);
   p.on('pageerror',e=>errors.push(e.name));
   p.on('request',r=>{assert(r.url().startsWith(url+'/'));requests.push(new URL(r.url()).pathname)});
   await p.goto(url+'/');
   await p.evaluate(v=>connectBedside(v.token,v.device),{token,device});
   await p.locator('#progress').filter({hasText:'0 件'}).waitFor();
   if(kind!=='offline'){
    await p.route('**/interrupt',route=>route.abort('internetdisconnected'));
    await p.locator('#draft').fill(kind==='unsent'?'突然胸痛':'医嘱禁止负重');
    await p.locator('#status').filter({hasText:'服务端尚未确认'}).waitFor();
   }else{
    await p.locator('[data-choice]').first().click();
    await p.locator('#review').click();await p.locator('#send').click();
    await p.locator('#card').waitFor();
   }
   await ctx.setOffline(true);
   await p.locator('#status').filter({hasText:'撤销尚未确认'}).waitFor();
   assert(await p.locator('#space').isHidden());
   const n=requests.length;
   await ctx.setOffline(false);
   if(before)await p.waitForTimeout(500);
   else await p.locator('#status').filter({hasText:'已撤销'}).waitFor();
   assert(await p.locator('#space').isHidden());
   assert.deepEqual(await p.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
   assert(!requests.includes('/finish'));assert.deepEqual(errors,[]);
   const replay=requests.slice(n);
   if(!before)assert.deepEqual(replay,['/logout']);
   checks.push({kind,cleared:true,replay,storage:0,credits:0});
   await ctx.close();
  }
  console.log(JSON.stringify(checks));
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
