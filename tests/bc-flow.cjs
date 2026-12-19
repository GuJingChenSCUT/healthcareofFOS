'use strict';
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {url,device,token,out}=JSON.parse(fs.readFileSync(0,'utf8'));
(async()=>{
 const browser=await chromium.launch({channel:process.env.S01_CHANNEL||'msedge'});
 const p=await browser.newPage({viewport:{width:390,height:844},permissions:[]});
 p.setDefaultTimeout(7500);
 const history=[],faults=[],requests=[],checks=[];
 const click=s=>p.locator(s).click();
 const capture=async name=>{
   await p.screenshot({path:path.join(out,name+'.png'),fullPage:true});
   assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth));
   assert(await p.locator('#sos').isVisible());
   checks.push(name);
 };
 p.on('request',q=>{if(!q.url().startsWith(url+'/'))faults.push('offsite');requests.push(new URL(q.url()).pathname)});
 p.on('pageerror',err=>faults.push(err.message));
 p.on('response',r=>{history.push([new URL(r.url()).pathname,r.status(),r.headers()['content-type']]);if(r.headers()['cache-control']!=='no-store')faults.push('cache')});
 const n=()=>requests.filter(x=>x==='/decision').length;
 try{
  await p.goto(url+'/');
  await p.evaluate(o=>{document.querySelector('a[href^=tel]').onclick=e=>e.preventDefault();connectBedside(o.token,o.device)}, {token,device});
  await p.locator('#progress').filter({hasText:'0 件'}).waitFor();
  await capture('01-input');
  await p.setViewportSize({width:320,height:718});
  await capture('01-small');
  await p.evaluate(()=>document.documentElement.style.fontSize='200%');
  await capture('01-zoom');
  await p.evaluate(()=>document.documentElement.style.fontSize='');
  await p.setViewportSize({width:390,height:844});
  const select=async k=>{
    const before=n();
    await click('[data-choice="'+k+'"]');
    assert(await p.locator('#draft').inputValue());
    assert.equal(n(),before);
    await click('#review');
    await p.getByRole('heading',{name:'我听懂了'}).waitFor();
    assert(await p.locator('#card').isHidden());
    assert.equal(n(),before);
  };
  await select('mov');
  await p.locator('#draft').fill('我总忘记喝水');
  await capture('02-confirm');
  await click('#send');
  await p.locator('#engine').filter({hasText:'营养'}).waitFor();
  await capture('03-card');
  await click('#skip');
  assert(!requests.includes('/finish'));
  for(const [i,k] of ['nut','mov','rec'].entries()){
   await select(k); await click('#send');
   await p.locator('#done').waitFor();
   assert.equal(await p.locator('#card article:visible').count(),1);
   assert(await p.locator('#entry').isHidden());
   await click('#done');
   await p.locator('#receipt .summary').waitFor();
   assert.equal(await p.locator('.engine-totals .'+k+' strong').innerText(),'1');
   assert.match(await p.locator('#progress').innerText(),new RegExp((i+1)+' 件 · 点亮 '+(i===2?1:0)+' 格'));
   if(i===2){
    assert.equal(await p.locator('.summary svg circle').count(),3);
    assert.equal(await p.locator('.earned b').count(),1);
    await capture('04-ledger');
   }
   await click('#again');
  }
  await p.locator('#draft').fill('我想做一件小事');
  await click('#review');await click('#send');
  await p.locator('.engine-line small').filter({hasText:'通用'}).waitFor();
  await capture('03-general');await click('#skip');
  await click('#simulate');
  await p.getByRole('heading',{name:'我听懂了'}).waitFor();
  const before=n();
  await p.locator('#draft').fill('我现在胸口发紧冒冷汗，想运动');
  await p.locator('#help').waitFor();
  assert.equal(n(),before);
  assert.equal(requests.filter(x=>x==='/finish').length,3);
  await capture('stop');
  await click('#exit');
  await p.locator('#status').filter({hasText:'已撤销'}).waitFor();
  assert(await p.locator('#space').isHidden());
  assert.deepEqual(faults,[]);
  assert.equal(history.filter(([p,s,c])=>p==='/ledger'&&s===200&&c.startsWith('text/event-stream')).length,3);
 }catch(error){
  await p.screenshot({path:path.join(out,'failed.png'),fullPage:true});throw error;
 }finally{
  fs.writeFileSync(path.join(out,'flow.json'),JSON.stringify({checks,history,faults},null,2));
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1});
