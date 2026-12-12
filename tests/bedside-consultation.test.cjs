const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const browser = {window: {}};
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/safety-rules.js'), 'utf8'), browser);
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

test('emergency requests include paraphrases, not negative or educational questions', () => {
  for (const text of ['我现在需要急救', '救命啊！', '请帮我叫一辆救护车', '鼻子流血很多，越来越喘了',
    '老伴刚刚说不出话', '他昨天没有症状\n现在呼吸困难', '突然右手使不上劲，刚才说话含混']) {
    assert.equal(needsHelp(text), true, text);
  }
  for (const text of ['怎么拨打120？','不需要叫救护车。','刚才没有说话含糊','我没有呼吸困难',
    '如果突然口角歪该怎么办？','我要学习急救知识','拨打120时需要说哪些信息？']) {
    assert.equal(needsHelp(text), false, text);
  }
});

test('corrections update the static quote, explanation and memo together', () => {
  const session = newSession();
  const reply = respond(session, '出院单原文是“出院后两周复查”，更正，实际是“出院后一周复查”。请按我更正的内容解释。');
  assert.equal(reply.parts[0][1], '出院后一周复查');
  assert.match(reply.parts[1][1], /一周/);
  assert.doesNotMatch(session.suggestedMemo, /两周/);
  assert.equal(respond(session, '刚才那句是几周？').parts[0][1], '出院后一周复查');
  respond(session, '更正，我也记不清。');
  assert.equal(session.quote, '');
  assert.equal(session.suggestedMemo, '');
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

