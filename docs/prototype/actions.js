/* Only explicit completions are counted. No free text, symptoms or rule triggers in the activity log. */
window.BedsideActions = (() => {
  const rules = window.BedsideActivityList;
  const labels = {nut:'营养',mov:'运动',rec:'恢复'};
  const key = 'bedside.activity.v1';
  const day = date => new Date(date.getTime()+8*3600000).toISOString().slice(0,10);
  const days = () => Array.from({length:7}, (_,i)=>day(new Date(Date.now()-(6-i)*86400000)));
  const byId = id => document.getElementById(id);

  function local(text) {
    if (window.BedsideGuard.needsHelp(text)) return {status:'urgent'};
    const advice = window.BedsideGuard.caution(text);
    if (advice) return {...advice,status:'pause'};
    if (new RegExp(rules.stop).test(text)) return {status:'pause',text:rules.stopText};
    if (new RegExp(rules.deny).test(text))
      return {status:'listen',text:'我在听，今天先不安排任务。'};
    if (new RegExp(rules.indirect).test(text)) return {status:'listen',text:'不会把这句话记作您的个人任务。'};
    const code = Object.keys(rules.matches).find(k => new RegExp(rules.matches[k]).test(text));
    if (code === 'SLEEP_LOG') return {status:'sleep',engine:'rec'};
    const rule = window.BedsideCards[code];
    if (!rule) return {status:'fallback',...rules.fallback};
    const alt = (rule.engine==='mov' && /疼|痛|受限|难受|不适|膝盖|轮椅|不能动|不方便/.test(text)) ||
      (code==='WATER_CUE' && /没带杯|没有杯|没带水杯/.test(text));
    return {status:'card',code,engine:rule.engine,rule_id:null,...rule.choices[+alt]};
  }

  async function decide(text,signal) {
    const own = local(text);
    const online=window.BedsideTrial?.online;
    if (['urgent','pause','listen'].includes(own.status)) return own;
    if (!window.BedsideActionApi && !online) return own;
    if (!navigator.onLine) return own.status==='sleep' ? own : {status:'listen',text:'当前离线，暂不安排新行动。'};
    const limited = new AbortController();
    const abort = () => limited.abort();
    const timer = setTimeout(abort, online ? 7000 : 2300);
    signal.addEventListener('abort',abort,{once:true});
    try {
      const response = online ? await window.BedsideTrial.request('/action',{text},limited.signal) : await fetch('/api/action',{method:'POST',cache:'no-store',signal:limited.signal,
        headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
      if (!response.ok) throw new Error();
      const decision = await response.json();
      if (!['urgent','pause','listen','card','sleep','fallback'].includes(decision.status)) throw new Error();
      if (decision.source && !/^https:\/\//.test(decision.source.url)) throw new Error();
      if (['card','fallback'].includes(decision.status) && (!labels[decision.engine] || !(decision.seconds>0 && decision.seconds<=60))) throw new Error();
      return decision;
    } catch {
      // Failure must not discard the local safety checks or initiate a new physical task.
      if (own.status === 'sleep') return own;
      return {status:'listen',text:'暂时无法核对行动规则，请稍后再试。'};
    } finally {
      clearTimeout(timer);
      signal.removeEventListener('abort',abort);
    }
  }

  function reply(result) {
    if (result.status==='urgent') return {urgent:true};
    if (result.status==='pause') return {pause:true,text:result.text,source:result.source};
    if (result.status==='listen') return {text:result.text};
    return {text:result.intro || '',card:result,options:[
      {label:'我做完了',action:'activity-done'},{label:'先不做',action:'activity-skip'},
      {label:'不舒服，停下',action:'activity-stop'}]};
  }

  function completions() {
    const saved = JSON.parse(localStorage.getItem(key)||'[]');
    const week = days();
    return saved.filter(item=>week.includes(item.date) && Object.hasOwn(labels,item.engine));
  }
  function finish(card) {
    try {
      const rows = completions();
      rows.push({date:day(new Date()),engine:card.engine});
      localStorage.setItem(key,JSON.stringify(rows));
      return '已记下今天这件小事。可以在“近七天”回看。';
    } catch {return '已完成。浏览器无法保存这次打卡。'}
  }
  async function week() {
    const out=byId('week-result');
    out.textContent='正在整理…';
    byId('week-dialog').showModal();
    const end = document.createElement('p');
    let events=[];
    try { events=completions(); } catch { end.textContent='本机打卡暂不可用。'; }
    try {
      const sleep=await window.BedsideSleepStore.list();
      for(const r of sleep) {
        if (['sleep_onset','early_waking','night_waking'].includes(r.action))
          events.push({engine:'rec',date:day(new Date(r.created_at))});
        if(r.action==='wake_time' && r.action_result==='done') events.push({engine:'rec',date:day(new Date(r.feedback_at))});
      }
    } catch {end.textContent+='暂时无法读取睡眠记录。';}
    const dates=days();
    events=events.filter(e=>dates.includes(e.date));
    const summary=document.createElement('p');
    summary.textContent=events.length?'有 '+new Set(events.map(x=>x.date)).size+' 天完成了小事，共 '+events.length+' 件。':'还没有完成记录。';
    const bars=document.createElement('div');bars.className='days';
    for(const date of dates) {
      const cell=document.createElement('div'), count=document.createElement('strong');
      cell.textContent=date.slice(5).replace('-','/');
      count.textContent=events.filter(e=>e.date===date).length||'·';
      if(count.textContent!=='·')cell.className='lit';
      cell.append(count);bars.append(cell);
    }
    const totals=document.createElement('p');
    totals.textContent=events.length?Object.entries(labels).map(([k,name])=>name+' '+events.filter(e=>e.engine===k).length).join('　'):'';
    out.replaceChildren(summary,bars,totals,end);
  }
  byId('week-close').onclick=()=>byId('week-dialog').close();
  const clear = byId('week-clear');
  clear.onclick=()=>{
    if(!clear.dataset.confirm){clear.dataset.confirm='1';clear.textContent='确认清除本机打卡？睡眠记录单独管理';return;}
    try{localStorage.removeItem(key);byId('week-dialog').close();}
    catch{clear.textContent='清除失败，请检查浏览器设置。';}
  };
  byId('week-dialog').onclose=()=>{delete clear.dataset.confirm;clear.textContent='清除本机打卡';};
  return {decide,reply,finish,week,labels};
})();
