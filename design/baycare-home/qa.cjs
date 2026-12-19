const {chromium}=require('playwright'),{pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
const file=pathToFileURL(process.argv[2] || '../../output/BayCare-v1/index.html').href;
require('node:fs').mkdirSync('checks',{recursive:true});
;(async()=>{
const b=await chromium.launch({channel:'msedge',headless:true});
const errors=[];
try{
const page=async(width,height)=>{
  const p=await b.newPage({viewport:{width,height},isMobile:width<760,hasTouch:width<760,locale:'zh-CN'});
  p.setDefaultTimeout(6500);
  await p.addInitScript(()=>{
    window.captureRequests=0;
    if(navigator.mediaDevices) navigator.mediaDevices.getUserMedia=async()=>{
      window.captureRequests++;
      throw Error('No microphone in the home preview');
    };
  });
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  return p;
};
const checks=async(w,h)=>{
  const p=await page(w,h);
  const click=s=>p.locator(s).first().click(),vis=s=>p.locator(s).first().waitFor({state:'visible'}),choice=name=>p.getByRole('button',{name,exact:true}).last().click();
  const validate=async s=>{
    const data=await p.evaluate(()=>{
      const log=document.querySelector('.chat-log'),over=Array.from(document.querySelectorAll('button,.quick,nav,.composer,.one-card,.modal[open],.days,.chat-log')).filter(x=>x.scrollWidth>x.clientWidth+2).map(x=>x.id||x.className);
      return [innerWidth,document.documentElement.scrollWidth,over]
    });
    assert.equal(data[0],data[1],w+' '+s+' body overflow');
    assert.deepEqual(data[2],[],w+' '+s+' content overflow: '+data[2])
  };
  try{
    await p.goto(file);
    await validate('home');
    await click('#trial-mode');await vis('#trial-dialog[open]');await validate('privacy');await click('#trial-close');
    const home=async()=>{
      await vis('.first-topics');
      assert.equal(await p.locator('.help-trigger').isVisible(),false);
      assert.equal(await p.locator('#main-action').isDisabled(),true);
      assert.equal(await p.innerText('#main-label'),'发送');
      assert.equal(await p.getAttribute('#main-icon','href'),'#i-send');
      assert.equal(await p.getAttribute('#main-action','aria-describedby'),'input-hint');
      assert.doesNotMatch(await p.innerText('body'),/开始说话|立即求[助救]|识别后自动|录音提问|改用语音/);
      assert.deepEqual(await p.locator('.quick').evaluateAll(items=>items.map(x=>[x.dataset.topic,x.textContent.replace(/\s/g,'')])),
        [['sleep','恢复我今天失眠了'],['water','营养忙忘了喝水'],['sit','运动坐得太久了']]);
      assert.equal(await p.locator('.quick :is(.spot,svg,img,picture,canvas,i)').count(),0);
      assert(await p.locator('.quick, .quick *').evaluateAll(nodes=>nodes.every(n=>[null,'::before','::after'].every(pseudo=>{
        const s=getComputedStyle(n,pseudo);
        return !/url\(/.test(s.backgroundImage+s.content);
      }))));
      await click('#tools summary');
      for(const s of ['#mic-check','#voice-file','#voice-mode','#voice-replace','#voice-cancel','#mic-rescue']) assert(!await p.locator(s).isVisible(),s);
      await click('#tools summary');
    };
    await home();
    await p.fill('#draft','   ');await p.press('#draft','Enter');
    assert(await p.locator('#main-action').isDisabled());
    assert.equal(await p.evaluate(()=>{
      document.querySelector('#composer').requestSubmit();
      window.BedsideDevice.pressButton('talk');
      return window.BedsideDevice.beginVoice();
    }),null);
    assert.equal(await p.locator('#audio-dialog[open],#help-dialog[open],.in-session').count(),0);
    await p.fill('#draft','我今天坐得太久了');
    assert(!await p.locator('#main-action').isDisabled());
    assert(!await p.locator('#voice-replace').isVisible());
    await p.press('#draft','Shift+Enter');
    assert(await p.locator('.first-topics').isVisible());
    await p.press('#draft','Enter');await vis('.one-card.mov');
    await click('#main-action');await vis('#audio-dialog[open]');await click('#audio-skip');
    await click('.help-trigger');await vis('#help-dialog[open]');assert.equal(await p.locator('[href^="tel:"]').count(),0);await click('#resume');
    await click('[data-action=reset]');await click('#confirm-reset');await home();
    assert.equal(await p.evaluate(()=>window.captureRequests),0);
    await click('[data-topic=water]');await vis('.one-card.nut');await validate('water');
    await click('[data-choice=activity-done]');await vis('.completed');await click('.completed .text-btn');await vis('.days .lit');await validate('week');
    assert.match(await p.innerText('.week-totals .nut'),/1 件/);
    await click('#week-close');await click('[data-action=reset]');await click('#confirm-reset');
    await click('[data-topic=sit]');await vis('.one-card.mov');await click('[data-choice=activity-skip]');await click('#week-open');await vis('.days');assert.match(await p.innerText('.week-totals .mov'),/0 件/);await click('#week-close');
    await p.reload();await click('[data-topic=sleep]');await choice('最近反复');await choice('影响了日常活动');await vis('.one-card.rec');await validate('sleep');
    await choice('难入睡');await vis('.sleep-review');await validate('review');await choice('确认保存，下次回访');await vis('#sleep-return-open');
    await p.reload();await vis('#sleep-return-open');await click('#sleep-return-open');await vis('#sleep-feedback-form');await validate('followup');
    await p.selectOption('#sleep-outcome','same');await choice('保存回访');await p.waitForFunction(()=>document.querySelector('#sleep-record-facts').textContent.includes('本人回访'));
    await click('#sleep-delete');await click('#sleep-delete-confirm');await p.reload();await click('#week-open');await vis('.days');await click('#week-clear');await click('#week-clear');await click('#week-open');await vis('.days');assert.equal(await p.locator('.days .lit').count(),0);await click('#week-close');
    await click('#memo-open');await vis('#memo-dialog[open]');await p.fill('#memo-text','示例备忘');await click('[data-close=memo]');await click('#memo-open');assert.equal(await p.inputValue('#memo-text'),'示例备忘');await click('[data-close=memo]');
    await click('#tools summary');await click('#nav-workflow');await vis('#workflow-view');await click('#nav-consult');await home();
    await click('#tools summary');await click('#nav-workflow');await vis('#workflow-view');await click('#simulate-voice');await vis('#consult-view');await validate('text');
    assert.equal(await p.inputValue('#draft'),'我今天失眠了');assert.equal(await p.evaluate(()=>window.captureRequests),0);
    await p.reload();await home();
    await p.fill('#draft','立即求救');await p.press('#draft','Enter');await vis('#help-dialog[open]');
    assert.equal(await p.locator('.one-card').count(),0);
    await p.reload();
    await p.fill('#draft','我突然胸口痛');await click('#main-action');await vis('#help-dialog[open]');assert.equal(await p.locator('.one-card').count(),0);await click('#resume');await validate('urgent');assert.equal(await p.evaluate(()=>window.captureRequests),0);
    await p.reload();await click('[data-topic=order]');await vis('.assistant');await validate('order');await p.reload();await click('[data-topic=symptom]');await vis('.assistant');
    await p.goto(file+'?demo=1');assert.equal(await p.locator('#read-toggle').isVisible(),false);await p.fill('#draft','我今天坐得太久了');await p.press('#draft','Enter');await vis('.one-card.mov');await validate('demo');
    console.log('PASS',w,'plain shortcuts, no home mic/help, blank/device/keyboard/reset, privacy, in-session voice consent/decline, help preview, actions, completion/skip, weekly counts, sleep save/revisit/delete, memo, simulator, explicit help and danger interception, order, symptom, text');
  }catch(e){console.log('FAILED',w,e.message.slice(0,400));await p.screenshot({path:'checks/fail'+w+'.png'});errors.push(w+':'+e.message.slice(0,100))}finally{await p.close()}
};
await Promise.all([checks(390,844),checks(1366,768),checks(320,640)]);
const p=await page(375,812);
await p.goto(file);
const widths=[320,350,360,375,390,414,430,520,540,680,760,768,820,920,960,1024,1100,1280,1366,1440,1580,1920];
for(const width of widths){
  await p.setViewportSize({width,height:850});
  const ok=await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth && [...document.querySelectorAll('.quick,button,.nav-inner')].every(x=>x.scrollWidth<=x.clientWidth+2));
  if(!ok)errors.push(width+'px responsive overflow');
}
console.log('Checked',widths.length,'viewport widths:',widths.join(','),'errors:',JSON.stringify(errors));assert.deepEqual(errors,[]);
}finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});