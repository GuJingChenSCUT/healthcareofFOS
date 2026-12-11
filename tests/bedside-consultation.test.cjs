const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const browser = {window: {}};
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/consultation.js'), 'utf8'), browser);
const {newSession, respond, needsHelp} = browser.window.BedsideConsultation;

test('a direct request or sudden symptom interrupts any open consultation', () => {
  const s = newSession();
  respond(s, '我想看懂医嘱', 'order');
  for (const phrase of ['求助', '帮我叫个救护车', '我妈刚才突然说不清楚，现在好多了', '没有胸口剧痛，但我现在喘不过气']) {
    assert.equal(respond(s, phrase).urgent, true, phrase);
  }
  assert.equal(s.stage, 'order');
  assert.equal(needsHelp('没有呼吸困难'), false);
  assert.equal(needsHelp('医嘱写着如果出现呼吸困难时就医'), false);
});

test('only supported original wording produces a date explanation', () => {
  const s = newSession();
  respond(s, '我应该什么时候复查？', 'order');
  const a = respond(s, '医嘱写着：“请择期复查。”');
  assert.match(a.parts[1][1], /不能确定具体哪一天/);
  respond(s, '更正原句');
  const b = respond(s, '出院后两周门诊复查。');
  assert.match(b.parts[1][1], /出院后两周/);
  assert.doesNotMatch(s.suggestedMemo, /择期/);
  respond(s, '更正原句');
  const unknown = respond(s, '择期复查，另约 12 月 18 日。');
  assert.match(unknown.parts[1][1], /还没有能可靠解释/);
  assert.match(s.suggestedMemo, /12 月 18 日/);
});

test('unknown inputs keep their uncertainty and the patient’s own words', () => {
  const s = newSession();
  respond(s, '', 'order');
  respond(s, '原文不在手边');
  assert.match(s.suggestedMemo, /找不到医嘱原文/);
  respond(s, '', 'symptom');
  respond(s, '说不清哪里不舒服');
  respond(s, '开始时间不确定');
  assert.match(s.suggestedMemo, /说不清哪里不舒服/);
  assert.match(s.suggestedMemo, /开始时间不确定/);
});

test('self-care example requires explicit eligibility and escalates persistent bleeding', () => {
  const s = newSession();
  respond(s, '成人少量鼻出血怎么处理？');
  assert.equal(s.stage, 'nose-check');
  const unsure = respond(s, '不确定');
  assert.match(unsure.text, /联系医务人员/);
  respond(s, '成人少量鼻出血怎么处理？');
  const card = respond(s, '符合上述条件');
  assert.match(card.text, /从第一次捏紧算起/);
  const pending = respond(s, '还在流');
  assert.doesNotMatch(s.suggestedMemo, /已持续按压/);
  assert.match(pending.text, /从第一次/);
  assert.match(respond(s, '已经按压15分钟，仍在出血').text, /现在到急诊/);
});

