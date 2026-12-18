const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const browser = {window: {}};
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/safety-rules.js'), 'utf8'), browser);
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/guard.js'), 'utf8'), browser);
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/sleep-conversation.js'), 'utf8'), browser);
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/consultation.js'), 'utf8'), browser);
vm.runInNewContext(readFileSync(path.join(__dirname, '../docs/prototype/activity-list.js'), 'utf8'), browser);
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

test('sleep drafts require review and explicit confirmation, and can be corrected or discarded', () => {
  const s = newSession();
  assert.match(respond(s, '我今天失眠了').text, /反复/);
  respond(s, '过去三晚有两晚');
  respond(s, '白天开会很困');
  let review = respond(s, '明早记下醒来时间', 'sleep-action');
  assert.equal(review.saveSleep, undefined);
  assert.equal(review.parts[1][1], '过去三晚有两晚');
  assert.equal(respond(s, '修改记录', 'sleep-edit').draft, '我今天失眠了');
  respond(s, '昨晚半夜醒了'); respond(s, '就这一晚'); respond(s, '记不清');
  review = respond(s, '只记录这次情况');
  assert.equal(review.parts[0][1], '昨晚半夜醒了');
  assert.equal(respond(s, '仅保存记录').followUp, false);
  assert.equal(respond(s, '确认保存，下次回访').saveSleep, true);
  respond(s, '这次不记录');
  assert.equal(s.sleep, null);
});

test('a sleep aside preserves both the pending order question and an existing reviewed quote', () => {
  const s = newSession();
  respond(s, '', 'order');
  assert.match(respond(s, '对了，我今天失眠了。').text, /继续看刚才的医嘱/);
  assert.equal(s.quote, '');
  assert.match(respond(s, '继续看医嘱','sleep-leave').text, /原句/);
  respond(s, '请择期复查');
  const memo = s.suggestedMemo;
  respond(s, '还有，我昨晚没睡好'); respond(s, '先聊我的睡眠','sleep-start');
  assert.equal(respond(s, '我妈刚才突然说话含糊').urgent, true);
  const back = browser.window.BedsideSleepConversation.finish(s, '已结束。');
  assert.equal(back.parts[0][1], '请择期复查');
  assert.equal(s.suggestedMemo, memo);
});

test('quoted, negated and third-person mentions never create a personal sleep draft', () => {
  for (const line of ['我没有失眠', '我妈昨晚没睡好', '什么是失眠？', '如果我今天失眠了', '医嘱写着：“如果出现失眠，请复诊。”']) {
    const s = newSession(); respond(s, line); assert.equal(s.sleep, null, line);
  }
  const s = newSession(); respond(s, '我今天失眠了'); respond(s, '不是我，是我妈昨晚失眠');
  assert.equal(s.sleep, null);
  respond(s, '我今晚睡不着'); assert.match(respond(s, '安眠药能加量吗').text, /医务人员/);
  assert.equal(s.sleep, null);
});

test('a single turn can supply the original order, sleep frequency and daytime impact', () => {
  const s = newSession(); respond(s, '', 'order');
  respond(s, '医嘱是“出院后两周门诊复查”，对了，我连续三晚睡不着，白天很困。');
  assert.equal(s.quote, '出院后两周门诊复查');
  const suggestion = respond(s, '先聊我的睡眠', 'sleep-start');
  assert.equal(suggestion.card.engine,'rec');
  assert.match(suggestion.text,/就医/);
  const preview = respond(s, '只记录这次情况');
  assert.equal(preview.parts[1][1], '连续三晚');
  assert.equal(preview.parts[2][1], '白天很困');
  assert.doesNotMatch(preview.parts[0][1], /医嘱/);
});

test('sleep advice changes with impact and only the selected observation appears in review', () => {
  for (const [daytime, expected] of [['影响了日常活动', /尽早就医/], ['没感觉到影响', /规律起床/]]) {
    const s = newSession();
    respond(s, '我今天失眠了');
    respond(s, '就这一晚');
    const advice = respond(s, daytime);
    assert.match(advice.text, expected);
    assert.equal(advice.card.engine, 'rec');
    assert.ok(advice.card.seconds <= 60);
    assert.match(advice.source.url, /^https:/);
    const preview = respond(s, '夜里醒后难再睡', 'sleep-pattern');
    assert.match(preview.parts.at(-1)[1], /夜里醒后难再睡/);
    assert.equal(s.sleep.action, 'night_waking');
    assert.equal(preview.saveSleep, undefined);
    assert.equal(respond(s, '这次不记录').saveSleep, undefined);
    assert.equal(s.sleep, null);
  }
});

test('a current danger interrupts even after a denial or an educational aside', () => {
  for (const phrase of ['我没有胸痛，不过我现在呼吸困难', '刚才突然左手抬不起来，现在好了',
    '胸口像压了块石头', '我今天失眠了，手脚抽搐', '没有呼吸了']) {
    assert.ok(needsHelp(phrase), phrase);
  }
  for (const phrase of ['小时候抽搐过', '没有呼吸困难', '医嘱写着如果胸痛要打120', '什么是胸痛']) {
    assert.equal(needsHelp(phrase), false, phrase);
  }
});

test('restrictions and declining tasks stop an active sleep draft before the next question', () => {
  for (const phrase of ['医生不让我喝水', '刚崴脚，今天想运动', '夜里反复憋醒', '安眠药能不能多吃半片',
    '医生说要卧床', '起床后头痛加重了', '膝盖变形不能着地', '我有点头晕', '不想做任务']) {
    const s = newSession();
    respond(s, '我今天失眠了');
    respond(s, '就这一晚');
    const reply = respond(s, phrase);
    assert.equal(reply.card, undefined, phrase);
    assert.equal(s.sleep, null, phrase);
    assert.equal(reply.saveSleep, undefined);
  }
});
