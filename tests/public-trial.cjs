const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const origin='http://127.0.0.1:18843';
const ai=process.argv.includes('--ai');
const asr=process.argv.includes('--asr');
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,isMobile:true,locale:'zh-CN'});
    page.setDefaultTimeout(13500);
    const errors=[],requests=[];
    page.on('pageerror',err=>{errors.push(err.message);console.log(err.message.slice(0,90))});
    page.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,125))});
    await page.route('**/*',r=>{
      const req=r.request(), u=new URL(req.url());
      if(u.origin!==origin){errors.push('external');return r.abort()}
      if(u.pathname.startsWith('/bedside-api/'))requests.push(u.pathname);
      return r.continue();
    });
    const tap=s=>page.locator(s).first().tap();
    const choice=name=>page.getByRole('button',{name,exact:true}).last().tap();
    const say=async text=>{await page.fill('#draft',text);await tap('#main-action')};
    await page.goto(origin);
    assert.deepEqual(errors,[]);
    assert.ok(await page.evaluate(()=>!!window.BedsideDevice));
    await tap('[data-topic=sleep]');
    await choice('这次不记录');
    assert.deepEqual(requests,[]);
    await page.reload();
    await tap('#trial-mode');await tap('#trial-enable');
    await page.waitForSelector('#trial-mode.online');
    await tap('[data-topic=sleep]');
    await page.waitForSelector('.message .ai-tag');
    assert.match(await page.locator('.message .ai-tag').first().innerText(),ai?/AI 辅助表达/:/预生成/);
    await choice('最近反复');await choice('影响了日常活动');
    await choice('难入睡');
    await tap('.ai-summary summary');
    assert.match(await page.innerText('.ai-summary p'),/难入睡/);
    assert.doesNotMatch(await page.innerText('.ai-summary p'),/\{impact\}/);
    await choice('确认保存，下次回访');
    await page.waitForSelector('#sleep-return:not([hidden])');
    await say('我午睡醒来觉得累');
    await page.waitForSelector('.one-card');
    assert.equal(await page.locator('.rule-id').count(),0);
    await choice('先不做');
    if(asr){
      await tap('#main-action');
      await tap('#audio-ok');
      await page.waitForSelector('#mic-rescue:visible');
      assert.equal(await page.locator('#mic-pick').isVisible(),true);
      await tap('#mic-type');
    }
    const previous=requests.length;
    await say('我突然胸口痛');
    await page.waitForSelector('#help-dialog[open]');
    assert.equal(requests.length,previous);
    assert.deepEqual(errors,[]);
    console.log('PASS opt-in, sleep, generated wording, local summary, selected card, no ID, help, microphone. API calls',requests.length);
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
