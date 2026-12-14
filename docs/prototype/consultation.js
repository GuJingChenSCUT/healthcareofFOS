/* Fixed demonstration content. The view renders patient text as text nodes. */
window.BedsideConsultation = (() => {
  const topics = {
    order: '出院单说要复查，我什么时候去？',
    visit: '我准备去看医生，想整理要问的事。',
    knowledge: '我想了解一些健康知识。',
    symptom: '我现在不舒服。'
  };
  const emergencySource = {
    label: '北京市卫生健康委员会 · 如何正确拨打 120',
    url: 'https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jzjj/202108/t20210816_2469247.html'
  };
  const noseSource = {label: 'NHS · Nosebleed（鼻出血）', url: 'https://www.nhs.uk/conditions/nosebleed/'};
  const choice = (label, value = label, action = 'say') => ({label, value, action});
  const memoButton = choice('整理给医生', '', 'memo');
  const helpButton = choice('立即求助', '', 'help');
  const sampleQuote = choice('用示例「请择期复查」', '请择期复查。', 'example-follow-up');
  const quoteChoices = [sampleQuote, choice('用示例「出院后两周复查」', '出院后两周门诊复查。'), choice('原文不在手边')];
  const welcome = {
    text: '今天身体有什么变化？可以说“我今天失眠了”，也可以把想看懂的一句医嘱发给我。',
    options: [choice('我今天失眠了'), choice('试问复查时间', topics.order, 'order'), choice('我现在不舒服', topics.symptom, 'symptom')]
  };

  function newSession() {
    return {stage: 'start', quote: '', symptom: '', suggestedMemo: '', sleep: null, orderReply: null};
  }

  const rules = window.BedsideSafetyRules;
  const split = new RegExp(rules.split);
  const indirect = new RegExp(rules.indirect);
  const current = new RegExp(rules.current);
  const educational = new RegExp(rules.educational);
  const negative = new RegExp(rules.negative);
  const direct = new RegExp(rules.direct, 'g');
  const signs = new RegExp(rules.signs.join('|'), 'g');
  const riskContext = new RegExp(rules.combined.context);
  const riskSign = new RegExp(rules.combined.sign, 'g');

  function needsHelp(text) {
    const atRisk = riskContext.test(text);
    return text.replace(/[^\S\n]+/g, '').split(split).some(clause => {
      if (indirect.test(clause) && !current.test(clause)) return false;
      for (const found of clause.matchAll(signs)) {
        if (!negative.test(clause.slice(0, found.index))) return true;
      }
      if (atRisk) for (const found of clause.matchAll(riskSign)) {
        if (!negative.test(clause.slice(0, found.index))) return true;
      }
      if (educational.test(clause)) return false;
      for (const found of clause.matchAll(direct)) {
        const prefix = clause.slice(0, found.index);
        if (!negative.test(prefix) && !prefix.endsWith('不')) return true;
      }
      return false;
    });
  }

  function beginTopic(session, key) {
    session.stage = key;
    switch (key) {
      case 'order':
        return {text: '请把报告或医嘱中最想看懂的那一句告诉我。只需要相关原句，姓名和编号可以省略。', options: quoteChoices};
      case 'visit':
        return {text: '这次见医生，您最想请医生确认哪一件事？', options: [choice('想确认复查时间'), choice('想问要带哪些资料')]};
      case 'knowledge':
        return {text: '您想了解哪件事？这些示例都可以查看资料出处。', options: [choice('睡前怎样安排手机使用？'), choice('拨打 120 时要说什么？'), choice('成人少量鼻出血怎么处理？')]};
      case 'symptom':
        session.symptom = '';
        return {text: '如果您需要马上找人帮忙，可以直接求助。您现在最明显的不适是什么？', options: [helpButton, choice('说不清哪里不舒服'), choice('少量流鼻血')]};
    }
  }

  function readOrder(session, raw) {
    session.stage = 'review';
    session.quote = raw;
    const plain = raw.replace(/[\s。！，“”「」：:,.]/g, '');
    let explanation, followup;
    if (/^(?:请|建议)?择期(?:到)?(?:门诊)?复[查诊]$/.test(plain)) {
      explanation = '这句话提醒您之后安排复查。仅凭这句原文，还不能确定具体哪一天去。';
      followup = '请问建议我什么时候复查？需要提前预约或带哪些资料？';
    } else if (/^(?:请|建议)?出院后(?:一|两|二|1|2)周(?:到)?(?:门诊)?复[查诊]$/.test(plain)) {
      const interval = plain.match(/出院后.周/)[0];
      explanation = '原文把复查时间写在' + interval + '。请结合自己的出院日期，向原诊疗团队核对实际预约时间。';
      followup = '请问该预约哪一天、哪个门诊？复查时要带哪些资料？';
    } else {
      explanation = '本演示还没有能可靠解释这句原文的资料。已保留您的原话，具体含义请向开具医嘱的团队确认。';
      followup = '请帮我解释这句原文，并确认我接下来需要做什么。';
    }
    session.suggestedMemo = '我想核对医嘱原句：“' + raw + '”\n我想问医生：' + followup;
    return {
      text: '我们一起看这句医嘱。',
      parts: [['您提供的原句', raw], ['这句话的意思', explanation], ['还需要确认', followup]],
      options: [memoButton, choice('更正原句', '我想更正刚才提供的原句。', 'revise')]
    };
  }

  function unknownOrder(session) {
    session.stage = 'review';
    session.quote = '';
    session.suggestedMemo = '我暂时找不到医嘱原文。请帮我核对原医嘱、复查时间和需要准备的资料。';
    return {text: '没有原句，暂时不能确认复查要求。可以先把要问的问题记下来，找到原文后再回来核对。', options: [memoButton, choice('补充医嘱', topics.order, 'order')]};
  }

  function callKnowledge(session) {
    session.stage = 'knowledge';
    return {text: '在中国内地拨打 120 时，先说清详细位置，再简要说明患者当前的情况，留下可以回拨的号码。根据接线员的提问补充信息。',
      source: emergencySource, options: [helpButton, choice('准备就医提问', topics.visit, 'visit')]};
  }

  function noseCheck(session) {
    session.stage = 'nose-check';
    return {text: '下面是成人少量鼻出血的操作示例。是否清醒、能坐稳，且没有头面部受伤、大量出血、呼吸困难或头晕乏力？使用抗凝药或有凝血问题时，请联系医务人员。',
      options: [choice('符合上述条件', '符合上述条件', 'nose-ok'), choice('不符合或不确定', '不符合或不确定', 'nose-unknown'), helpButton]};
  }

  function discomfortMemo(session, onset) {
    const symptom = session.symptom || '具体不适尚未说明';
    session.suggestedMemo = '我现在的情况：' + symptom + '\n开始时间：' + onset + '\n想请医务人员判断接下来该怎么做。';
    session.stage = 'symptom-done';
    return {text: '已把您说的情况整理到就医备忘，可给身边的人看，或联系医务人员说明情况。如果情况严重或突然加重，请立即求助。', options: [memoButton, helpButton]};
  }

  function respond(session, text, intent = 'say') {
    if (needsHelp(text)) return {urgent: true};
    if (session.sleep && intent === 'say' && /我(?:现在|突然|有点)?(?:不舒服|头晕|恶心|疼|痛|难受)/.test(text)) {
      session.sleep = null; session.orderReply = null;
      return beginTopic(session, 'symptom');
    }
    const sleepMention = intent === 'say' ? window.BedsideSleepConversation.mention(text) : null;
    if ((session.sleep || sleepMention) && /加药|减药|停药|换药|加量|剂量|药量|吃几片|吃几粒|多吃一片/.test(text)) {
      session.sleep = null;
      return medicationReply(session, text);
    }
    if (!session.sleep && session.stage === 'order' && sleepMention?.kind === 'self') {
      const order = text.match(/(?:医嘱(?:原文)?|原句|原文)(?:上|里)?(?:写着|是)?[：:\s]*[“「"]([^”」"]+)[”」"]/);
      if (order) session.orderReply = readOrder(session, order[1]);
    }
    const sleepReply = window.BedsideSleepConversation.turn(session, text, intent, sleepMention);
    if (sleepReply) return sleepReply;
    const reply = consult(session, text, intent);
    session.orderReply = ['order','review'].includes(session.stage) ? reply : null;
    return reply;
  }

  function medicationReply(session, text) {
    session.suggestedMemo = '想向开药的医务人员核对：' + text;
    return {text: '个人用药安排需要开药的医务人员结合您的实际情况确认。可以把药名、现有医嘱和这条疑问整理好，联系原诊疗团队。', options: [memoButton, helpButton]};
  }

  function consult(session, text, intent) {
    if (Object.hasOwn(topics, intent)) return beginTopic(session, intent);
    if (intent === 'revise' || (session.quote && /^(?:我想|请帮我)?(?:更正|修改)(?:刚才的|医嘱)?原句[。！]?$/.test(text))) {
      session.stage = 'order';
      return {text: '请核对并修改输入框里的原句，然后重新发送。', draft: session.quote, options: quoteChoices};
    }
    if (intent === 'nose-ok') {
      session.stage = 'nose-follow';
      return {text: '坐稳，身体和头稍向前倾，捏紧鼻孔上方柔软的鼻翼，用嘴呼吸，连续按压 10 至 15 分钟。已经开始按压的，从第一次捏紧算起。',
        parts: [['何时找医务人员', '足时按压后仍在出血，请及时到急诊。出血量大、呼吸困难或快要晕倒时立即求助。']],
        source: noseSource, options: [choice('足时按压后仍在出血', '足时按压后仍在出血。', 'nose-persists'), helpButton]};
    }
    if (intent === 'nose-unknown' || intent === 'nose-persists') {
      session.stage = 'symptom-done';
      session.suggestedMemo = intent === 'nose-persists' ? '鼻出血已持续按压 10 至 15 分钟，仍在出血。' : '正在流鼻血，自我处理的适用条件暂时不能确认。';
      return {text: intent === 'nose-persists' ? '持续按压后仍在出血，请现在到急诊就医。需要紧急帮助时，可立即打开求助卡。' : '请让身边的人协助联系医务人员，说明出血情况。若有头部受伤、大量出血、头晕乏力或呼吸困难，应尽快获得急诊帮助。',
        source: noseSource, options: [helpButton, memoButton]};
    }
    if (/^(?:我|我现在|我突然|现在)(?:有点|很|突然)?不舒服|我说不清哪里不舒服/.test(text) && session.stage !== 'symptom') {
      return beginTopic(session, 'symptom');
    }
    if (/鼻(?:子)?(?:出|流)血|流(?:了|一点|少量)?鼻血/.test(text) && !['order','nose-check','nose-follow'].includes(session.stage)) return noseCheck(session);
    if (/120.{0,8}(?:说什么|说明什么|说哪些)|如何(?:正确)?拨打.{0,3}120/.test(text)) return callKnowledge(session);
    if (/原文不在手边|没有原文|找不到原文|没带(?:医嘱|出院单)/.test(text)) return unknownOrder(session);
    text = text.replace(/[，,。；;]\s*(?:(?:可以|能不能|可不可以|能否|请)?再?(?:帮我|给我)?(?:解释|读|回读|讲讲|说说)|(?:这句话|这|那)?是什么意思|那我什么时候去)[^，,。；;]*[？?。]?$/, '');
    if ((session.quote || /医嘱|复诊|复查|出院单|原文|原句/.test(text)) && !/能不能|可以改|如果|能否改|想改|改[成为].{0,16}吗/.test(text)) {
      const parts = text.split(/更正(?!过的|的|后)|更正后(?:原文)?[为是：:]|改为|改成了?|(?:说|记|看|读|写)错了?|不对[，,。]|其实是|实际是|不是[^，,]{1,36}[，,]是/);
      if (parts.length > 1) {
        const last = parts.at(-1).replace(/^[，,。是：:\s为]+/, '');
        const found = Array.from(last.matchAll(/[“「‘"]([^”」’"]+)[”」’"]/g));
        const value = found.length === 1 ? found[0][1] : last.replace(/^(?:原文|原句|医嘱)[是为：:]?/, '').split(/[。？]/)[0];
        if (found.length < 2 && /复[诊查]|门诊|[天周月]后/.test(value) && !/还是|不确定|记不清/.test(last)) {
          return readOrder(session, value);
        }
        session.quote = ''; session.suggestedMemo = '';
        return beginTopic(session,'order');
      }
      if (session.quote && /刚才.*(?:几周|几天|原句)|再读一遍|更正后.*几周/.test(text)) return readOrder(session, session.quote);
    }
    const quoted = text.match(/^(?:我的|这句)?(?:医嘱(?:原文|原句)?|原文|原句)(?:写的?是|上写着|里写着|写着|是)?\s*[：:“「]+\s*([\s\S]+?)\s*[”」]?[。]?$/);
    if (quoted) return readOrder(session, quoted[1].trim());
    if (/^(?:我|患者|病人)(?:现在|突然|有点).{0,5}(?:头晕|恶心|疼|痛|难受)/.test(text)) {
      session.symptom = text; session.stage = 'onset';
      return {text: '先说您当下的不适。大约是什么时候开始的？如果需要紧急帮助，可以马上求助。', options: [helpButton, choice('刚刚开始'), choice('开始时间不确定')]};
    }
    if (session.stage === 'order') return readOrder(session, text);
    if (/睡前.{0,12}(?:手机|屏幕)|晚.{0,4}看手机/.test(text)) {
      session.stage = 'knowledge';
      return {text: '作为一般的睡眠习惯，可以试着在睡前至少半小时关掉手机等电子设备，给入睡留一段安静的时间。经常睡不好，建议向医务人员说明睡眠情况。',
        source: {label: '美国疾控中心（CDC）· About Sleep', url: 'https://www.cdc.gov/sleep/about/index.html'},
        options: [choice('整理就医问题', topics.visit, 'visit'), choice('再问一个健康问题', topics.knowledge, 'knowledge')]};
    }
    if (/^(?:请|建议)?(?:择期(?:门诊)?复[查诊]|出院后(?:两|2)周(?:门诊)?复[查诊])[。！\s]*$/.test(text)) return readOrder(session, text);
    if (session.stage === 'nose-check') {
      if (/^(?:是的[，,]?)?符合(?:上述)?条件[。！]?$/.test(text)) return respond(session, text, 'nose-ok');
      if (/不符合|不确定|不知道|说不清/.test(text)) return respond(session, text, 'nose-unknown');
      return {text: '请逐项核对上面的适用条件。可以选择“符合上述条件”，或在信息不确定时联系医务人员。', options: [choice('符合上述条件', '符合上述条件', 'nose-ok'), choice('不符合或不确定', '不符合或不确定', 'nose-unknown'), helpButton]};
    }
    if (session.stage === 'nose-follow' && /仍|继续出血|没止住|还在流/.test(text)) {
      if (/足时|(?:15|十五)分钟/.test(text)) return respond(session, text, 'nose-persists');
      return {text: '请从第一次捏紧鼻翼时算起。连续按压 10 至 15 分钟后仍在出血，应及时到急诊。出血量大、呼吸困难或快要晕倒时立即求助。', source: noseSource, options: [choice('足时按压后仍在出血', '足时按压后仍在出血。', 'nose-persists'), helpButton]};
    }
    if (session.stage === 'symptom') {
      session.symptom = text;
      session.stage = 'onset';
      return {text: '这种不适大约是什么时候开始的？不确定也可以直接说明。', options: [choice('刚刚开始'), choice('开始时间不确定'), helpButton]};
    }
    if (session.stage === 'onset') return discomfortMemo(session, text);
    if (session.stage === 'visit') {
      session.stage = 'visit-done';
      session.suggestedMemo = '我这次就医想问：' + text + '\n请问我需要带哪些相关医嘱或检查资料？';
      return {text: '这件事已记入就医备忘。打开后可以补充、修改，再决定是否复制给医生。', options: [memoButton, choice('再看一句医嘱', topics.order, 'order')]};
    }
    if (/加药|减药|停药|换药|剂量|药量|吃几片|几粒|能.{0,3}停.{0,2}药/.test(text)) {
      return medicationReply(session, text);
    }
    if (/医嘱|复查|复诊|检查报告|出院单/.test(text)) return beginTopic(session, 'order');
    if (/就医|想问医生|看医生|看病/.test(text)) return beginTopic(session, 'visit');
    if (/健康知识|健康常识|科普/.test(text)) return beginTopic(session, 'knowledge');
    if (/不舒服|头晕|难受|疼|痛|恶心|不适/.test(text)) {
      session.symptom = text; session.stage = 'onset';
      return {text: '我记下了您描述的不适。大约什么时候开始的？如需紧急帮助，可以马上求助。', options: [choice('刚刚开始'), choice('开始时间不确定'), helpButton]};
    }
    session.suggestedMemo = '我想向医务人员确认：' + text;
    return {text: '这条问题目前没有匹配的演示资料。我可以保留您的原话，整理成给医生的问题，也可以陪您核对一条具体医嘱。', options: [memoButton, choice('看懂医嘱', topics.order, 'order'), helpButton]};
  }

  return {topics, welcome, newSession, respond, needsHelp};
})();

