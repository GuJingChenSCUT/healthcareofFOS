// S01: synthetic input only. No real API, microphone access or activation of tel: links.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');

const root = path.join(__dirname, '..');
const out = process.argv[2] && path.resolve(process.argv[2]);
if (out) fs.mkdirSync(out, {recursive: true});
const origin = 'http://127.0.0.1:18987';
const paths = [
  ['home', '/'], ['demo', '/?demo=1'], ['sleep', '/?start=sleep'],
  ['live', '/?model=live#card'], ['bookmark', '/index.html?demo=1&start=sleep#history'],
  ['pages', '/healthcareofFOS/?demo=1'], ['legacy', '/one-thing/'],
  ['legacy-link', '/one-thing/index.html?demo=1#today'],
  ['legacy-pages', '/healthcareofFOS/one-thing/'], ['mounted', '/bedside/'],
  ['mounted-legacy', '/bedside/one-thing/'], ['no-script', '/?start=sleep', 'no-js'],
  ['narrow', '/', 'small'], ['desktop', '/?start=sleep', 'wide'],
  ['large-text', '/?demo=1', 'large'], ['narrow-large', '/', 'large'], ['offline', '/?demo=1', 'offline'],
  ['local-root', 'docs/index.html', 'file'],
  ['local-legacy', 'docs/one-thing/index.html', 'file'],
  ['local-old-signin', 'deploy/entry.html', 'file'],
  ['local-old-prototype', '三引擎/评审/早期原型.html', 'file'],
  ['local-three-web', '三引擎/web/index.html', 'file'],
  ['local-three-static', '三引擎/static/index.html', 'file'],
  ['local-demo', 'output/床边顾问-点选体验.html', 'file']
];

async function snapshot(page) {
  return page.evaluate(async () => ({
    local: {...localStorage}, session: {...sessionStorage}, cookie: document.cookie,
    databases: await indexedDB.databases(), caches: await caches.keys(),
    workers: (await navigator.serviceWorker.getRegistrations()).length
  }));
}

async function check(browser, [name, target, mode = 'normal']) {
  const local = mode === 'file';
  const viewport = mode === 'wide' ? {width: 1280, height: 820}
    : mode === 'small' || name === 'narrow-large' ? {width: 320, height: 568} : {width: 390, height: 844};
  const ctx = await browser.newContext({viewport, locale: 'zh-CN', javaScriptEnabled: mode !== 'no-js'});
  try {
    const url = local ? pathToFileURL(path.join(root, target)).href : origin + target;
    const page = await ctx.newPage();
    page.setDefaultTimeout(5000);
    const requests = [], errors = [], attemptedCalls = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
    page.on('popup', () => errors.push('popup'));
    page.on('request', req => requests.push([req.method(), req.url(), req.resourceType()]));
    if (local) {
      await ctx.setOffline(true);
    } else {
      // Fulfil exactly one document from disk. Block everything else.
      await ctx.route('**/*', route => {
        if (route.request().url() !== url.split('#')[0] || !route.request().isNavigationRequest()) {
          errors.push('unexpected request');
          return route.abort();
        }
        const file = target.includes('one-thing/') ? 'docs/one-thing/index.html' : 'docs/index.html';
        return route.fulfill({contentType: 'text/html; charset=utf-8', path: path.join(root, file)});
      });
    }
    await page.exposeFunction('flagCall', () => attemptedCalls.push('activation'));
    await page.addInitScript(() => {
      window.addEventListener('click', event => {
        if (event.target.closest('a')) { event.preventDefault(); window.flagCall(); }
      }, true);
      window.storageWrites = [];
      for (const method of ['setItem', 'removeItem', 'clear']) {
        const original = Storage.prototype[method];
        Storage.prototype[method] = function (...args) {
          window.storageWrites.push(method);
          return original.apply(this, args);
        };
      }
    });
    await page.goto(url);
    if (mode === 'offline') await ctx.setOffline(true);
    if (mode === 'large') await page.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
    const before = local ? null : await snapshot(page);
    if (before) assert.deepEqual(before, {local:{}, session:{}, cookie:'', databases:[], caches:[], workers:0});
    const heading = page.getByRole('heading', {name: '紧急求助', exact: true});
    const dial = page.getByRole('link', {name: '拨打 120', exact: true});
    assert(await heading.isVisible());
    assert(await dial.isVisible());
    assert.equal(await dial.getAttribute('href'), 'tel:120');
    assert.equal(await page.locator('a').count(), 1);
    const actionSelectors = 'input,textarea,button,form,[contenteditable],[role=button],audio,video,iframe,' +
      '#draft,#main-action,#sharing,.one-card,[data-op],#help-dialog';
    assert.equal(await page.locator(actionSelectors).count(), 0);
    assert.equal(await page.getByText('我做完了', {exact:true}).count(), 0);
    const box = await dial.boundingBox();
    assert(box.height >= 44 && box.y + box.height <= viewport.height);
    await page.keyboard.insertText('synthetic test');
    if (mode !== 'no-js') {
      const bridge = await page.evaluate(() => {
        const d = window.BedsideDevice;
        return [d.pressButton('talk'), d.pressButton('sleep'), d.beginVoice(),
          d.transcript(0, 'sample', false), d.transcript(0, 'sample', true), d.cancelVoice(0),
          d.pressButton('help'), document.activeElement.id];
      });
      assert.deepEqual(bridge, [false, false, null, false, false, false, true, 'help']);
    }
    await dial.focus();
    assert(await dial.evaluate(el => document.activeElement === el));
    // Never activate the telephone link. Only the native disclosure is toggled.
    const summary = page.locator('summary');
    await summary.focus();
    await page.keyboard.press('Enter');
    await page.locator('details[open] p').waitFor({state: 'visible'});
    assert.match(await page.locator('details p').innerText(), /联系医护人员/);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (out && ['offline', 'large-text', 'narrow-large'].includes(name))
      await page.screenshot({path: path.join(out, name+'.png'), fullPage:true});
    await summary.click();
    await page.locator('details p').waitFor({state:'hidden'});
    await page.evaluate(() => { document.activeElement.blur(); window.scrollTo(0, 0); });
    if (out && ['home', 'desktop', 'legacy', 'narrow', 'no-script', 'local-demo'].includes(name))
      await page.screenshot({path: path.join(out, name+'.png'), fullPage:true});
    assert.equal(await page.locator(actionSelectors).count(), 0);
    assert.equal(page.url(), url);
    assert.deepEqual(requests, [['GET', url.split('#')[0], 'document']]);
    assert.deepEqual(errors, []);
    assert.deepEqual(attemptedCalls, []);
    if (mode !== 'no-js') assert.deepEqual(await page.evaluate(() => window.storageWrites), []);
    const after = local ? null : await snapshot(page);
    assert.deepEqual(after, before);
    assert.deepEqual(await ctx.cookies(), []);
    return {name, target, mode, viewport, before, after, requests: [['GET', target, 'document']],
      errors, attemptedCalls, actionControls:0, help:true, passed:true};
  } finally {
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch({channel:process.env.S01_CHANNEL || 'msedge', headless:true});
  const result = {browser:browser.version(), node:process.version,
    playwright:require('playwright-core/package.json').version, started:new Date().toISOString(), log:[]};
  try {
    for (const spec of paths) {
      try {
        result.log.push(await check(browser, spec));
        console.log('PASS', spec[0]);
      } catch (e) {
        result.log.push({name:spec[0], passed:false, error:e.message});
        console.error('FAIL', spec[0], e);
        process.exitCode = 1;
      }
    }
    console.log(result.log.filter(x => x.passed).length, '/', paths.length);
  } finally {
    result.finished = new Date().toISOString();
    if (out) fs.writeFileSync(path.join(out, 'browser.json'), JSON.stringify(result, null, 2));
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
