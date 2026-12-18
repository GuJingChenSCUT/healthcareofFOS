const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function page(response, endpoint = '/api/chat') {
  const calls = [];
  const browser = {
    window: {BedsideChatEndpoint: endpoint},
    async fetch(url, options) {
      calls.push({url, ...options, body:JSON.parse(options.body)});
      return {ok:true, json:async () => response};
    }
  };
  for (const file of ['safety-rules', 'guard', 'sleep-conversation', 'consultation', 'live-chat']) {
    vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype', file + '.js'), 'utf8'), browser);
  }
  return {live:browser.window.BedsideLiveChat, calls};
}

test('only the last six completed turns accompany a question, and clear resets them', async () => {
  const {live, calls} = page({kind:'conversation', message:'您好', sources:[], claims:[]});
  assert.equal(live.active, true);
  assert.equal(page(null, null).live.active, false);
  for (let i=1; i<=8; i++) live.remember('问题' + i, '答复' + i);
  const controller = new AbortController();
  await live.ask('继续', controller.signal);
  assert.equal(calls[0].url, '/api/chat');
  assert.equal(calls[0].signal, controller.signal);
  assert.deepEqual(calls[0].body, {
    question:'继续', history:[3,4,5,6,7,8].map(i => ({question:'问题' + i, answer:'答复' + i}))
  });
  live.clear();
  await live.ask('新问题', controller.signal);
  assert.deepEqual(calls[1].body, {question:'新问题', history:[]});
});

test('sourced text can be corrected and a verified memo can be opened', async () => {
  const {live} = page({kind:'order', claims:[{source:'patient', text:'您提供的原句中写了复查。'}],
    sources:[{id:'patient', text:'出院后两周复查'}], memo:'请问具体哪天去复查？'});
  const reply = await live.ask('医嘱原文是“出院后两周复查”。');
  live.prepare(reply, '医嘱原文是“出院后两周复查”。', 'say');
  assert.equal(reply.options.find(item => item.action === 'correct-order').value, '出院后两周复查');
  assert.ok(reply.options.some(item => item.action === 'memo'));
  const broken = page({kind:'answer', claims:[{source:'unknown', text:'缺少出处'}], sources:[]});
  await assert.rejects(broken.live.ask('问题'), /出处/);
});

test('sleep logging is optional and stays separate from live questions about family', async () => {
  const {live} = page({kind:'clarify', message:'您想了解什么？', claims:[], sources:[]});
  for (const [question, canRecord] of [['我今天失眠了', true], ['妈妈最近睡不好', false]]) {
    const reply = await live.ask(question);
    live.prepare(reply, question, 'say');
    assert.equal(reply.options.some(item => item.action === 'record-sleep'), canRecord);
    assert.ok(reply.options.some(item => item.action === 'generate-memo'));
  }
  assert.equal((await page({kind:'urgent'}).live.ask('立即求助')).urgent, true);
});

test('corrected and ambiguous orders replace stale automatic memo text', async () => {
  const {live} = page({kind:'order', corrected_quote:'一周后复查',
    claims:[{source:'patient', text:'更正为一周后复查。'}], sources:[{id:'patient', text:'一周后复查'}]});
  live.remember('医嘱写着两周后复查', '请核对。');
  const reply = await live.ask('更正为一周后复查');
  live.remember('更正为一周后复查', reply.text, reply.correction);
  assert.match(live.memo(), /一周/);
  assert.doesNotMatch(live.memo(), /两周/);
  live.remember('我记不清了', '请确认', '');
  assert.match(live.memo(), /待确认/);
  assert.doesNotMatch(live.memo(), /一周|两周/);
  live.clear();
  assert.equal(live.memo(), '');
});
