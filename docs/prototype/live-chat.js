/* The FastAPI page injects its same-origin endpoint before this script loads. */
window.BedsideLiveChat = (() => {
  'use strict';
  const endpoint = window.BedsideChatEndpoint;
  const active = typeof endpoint === 'string' && endpoint === '/api/chat';
  let history = [];
  let memoQuestions = [];

  async function ask(question, signal) {
    const response = await fetch(endpoint, {
      method: 'POST', signal, cache: 'no-store', credentials: 'same-origin',
      headers: {'Content-Type':'application/json'}, body: JSON.stringify({question, history})
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.message || '暂时无法连接咨询服务，请稍后重试。');
    }
    const result = await response.json();
    if (result.kind === 'urgent') return {urgent:true};
    const cards = new Map(result.sources.map(s => [s.id, s]));
    const lines = result.claims.map(claim => {
      const card = cards.get(claim.source);
      if (!card || !claim.text) throw new Error('这句回答的出处不完整，请重试。');
      return {text:claim.text, card};
    });
    const text = [result.message, ...lines.map(x => x.text), result.followup].filter(Boolean).join('\n');
    if (!text) throw new Error('本次没有收到完整答复，请重试。');
    return {text, lines, intro:result.message, followup:result.followup, model:result.model,
      correction:result.corrected_quote,
      kind:result.kind, memo:result.memo, options:[]};
  }

  function remember(question, answer, correction) {
    history = [...history, {question, answer:answer.slice(0,2000)}].slice(-6);
    if (correction !== undefined) {
      memoQuestions = memoQuestions.filter(item => !/医嘱|原文|原句|出院|复[诊查]|更正|周后|天后|月后/.test(item));
      question = correction ? '请帮我核对更正后的原句“' + correction + '”。' : '请帮我核对医嘱，原句待确认。';
    }
    memoQuestions = [...memoQuestions, question].slice(-3);
  }

  function sourceLine(line, number) {
    const wrap = document.createElement('div');
    wrap.className = 'cited-line';
    const sentence = document.createElement('p');
    sentence.textContent = line.text;
    const disclosure = document.createElement('details');
    disclosure.className = 'evidence-note';
    const summary = document.createElement('summary');
    const card = line.card;
    summary.textContent = card.id === 'patient' ? '核对您提供的原句' : '依据 ' + number + ' · ' + card.institution;
    const content = document.createElement('div');
    const extract = document.createElement('p');
    extract.textContent = (card.id === 'patient' ? '“' : '依据摘要　') + card.text + (card.id === 'patient' ? '”' : '');
    content.append(extract);
    if (card.url && /^https:\/\//i.test(card.url)) {
      const location = document.createElement('p');
      location.textContent = '原文位置　' + card.title + ' · ' + card.section;
      if (card.review_id) location.textContent += '（复核编号 ' + card.review_id + '）';
      const link = document.createElement('a');
      link.className = 'source-link'; link.href = card.url; link.target = '_blank'; link.rel = 'noopener noreferrer';
      link.textContent = '打开机构原文 ↗'; content.append(location, link);
    }
    disclosure.append(summary, content); wrap.append(sentence, disclosure); return wrap;
  }

  function render(bubble, reply) {
    if (reply.intro) bubble.append(document.createTextNode(reply.intro));
    reply.lines.forEach((line, i) => bubble.append(sourceLine(line, i + 1)));
    if (reply.followup) {
      const question = document.createElement('p');
      question.className = 'next-question'; question.textContent = reply.followup; bubble.append(question);
    }
    if (reply.model) {
      const mark = document.createElement('small');
      mark.className = 'model-attribution'; mark.textContent = '本轮模型 · ' + reply.model; bubble.append(mark);
    }
  }

  function prepare(reply, question, intent) {
    const consultation = window.BedsideConsultation;
    if (reply.kind === 'clarify' && Object.hasOwn(consultation.topics, intent)) {
      const topic = consultation.respond(consultation.newSession(), question, intent);
      reply.options.push(...topic.options);
    }
    const quote = reply.lines.find(line => line.card.id === 'patient')?.card.text;
    if (quote) reply.options.push({label:'更正原句', action:'correct-order', value:quote});
    if (['self', 'unsure'].includes(window.BedsideSleepConversation.mention(question)?.kind)) {
      reply.options.push({label:'记录这次睡眠', action:'record-sleep', value:question});
    }
    if (reply.kind !== 'conversation' && !reply.options.some(option => option.action === 'memo')) {
      reply.options.push({label:'整理给医生', action:reply.memo ? 'memo' : 'generate-memo'});
    }
  }

  return {active, ask, remember, prepare, render, clear() { history = []; memoQuestions = []; },
    memo() {return memoQuestions.map(question => '我想问医生：' + question).join('\n');}};
})();
