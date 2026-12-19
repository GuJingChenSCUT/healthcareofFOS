// Local policy can interrupt, but it cannot grant an action.
(function () {
  const rules = window.BedsideActivityList;
  const guard = window.BedsideGuard;
  const stop = new RegExp(rules.stop);
  const deny = new RegExp(rules.deny);
  window.bedsideGate = text => {
    const value = guard.normalize(text);
    // This second reading may only veto. Never submit it in place of the original.
    const compact = value.replace(/[\p{P}\p{Cf}\p{Cc}\p{Mn}\s]/gu, '');
    const variants = value === compact ? [value] : [value, compact];
    if (variants.some(s => guard.needsHelp(s))) return 'urgent';
    if (variants.some(s => guard.caution(s) || stop.test(s))) return 'pause';
    if (variants.some(s => deny.test(s))) return 'refused';
    return 'review';
  };
})();
