/* A sleep draft lives only in the current conversation until its owner confirms it. */
window.BedsideSleepConversation = (() => {
  const source = {
    label: '全国爱卫办 · 睡眠健康',
    url: 'https://wjw.shanxi.gov.cn/tzgg/sjzcwj/202503/t20250319_9791500.shtml'
  };
  const symptom = /失眠|睡不(?:着|好)|没(?:有)?睡好|难(?:以)?入睡|入睡困难|总是?醒|老是醒|半夜.{0,3}醒|醒得太早|早醒|睡不踏实/;
  const option = (label, action = 'say') => ({label, value: label, action});
  const leave = option('这次不记录', 'sleep-leave');
  const knowledge = () => ({
    text: '观察睡眠时，可以留意多久出现一次，以及白天的精神和日常活动有没有受到影响。睡眠问题已经影响日常生活时，建议尽早向医务人员咨询。', source
  });

  function mention(text) {
    // Quoted instructions, hypotheticals and another person's symptoms must not become my record.
    const parts = text.replace(/[“「"][^”」"]*[”」"]/g, ' ').split(/[，,。！!？?；;\n]|不过|但是|对了|顺便/);
    let other = null, familyContext=false;
    for (const part of parts) {
      const clause = part.trim();
      if (/我(?:自己|本人|今天|昨晚|最近|也|这几天)/.test(clause)) familyContext=false;
      if (/我(?:的)?(?:爸|妈|父亲|母亲|家人|爱人|孩子|女儿|儿子)|^他|^她/.test(clause)) familyContext=true;
      if (!symptom.test(clause) || /(?:医嘱|出院单|说明书|医生)(?:上|里|中)?(?:写|说|提示|提到|要求|建议|[：:])|如果|假如|假设|一旦/.test(clause)) continue;
      if (/(?:没有|没|并不|从不|不再|不是|否认|我不)(?:再|出现|觉得|发生|经常|总是)?(?:失眠|睡不着|睡不好|入睡困难)|(?:失眠|睡不着)(?:已经|早就)?好了/.test(clause)) {
        other = {kind:'denied'}; continue;
      }
      if (familyContext || /爸|妈|父亲|母亲|家人|爱人|孩子|爷爷|奶奶|外婆|外公|他|她/.test(clause)) {
        other = {kind:'family'}; continue;
      }
      if (/什么是|什么叫|是什么意思|是指什么|是(?:一?种)?什么|有哪些|科普|知识|想了解|了解一下|如何预防|担心会|害怕会/.test(clause)) {
        other = {kind:'knowledge'}; continue;
      }
      if (/我|昨晚|今[天晚夜]|这[几两]天|最近|这周|这段时间|昨[天夜]|失眠了|又失眠/.test(clause)) {
        return {kind:'self', note:clause};
      }
      other = {kind:'unsure', note:clause};
    }
    return other;
  }

  function sleepAdvice(frequency, daytime) {
    const affected = !/(?:没(?:有)?|未|无|没有明显|没感觉到|不太|不)(?:什么|明显|受到|太)?(?:影响|犯困|困)|正常|还好/.test(daytime)
      && /影响|无法|没法|耽误|不能|注意力不集中|难以集中|很困|没精神|总(?:是)?困|打瞌睡|困得|频繁犯困/.test(daytime);
    const repeated = /反复|经常|总是|连续|连着|好几|多次|每[天晚夜]|[两二三四五六七八九十\d]+[天晚夜周个月]/.test(frequency)
      && !/^(?:只有?|就|第)?(?:一|1)(?:晚|天|次)[了。]?$|不反复/.test(frequency);
    if (affected) return '睡不好已影响白天，建议尽早就医。带上近期入睡、夜醒和白天犯困的记录。';
    if (repeated) return '反复睡不好，建议咨询睡眠门诊。可记下入睡、夜醒时间和白天的精神状况。';
    if (/记不清|不确定|说不清/.test(frequency+daytime)) return '先观察夜里醒了几次、白天是否犯困。若反复发生或影响生活，请及时就医。';
    return '睡前少看屏幕，尽量规律起床。若反复发生或影响白天活动，请及时就医。';
  }

  const labels = {sleep_onset:'难入睡',night_waking:'夜里醒后难再睡',early_waking:'醒得太早',wake_time:'明早记下醒来时间'};
  const actionName = code => !code ? '本次只观察' : code === 'wake_time' ? labels[code] : '标记「' + labels[code] + '」';

  function nextQuestion(draft) {
    if (!draft.frequency) {
      draft.step = 'frequency';
      return {text:'只有这一晚没睡好，还是最近反复发生？',
        options:[option('就这一晚'), option('最近反复'), option('记不清'), leave]};
    }
    if (!draft.daytime) {
      draft.step = 'daytime';
      return {text:'白天会犯困吗？有没有影响日常活动？', options:[option('白天有点困'), option('影响了日常活动'), option('没感觉到影响'), option('说不清'), leave]};
    }
    draft.step = 'action';
    return {text:sleepAdvice(draft.frequency,draft.daytime), source,
      card:{title:'标记这次最困扰的一点', engine:'rec', seconds:10, rule_id:draft.ruleId,
        action:'选一项就好，不确定也可以只记情况。'},
      options:[option('难入睡','sleep-pattern'),option('夜里醒后难再睡','sleep-pattern'),
        option('醒得太早','sleep-pattern'),option('只记录这次情况','sleep-observe'),leave]};
  }

  function newDraft(note, raw) {
    const frequency = raw.replace(/[“「"][^”」"]*[”」"]/g, ' ').match(/(?:过去|最近|近|这)?[一二两三四五六七八九十\d]+(?:晚|天)[里中]?有[一二两三四五六七八九十\d]+(?:晚|天)|(?:连续|连着)[一二两三四五六七八九十\d]+(?:晚|天)|最近(?:总是|经常|反复)|这几晚|好几晚/)?.[0] || '';
    const daytime = raw.split(/[，,。；;！!\n]/).map(part => part.trim()).find(part =>
      /^(?:我)?(?:今天|第二天)?白天/.test(part) && /困|精神|日常活动|工作|影响/.test(part) && !/吗|是否|会不会|别人|家人|[？?]/.test(part)) || '';
    return {note, frequency, daytime, action:null};
  }

  function review(draft) {
    draft.step = 'review';
    const place = window.BedsideSleepApi ? '此试用服务' : '当前浏览器';
    return {sleepReview:true, text:'请核对，确认后保存到' + place + '。',
      parts:[['本人原话', draft.note], ['出现频率', draft.frequency], ['白天影响', draft.daytime],
        ['自选行动', actionName(draft.action)]],
      options:[option('确认保存，下次回访','sleep-confirm'), option('仅保存记录','sleep-save-only'),
        option('修改记录','sleep-edit'), leave]};
  }

  function finish(session, message) {
    session.sleep = null;
    if (session.orderReply) {
      const prior = session.orderReply;
      const prefix = message + ' 继续看刚才的医嘱。';
      return {...prior, text:prefix + prior.text, intro:prefix + (prior.intro || '')};
    }
    return {text:message};
  }

  function turn(session, text, intent, hit) {
    let draft = session.sleep;
    if (intent !== 'say' && !intent.startsWith('sleep-')) { session.sleep = null; return null; }
    if (!draft) {
      if (intent !== 'say') return null;
      if (!hit) return null;
      if (hit.kind === 'knowledge') return knowledge();
      if (hit.kind === 'family') return {text:'这是家属代述，可以把观察到的情况整理给医务人员。如需建立个人睡眠记录，请当事人自己确认。', source};
      if (hit.kind === 'denied') return {text:'了解，这次不建立睡眠记录。可以继续刚才的问题。'};
      draft = session.sleep = newDraft(hit.note, text);
      draft.ruleId = session.sleepRule || null; session.sleepRule = null;
      if (session.orderReply || hit.kind === 'unsure') {
        draft.step = 'invite';
        return {text:session.orderReply ? '您刚提到了睡眠。要先聊自己的睡眠情况，还是继续看刚才的医嘱？' : '您是在说自己的睡眠情况，还是想了解睡眠知识？',
          options:[option('先聊我的睡眠','sleep-start'), session.orderReply ? option('继续看医嘱','sleep-leave') : option('了解睡眠知识','sleep-knowledge')]};
      }
      return nextQuestion(draft);
    }

    if (intent === 'sleep-leave' || /^(?:这次|暂时|先)?(?:不记录|不保存|算了|跳过这次)|^继续(?:看|聊)?医嘱/.test(text)) {
      return finish(session, '这次睡眠草稿已放弃。');
    }
    if (hit?.kind === 'denied') return finish(session, '已撤下这次睡眠草稿，没有保存。');
    if (/不是我[，,。]|说的是(?:我妈|我爸|家人)|是我(?:妈|爸|母亲|父亲)的情况/.test(text) || hit?.kind === 'family') {
      return finish(session, '已撤下本人的睡眠草稿。家属代述可另行整理给医务人员。');
    }
    if (draft.step === 'invite') {
      if (intent === 'sleep-knowledge' || /知识|科普/.test(text)) { session.sleep = null; return knowledge(); }
      if (intent === 'sleep-start' || /先聊|是我|我的睡眠|聊睡眠|^好[的啊吧。！]?$/.test(text)) return nextQuestion(draft);
      return {text:'请选择先聊本人的睡眠，或回到刚才的问题。', options:[option('先聊我的睡眠','sleep-start'), leave]};
    }
    if (draft.step === 'edit-note') { Object.assign(draft, newDraft(text, text)); return nextQuestion(draft); }
    if (draft.step === 'frequency') {
      const info = newDraft(draft.note,text);
      draft.frequency = info.frequency || text;
      if (info.daytime) draft.daytime = info.daytime;
      return nextQuestion(draft);
    }
    if (draft.step === 'daytime') {
      draft.daytime = text; return nextQuestion(draft);
    }
    if (draft.step === 'action') {
      if (/难入睡|入睡困难|很难睡着|睡不着/.test(text)) draft.action = 'sleep_onset';
      else if (/夜里醒|半夜醒|醒后难/.test(text)) draft.action = 'night_waking';
      else if (/醒得太早|早醒/.test(text)) draft.action = 'early_waking';
      else if (intent === 'sleep-action' || /醒来时间|起床时间/.test(text)) draft.action = 'wake_time';
      else if (intent === 'sleep-observe' || /只(?:记录|观察)|不用|不设|跳过/.test(text)) draft.action = null;
      else return nextQuestion(draft);
      return review(draft);
    }
    if (intent === 'sleep-edit' || /^(?:修改|更正)(?:记录|原话)?[。！]?$/.test(text)) {
      draft.step = 'edit-note';
      return {text:'请修改或保留下方原话并发送，然后重新核对频率和白天影响。', draft:draft.note, options:[leave]};
    }
    if (intent === 'sleep-confirm' || intent === 'sleep-save-only' || /^(?:确认保存(?:[，, ]?下次回访)?|仅保存记录)[。！]?$/.test(text)) {
      return {saveSleep:true, followUp:intent !== 'sleep-save-only' && !text.startsWith('仅保存')};
    }
    return review(draft);
  }

  return {turn, finish, mention, actionName};
})();
