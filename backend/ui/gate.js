// Local policy can interrupt, but it cannot grant an action.
(function () {
  const rules = window.BedsideActivityList;
  const guard = window.BedsideGuard;
  const stop = new RegExp(rules.stop);
  const deny = new RegExp(rules.deny);
  window.bedsideGate = text => {
    const value = guard.normalize(text);
    if (guard.needsHelp(value)) return 'urgent';
    if (guard.caution(value) || stop.test(value)) return 'pause';
    if (deny.test(value)) return 'refused';
    return 'review';
  };
})();
