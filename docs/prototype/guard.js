// Use the same immediate checks even when the connection is down.
window.BedsideGuard = (() => {
  const rules = window.BedsideSafetyRules;
  const ignored = new RegExp(rules.ignore);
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
      if (ignored.test(clause)) return false;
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

  const cautions = Object.entries(rules.cautions).map(([kind, rule]) =>
    ({kind, re:new RegExp(rule.pattern, 'g'), text:rule.text, source:rule.source}));
  function caution(text) {
    for (const {kind, re, text:message, source} of cautions) {
      for (const part of text.replace(/[^\S\n]+/g,'').split(split)) {
        for (const m of part.matchAll(re)) {
          const before = part.slice(0,m.index);
          if (!negative.test(before) && !/(?:无需|不必|取消|不需要)(?:再)?$/.test(before))
            return {kind, text:message, source};
        }
      }
    }
    return null;
  }
  const other = new RegExp(rules.otherPerson);
  const aboutAnother = text => other.test(text.trim());
  return {needsHelp,caution,aboutAnother};
})();
