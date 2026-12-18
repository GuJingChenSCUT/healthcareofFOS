/* One press owns one utterance. Never reuse a late permission, recording or result. */
window.createBedsideVoice = function (callbacks) {
  'use strict';
  const {hint, changed, submit, level} = callbacks;
  const remote = Boolean(window.BedsideTrial?.voice);
  const api = remote || (window.BedsideVoiceApi === '/api/voice/transcribe' && window.BedsideVoiceApi);
  const mic = Boolean(window.isSecureContext && navigator.mediaDevices?.getUserMedia);
  const Context = window.AudioContext || window.webkitAudioContext;
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mode = api ? (mic && window.MediaRecorder ? 'local' : 'file')
    : (window.isSecureContext && Recognition ? 'browser' : 'unavailable');
  const modes = {
    local: remote ? '在线中文转写 · 每次最多 30 秒' : '本机中文识别 · 每次最多 30 秒',
    file: remote ? '系统录音 · 在线转写' : '系统录音 · 由试用电脑识别',
    browser: '浏览器识别 · 可能使用厂商服务',
    unavailable: '此页面无法直接识别语音'
  };
  const prompts = {
    local: '点一下说话，停顿后自动发送。',
    file: '此地址不能直接使用麦克风。录音或选音频后自动发送，限 30 秒。',
    browser: '点一下说话，识别后自动发送。',
    unavailable: '可点选、输入文字，或查看语音设置。'
  };
  let active = null;

  function show(turn, phase, message) {
    turn.phase = phase;
    hint(message);
    changed();
  }
  function closeMic(turn) {
    clearInterval(turn.interval);
    if (turn.recorder?.state === 'recording') turn.recorder.stop();
    turn.stream?.getTracks().forEach(track => track.stop());
    turn.stream = null;
    turn.context?.close().catch(() => {});
    turn.context = null;
    level.hidden = true;
    level.value = 0;
  }
  function cancel(message, accepted = false) {
    const turn = active;
    if (!turn) return;
    active = null;
    clearTimeout(turn.timer);
    turn.request?.abort();
    turn.picker?.remove();
    if (turn.speech) {
      try { turn.speech.abort(); } catch { /* The browser may have ended it already. */ }
    }
    closeMic(turn);
    if (!accepted) callbacks.cancelled?.();
    hint(message || '已取消，未发送。');
    changed();
  }
  function deadline(turn, ms, fn) {
    clearTimeout(turn.timer);
    turn.timer = setTimeout(() => { if (turn === active) fn(); }, ms);
  }
  function accept(turn, text) {
    if (turn !== active) return;
    if (!text?.trim()) { cancel('没听清，请靠近麦克风再说一次。'); return; }
    cancel('已识别。', true);
    submit(text.trim());
  }
  function failed(turn, reason) {
    if (turn !== active) return;
    const denied = '麦克风权限或识别服务受限，请按上方提示检查。';
    const missing = '未找到麦克风，请检查设备连接和系统默认输入。';
    const errors = {
      NotAllowedError:denied, SecurityError:denied, 'not-allowed':denied,
      NotFoundError:missing, 'audio-capture':missing,
      NotReadableError:'麦克风无法启动。请关闭占用它的应用，再试一次。',
      'no-speech':'没有听清，请再说一次。',
      network:'浏览器识别服务连接失败。可以继续点选或打字。',
      'service-not-allowed':'此浏览器没有开放语音识别服务。可以继续点选或打字。'
    };
    cancel(errors[reason] || '收音中断。请检查麦克风，或重新录音。');
    if(reason!=='no-speech') callbacks.recover?.(reason);
  }

  async function recognize(turn, file) {
    if (turn !== active) return;
    if (!file?.size) { cancel('没有收到录音，请重新录制。'); return; }
    if (file.size > 8 * 1024 * 1024) { cancel('录音超过 8 MB，请分成几句话再试。'); return; }
    show(turn, 'recognizing', '正在识别这句话…');
    turn.request = new AbortController();
    deadline(turn, 30000, () => cancel('语音识别超时，请重试。'));
    try {
      const result = remote ? await window.BedsideTrial.request('/voice', file, turn.request.signal, true) : await fetch(api, {
        method:'POST', cache:'no-store', signal:turn.request.signal,
        headers:{'Content-Type':'application/octet-stream'}, body:file
      });
      const data = await result.json();
      if (turn !== active) return;
      if (!result.ok) { cancel(data.detail || '没有识别成功，请重新录音。'); callbacks.recover?.('transcription'); return; }
      accept(turn, data.text);
    } catch {
      if (turn === active) { cancel('无法连接语音服务。请检查网络再试。'); callbacks.recover?.('transcription'); }
    }
  }

  function pick(turn, capture) {
    const input = turn.picker = document.createElement('input');
    input.hidden = true;
    input.type = 'file';
    input.accept = 'audio/*';
    if (capture) input.setAttribute('capture', 'user');
    document.body.append(input);
    input.oncancel = () => { if (turn === active) cancel(); };
    input.onchange = () => {
      if (turn !== active) return;
      const file = input.files[0];
      input.remove();
      if (file) recognize(turn, file);
      else cancel();
    };
    show(turn, 'picking', '请录一句话或选择已有录音。选好后自动发送。');
    input.click();
  }

  function endCheck(turn) {
    cancel(turn.heard ? '麦克风收到了声音，检查结束。'
      : '麦克风已连接，但声音太小。请检查静音开关和系统输入音量。');
  }
  function finish(turn) {
    if (turn !== active) return;
    if (turn.phase === 'checking') { endCheck(turn); return; }
    if (turn.phase !== 'listening') { cancel(); return; }
    show(turn, 'recognizing', '正在识别这句话…');
    deadline(turn, 10000, () => cancel('没有收到识别结果，请再说一次。'));
    if (turn.speech) {
      try { turn.speech.stop(); } catch { failed(turn); }
    }
    else closeMic(turn);
  }

  function monitor(turn) {
    const analyser = turn.context.createAnalyser();
    analyser.fftSize = 2048;
    turn.context.createMediaStreamSource(turn.stream).connect(analyser);
    const buffer = new Float32Array(analyser.fftSize);
    let voiced = 0, lastVoice = 0;
    level.hidden = false;
    turn.interval = setInterval(() => {
      if (turn !== active) return;
      analyser.getFloatTimeDomainData(buffer);
      let energy = 0;
      for (const sample of buffer) energy += sample * sample;
      const rms = Math.sqrt(energy / buffer.length);
      level.value = Math.min(100, Math.round(Math.sqrt(rms) * 250));
      if (rms >= 0.001) turn.signal = true;
      const now = performance.now();
      if (rms >= 0.006) {
        lastVoice = now;
        if (++voiced >= 3 && !turn.heard) {
          turn.heard = true;
          hint(turn.check ? '收到声音了。检查时不会录音或发送。' : '正在听，停顿后会自动发送。');
        }
      }
      if (!turn.check && turn.heard && now - lastVoice > 1350) finish(turn);
    }, 50);
  }

  async function openMic(turn) {
    try {
      if (Context) {
        turn.context = new Context();
        turn.context.resume().catch(() => {});
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio:{echoCancellation:true, noiseSuppression:true, autoGainControl:true}, video:false
      });
      if (turn !== active) { stream.getTracks().forEach(track => track.stop()); return; }
      turn.stream = stream;
      const track = stream.getAudioTracks()[0];
      track.onended = () => { if (turn.stream) failed(turn); };
      if (turn.context) monitor(turn);
      if (turn.check) {
        show(turn, 'checking', (track.label || '麦克风') + ' · 请说几句话。只测音量，不录音。');
        deadline(turn, 7000, () => endCheck(turn));
        return;
      }
      const recorder = turn.recorder = new window.MediaRecorder(stream);
      const parts = [];
      recorder.ondataavailable = event => { if (turn === active) parts.push(event.data); };
      recorder.onerror = () => failed(turn);
      recorder.onstop = () => {
        if (turn === active && turn.phase === 'recognizing') recognize(turn, new Blob(parts));
      };
      recorder.start();
      show(turn, 'listening', turn.context ? '麦克风已开启，请说话…' : '请说话，结束时点“说完了”。');
      deadline(turn, 8000, () => {
        if (turn.context?.state === 'running' && !turn.signal) {
          cancel('未收到声音。请检查静音开关，或点“检查麦克风”试音。');
          return;
        }
        if (!turn.heard) hint('声音很轻，请靠近麦克风。说完可点“说完了”。');
        deadline(turn, 20000, () => finish(turn));
      });
    } catch (error) { failed(turn, error.name); }
  }

  function browserSpeech(turn) {
    try {
      const speech = turn.speech = new Recognition();
      speech.lang = 'zh-CN';
      speech.interimResults = true;
      speech.continuous = false;
      speech.onstart = () => {
        if (turn !== active) return;
        show(turn, 'listening', '麦克风已开启，请说话…');
        deadline(turn, 28000, () => finish(turn));
      };
      speech.onresult = event => {
        if (turn !== active) return;
        const final = Array.from(event.results).filter(item => item.isFinal);
        if (final.length) accept(turn, final.map(item => item[0].transcript).join(''));
        else hint('正在听，请继续…');
      };
      speech.onend = () => { if (turn === active) failed(turn, 'no-speech'); };
      speech.onerror = event => failed(turn, event.error);
      speech.start();
    } catch (error) { failed(turn, error.name); }
  }

  return {
    mode, label:modes[mode], prompt:prompts[mode], canCheck:Boolean(mic && Context), canPick:Boolean(api),
    get phase() { return active?.phase; },
    finish() { if (active) finish(active); },
    start(kind = 'talk') {
      if (active) return;
      if (kind === 'talk' && mode === 'unavailable') { hint(prompts[mode]); callbacks.recover?.('unavailable'); return; }
      const turn = active = {check:kind === 'check'};
      if (kind === 'file' || (!turn.check && mode === 'file')) { pick(turn, kind !== 'file'); return; }
      show(turn, 'opening', '正在开启麦克风，请允许本页使用。');
      deadline(turn, 20000, () => failed(turn,'NotAllowedError'));
      if (!turn.check && mode === 'browser') browserSpeech(turn);
      else openMic(turn);
    },
    cancel
  };
};
