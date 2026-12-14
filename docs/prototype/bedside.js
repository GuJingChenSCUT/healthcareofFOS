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
  const welcome = live.active ? {
    text:'您好，您想先聊什么？可以直接提问、贴一句医嘱，或告诉我想替家人了解的事。',
    options:model.welcome.options
  } : model.welcome;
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
  function composerPrompt() {
    return draft.value.trim() ? '回车发送，Shift + 回车换行。' : voice.prompt;
  }
  function stopReading() {
    reading = null;
    if (hasSpeechOutput) window.speechSynthesis.cancel();
  }
  function interruptTurn() {
    continuous = false;
    turnVersion++;
    modelRequest?.abort();
    modelRequest = null;
    abortCapture();
    stopReading();
  }
  function speak(reply) {
    if (!readAloud || !hasSpeechOutput || helpActive || memoDialog.open || resetDialog.open || sleepHistory.dialog.open || !reply) return;
    stopReading();
    const details = (reply.parts || []).map(([label, text]) => label + '。' + text);
    const utterance = new SpeechSynthesisUtterance([reply.text, ...details].join('。'));
    utterance.lang = 'zh-CN';
    const local = window.speechSynthesis.getVoices().find(v => v.localService && /^zh[-_]CN$/i.test(v.lang));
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
    toggle.setAttribute('aria-label', readAloud ? '关闭朗读' : '开启朗读');
  }

  const voice = window.createBedsideVoice({
    hint:setHint, changed:updatePrimary, level:byId('mic-level'),
    cancelled() { continuous = false; },
    submit(text) {
      if (!canCompose()) return;
      if (!readPreferenceChosen && hasSpeechOutput) { readAloud = true; updateReadToggle(); }
      send(text, 'say', true);
    }
  });
  byId('voice-mode').textContent = voice.label;
  if (voice.mode === 'unavailable') draft.placeholder = '在这里打字或粘贴医嘱…';
  function canContinue() {
    return live.active && !session.sleep && voice.mode === 'browser' && hasSpeechOutput &&
      (!readPreferenceChosen || readAloud);
  }
  function updatePrimary() {
    let label = canContinue() ? '开始连续说话' : voice.mode === 'file' ? '录音提问' : '开始说话', symbol = 'mic';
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
    byId('main-label').textContent = label;
    byId('main-icon').setAttribute('href', '#i-' + symbol);
    document.body.classList.toggle('listening', voice.phase === 'listening');
    const busy = Boolean(continuous || modelRequest || voice.phase || deviceVoice !== null);
    byId('mic-check').hidden = !voice.canCheck || busy;
    byId('voice-file').hidden = !voice.canPick || busy || Boolean(draft.value.trim());
    byId('voice-replace').hidden = busy || voice.mode === 'unavailable' || !draft.value.trim();
    byId('voice-cancel').hidden = continuous || voice.phase !== 'listening';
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
    if (!canCompose()) return;
    if (kind !== 'check' && !navigator.onLine && voice.mode === 'browser') {
      setHint('当前离线，浏览器识别可能不可用。求助卡仍可打开。'); return;
    }
    stopReading();
    continuous = !kind && canContinue();
    if (continuous && !readPreferenceChosen) { readAloud = true; updateReadToggle(); }
    voice.start(kind);
  }

  function addMessage(role, reply) {
    const row = element('div', 'message ' + role);
    if (role === 'assistant') {
      log.classList.toggle('reviewing-sleep', Boolean(reply.sleepReview));
      if (reply.sleepReview) row.classList.add('sleep-review');
      const avatar = element('span', 'avatar');
      avatar.setAttribute('aria-hidden','true'); avatar.append(icon('wave')); row.append(avatar);
    }
    const body = element('div','message-body');
    body.append(element('span','name',role === 'patient' ? '您' : '床边顾问'));
    const bubble = element('div','bubble');
    if (reply.lines) live.render(bubble, reply);
    else bubble.append(document.createTextNode(reply.text));
    if (reply.parts) {
      const parts = element('dl','answer-parts');
      for (const [key, value] of reply.parts) parts.append(element('dt','',key), element('dd','',value));
      bubble.append(parts);
    }
    if (reply.source) {
      const a = element('a','source-link','资料来源 · ' + reply.source.label);
      a.href = reply.source.url; a.target = '_blank'; a.rel = 'noopener';
      bubble.append(document.createElement('br'),a);
    }
    body.append(bubble);
    if (reply.options?.length) {
      const box = element('div','options');
      for (const option of reply.options) {
        const b = element('button','option',option.label); b.type = 'button';
        b.addEventListener('click', () => {
          if (option.action === 'memo') { openMemo(); return; }
          if (option.action === 'help') { openHelp(); return; }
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
  function clearChoices() { log.querySelectorAll('.options').forEach(node => node.remove()); }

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
    if (location.hash !== '#consult') history.replaceState(null,'','#consult');
    byId('consult-view').hidden = false; byId('workflow-view').hidden = true;
    byId('nav-consult').setAttribute('aria-current','page'); byId('nav-workflow').removeAttribute('aria-current');
  }
  function route() {
    if (['#architecture','#interaction','#runtime'].includes(location.hash)) {
      location.replace('./design-handbook.html' + location.hash); return;
    }
    if (location.hash !== '#workflow' || helpActive) { showConsult(); return; }
    interruptTurn();
    byId('consult-view').hidden = true; byId('workflow-view').hidden = false;
    byId('nav-consult').removeAttribute('aria-current'); byId('nav-workflow').setAttribute('aria-current','page');
    setHint(voice.prompt);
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
      const message = followUp ? '这条睡眠记录已保存。下次在同一浏览器打开时，点“本人继续回访”，可以接着聊这次睡眠。' : '这条睡眠记录已保存，您可以在本页打开查看。';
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
    if (model.needsHelp(text)) { urgentInput(text); return; }
    if (session.sleep && savingSleep === session.sleep) { setHint('正在保存，请稍候。'); return; }
    if (fromVoice && !navigator.onLine) { draft.value = text; updatePrimary(); }
    if (intent === 'say' && /^(?:请|帮我|我想|请帮我)?(?:打开备忘|查看就医备忘)[。！]?$/.test(text)) {
      draft.value = ''; updatePrimary(); openMemo(); return;
    }
    if (live.active && Object.hasOwn(model.topics, intent)) session.sleep = null;
    if (live.active && !session.sleep && !intent.startsWith('sleep-')) {
      if (!navigator.onLine) {
        setHint('当前离线，已保留草稿。需要帮助可直接点“立即求助”。');
        return;
      }
      sendLive(text, intent, fromVoice);
      return;
    }
    if (intent === 'say' && /^(?:请|帮我|我想|请帮我)?(?:整理给医生|整理就医备忘)[。！]?$/.test(text)) {
      draft.value = ''; updatePrimary(); openMemo(); return;
    }
    if (!navigator.onLine && !session.sleep && !intent.startsWith('sleep-') && !window.BedsideSleepConversation.mention(text)) {
      setHint('当前离线，已保留草稿。需要帮助可直接点“立即求助”。'); return;
    }
    interruptTurn(); showConsult();
    const reply = model.respond(session,text,intent);
    if (reply.urgent) { urgentInput(text); return; }
    if (reply.saveSleep) {
      if (fromVoice) {
        const reminder = '还未保存。请本人核对上方记录，再点选保存方式。';
        setHint(reminder); speak({text:reminder}); return;
      }
      confirmSleep(text, reply.followUp); return;
    }
    displayTurn(text, reply);
  }
  function displayTurn(text, reply) {
    document.body.classList.add('in-session');
    clearChoices(); addMessage('patient',{text});
    lastReply = reply;
    addMessage('assistant',reply);
    draft.value = reply.draft ?? '';
    updatePrimary(); updateMemoPreview();
    setHint(reply.draft !== undefined ? '请更正原句，再发送。' : voice.prompt);
    if (reply.draft !== undefined) draft.focus({preventScroll:true});
    focusTalk(); speak(reply);
  }
  function mainPress() {
    if (!canCompose()) return;
    if (draft.value.trim() && model.needsHelp(draft.value)) { urgentInput(draft.value.trim()); return; }
    if (continuous) {
      interruptTurn();
      setHint('已停止。您可以继续打字，或重新开启语音。');
      return;
    }
    if (modelRequest) {
      modelRequest.abort('cancel');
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
    return !helpActive && !memoDialog.open && !resetDialog.open && !sleepHistory.dialog.open && !byId('consult-view').hidden;
  }

  // Native hosts call the same controls as the tablet simulator. A final transcript is still a draft.
  const device = window.BedsideDevice = Object.freeze({
    pressButton(button) {
      if (button === 'help') { openHelp(); return true; }
      if (button !== 'talk' || !canCompose()) return false;
      mainPress(); return true;
    },
    beginVoice() {
      if (!canCompose()) return null;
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
    helpActive = true; interruptTurn();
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
    setHint('已返回咨询。' + voice.prompt);
    byId('main-action').focus({preventScroll:true});
  }

  function currentMemo() { return editedMemo ?? session.suggestedMemo; }
  function updateMemoPreview() {
    byId('memo-preview').textContent = currentMemo().trim() || '有想问医生的事，可以在这里整理成一段话。';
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
    interruptTurn(); resetDialog.close(); session = model.newSession();
    live.clear();
    lastReply = welcome; editedMemo = null; editedFrom = '';
    readAloud = false; readPreferenceChosen = false; updateReadToggle();
    draft.value = ''; memoText.value = ''; byId('memo-status').textContent = ''; byId('refresh-memo').hidden = true;
    document.body.classList.remove('in-session');
    log.replaceChildren(); addMessage('assistant',welcome);
    updateMemoPreview(); updatePrimary(); showConsult();
    setHint('本次咨询已清空，可以重新开始。'); window.scrollTo(0,0);
  }
  function networkChange() {
    if (!navigator.onLine) interruptTurn();
    setHint(navigator.onLine ? '网络已恢复，可以继续咨询。' : '当前离线，求助卡仍可打开。');
    updatePrimary();
  }

  const bars = byId('wave-bars');
  for (let i=0; i<69; i++) {
    const x = i/68;
    const envelope = Math.exp(-Math.pow((x-.27)/.13,2))*0.75 + Math.exp(-Math.pow((x-.7)/.18,2));
    const height = 9 + 82*envelope*(.23 + .77*Math.abs(Math.sin(x*24+.8)));
    const bar = element('i'); bar.style.setProperty('--bar',height + '%'); bar.style.setProperty('--delay',(-i/17) + 's');
    bars.append(bar);
  }
  document.querySelectorAll('[data-topic]').forEach(b => b.addEventListener('click', () => send(model.topics[b.dataset.topic], b.dataset.topic)));
  document.querySelectorAll('[data-action="help"]').forEach(b => b.addEventListener('click', openHelp));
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
    if (live.active && !modelRequest) setHint(composerPrompt());
    updatePrimary();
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
  byId('simulate-talk').addEventListener('click', () => device.pressButton('talk'));
  byId('simulate-help').addEventListener('click', () => device.pressButton('help'));
  byId('simulate-voice').addEventListener('click', () => {
    const token = device.beginVoice();
    if (token !== null) device.transcript(token, '我今天失眠了');
  });
  if (live.active) {
    byId('consult-mode').textContent = '实时模型';
    const description = byId('mode-description');
    const provider = window.BedsideHasPrimary ? '当前模型' : 'DeepSeek';
    description.textContent = provider + ' 会收到您的问题和最近 6 轮对话。语音识别后自动发送文字，请隐去姓名、证件号等信息。';
    byId('local-consult').hidden = true;
    byId('session-note').textContent = '模型回答仅供参考。结束后会清空本页对话和备忘。';
  }
  setHint(voice.prompt);
  addMessage('assistant',welcome); updateReadToggle(); updatePrimary(); route();
  sleepHistory.refresh();
  if (!navigator.onLine) networkChange();
})();

