// On a locally started demo service, with isolated browser storage and a disposable database.
// No external APIs, dialing, microphone capture, real user details, or speech provider.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.BEDSIDE_TEST_URL;
if (!base || new URL(base).hostname !== '127.0.0.1') {
  throw Error('Set BEDSIDE_TEST_URL to http://127.0.0.1:<test port>/bedside/ on a disposable instance.');
}
(async () => {
  const browser = await chromium.launch({channel:process.env.BROWSER_CHANNEL || 'msedge', headless:true});
  try {
    const page = await browser.newPage({viewport:{width:360,height:640},locale:'zh-CN'});
    const errors = [], writes = [];
    const click = selector => page.locator(selector).first().click();
    const button = name => page.getByRole('button',{name,exact:true}).last().click();
    const say = async text => {await page.fill('#draft',text);await click('#main-action');};
    const visible = selector => page.waitForSelector(selector);
    const last = () => page.locator('.message.assistant').last().innerText();
    page.setDefaultTimeout(5500);
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/*', route => {
      const req = route.request();
      const {origin,pathname} = new URL(req.url());
      if (origin !== new URL(base).origin || /^\/api\/(chat|words|signals|voice)/.test(pathname)) {
        errors.push('Unexpected network access: '+pathname);
        return route.abort();
      }
      if (pathname.endsWith('/voice-config.js')) {
        return route.fulfill({contentType:'text/javascript',body:'window.BedsideVoiceApi=null;'});
      }
      if (req.method()==='PUT') writes.push(req.postDataJSON());
      return route.continue();
    });
    await page.addInitScript(() => {
      window.SpeechRecognition = class {
        start() {
          setTimeout(() => {
            this.onstart?.();
            const row = Object.assign([{transcript:window.nextSpeech || '我今天失眠了'}],{isFinal:true});
            this.onresult?.({resultIndex:0,results:[row]});
          },10);
        }
        abort() {}
        stop() {}
      };
      window.speechSynthesis?.cancel();
      if (window.speechSynthesis) window.speechSynthesis.speak = () => {};
    });

    await page.goto(base);
    assert.equal(await page.innerText('#main-label'), '发送');
    assert.equal(await page.isDisabled('#main-action'), true);
    assert.equal(await page.evaluate(() => window.BedsideDevice.beginVoice()), null);
    await say('我今天失眠了');
    await button('就这一晚');
    await button('没感觉到影响');
    assert.equal(await page.locator('.one-card').count(),1);
    await button('难入睡');
    await page.evaluate(() => { window.nextSpeech='确认保存，下次回访'; });
    await click('#main-action');
    if (await page.isVisible('#audio-ok')) await click('#audio-ok');
    await page.getByText(/还未保存。请本人核对/).first().waitFor({state:'attached'});
    assert.equal(writes.length,0);
    await button('修改记录');
    assert.equal(await page.inputValue('#draft'),'我今天失眠了');
    await say('我昨晚很难入睡');
    await button('最近反复');
    await button('影响了日常活动');
    assert.match(await last(),/尽早就医/);
    await button('难入睡');
    await button('这次不记录');
    assert.equal(writes.length,0);

    await page.goto(base+'?demo=1');
    await click('[data-topic=order]');
    await say('医嘱是“出院后两周门诊复查”，对了，我今天失眠了。');
    await button('先聊我的睡眠');
    await button('最近反复');
    await button('影响了日常活动');
    await button('夜里醒后难再睡');
    assert.equal(writes.length,0);
    await button('确认保存，下次回访');
    await visible('#sleep-return:not([hidden])');
    assert.match(await last(),/出院后两周门诊复查/);
    assert.equal(writes.length,1);
    assert.equal(writes[0].action,'night_waking');
    assert.doesNotMatch(writes[0].note,/医嘱/);
    await page.reload();
    await click('#sleep-return-open');
    await visible('#sleep-outcome');
    assert.match(await page.innerText('#sleep-record-facts'),/夜里醒后难再睡/);
    await page.selectOption('#sleep-outcome','worse');
    await button('保存回访');
    await page.locator('#sleep-feedback-form').waitFor({state:'hidden'});
    assert.equal(writes[1].outcome,'worse');
    assert.match(await page.innerText('#sleep-record-facts'),/早.*医生/);
    await click('#sleep-history-close');
    await click('[data-topic=water]');
    await visible('.one-card');
    assert.match(await last(),/营养/);
    await button('我做完了');
    await click('#week-open');
    await page.getByText(/营养 1.*恢复 1/).first().waitFor();
    await click('#week-close');
    await say('医生让我控制饮水量');
    await say('我总忘了喝水');
    assert.match(await last(),/按医嘱/);
    assert.equal(await page.locator('.one-card').count(),0);

    await page.setViewportSize({width:1024,height:768});
    await page.goto(base);
    await click('[data-topic=sit]');
    await visible('.one-card');
    assert.match(await last(),/运动/);
    await button('先不做');
    await say('我今天失眠了');
    await button('最近反复');
    await page.context().setOffline(true);
    await say('我现在喘不过气来');
    await visible('#help-dialog[open]');
    assert.match(await page.innerText('#help-dialog'),/120/);
    await button('返回咨询');
    assert.equal(await page.locator('.options:visible,.one-card').count(),0);
    await page.context().setOffline(false);

    await page.reload();
    let release;
    const hold = new Promise(resolve => { release=resolve; });
    await page.route('**/api/action', async route => {
      await hold;
      await route.fulfill({json:{status:'card',engine:'mov',title:'EXPIRED',seconds:10,action:'EXPIRED'}}).catch(()=>{});
    });
    const sent = page.waitForRequest('**/api/action');
    await click('[data-topic=water]');
    await sent;
    await page.evaluate(() => window.BedsideDevice.pressButton('help'));
    release();
    await visible('#help-dialog[open]');
    await button('返回咨询');
    await page.waitForLoadState('networkidle');
    assert.equal(await page.locator('.one-card').count(),0);
    await click('[data-topic=order]');
    await visible('.assistant');
    const accepted = await page.evaluate(() => {
      const device=window.BedsideDevice, token=device.beginVoice();
      if (token === null) throw Error('Expected an active in-session recording');
      device.pressButton('help');
      return device.transcript(token,'我今天失眠了');
    });
    assert.equal(accepted,false);
    assert.equal(writes.length,2);
    assert.deepEqual(errors,[]);
    console.log('PASS sleep, order, voice confirmation, revisit, week, restrictions, offline help and cancelled responses');
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
