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
  let continuous = false;
  let voiceEpoch = 0;
  let modelRequest = null;
  let session = model.newSession();
  let lastReply = model.welcome;
  let editedMemo = null;
  let editedFrom = '';
  let recording = null;
  let captureId = 0;
  let readAloud = false;
  let readPreferenceChosen = false;
  let textMode = false;
  let helpActive = false;
  let dialogReturnFocus = null;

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
  function stopReading() { if (hasSpeechOutput) window.speechSynthesis.cancel(); }
  function interruptTurn() {
    continuous = false;
    voiceEpoch++;
    modelRequest?.abort();
    modelRequest = null;
    abortCapture();
    stopReading();
  }
  function speak(reply, after) {
    if (!readAloud || !hasSpeechOutput || helpActive || memoDialog.open || resetDialog.open || !reply) {
      after?.();
      return;
    }
    stopReading();
    const details = (reply.parts || []).map(([label, text]) => label + '。' + text);
    const utterance = new SpeechSynthesisUtterance([reply.text, ...details].join('。'));
    utterance.lang = 'zh-CN';
    utterance.rate = 0.94;
    if (after) {
      const epoch = voiceEpoch;
      utterance.onend = () => { if (epoch === voiceEpoch && continuous) after(); };
      utterance.onerror = () => {
        if (epoch === voiceEpoch && continuous) typingFallback('朗读已中断。答复保留在对话中，您可以打字或重试语音。');
      };
    }
    window.speechSynthesis.speak(utterance);
  }
  function updateReadToggle() {
    const toggle = byId('read-toggle');
    toggle.disabled = !hasSpeechOutput;
    toggle.setAttribute('aria-pressed', String(readAloud));
    toggle.querySelector('span').textContent = hasSpeechOutput ? (readAloud ? '关闭朗读' : '开启朗读') : '朗读不可用';
    toggle.setAttribute('aria-label', readAloud ? '关闭朗读' : '开启朗读');
  }

  function updatePrimary() {
    let label = live.active ? '开始连续说话' : '开始说话', symbol = 'mic';
    if (continuous) {
      label = '结束连续对话'; symbol = 'stop';
    } else if (modelRequest) {
      label = '取消本次提问'; symbol = 'stop';
    } else if (recording) {
      label = {opening:'取消开启', listening:'结束说话', stopping:'结束收音'}[recording.phase];
      symbol = 'stop';
    } else if (draft.value.trim()) {
      label = '发送提问'; symbol = 'send';
    } else if (textMode) {
      label = '输入问题'; symbol = 'chat';
    }
    byId('main-label').textContent = label;
    byId('main-icon').setAttribute('href', '#i-' + symbol);
    document.body.classList.toggle('listening', Boolean(recording && recording.phase === 'listening'));
    byId('retry-mic').hidden = !textMode || !speechInputClass() || !window.isSecureContext || !navigator.onLine;
  }
  function speechInputClass() { return window.SpeechRecognition || window.webkitSpeechRecognition; }
  function abortCapture() {
    captureId++;
    const active = recording;
    recording = null;
    if (active) {
      clearTimeout(active.deadline);
      try { active.instance.abort(); } catch { /* Some engines end before abort. */ }
    }
    updatePrimary();
  }
  function typingFallback(message) {
    interruptTurn(); textMode = true;
    updatePrimary(); setHint(message);
    draft.focus({preventScroll:true});
  }
  function startCapture() {
    const Recognition = speechInputClass();
    if (!navigator.onLine) { interruptTurn(); setHint('当前离线。已加载的求助卡仍可打开。'); return; }
    if (!Recognition || !window.isSecureContext) {
      typingFallback('此浏览器无法使用语音。请打字或点选示例。');
      return;
    }
    stopReading();
    const id = ++captureId;
    const stillCurrent = () => id === captureId && recording !== null && !helpActive;
    try {
      const instance = new Recognition();
      instance.lang = 'zh-CN';
      instance.interimResults = true;
      instance.continuous = false;
      recording = {instance, phase:'opening', deadline:null, confirmed:''};
      updatePrimary();
      setHint('正在请求麦克风，可点按钮取消。');
      recording.deadline = setTimeout(() => {
        if (stillCurrent()) typingFallback('麦克风未能开启。可打字、选示例或重试语音。');
      }, 15000);
      instance.onstart = () => {
        if (!stillCurrent()) return;
        clearTimeout(recording.deadline);
        recording.phase = 'listening'; updatePrimary();
        setHint(continuous ? '正在听。说完稍停即可发送，点主按钮随时结束。' : '正在听，请说话。说完可再点同一按钮。');
      };
      instance.onresult = event => {
        if (!stillCurrent()) return;
        const results = Array.from(event.results);
        const text = results.map(result => result[0].transcript).join('').trim().slice(0,1600);
        draft.value = text;
        const confirmed = results.filter(result => result.isFinal).map(result => result[0].transcript).join('');
        recording.confirmed = confirmed.trim().slice(0,1600);
        if (confirmed && model.needsHelp(confirmed)) { urgentInput(confirmed); return; }
        updatePrimary();
      };
      instance.onend = () => {
        if (!stillCurrent()) return;
        clearTimeout(recording.deadline);
        const confirmed = recording.confirmed;
        recording = null;
        if (continuous) {
          if (confirmed) {
            send(confirmed, 'say', true);
          } else {
            typingFallback('没有听清完整的问题。可核对输入框后发送，或重试语音。');
          }
          return;
        }
        if (draft.value.trim()) {
          if (!readPreferenceChosen && hasSpeechOutput) { readAloud = true; updateReadToggle(); }
          setHint('请核对听到的文字。可修改，再点“发送提问”。');
        } else {
          textMode = true; setHint('没有听清。可打字、点选示例或重试语音。');
        }
        updatePrimary();
      };
      instance.onerror = event => {
        if (!stillCurrent()) return;
        const message = {
          'not-allowed':'麦克风权限未开启。',
          'service-not-allowed':'浏览器的识别服务不可用。',
          'audio-capture':'没有找到可用的麦克风。',
          'no-speech':'没有听清语音。',
          'network':'语音识别服务未连接。'
        }[event.error] || '本次语音识别已中断。';
        typingFallback(message + '可打字、点选示例或重试语音。');
      };
      instance.start();
    } catch { typingFallback('语音未能启动。请打字或选择一个示例。'); }
  }
  function finishCapture() {
    if (recording.phase !== 'listening') {
      abortCapture();
      setHint(draft.value.trim() ? '可核对已有文字，再发送。' : '已取消，可重新说话或打字。');
      return;
    }
    recording.phase = 'stopping'; updatePrimary(); setHint('正在整理听到的文字…');
    const id = captureId;
    recording.deadline = setTimeout(() => {
      if (id === captureId && recording) typingFallback('收音已停止。请核对已有文字，或直接输入。');
    }, 2500);
    try { recording.instance.stop(); } catch { abortCapture(); setHint('请核对文字后发送。'); }
  }

  function addMessage(role, reply) {
    const row = element('div', 'message ' + role);
    if (role === 'assistant') {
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

  async function sendLive(text, fromVoice) {
    if (!fromVoice) interruptTurn();
    else if (!continuous) return;
    showConsult();
    const epoch = voiceEpoch;
    const controller = new AbortController();
    modelRequest = controller;
    document.body.classList.add('in-session');
    clearChoices();
    addMessage('patient', {text});
    const pending = element('div','consult-access','正在查找依据并核对答复…');
    log.append(pending); log.scrollTop = log.scrollHeight;
    draft.value = ''; updatePrimary();
    const current = () => !controller.signal.aborted && modelRequest === controller && !helpActive;
    const timer = setTimeout(() => controller.abort('timeout'), 125000);
    controller.signal.addEventListener('abort', () => {
      if (controller.signal.reason === 'timeout') {
        pending.textContent = '本次咨询超时，可再发送一次。';
        if (!draft.value) draft.value = text;
        typingFallback(pending.textContent);
      } else {
        pending.textContent = '这次提问已停止。';
      }
    }, {once:true});
    setHint(continuous ? '正在核对回答。可随时点主按钮结束。' : '正在核对回答，可点主按钮取消。');
    try {
      const reply = await live.ask(text, controller.signal);
      if (!current()) return;
      pending.remove(); modelRequest = null;
      if (reply.urgent) { openHelp(); return; }
      live.remember(text,reply.text,reply.correction);
      lastReply = reply;
      session.suggestedMemo = live.memo();
      addMessage('assistant', reply);
      updateMemoPreview(); updatePrimary(); focusTalk();
      const again = fromVoice && continuous && epoch === voiceEpoch;
      if (again) {
        setHint(readAloud && hasSpeechOutput ? '正在朗读，结束后会继续听。' : '已显示回答，您可以继续说。');
        speak(reply, () => {
          if (continuous && epoch === voiceEpoch && !document.hidden && !helpActive) startCapture();
        });
      } else {
        setHint('可继续追问。点击回答下方的依据可核对原文。');
        speak(reply);
      }
    } catch (err) {
      if (!current()) return;
      modelRequest = null; pending.remove();
      if (!draft.value) draft.value = text;
      typingFallback((err instanceof TypeError ? '未能连接咨询服务。' : err.message) + ' 问题已保留，可以重试。');
    } finally {
      clearTimeout(timer);
      if (modelRequest === controller) modelRequest = null;
      updatePrimary();
    }
  }

  function showConsult() {
    if (location.hash !== '#consult') history.replaceState(null,'','#consult');
    byId('consult-view').hidden = false; byId('workflow-view').hidden = true;
    byId('nav-consult').setAttribute('aria-current','page'); byId('nav-workflow').removeAttribute('aria-current');
  }
  function route() {
    if (['#architecture','#interaction','#runtime'].includes(location.hash)) {
      location.replace('https://bedside-care-design.justdog33.chatgpt.site/design-handbook.html' + location.hash); return;
    }
    if (location.hash !== '#workflow' || helpActive) { showConsult(); return; }
    interruptTurn();
    byId('consult-view').hidden = true; byId('workflow-view').hidden = false;
    byId('nav-consult').removeAttribute('aria-current'); byId('nav-workflow').setAttribute('aria-current','page');
    setHint('点一下说话，也可以打字。');
  }
  function focusTalk() {
    const panel = document.querySelector('.talk-panel');
    if (panel.getBoundingClientRect().top < 40 || panel.getBoundingClientRect().top > innerHeight - 100) {
      panel.scrollIntoView({block:'start'});
    }
  }
  function send(input, intent = 'say', fromVoice = false) {
    const text = String(input || '').trim().slice(0,1600);
    if (!text || helpActive) return;
    if (model.needsHelp(text)) { urgentInput(text); return; }
    if (intent === 'say' && /^(?:请|帮我|我想|请帮我)?(?:打开备忘|整理给医生|查看就医备忘|整理就医备忘)[。！]?$/.test(text)) {
      draft.value = ''; updatePrimary(); openMemo(); return;
    }
    if (!navigator.onLine) { setHint('当前离线，已保留草稿。需要帮助可直接点“立即求助”。'); return; }
    if (live.active) { sendLive(text, fromVoice); return; }
    interruptTurn(); showConsult();
    const reply = model.respond(session,text,intent);
    if (reply.urgent) { urgentInput(text); return; }
    document.body.classList.add('in-session');
    clearChoices(); addMessage('patient',{text});
    lastReply = reply;
    addMessage('assistant',reply);
    draft.value = reply.draft ?? '';
    updatePrimary(); updateMemoPreview();
    setHint(reply.draft !== undefined ? '请更正原句，再发送。' : '可继续说话、打字或点选回复。');
    if (reply.draft !== undefined) draft.focus({preventScroll:true});
    focusTalk(); speak(reply);
  }
  function mainPress() {
    if (helpActive || memoDialog.open || resetDialog.open || byId('consult-view').hidden) return;
    if (draft.value.trim() && model.needsHelp(draft.value)) { urgentInput(draft.value.trim()); return; }
    if (continuous || modelRequest) {
      interruptTurn();
      setHint('已停止。您可以继续打字，或重新开启语音。'); return;
    }
    if (recording) { finishCapture(); return; }
    if (draft.value.trim()) { send(draft.value); return; }
    if (textMode) { draft.focus(); setHint('输入问题后，点同一按钮发送。也可以直接选用示例。'); return; }
    beginVoice();
  }
  function beginVoice() {
    if (live.active) {
      continuous = true;
      voiceEpoch++;
      if (!readPreferenceChosen && hasSpeechOutput) { readAloud = true; updateReadToggle(); }
    }
    startCapture();
  }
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
    helpDialog.showModal();
    helpDialog.scrollTop = 0;
    byId('help-title').focus({preventScroll:true});
  }
  function resume() {
    if (!helpActive) return;
    helpDialog.close(); helpActive = false; showConsult();
    setHint('已返回咨询。您可以继续输入，或再次求助。');
    draft.focus({preventScroll:true});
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
    lastReply = model.welcome; editedMemo = null; editedFrom = ''; textMode = false;
    readAloud = false; readPreferenceChosen = false; updateReadToggle();
    draft.value = ''; memoText.value = ''; byId('memo-status').textContent = ''; byId('refresh-memo').hidden = true;
    document.body.classList.remove('in-session');
    log.replaceChildren(); addMessage('assistant',model.welcome);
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
    if (continuous) { interruptTurn(); setHint('已更新朗读设置。可以重新开始连续对话。'); }
    else if (readAloud) { abortCapture(); speak(lastReply); } else stopReading();
  });
  byId('composer').addEventListener('submit',event => {event.preventDefault(); mainPress();});
  draft.addEventListener('input', () => { if (continuous || recording) interruptTurn(); updatePrimary(); });
  draft.addEventListener('keydown',event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229 && draft.value.trim()) {
      event.preventDefault(); send(draft.value);
    }
  });
  byId('retry-mic').addEventListener('click', () => {
    if (draft.value.trim()) { draft.focus(); setHint('请先发送或清除草稿，再重新录音。'); return; }
    textMode = false; beginVoice();
  });
  window.addEventListener('online',networkChange);
  window.addEventListener('offline',networkChange);
  window.addEventListener('pagehide', interruptTurn);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && (continuous || recording || modelRequest)) {
      interruptTurn(); setHint('咨询已暂停。回到此页后可继续提问。');
    }
  });
  window.addEventListener('hashchange',route);
  if (live.active) {
    byId('consult-mode').textContent = '实时模型';
    byId('local-consult').hidden = true;
    byId('mode-description').textContent = '问题和最近六轮对话会发送给配置的模型。体验时请省略姓名、证件号。';
    byId('session-note').textContent = '对话保存在当前页面内存中。可随时结束语音或清空。';
    setHint('点一下即可连续问答。也可以直接打字。');
  }
  addMessage('assistant',model.welcome); updateReadToggle(); updatePrimary(); route();
  if (!navigator.onLine) networkChange();
})();

