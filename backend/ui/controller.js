// UI generation, server turn and device token are deliberately separate.
(function () {
  function createController(api, paint, silence = () => {}, clock = window) {
    const voiceLimit = 20000;
    let watchdog;
    function stopTimer() {
      if (watchdog !== undefined) clock.clearTimeout(watchdog);
      watchdog = undefined;
    }
    let epoch = 0, generation = null, grant = null, closed = false;
    let barrier = Promise.resolve(), latched = null;
    const fresh = t => !closed && generation === t && epoch === t.id;
    function freeze(state) {
      stopTimer();
      grant = null;
      silence();
      paint({status: latched || state});
    }
    function interrupt(kind) {
      if (closed || latched) return null;
      const t = {id: ++epoch, kind, phase: 'waiting', raw: '', turn: null};
      generation = t;
      freeze('waiting');
      // Serialize registration only. Slow evaluation may not delay revocation.
      t.ready = barrier = barrier.then(async () => {
        if (!fresh(t)) return false;
        try {
          const reply = await api.start(kind);
          if (!fresh(t)) return false;
          if (!reply || !Number.isSafeInteger(reply.turn) || reply.revoked !== true) throw Error();
          t.turn = reply.turn;
          if (reply.blocked) {
            latched = reply.blocked === 'urgent' ? 'urgent' : 'pause';
            freeze(latched);
            return false;
          }
          t.phase = kind === 'voice' ? 'capturing' : 'editing';
          if (kind === 'voice') {
            t.started = clock.Date.now();
            // An interim fragment cannot extend the capture lease.
            watchdog = clock.setTimeout(() => {
              if (fresh(t) && t.phase === 'capturing') cancel(t.id);
            }, voiceLimit);
          }
          paint({status:t.phase});
          return true;
        } catch {
          if (fresh(t)) { t.phase = 'error'; freeze('unavailable'); }
          return false;
        }
      });
      return t;
    }
    function signal(status, text) {
      if (closed) return false;
      latched = status === 'urgent' || latched === 'urgent' ? 'urgent' : 'pause';
      ++epoch;
      generation = null;
      freeze(latched);
      // Local help never waits for the authority. Failure cannot unfreeze the page.
      barrier = barrier.then(() => api.restrict(latched, text)).catch(() => {
        if (!closed) paint({status:latched, unsynced:true});
      });
      return true;
    }
    function inspect(value) {
      const s = window.bedsideGate(value);
      return (s === 'urgent' || s === 'pause') && signal(s, value);
    }
    function transcript(id, text, final, quality = 'ok') {
      const t = generation;
      if (!t || !fresh(t) || t.phase !== 'capturing' || id !== t.id) return false;
      // Only a cumulative final transcript can enter confirmation. Devices
      // may also emit fragments: read their join for vetoes only, never as
      // a statement made by the user or as a candidate for a card.
      const prior = t.heard || '';
      const hasText = typeof text === 'string';
      const split = hasText && !!prior && !text.startsWith(prior);
      const heard = split ? prior + text : text;
      if (hasText) {
        const single = window.bedsideGate(text);
        const joined = split ? window.bedsideGate(heard) : single;
        for (const level of ['urgent','pause']) {
          if (single === level) return signal(level, text);
          // A synthetic join is not a transcript. Only send the veto.
          if (joined === level) return signal(level, '');
        }
        if (single === 'refused' || joined === 'refused') {
          cancel(id);
          return false;
        }
      }
      const elapsed = clock.Date.now() - t.started;
      if (elapsed < 0 || elapsed >= voiceLimit || typeof text !== 'string' ||
          typeof final !== 'boolean' || quality !== 'ok' || (final && !text.trim()) ||
          heard.length > 1600 || (final && split)) {
        cancel(id);
        return false;
      }
      if (final === true) {
        stopTimer();
        t.heard = '';
        t.raw = text;
        t.phase = 'editing';
        paint({status:'verify', text});
      } else {
        t.heard = heard;
        paint({status:'partial'});
      }
      return true;
    }
    function edit(text) {
      if (closed || inspect(text) || latched) return;
      if (!generation || !['waiting','editing'].includes(generation.phase)) interrupt('text');
    }
    function review(text) {
      if (closed || latched || !text.trim() || inspect(text)) return false;
      if (!generation || !['waiting','editing'].includes(generation.phase)) interrupt('text');
      if (!generation) return false;
      generation.raw ||= text;
      return true;
    }
    async function submit(text, kind = 'text', personal = false) {
      if (closed || inspect(text) || latched || !text.trim()) return false;
      let t = generation;
      if (!t || !['waiting','editing'].includes(t.phase) || kind !== 'text') t = interrupt(kind);
      if (!t || !(await t.ready) || !fresh(t) || t.phase !== 'editing') return false;
      t.phase = 'sending';
      freeze('sending');
      try {
        const reply = await api.decide(t.turn, t.raw || text, text, personal === true && t.raw === text);
        if (!fresh(t)) return false;
        if (reply.turn !== t.turn || !['card','urgent','pause','refused','clarify','sleep','unavailable'].includes(reply.status)) throw Error();
        t.phase = 'answered';
        if (['urgent','pause'].includes(reply.status)) latched = reply.status;
        if (reply.status === 'card') {
          if (!api.valid(reply)) throw Error();
          grant = reply.decision;
        }
        paint(reply);
        return true;
      } catch {
        if (fresh(t)) { t.phase = 'error'; freeze('unavailable'); }
        return false;
      }
    }
    function cancel(id) {
      if (!generation || (id !== undefined && id !== generation.id)) return false;
      ++epoch;
      generation = null;
      freeze('cancelled');
      barrier = barrier.then(() => api.start('cancel')).catch(() => {
        if (!closed) freeze('unavailable');
      });
      return true;
    }
    async function complete(decision) {
      if (closed || !grant || decision !== grant || latched) return false;
      const t = generation;
      freeze('confirming');
      try {
        const receipt = await api.finish(decision);
        if (!fresh(t)) return false;
        if (receipt.decision !== decision || receipt.status !== 'credited') throw Error();
        paint(receipt);
        return true;
      } catch {
        if (fresh(t)) freeze('unavailable');
        return false;
      }
    }
    function close() {
      if (closed) return;
      closed = true;
      ++epoch;
      generation = null;
      freeze('closed');
      paint({status:'closed'});
      // Drain pending safety reports before logging out.
      barrier = barrier.then(() => api.logout(latched)).catch(() => paint({status:'offline-closed'}));
      return barrier;
    }
    return {interrupt, edit, review, submit, cancel, complete, close, settled: () => barrier,
      help: () => signal('urgent', ''), device: {
        beginVoice: () => interrupt('voice')?.id ?? null,
        ready: async id => {
          const t = generation;
          return !!t && t.id === id && await t.ready && fresh(t) && t.phase === 'capturing';
        },
        transcript, cancelVoice: id => {
          const t = generation;
          return !!t && t.id === id && t.kind === 'voice' &&
            ['waiting','capturing'].includes(t.phase) && cancel(id);
        },
        pressButton: key => key === 'help' ? signal('urgent','') : false
      }};
  }
  window.createController = createController;
})();
