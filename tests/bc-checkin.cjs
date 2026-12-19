'use strict';
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {url,jobs,out}=JSON.parse(fs.readFileSync(0,'utf8'));
const keys=['nut','mov','rec'], names=['营养','运动','恢复'], results=[];
(async()=>{
 const browser=await chromium.launch({channel:process.env.S01_CHANNEL||'msedge'});
 try{
  for(const {key,device,token} of jobs){
   const width=key==='mov'?320:key==='rec'?1024:390;
   const ctx=await browser.newContext({viewport:{width,height:844},permissions:[]});
   const p=await ctx.newPage(), faults=[], req=[];
   p.setDefaultTimeout(11000);
   const click=s=>p.locator(s).click();
   const picture=async name=>{
    assert(await p.locator('#sos').isVisible());
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
    await p.evaluate(()=>scrollTo(0,0));
    await p.screenshot({path:path.join(out,name+'.png'),fullPage:true});
   };
   p.on('request',r=>{
    if(!r.url().startsWith(url+'/'))faults.push('external');
    req.push(r.method()+' '+new URL(r.url()).pathname);
   });
   p.on('pageerror',e=>faults.push(e.name));
   const count=s=>req.filter(x=>x==='POST /'+s).length;
   const fill=async (answers,scope)=>{
    for(const [i,engine] of keys.entries()){
     await click(scope+' [data-axis="'+engine+'"]');
     for(let j=i*2;j<i*2+2;j++)await p.locator(scope+' input[name=item'+j+'][value="'+answers[j]+'"]').check();
    }
    const reply=p.waitForResponse(r=>r.url()===url+'/assessment'&&r.request().method()==='POST');
    await click(scope+' [data-next-rating]');
    const res=await reply;
    assert.equal(res.status(),200);
    await p.locator(scope+' .scores').waitFor();
    return res.json();
   };
   let before,after,delta;
   try{
    if(key==='late'){
     await p.route('**/assessment',async route=>{
      const response=await route.fetch();
      await new Promise(resolve=>setTimeout(resolve,550));
      await route.fulfill({response});
     });
    }
    await p.goto(url+'/');
    await p.evaluate(v=>{document.querySelector('a[href^=tel]').onclick=e=>e.preventDefault();
                         window.connectBedside(v.token,v.device)}, {token,device});
    await p.locator('#progress').filter({hasText:'0 件'}).waitFor();
    assert.equal(await p.locator('nav span').count(),4);
    assert.match(await p.locator('.operation').innerText(),/大模型未连接/);
    if(key==='late'){
     await click('#exit');
     await p.waitForTimeout(800);
     assert(await p.locator('#space').isHidden());
    }else{
     await p.locator('#baseline [data-next-rating]').waitFor();
     assert(await p.locator('#baseline [data-next-rating]').isDisabled());
     if(key==='interrupt'){
      await p.locator('#baseline input[name=item0]').first().check();
      await click('#sos');
      await p.locator('#urgent').waitFor();
      assert(await p.locator('#baseline').isHidden());
      assert.equal(count('assessment'),0);
      await picture('urgent');
     }else if(key==='skip'){
      await click('[data-skip-rating]');
      await click('[data-choice=nut]');await click('#review');await click('#send');
      await click('#done');await p.locator('#receipt .summary').waitFor();
      assert.equal(count('assessment'),0);
      assert.equal(await p.locator('#recheck').count(),0);
      assert.match(await p.locator('#receipt').innerText(),/只记录完成次数/);
     }else{
      const idx=Math.max(0,keys.indexOf(key));
      if(key==='nut')await picture('01-questions');
      const answers=[4,4,4,4,4,4];
      answers[2*idx]=1;answers[2*idx+1]=2;
      const a=await fill(answers,'#baseline');
      before=a.saved;
      assert.equal(count('decision')+count('finish'),0);
      assert.deepEqual(a.topic.keys,[keys[idx]]);
      if(key==='urgent'){
       await p.fill('#draft','我现在胸口发紧冒冷汗，想运动');
       await p.locator('#urgent').waitFor();
       assert(await p.locator('#baseline').isHidden());
       assert(await p.locator('#card').isHidden());
       assert.equal(count('finish'),0);
      }else{
       await picture('01-'+key);
       await click('[data-topic="'+key+'"]');
       await click('#review');
       assert.equal(count('decision'),0);
       await p.locator('#send').waitFor();
       if(key==='nut')await picture('02-confirm');
       await click('#send');await p.locator('#done').waitFor();
       assert.match(await p.locator('#engine').innerText(),new RegExp(names[idx]));
       assert.equal(await p.locator('#card article').count(),1);
       if(key==='nut')await picture('03-action');
       await click('#done');
       await p.locator('#recheck [data-next-rating]').waitFor();
       const b=await fill([3,3,3,3,3,3],'#recheck');
       after=b.saved;delta=b.delta;
       assert.deepEqual(b.before,before);
       assert.equal(b.methods.length,1);assert(!b.methods[0].highlight);
       for(const [i,k] of keys.entries()){
        assert.equal(delta[k],idx===i?3:-2);
        const score=p.locator('#recheck [data-score="'+k+'"]');
        assert.equal(await score.locator('strong').innerText(),'6');
        assert.match(await score.locator('.change').innerText(),idx===i?/\+3 分/:/-2 分/);
       }
       assert.equal(count('finish'),1);
       assert.equal(count('assessment'),2);
       assert.match(await p.locator('#progress').innerText(),/1 件/);
       await picture('04-'+key);
       await click('#again');
       await p.locator('#baseline [data-new-rating]').waitFor();
       assert.match(await p.locator('#baseline .history').innerText(),/1 天 1 次/);
       assert.equal(await p.locator('#baseline input').count(),0);
      }
     }
     await click('#exit');
    }
    await p.locator('#status').filter({hasText:'已撤销'}).waitFor();
    assert.equal(await p.locator('.survey').count(),0);
    assert.deepEqual(await p.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
    assert.deepEqual(faults,[]);
    results.push({key,width,req,before,after,delta,passed:true});
   }catch(e){
    await p.screenshot({path:path.join(out,'failure-'+key+'.png'),fullPage:true});
    console.error(key,req,faults);
    throw e;
   }finally{
    await ctx.close();
    fs.writeFileSync(path.join(out,'cases.json'),JSON.stringify(results,null,2));
   }
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
