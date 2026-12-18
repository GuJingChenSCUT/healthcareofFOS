window.createSleepHistory = function (interrupt) {
  const byId = id => document.getElementById(id);
  const store = window.BedsideSleepStore;
  const dialog = byId('sleep-history-dialog');
  const select = byId('sleep-record-select');
  const facts = byId('sleep-record-facts');
  const form = byId('sleep-feedback-form');
  const outcome = byId('sleep-outcome');
  const actionResult = byId('sleep-action-result');
  const status = byId('sleep-history-status');
  let rows = [], generation = 0, refreshId = 0;
  const selected = () => rows.find(row => row.id === select.value);

  async function refresh() {
    const id = ++refreshId;
    try {
      const counts = await store.summary();
      if (id !== refreshId) return;
      byId('sleep-return').hidden = !counts.total;
      byId('sleep-return-label').textContent = counts.pending ? '上次约好了再聊一聊。' : '您已保存过记录。';
      byId('sleep-return-open').textContent = counts.pending ? '本人继续回访' : '本人打开记录';
    } catch {
      if (id !== refreshId) return;
      byId('sleep-return').hidden = false;
      byId('sleep-return-label').textContent = '暂时无法读取已保存的记录。';
      byId('sleep-return-open').textContent = '本人重新查看';
    }
  }

  function addFact(label, value) {
    const dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = label; dd.textContent = value; facts.append(dt, dd);
  }
  function paint() {
    const row = selected();
    facts.replaceChildren(); form.reset();
    byId('sleep-history-detail').hidden = !row;
    byId('sleep-delete-check').hidden = true;
    if (!row) return;
    addFact('本人原话', row.note); addFact('出现频率', row.frequency); addFact('白天影响', row.daytime);
    addFact('自选行动', window.BedsideSleepConversation.actionName(row.action));
    form.hidden = !row.follow_up || Boolean(row.outcome);
    byId('sleep-action-question').hidden = row.action !== 'wake_time';
    actionResult.required = row.action === 'wake_time';
    if (row.outcome) {
      outcome.value = row.outcome;
      addFact('本人回访', outcome.selectedOptions[0]?.textContent || '说不清');
      if (row.outcome === 'worse') addFact('就医建议','睡眠比上次更差，建议带着记录尽早咨询医生。');
      if (row.action_result) {
        actionResult.value = row.action_result;
        addFact('行动反馈', actionResult.selectedOptions[0]?.textContent || '记不清');
      }
    } else if (!row.follow_up) addFact('回访安排', '仅保存记录');
    else addFact('回访状态', '等待本人反馈');
  }
  function populate(records, preferredId) {
    rows = records;
    select.replaceChildren();
    for (const row of rows) {
      const when = new Date(row.created_at).toLocaleString('zh-CN', {month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
      const state = row.outcome ? '已回访' : row.follow_up ? '待回访' : '仅记录';
      select.add(new Option(when + ' · ' + state, row.id));
    }
    const preferred = rows.find(row => row.id === preferredId) || rows.find(row => row.follow_up && !row.outcome) || rows[0];
    if (preferred) select.value = preferred.id;
    paint();
  }
  function busy(value) {
    for (const field of byId('sleep-history-detail').querySelectorAll('button, select')) field.disabled = value;
  }
  function message(error) {
    return error.name === 'AbortError' ? '服务响应超时。可以关闭后重新查看。' : (error.message || '请重新打开记录再试。');
  }
  async function open() {
    interrupt();
    const current = ++generation;
    populate([]); busy(false); status.textContent = '正在读取本人的记录…';
    dialog.showModal();
    try {
      const records = await store.list();
      if (generation !== current || !dialog.open) return;
      populate(records);
      status.textContent = rows.length ? '' : '当前试用档案还没有已确认的记录。';
    } catch (error) { if (generation === current && dialog.open) status.textContent = message(error); }
  }
  async function updateRecord(operation, success) {
    const current = generation, row = selected();
    if (!row) return;
    busy(true); status.textContent = '正在保存更改…';
    try {
      const updated = await operation(row);
      refresh();
      if (generation !== current || !dialog.open) return;
      const records = updated ? rows.map(item => item.id === row.id ? updated : item) : rows.filter(item => item.id !== row.id);
      populate(records, row.id); status.textContent = success;
    } catch (error) {
      if (generation === current && dialog.open) status.textContent = message(error);
    } finally {
      if (generation === current && dialog.open) busy(false);
    }
  }
  byId('sleep-return-open').addEventListener('click', open);
  byId('sleep-history-close').addEventListener('click', () => dialog.close());
  byId('sleep-later').addEventListener('click', () => dialog.close());
  select.addEventListener('change', () => { status.textContent = ''; paint(); });
  form.addEventListener('submit', event => {
    event.preventDefault();
    const feedback = outcome.value, action = actionResult.value || null;
    updateRecord(row => store.feedback(row.id, feedback, action), '本次回访已保存。');
  });
  byId('sleep-delete').addEventListener('click', () => { byId('sleep-delete-check').hidden = false; });
  byId('sleep-delete-cancel').addEventListener('click', () => { byId('sleep-delete-check').hidden = true; });
  byId('sleep-delete-confirm').addEventListener('click', () =>
    updateRecord(async row => { await store.remove(row.id); return null; }, '这条记录及回访已删除。'));
  dialog.addEventListener('close', () => {
    generation++; populate([]); status.textContent = ''; refresh();
  });
  return {refresh, dialog};
};
