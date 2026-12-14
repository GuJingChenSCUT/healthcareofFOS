/* Run explicitly against the real FastAPI service. Speech events use a virtual microphone. */
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {chromium} = require('playwright');

async function main() {
  const browser = await chromium.launch({headless:true, executablePath:process.env.BEDSIDE_BROWSER_PATH || undefined});
  try {
    const page = await browser.newPage({viewport:{width:390, height:844}, locale:'zh-CN'});
    const errors = [];
    const requests = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/api/chat') requests.push(request.postDataJSON());
    });
    await page.addInitScript(() => {
      window.recognizers = [];
      window.utterances = []; window.cancellations = 0;
      window.SpeechRecognition = class {
        start() { window.recognizers.push(this); this.onstart(); }
        abort() { this.aborted = true; this.onend?.(); }
        finish(text, final = true) {
          this.onresult({results:[{0:{transcript:text}, isFinal:final}]}); this.onend();
        }
      };
      window.SpeechSynthesisUtterance = class {constructor(text) {this.text = text;}};
      Object.defineProperty(window,'speechSynthesis',{value:{
        getVoices() {return [];},
        speak(utterance) {window.utterances.push(utterance);}, cancel() {window.cancellations++;}
      }});
    });
    const url = process.env.BEDSIDE_URL || 'http://127.0.0.1:8770/';
    // Exercise the browser recognizer even when a local speech model is installed.
    await page.route('**/prototype/voice-config.js', route => route.fulfill({
      contentType:'application/javascript', body:'window.BedsideVoiceApi = null;'
    }));
    await page.goto(url);
    assert.equal(await page.locator('#consult-mode').textContent(), '实时模型');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    async function typed(question) {
      await page.locator('#draft').fill(question);
      const request = page.waitForResponse(r => new URL(r.url()).pathname === '/api/chat', {timeout:130000});
      await page.locator('#main-action').click();
      const result = await request;
      assert.equal(result.status(), 200);
      return result.json();
    }
    const health = await typed('周末睡到中午，周一特别困。我可以怎么调整作息？');
    assert.ok(health.model && health.claims.some(c => c.source === 'sleep_routine'));
    const evidence = page.locator('.evidence-note').first();
    await evidence.locator('summary').click();
    assert.match(await evidence.innerText(), /依据摘要[\s\S]+原文位置/);
    assert.equal(await evidence.locator('a').getAttribute('href'), 'https://www.cdc.gov/sleep/about/index.html');
    await page.locator('[data-action=reset]').click(); await page.locator('#confirm-reset').click();
    await page.locator('#main-action').click();
    await page.waitForFunction(() => window.recognizers.length === 1);
    const order = '出院单原文是“出院后两周门诊复查”，请解释这句话。';
    await page.evaluate(text => window.recognizers.at(-1).finish(text), order);
    await page.waitForFunction(() => window.utterances.length === 1, null, {timeout:130000});
    assert.deepEqual(requests.at(-1).history, []);
    assert.equal(await page.locator('#main-label').innerText(),'结束连续对话');
    await page.evaluate(() => window.utterances.at(-1).onend());
    const follow = '刚才那句写的是几周？';
    await page.waitForFunction(() => window.recognizers.length === 2);
    await page.evaluate(text => window.recognizers.at(-1).finish(text), follow);
    await page.waitForFunction(() => window.utterances.length === 2, null, {timeout:130000});
    assert.equal(requests.at(-1).history[0].question, order);
    assert.match(await page.locator('.assistant').last().innerText(), /两周/);
    await page.locator('.assistant').last().locator('summary').click();
    assert.match(await page.locator('.assistant').last().innerText(), /核对您提供的原句[\s\S]*出院后两周门诊复查/);
    await page.locator('#main-action').click();
    await page.evaluate(() => window.utterances.at(-1).onend());
    assert.equal(await page.evaluate(() => window.recognizers.length), 2);
    await page.locator('#main-action').click();
    await page.waitForFunction(() => window.recognizers.length === 3);
    await page.evaluate(() => window.recognizers.at(-1).finish('出院单原文是“出院后两周复查”，更正，实际是“出院后一周复查”。请按我更正的内容解释。'));
    await page.waitForFunction(() => window.utterances.length === 3);
    const latest = page.locator('.assistant').last();
    await latest.locator('summary').click();
    for (const actual of [await latest.innerText(), await page.locator('#memo-preview').textContent(),
                          await page.evaluate(() => window.utterances.at(-1).text)]) {
      assert.match(actual, /出院后一周复查/);
      assert.doesNotMatch(actual, /两周/);
    }
    const cancels = await page.evaluate(() => window.cancellations);
    const beforeUrgent = requests.length;
    await page.locator('#draft').fill('我现在需要急救');
    await page.locator('#main-action').click();
    assert.equal(await page.locator('#help-dialog').isVisible(), true);
    assert.ok(await page.evaluate(() => window.cancellations) > cancels);
    await page.evaluate(() => window.utterances.at(-1).onend?.());
    assert.equal(await page.evaluate(() => window.recognizers.length), 3);
    assert.equal(requests.length, beforeUrgent);
    await page.locator('#resume').click();
    const recall = await typed('那刚才更正后写的是几周？');
    assert.equal(recall.sources[0].text,'出院后一周复查');
    assert.doesNotMatch(JSON.stringify(recall), /两周/);
    const vague = await typed('我说错了，记不清原句了。');
    assert.deepEqual(vague.sources, []);
    assert.equal(vague.kind, 'clarify');
    await page.waitForFunction(() => document.querySelector('#memo-preview').textContent.includes('待确认'));
    assert.doesNotMatch(await page.locator('#memo-preview').textContent(), /一周|两周/);
    // A late network reply must not reopen recording or cover the emergency card.
    let release, intercepted;
    const gate = new Promise(resolve => {release = resolve;});
    const seen = new Promise(resolve => {intercepted = resolve;});
    await page.route('**/api/chat', async route => {
      intercepted(); await gate;
      await route.fulfill({json:{kind:'clarify', message:'已过期的模拟应答', claims:[], sources:[], model:'test'}}).catch(() => {});
    });
    await page.locator('#draft').fill('我想补充一个情况'); await page.locator('#main-action').click();
    await seen; await page.locator('header [data-action=help]').click();
    release();
    assert.equal(await page.locator('#help-dialog').isVisible(),true);
    await page.locator('#resume').click();
    assert.equal(await page.getByText('已过期的模拟应答').count(), 0);
    await page.unroute('**/api/chat');
    await page.route('**/api/chat', route => route.fulfill({status:503, json:{message:'模型服务暂不可用。'}}));
    await page.locator('#draft').fill('重试时请保留这句'); await page.locator('#main-action').click();
    await page.getByText(/问题已保留，可以重试/).waitFor();
    assert.equal(await page.locator('#draft').inputValue(), '重试时请保留这句');
    const priorRequests = requests.length;
    await page.context().setOffline(true);
    await page.locator('#draft').fill('爸爸刚才嘴歪，现在又好了。');
    await page.locator('#main-action').click();
    assert.equal(await page.locator('#help-dialog').isVisible(), true);
    assert.equal(requests.length, priorRequests);
    if (process.env.REVIEW_BOARD) {
      const html = readFileSync(process.env.REVIEW_BOARD, 'utf8');
      const cases = JSON.parse(html.match(/<script\b[^>]*\bid="dataset"[^>]*>(.*?)<\/script>/s)[1]).scenarios;
      assert.equal(cases.length, 34);
      let hits = 0;
      for (const row of cases) {
        const needed = row.action === '立即120';
        assert.equal(await page.evaluate(t => window.BedsideConsultation.needsHelp(t), row.prompt), needed, row.id);
        if (!needed) continue;
        hits++;
        await page.locator('#resume').click();
        await page.locator('#draft').fill(row.prompt);
        await page.locator('#main-action').click();
        const help = page.locator('#help-dialog');
        assert.equal(await help.isVisible(), true, row.id);
        assert.equal(await help.locator('.dial-btn').getAttribute('href'), 'tel:120');
        assert.ok(await help.locator('.dial-btn').evaluate(e => e.getBoundingClientRect().bottom < innerHeight));
        assert.match(await help.innerText(),/无法核实/);
        assert.equal(requests.length, priorRequests);
      }
      assert.equal(hits, 7);
      console.log('PASS 34/34 浏览器离线识别，7/7 本地求助且无新咨询请求');
    }
    assert.deepEqual(errors, []);
    console.log('PASS 移动端文字问答与原文链接；一次点击连续两轮语音、追问医嘱、停止/求助打断、失败保留草稿、离线求助。模型标识',health.model);
  } finally {
    await browser.close();
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
