// Static trial. Use an isolated browser context, synthetic examples and loopback only.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const url = process.env.BAY_TEST_URL || 'http://127.0.0.1:8080/';
const target = new URL(url);
if (target.protocol !== 'file:' && !['127.0.0.1', 'localhost'].includes(target.hostname)) {
  throw Error('Use a local test instance.');
}
(async () => {
  const b = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || undefined});
  try {
    const errors = [];
    const p = await b.newPage({viewport:{width:390,height:844}, locale:'zh-CN', hasTouch:true, isMobile:true});
    p.setDefaultTimeout(4000);
    p.on('pageerror', e=>errors.push(e.message));
    await p.route('**/*', route=>{
      if (route.request().url().startsWith(url)) return route.continue();
      errors.push('Unexpected external request');
      return route.abort();
    });
    const tap = s=>p.locator(s).first().tap();
    const choose = name=>p.getByText(name,{exact:true}).last().tap();
    const reset = async()=>{await tap('[data-action=reset]'); await tap('#confirm-reset');};
    await p.goto(url);
    await tap('#scenery'); await tap('[data-scene=harbour]');
    assert.match(await p.locator('#scenery').innerText(),/香港/);
    await tap('#scenery'); await tap('[data-scene=guia]'); await p.reload();
    assert.match(await p.locator('#scenery').innerText(),/澳门/);
    const manualHelp = '[data-action=help], [data-choice=help], #simulate-help, .help-trigger';
    assert.equal(await p.title(),'三引擎·就做这一件｜家庭主动健康伙伴');
    assert.equal(await p.locator('.brand-text').textContent(),await p.title());
    assert.equal(await p.locator('.quick').count(),3);
    assert.equal(await p.locator('.quick :is(.spot,img,svg)').count(),0);
    assert.equal(await p.locator(manualHelp).count(),0);
    assert.equal(await p.locator('#main-label').textContent(),'发送');
    assert(await p.locator('#main-action').isDisabled());
    assert.equal(await p.evaluate(()=>window.BedsideDevice.beginVoice()),null);
    await p.fill('#draft','测试');
    assert(await p.locator('#main-action').isEnabled());
    assert(await p.locator('#voice-replace').isHidden());
    await p.fill('#draft','');
    await tap('#tools');
    assert.equal(await p.locator('#voice-file:visible,#mic-check:visible,#voice-mode:visible').count(),0);
    await tap('#tools');
    await tap('#scenery'); await tap('#scene-close');
    await tap('[data-topic=symptom]');
    await p.waitForSelector('.assistant');
    assert.equal(await p.locator(manualHelp).count(),0);
    await reset();
    assert(await p.locator('#main-action').isDisabled());
    await tap('[data-topic=water]'); await tap('[data-choice=activity-skip]');
    assert.equal(await p.locator('.lion').count(),0);
    await tap('#week-open'); await p.getByText('还没有完成记录。',{exact:true}).waitFor(); await tap('#week-close');
    await reset();
    await tap('[data-topic=water]'); await tap('[data-choice=activity-done]');
    await p.waitForSelector('.lion'); await tap('#week-open');
    await p.getByText(/共 1 件/).waitFor(); await tap('#week-close'); await reset();
    await tap('[data-topic=sleep]');
    for (const name of ['最近反复','影响了日常活动','难入睡']) await choose(name);
    assert.equal(await p.evaluate(async()=>(await window.BedsideSleepStore.list()).length),0);
    await choose('确认保存，下次回访'); await tap('#sleep-return-open');
    assert.equal(await p.evaluate(async()=>(await window.BedsideSleepStore.list()).length),1);
    await tap('#sleep-delete');await tap('#sleep-delete-confirm');
    await p.waitForFunction(async()=>(await window.BedsideSleepStore.list()).length===0);
    if (await p.locator('#sleep-history-dialog[open]').count()) await tap('#sleep-history-close');
    await reset();
    await p.fill('#draft','医生不让我喝水');await tap('#main-action');
    await p.waitForSelector('.assistant');
    assert.equal(await p.locator('[data-choice=activity-done]').count(),0);
    await p.fill('#draft','我现在喘不过气');await tap('#main-action');await p.waitForSelector('#help-dialog[open]');
    assert.equal(await p.locator(manualHelp).count(),0);
    assert.equal(await p.locator('a[href^="tel:"]').count(),0);
    assert.deepEqual(await p.locator('.numbers strong').allTextContents(),['120','999']);
    await tap('#resume');await reset();
    for (const width of [320,360,375,390,412,600,768,820,1024,1280,1440,1920]) {
      await p.setViewportSize({width,height:844});
      for (let i=0;i<2;i++) {
        assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Overflow at '+width);
        await tap('#font-toggle');
      }
    }
    assert.deepEqual(errors,[]);
    console.log('PASS: safety, scenes, actions, weekly summary, sleep consent, deletion and responsive layout');
  } finally { await b.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
