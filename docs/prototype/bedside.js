(() => {
  'use strict';
  const model = window.BedsideConsultation;
  const byId = id => document.getElementById(id);
  const draft = byId('draft');
  const log = byId('chat-log');
  const helpDialog = byId('help-dialog');
  const memoDialog = byId('memo-dialog');
  const resetDialog = byId('reset-dialog');
  const memoText = byId('memo-text');
  const hasSpeechOutput = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
  const live = window.BedsideLiveChat;
  const actions = window.BedsideActions;
  const trial = window.BedsideTrial;
  let phraseRequest = null;
  const welcome = {text:'今天感觉怎么样？可以告诉我昨晚睡得好不好。'};
  const params = new URLSearchParams(location.search);
  const demo = document.documentElement.dataset.demo === '1' || params.get('demo') === '1';
  // Only the explicit legacy consultation link can request a free-form model exchange.
  const legacy = !demo && live.active && params.get('model') === 'live';
  document.body.classList.toggle('demo', demo);
  let modelRequest = null;
  let session = model.newSession();
  let lastReply = welcome;
  let editedMemo = null;
  let editedFrom = '';
  let captureId = 0;
  let deviceVoice = null;
  let turnVersion = 0;
  let savingSleep = null;
  let readAloud = false;
  let readPreferenceChosen = false;
  let reading = null;
  let continuous = false;
  let helpActive = false;
  let dialogReturnFocus = null;
  const sleepHistory = window.createSleepHistory(interruptTurn);

  function element(tag, className, content) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (content !== undefined) el.textContent = content;
    return el;
  }
  function icon(name) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'ico');
    svg.setAttribute('aria-hidden', 'true');
    const use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#i-' + name);
    svg.append(use);
    return svg;
  }
  function setHint(message) { byId('input-hint').textContent = message; }
  function onHome() {
    return !document.body.classList.contains('in-session');
  }
  function composerPrompt() {
    if (onHome()) return draft.value.trim() ? '' : '也可以点选下方例句';
    return draft.value.trim() ? '回车发送，Shift + 回车换行。' : voice.prompt;
  }
  function stopReading() {
    reading = null;
    if (hasSpeechOutput) window.speechSynthesis.cancel();
  }
  function interruptTurn() {
    continuous = false;
    turnVersion++;
    phraseRequest?.abort(); phraseRequest=null;
    modelRequest?.abort();
    modelRequest = null;
    abortCapture();
    stopReading();
  }
  function speak(reply) {
    if (!readAloud || !hasSpeechOutput || helpActive || memoDialog.open || resetDialog.open || sleepHistory.dialog.open || !reply) return;
    stopReading();
    const details = (reply.parts || []).map(([label, text]) => label + '。' + text);
    const spoken = reply.card ? [reply.card.title,reply.card.action] : [];
    const utterance = new SpeechSynthesisUtterance([reply.ai,reply.text,...spoken,...details].filter(Boolean).join('。'));
    utterance.lang = 'zh-CN';
    const local = window.speechSynthesis.getVoices().find(v => v.localService && /^zh[-_]CN$/i.test(v.lang));
    if(!local && hasSpeechOutput && !legacy){ readAloud=false; updateReadToggle();setHint('未找到本机中文朗读声音，已保留文字回答。');return; }
    if (local) utterance.voice = local;
    utterance.rate = 0.94;
    reading = utterance;
    utterance.onend = () => {
      if (reading !== utterance) return;
      reading = null;
      if (continuous && canCompose() && !document.hidden && !draft.value.trim()) startCapture();
    };
    utterance.onerror = () => {
      if (reading !== utterance) return;
      reading = null;
      continuous = false;
      readAloud = false; updateReadToggle(); updatePrimary();
      setHint('朗读未能启动。请检查设备中文语音和媒体权限，再点“开启朗读”。');
    };
    window.speechSynthesis.speak(utterance);
  }
  function updateReadToggle() {
    const toggle = byId('read-toggle');
    toggle.disabled = !hasSpeechOutput;
    toggle.setAttribute('aria-pressed', String(readAloud));
    toggle.querySelector('span').textContent = hasSpeechOutput ? (readAloud ? '关闭朗读' : '开启朗读') : '朗读不可用';
    toggle.setAttribute('aria-label', toggle.querySelector('span').textContent);
  }

  const makeVoice=()=>window.createBedsideVoice({
    recover:reason=>trial.recovery(reason,voice.canCheck,voice.canPick),
    hint:setHint, changed:updatePrimary, level:byId('mic-level'),
    cancelled() { continuous = false; },
    submit(text) {
      if (onHome() || !canCompose()) return;
      if (!readPreferenceChosen && hasSpeechOutput) { readAloud = true; updateReadToggle(); }
      send(text, 'say', true);
    }
  });
  let voice=makeVoice();
  byId('voice-mode').textContent = voice.label;
  trial.changed=()=>{
    interruptTurn();voice=makeVoice();updatePrimary();
    byId('voice-mode').textContent=voice.label;
    setHint(trial.online?'已开启在线试用，您可在上方随时关闭。':'已切回本机示例。');
  };
  byId('mic-retry').onclick=()=>startCapture('check');
  byId('mic-pick').onclick=()=>startCapture('file');
  if (voice.mode === 'unavailable') draft.placeholder = '在这里打字或粘贴医嘱…';
  function canContinue() {
    return legacy && !session.sleep && voice.mode === 'browser' && hasSpeechOutput &&
      (!readPreferenceChosen || readAloud);
  }
  function updatePrimary() {
    let label = demo ? '发送' : canContinue() ? '开始连续说话' : voice.mode === 'file' ? '录音提问' : '开始说话', symbol = 'mic';
    if (continuous) {
      label = '结束连续对话'; symbol = 'stop';
    } else if (deviceVoice !== null) {
      label = '取消设备收音'; symbol = 'stop';
    } else if (modelRequest) {
      label = '停止回答'; symbol = 'stop';
    } else if (voice.phase) {
      label = {opening:'取消开启', listening:'说完了', checking:'结束检查',
        picking:'取消选择', recognizing:'取消识别'}[voice.phase];
      symbol = 'stop';
    } else if (draft.value.trim()) {
      label = '发送提问'; symbol = 'send';
    } else if (voice.mode === 'unavailable') {
      label = '语音使用说明';
    }
    const home = onHome();
    const primary = byId('main-action');
    if (demo || (home && !modelRequest)) { label = '发送'; symbol = 'send'; }
    primary.disabled = home && !modelRequest && !draft.value.trim();
    primary.setAttribute('aria-describedby', home ? 'input-hint' : 'input-hint voice-mode');
    byId('voice-mode').hidden = home;
    if (home) byId('mic-rescue').hidden = true;
    byId('main-label').textContent = label;
    byId('main-icon').setAttribute('href', '#i-' + symbol);
    document.body.classList.toggle('listening', voice.phase === 'listening');
    const busy = Boolean(continuous || modelRequest || voice.phase || deviceVoice !== null);
    byId('mic-check').hidden = home || !voice.canCheck || busy;
    byId('voice-file').hidden = home || !voice.canPick || busy || Boolean(draft.value.trim());
    byId('voice-replace').hidden = home || busy || voice.mode === 'unavailable' || !draft.value.trim();
    byId('voice-cancel').hidden = home || continuous || voice.phase !== 'listening';
  }
  function abortCapture() {
    captureId++;
    if (deviceVoice !== null) {
      const token = deviceVoice; deviceVoice = null;
      window.dispatchEvent(new CustomEvent('bedside:voice-cancel', {detail:{token}}));
    }
    voice.cancel();
    updatePrimary();
  }
  function startCapture(kind) {
    if (onHome() || !canCompose()) return;
    if (kind !== 'check' && !navigator.onLine && voice.mode === 'browser') {
      setHint('当前离线，浏览器识别可能不可用。请用文字输入。'); return;
    }
    stopReading();
    continuous = !kind && canContinue();
    if (continuous && !readPreferenceChosen) { readAloud = true; updateReadToggle(); }
    byId('mic-rescue').hidden=true;
    const begin=()=>{if(!onHome() && canCompose())voice.start(kind)};
    if(kind==='check')begin();
    else trial.audioAccess(begin,voice.mode);
  }

  function addMessage(role, reply) {
    const row = element('div', 'message ' + role);
    if (role === 'assistant') {
      log.classList.toggle('reviewing-sleep', Boolean(reply.sleepReview));
      if (reply.sleepReview) row.classList.add('sleep-review');
      const avatar = element('span', 'avatar');
      avatar.setAttribute('aria-hidden','true'); avatar.append(icon('brand')); row.append(avatar);
    }
    const body = element('div','message-body');
    body.append(element('span','name',role === 'patient' ? '您' : '三引擎·就做这一件'));
    const bubble = element('div','bubble');
    if(reply.ai && !reply.summary)bubble.append(element('small','ai-tag',reply.ai));
    if (reply.completed) {
      const lion=element('span','spot lion');
      lion.setAttribute('aria-hidden','true'); bubble.append(lion);
    }
    if (reply.lines) live.render(bubble, reply);
    else bubble.append(document.createTextNode(reply.text));
    if (reply.card) {
      const card=reply.card;
      row.classList.add('action-row');
      const panel=element('div','one-card '+card.engine);
      const meta=element('div','card-meta',actions.labels[card.engine]+' · 约 '+card.seconds+' 秒');
      if (['WATER_CUE','SIT_LONG'].includes(card.code)) {
        const art=element('span','spot ' + (card.code==='WATER_CUE' ? 'water' : 'sit'));
        art.setAttribute('aria-hidden','true'); panel.append(art);
      }
      panel.append(meta,element('h3','',card.title),element('p','',card.action));
      bubble.append(panel);
    }
    if (reply.parts) {
      const parts = element('dl','answer-parts');
      for (const [key, value] of reply.parts) parts.append(element('dt','',key), element('dd','',value));
      bubble.append(parts);
    }
    if(reply.summary){
      const detail=element('details','ai-summary');
      detail.append(element('summary','',reply.ai+' · 展开就医表述'),element('p','',reply.summary));
      bubble.append(detail);
    }
    if (reply.source) {
      const a = element('a','source-link',reply.source.label + ' ↗');
      a.href = reply.source.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
      if (reply.card) bubble.append(a);
      else bubble.append(document.createElement('br'),a);
    }
    body.append(bubble);
    const options = reply.options?.filter(option => option.action !== 'help');
    if (options?.length) {
      const box = element('div','options');
      for (const option of options) {
        const b = element('button','option',option.label); b.type = 'button'; b.dataset.choice=option.action||'say';
        b.addEventListener('click', () => {
          if (!b.isConnected || helpActive) return;
          if (option.action?.startsWith('activity-')) {
            if (reply !== lastReply) return;
            interruptTurn();
            const done=option.action==='activity-done', stop=option.action==='activity-stop';
            const result=stop ? model.respond(session,'我现在不舒服','symptom') :
              {completed:done,text:done ? actions.finish(reply.card) : '这次先跳过，没有记为完成。'};
            displayTurn(option.label,result);return;
          }
          if (option.action === 'memo') { openMemo(); return; }
          if (option.action === 'generate-memo') {
            send('请根据刚才的对话，帮我整理一段可以直接问医生的话。', 'generate-memo');
            return;
          }
          if (option.action === 'correct-order') {
            interruptTurn();
            draft.value = '更正，原文是“' + option.value + '”';
            updatePrimary();
            draft.focus();
            draft.setSelectionRange(7, draft.value.length - 1);
            setHint('核对或修改原句后发送。');
            return;
          }
          if (option.action === 'record-sleep') { startSleepRecord(option.value); return; }
          send(option.value,option.action);
        });
        box.append(b);
      }
      body.append(box);
    }
    row.append(body); log.append(row);
    // Start each answer at its first line. The user can scroll to longer content.
    log.scrollTop = row.offsetTop - log.offsetTop - 10;
  }
  function clearChoices() { log.querySelectorAll('.options').forEach(node => node.remove());
    log.querySelectorAll('.one-card').forEach(node=>{ const row=node.closest('.message'); node.remove(); if(!row.querySelector('.bubble').textContent.trim())row.remove(); }); }

  async function sendLive(text, intent, fromVoice) {
    if (!fromVoice || !continuous) interruptTurn();
    showConsult();
    const controller = new AbortController();
    modelRequest = controller;
    document.body.classList.add('in-session');
    clearChoices();
    addMessage('patient', {text});
    const pending = element('div', 'consult-pending', '正在整理回答、核对依据…');
    pending.setAttribute('aria-busy', 'true');
    log.append(pending);
    log.scrollTop = log.scrollHeight;
    draft.value = '';
    updatePrimary();
    focusTalk();
    setHint('正在回答，您可以随时停止。');
    const timer = setTimeout(() => controller.abort('timeout'), 125000);
    const isCurrent = () => modelRequest === controller && !controller.signal.aborted && !helpActive;
    controller.signal.addEventListener('abort', () => {
      continuous = false;
      const timedOut = controller.signal.reason === 'timeout';
      pending.removeAttribute('aria-busy');
      pending.textContent = timedOut ? '等待回答超时，请重试。' : '已停止本次回答。';
      if (timedOut || controller.signal.reason === 'cancel' || !navigator.onLine) {
        if (!draft.value.trim()) draft.value = text;
        setHint(pending.textContent);
      }
    }, {once:true});
    try {
      const reply = await live.ask(text, controller.signal);
      if (!isCurrent()) return;
      if (!reply.urgent) live.prepare(reply, text, intent);
      modelRequest = null;
      pending.remove();
      if (reply.urgent) { openHelp(); return; }
      live.remember(text, reply.text, reply.correction);
      lastReply = reply;
      if (reply.correction !== undefined || !reply.memo) session.suggestedMemo = live.memo();
      else session.suggestedMemo = reply.memo;
      addMessage('assistant', reply);
      updateMemoPreview();
      updatePrimary();
      if (intent === 'generate-memo' && reply.memo) { openMemo(); return; }
      setHint(composerPrompt());
      focusTalk();
      speak(reply);
    } catch (error) {
      if (!isCurrent()) return;
      continuous = false;
      modelRequest = null;
      pending.removeAttribute('aria-busy');
      pending.textContent = error instanceof TypeError ? '未能连接咨询服务。' : error.message;
      if (!draft.value.trim()) draft.value = text;
      setHint('问题已保留，可以重试。');
      log.scrollTop = log.scrollHeight;
    } finally {
      clearTimeout(timer);
      if (modelRequest === controller) modelRequest = null;
      updatePrimary();
    }
  }

  function startSleepRecord(text) {
    interruptTurn();
    const reply = model.respond(session, text);
    displayTurn('我想记录这次睡眠。', reply);
  }
  function showConsult() {
    if (location.hash !== '#consult') { try { history.replaceState(null,'','#consult'); } catch { /* Local preview. */ } }
    byId('consult-view').hidden = false; byId('workflow-view').hidden = true;
    byId('nav-consult').setAttribute('aria-current','page'); byId('nav-workflow').removeAttribute('aria-current');
  }
  function route() {
    if (location.protocol !== 'file:' && ['#architecture','#interaction','#runtime'].includes(location.hash)) {
      location.replace('./design-handbook.html' + location.hash); return;
    }
    if (location.hash !== '#workflow' || helpActive) { showConsult(); return; }
    interruptTurn();
    byId('consult-view').hidden = true; byId('workflow-view').hidden = false;
    byId('nav-consult').removeAttribute('aria-current'); byId('nav-workflow').setAttribute('aria-current','page');
    setHint(composerPrompt());
  }
  function focusTalk() {
    const panel = document.querySelector('.talk-panel');
    if (panel.getBoundingClientRect().top < 40 || panel.getBoundingClientRect().top > innerHeight - 100) {
      panel.scrollIntoView({block:'start'});
    }
  }
  async function confirmSleep(text, followUp) {
    const pending = session.sleep, version = turnVersion;
    savingSleep = pending;
    setHint('正在保存本人确认的记录…');
    try {
      pending.recordId ??= window.BedsideSleepStore.newId();
      const {note, frequency, daytime, action} = pending;
      await window.BedsideSleepStore.confirm(pending.recordId, {note, frequency, daytime, action, follow_up:followUp});
      sleepHistory.refresh();
      if (version !== turnVersion || session.sleep !== pending || helpActive) return;
      const actionDone = action && action!=='wake_time';
      const message = (actionDone ? '已记下这次睡眠，今天的标记完成了。' : '已保存睡眠记录。') +
        (followUp ? '下次打开时，点“本人继续回访”。' : '');
      displayTurn(text, window.BedsideSleepConversation.finish(session, message));
    } catch (error) {
      if (version === turnVersion && session.sleep === pending) {
        setHint('未收到保存确认，草稿仍在。可重新点确认，或打开记录核对。');
        sleepHistory.refresh();
      }
    } finally { if (savingSleep === pending) savingSleep = null; }
  }
  function send(input, intent = 'say', fromVoice = false) {
    const text = String(input || '').trim().slice(0,1600);
    if (!text || helpActive) return;
    setTools(false);
    if (model.needsHelp(text)) { urgentInput(text); return; }
    if (session.sleep && savingSleep === session.sleep) { setHint('正在保存，请稍候。'); return; }
    if (fromVoice && !navigator.onLine) { draft.value = text; updatePrimary(); }
    if (intent === 'say' && /^(?:请|帮我|我想|请帮我)?(?:打开备忘|查看就医备忘)[。！]?$/.test(text)) {
      draft.value = ''; updatePrimary(); openMemo(); return;
    }
    if (intent==='say' && /^(?:请|帮我|我想|请帮我)?(?:整理给医生|整理就医备忘)[。！]?$/.test(text)) {
      draft.value = ''; updatePrimary(); openMemo(); return;
    }
    const sleep = intent==='say' && window.BedsideSleepConversation.mention(text);
    const caution = window.BedsideGuard.caution(text);
    if (caution?.kind==='fluid') session.fluid=caution;
    if (caution?.kind==='activity') session.restricted=caution;
    const prior = (session.fluid && /喝水|补水|饮水|水杯/.test(text) && session.fluid) ||
        (session.restricted && /坐|运动|锻炼|散步|活动|踏步/.test(text) && session.restricted);
    if (!caution && prior && intent==='say') {
      interruptTurn();session.sleep=null;displayTurn(text,{...prior,pause:true});return;
    }
    const clinical = /医嘱|出院单|复查|复诊|看医生|健康知识|科普|鼻血|鼻出血|不舒服|说不清哪里|呼叫|120|急救|就医|更正原句|原文|头晕|头疼|头痛|呕吐|用药|处方|吃什么药|诊断|怎么治疗/.test(text);
    if (!session.sleep && !caution && intent==='say' && (sleep?.kind==='self' ||
          ((!sleep || sleep.kind==='unsure') && !clinical && ['start','symptom-done','visit-done'].includes(session.stage)))) {
      requestCard(text, Boolean(sleep));
      return;
    }
    if (legacy && !session.sleep && !caution && !sleep && !intent.startsWith('sleep-') &&
          (intent==='knowledge' || intent==='generate-memo' || session.stage==='knowledge')) {
      sendLive(text,intent,fromVoice);return;
    }
    interruptTurn(); showConsult();
    const reply = model.respond(session,text,intent);
    if (reply.urgent) { urgentInput(text); return; }
    if (reply.saveSleep) {
      if (fromVoice) {
        const reminder = '还未保存。请本人核对上方记录，再点选保存方式。';
        speak({text:reminder}); setHint(reminder); return;
      }
      confirmSleep(text, reply.followUp); return;
    }
    displayTurn(text, reply);
  }
  async function requestCard(text,isSleep) {
    interruptTurn();showConsult();clearChoices();
    const job=modelRequest=new AbortController();
    const version=turnVersion;
    updatePrimary();setHint('正在核对规则…');
    try {
      const result=await actions.decide(text,job.signal);
      if(job.signal.aborted || modelRequest!==job || version!==turnVersion || helpActive)return;
      modelRequest=null;
      if(result.status==='urgent'){urgentInput(text);return;}
      const decline = result.status==='listen' && (!isSleep || new RegExp(window.BedsideActivityList.deny).test(text));
      const dreamOnly = result.status==='card' && result.engine==='rec' && /做梦|多梦|梦多/.test(text) &&
        !/失眠|睡不着|医嘱|复查/.test(text) && !session.orderReply;
      if(result.status==='pause' || decline || dreamOnly){
        displayTurn(text,actions.reply(result));return;
      }
      if(isSleep || result.status==='sleep'){
        session.sleepRule=result.status==='sleep'?result.rule_id:null;
        displayTurn(text,model.respond(session,text,'say'));
      } else displayTurn(text,actions.reply(result));
    } catch {
      if(modelRequest!==job || job.signal.aborted)return;
      modelRequest=null;draft.value=text;updatePrimary();setHint('未能核对，原话已保留。');
    }
  }
  function displayTurn(text, reply) {
    byId('mic-rescue').hidden=true;
    const scene=trial.sceneFor(reply,session);
    if(!scene){paintTurn(text,reply);return;}
    if(!trial.expression){paintTurn(text,trial.sample(reply,scene));return;}
    const id=turnVersion, job=phraseRequest=new AbortController();
    const style=text.length<12?'brief':'warm';
    const timer=setTimeout(()=>job.abort(),6500);
    clearChoices();setHint('正在整理措辞…');
    modelRequest=job;updatePrimary();
    trial.phrase(scene,style,job.signal).then(line=>{
      if(id!==turnVersion || helpActive || phraseRequest!==job || modelRequest!==job)return;
      modelRequest=null;phraseRequest=null;
      paintTurn(text,line && !job.signal.aborted ? trial.present(reply,scene,line,'AI 辅助表达') : trial.sample(reply,scene));
    }).finally(()=>clearTimeout(timer));
  }
  function paintTurn(text, reply) {
    document.body.classList.add('in-session');
    clearChoices(); addMessage('patient',{text});
    lastReply = reply;
    addMessage('assistant',reply);
    draft.placeholder='接着说…';draft.value = reply.draft ?? '';
    updatePrimary(); updateMemoPreview();
    setHint(reply.draft !== undefined ? '请更正原句，再发送。' : voice.prompt);
    if (reply.draft !== undefined) draft.focus({preventScroll:true});
    focusTalk(); speak(reply);
  }
  function mainPress() {
    if (!canCompose()) return;
    if((demo || onHome()) && !draft.value.trim() && !modelRequest){draft.focus();return;}
    if (draft.value.trim() && model.needsHelp(draft.value)) { urgentInput(draft.value.trim()); return; }
    if (continuous) {
      interruptTurn();
      setHint('已停止。您可以继续打字，或重新开启语音。');
      return;
    }
    if (modelRequest) {
      modelRequest.abort('cancel');
      // Keep the approved next question available when only the AI wording was cancelled.
      if (modelRequest === phraseRequest) return;
      modelRequest = null;
      updatePrimary();
      return;
    }
    if (deviceVoice !== null) { abortCapture(); setHint('设备收音已取消。可核对已有文字再发送。'); return; }
    if (voice.phase) { voice.finish(); return; }
    if (draft.value.trim()) { send(draft.value); return; }
    startCapture();
  }
  function canCompose() {
    return !helpActive && !byId('scene-dialog').open && !trial.modal && !memoDialog.open && !resetDialog.open && !sleepHistory.dialog.open && !byId('week-dialog').open && !byId('consult-view').hidden;
  }

  // Native hosts call the same controls as the tablet simulator. A final transcript is still a draft.
  const device = window.BedsideDevice = Object.freeze({
    pressButton(button) {
      if (button === 'help') { openHelp(); return true; }
      if (button !== 'talk' || !canCompose()) return false;
      mainPress(); return true;
    },
    beginVoice() {
      if (onHome() || !canCompose()) return null;
      interruptTurn(); deviceVoice = captureId;
      updatePrimary(); setHint('正在接收设备语音…');
      return deviceVoice;
    },
    transcript(token, text, final = true) {
      if (deviceVoice === null || token !== deviceVoice || typeof text !== 'string' || !canCompose()) return false;
      draft.value = text.trim().slice(0, 1600);
      if (final) {
        deviceVoice = null;
        if (model.needsHelp(draft.value)) { urgentInput(draft.value); return true; }
        setHint(draft.value ? '请核对设备识别的文字，再按问询键发送。' : '没有听清，可重新说话或打字。');
      }
      updatePrimary(); return true;
    },
    cancelVoice(token) {
      if (deviceVoice === null || token !== deviceVoice) return false;
      abortCapture(); setHint('设备收音已取消。'); return true;
    }
  });
  function urgentInput(text) {
    if (helpActive) return;
    document.body.classList.add('in-session');
    draft.value = '';
    addMessage('patient',{text});
    openHelp();
  }
  function openHelp() {
    if (helpActive) return;
    helpActive = true; trial.close();interruptTurn();clearChoices();
    session.sleep=null;session.sleepRule=null;lastReply=null;
    if (byId('scene-dialog').open) byId('scene-dialog').close();
    if(byId('week-dialog').open)byId('week-dialog').close();
    if (memoDialog.open) memoDialog.close();
    if (resetDialog.open) resetDialog.close();
    if (sleepHistory.dialog.open) sleepHistory.dialog.close();
    helpDialog.showModal();
    helpDialog.scrollTop = 0;
    byId('help-title').focus({preventScroll:true});
  }
  function resume() {
    if (!helpActive) return;
    helpDialog.close(); helpActive = false; showConsult();
    setHint('已返回咨询。' + composerPrompt());
    draft.focus({preventScroll:true});
  }

  function currentMemo() { return editedMemo ?? session.suggestedMemo; }
  function updateMemoPreview() {
    byId('memo-open').classList.toggle('has-memo',Boolean(currentMemo().trim()));
  }
  function openMemo() {
    interruptTurn(); dialogReturnFocus = document.activeElement;
    memoText.value = currentMemo();
    const needsRefresh = editedMemo !== null && editedFrom !== session.suggestedMemo;
    byId('refresh-memo').hidden = !needsRefresh;
    byId('memo-status').textContent = needsRefresh ? '对话已有新内容，下面保留了您编辑的备忘。' : '';
    byId('copy-memo').disabled = !memoText.value.trim();
    memoDialog.showModal();
  }
  async function copyMemo() {
    const text = memoText.value.trim();
    if (!text) return;
    let copied = false;
    try { await navigator.clipboard.writeText(text); copied = true; }
    catch {
      memoText.focus(); memoText.select();
      try { copied = document.execCommand('copy'); } catch { /* Leave the text selected. */ }
    }
    if (memoDialog.open) byId('memo-status').textContent = copied ? '已复制。您可以自行粘贴给原诊疗团队。' : '请长按或使用复制快捷键复制选中的文字。';
  }
  function resetSession() {
    interruptTurn(); trial.close();trial.reset();resetDialog.close(); session = model.newSession();
    live.clear();
    lastReply = welcome; editedMemo = null; editedFrom = '';
    readAloud = false; readPreferenceChosen = false; updateReadToggle();
    draft.value = ''; memoText.value = ''; byId('memo-status').textContent = ''; byId('refresh-memo').hidden = true;
    document.body.classList.remove('in-session');
    log.replaceChildren(); setTools(false); draft.placeholder='输入问题或医嘱（仅限虚构示例）';
    updateMemoPreview(); updatePrimary(); showConsult();
    setHint('本次咨询已清空，可以重新开始。'); window.scrollTo(0,0);
  }
  function networkChange() {
    if (!navigator.onLine) interruptTurn();
    setHint(navigator.onLine ? '网络已恢复，可以继续咨询。' : '当前离线，可继续使用本机示例。');
    updatePrimary();
  }

  // Personalisation is independent of clinical routing and emergency numbers.
  const sceneDialog = byId('scene-dialog');
  const sceneChoices = [...sceneDialog.querySelectorAll('[data-scene]')];
  const fontToggle = byId('font-toggle');
  function preference(key, value) {
    try {
      if (value === undefined) return localStorage.getItem('bedside.' + key);
      localStorage.setItem('bedside.' + key, value);
    } catch { /* Browser storage is optional. */ }
  }
  function setScene(id) {
    const picked = sceneChoices.find(b => b.dataset.scene === id) || sceneChoices[0];
    for (const choice of sceneChoices) choice.setAttribute('aria-pressed', String(choice === picked));
    document.documentElement.dataset.scene = picked.dataset.scene;
    byId('scenery').querySelector('span').textContent = picked.textContent;
    byId('scenery').setAttribute('aria-label','切换风景，' + picked.textContent);
  }
  function setLarge(on) {
    document.documentElement.classList.toggle('large',on);
    fontToggle.setAttribute('aria-pressed',String(on));
  }
  function setTools(open) {
    byId('tools').setAttribute('aria-expanded',String(open));
    byId('tool-list').hidden = !open;
  }
  byId('tools').onclick = () => setTools(byId('tool-list').hidden);
  setScene(preference('art'));
  setLarge(preference('large') === 'true');
  fontToggle.onclick = () => {
    const on = fontToggle.getAttribute('aria-pressed') !== 'true';
    setLarge(on); preference('large',String(on));
  };
  byId('scenery').onclick = () => { interruptTurn(); sceneDialog.showModal(); };
  byId('scene-close').onclick = () => sceneDialog.close();
  for (const choice of sceneChoices) choice.onclick = () => {
    setScene(choice.dataset.scene);
    preference('art',choice.dataset.scene);
    sceneDialog.close();
  };
  const examples={sleep:'我昨晚没睡好',water:'我忙起来总忘了喝水',sit:'我今天坐得太久了'};
  document.querySelectorAll('[data-topic]').forEach(b=>b.addEventListener('click',()=>{
    const topic=b.dataset.topic;
    if(examples[topic])send(examples[topic]);
    else send(model.topics[topic],topic);
  }));
  byId('week-open').onclick=()=>{interruptTurn();actions.week();};
  document.querySelectorAll('[data-action="memo"]').forEach(b => b.addEventListener('click', openMemo));
  document.querySelector('[data-action="reset"]').addEventListener('click', () => {
    interruptTurn(); dialogReturnFocus=document.activeElement; resetDialog.showModal();
  });
  document.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', () => {
    byId(b.dataset.close + '-dialog').close();
    if (dialogReturnFocus?.isConnected) dialogReturnFocus.focus({preventScroll:true});
  }));
  byId('confirm-reset').addEventListener('click',resetSession);
  byId('resume').addEventListener('click',resume);
  helpDialog.addEventListener('cancel',event => event.preventDefault());
  byId('try-order').addEventListener('click', () => {showConsult(); send(model.topics.order,'order');});
  memoText.addEventListener('input', () => {
    if (editedMemo === null) editedFrom = session.suggestedMemo;
    editedMemo = memoText.value; byId('copy-memo').disabled = !editedMemo.trim(); updateMemoPreview();
  });
  byId('refresh-memo').addEventListener('click', () => {
    editedMemo = null; editedFrom = ''; memoText.value = session.suggestedMemo;
    byId('refresh-memo').hidden = true; byId('copy-memo').disabled = !memoText.value.trim();
    byId('memo-status').textContent = '已使用本轮内容，可以继续编辑。'; updateMemoPreview();
  });
  byId('copy-memo').addEventListener('click',copyMemo);
  byId('read-toggle').addEventListener('click', () => {
    readPreferenceChosen = true; readAloud = !readAloud; updateReadToggle();
    if (continuous) { interruptTurn(); setHint('已结束连续对话。'); }
    else if (readAloud) { abortCapture(); speak(lastReply); } else stopReading();
    updatePrimary();
  });
  byId('composer').addEventListener('submit',event => {event.preventDefault(); mainPress();});
  draft.addEventListener('input', () => {
    if (continuous) interruptTurn();
    else if (voice.phase || deviceVoice !== null) abortCapture();
    if (modelRequest) interruptTurn();
    setHint(composerPrompt()); updatePrimary();
  });
  draft.addEventListener('keydown',event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229 && draft.value.trim()) {
      event.preventDefault(); send(draft.value);
    }
  });
  byId('mic-check').addEventListener('click', () => startCapture('check'));
  byId('voice-file').addEventListener('click', () => startCapture('file'));
  byId('voice-replace').addEventListener('click', () => startCapture());
  byId('voice-cancel').addEventListener('click', () => voice.cancel());
  document.addEventListener('visibilitychange', () => {
    // Mobile system recorders can temporarily hide the page while picking a file.
    if (document.hidden && voice.phase !== 'picking' && (continuous || voice.phase || modelRequest)) {
      interruptTurn();
      setHint('咨询已暂停。回到此页后可继续提问。');
    }
  });
  window.addEventListener('online',networkChange);
  window.addEventListener('online',sleepHistory.refresh);
  window.addEventListener('offline',networkChange);
  window.addEventListener('pagehide', interruptTurn);
  window.addEventListener('hashchange',route);
  window.addEventListener('pageshow', event => { if (event.persisted) sleepHistory.refresh(); });
  byId('simulate-talk').addEventListener('click', () => {showConsult();device.pressButton('talk');});
  byId('simulate-voice').addEventListener('click', () => {
    showConsult();
    if (onHome()) {
      draft.value = '我昨晚没睡好';
      draft.dispatchEvent(new Event('input'));
      draft.focus();
      return;
    }
    const token = device.beginVoice();
    if (token !== null) device.transcript(token, '我昨晚没睡好');
  });
  if (legacy) {
    byId('consult-mode').textContent = '实时模型';
    const description = byId('mode-description');
    const provider = window.BedsideHasPrimary ? '当前模型' : 'DeepSeek';
    description.textContent = provider + ' 会收到您的问题和最近 6 轮对话。语音识别后自动发送文字，请隐去姓名、证件号等信息。';
    description.hidden=false;
    byId('session-note').textContent = '模型回答仅供参考。结束后会清空本页对话和备忘。';
  }
  setHint(composerPrompt());
  if(!legacy)byId('consult-mode').textContent='三引擎·就做这一件';
  if(document.documentElement.dataset.demo==='1'){
    byId('session-note').textContent='公开示例 · 仅保存在此浏览器，不做诊断。';
  }
  byId('voice-mode').textContent += window.BedsideRuleCount ? ' · 本机 '+window.BedsideRuleCount+' 条规则' : ' · 公开示例';
  updateReadToggle(); updatePrimary(); route();
  sleepHistory.refresh();
  if (!navigator.onLine) networkChange();
  if(params.get('start')==='sleep') send(examples.sleep);
})();

