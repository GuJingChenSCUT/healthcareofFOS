export const $=id=>document.getElementById(id)
export const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export const dims=['nut','mov','rec'], names={nut:'营养',mov:'运动',rec:'恢复'}
export const labels=['还差挺远','有点差距','基本满意']
export const colors={nut:'#ad7620',mov:'#35775b',rec:'#526499'}
export const formatDay=d=>d.slice(5).replace('-','.')
export const offset=(d,n)=>{const a=new Date(d+'T12:00Z');a.setUTCDate(a.getUTCDate()+n);return a.toISOString().slice(0,10)}
export const weekday=d=>(new Date(d+'T12:00Z').getUTCDay()+6)%7
export const sum=s=>Object.values(s).reduce((n,k)=>n+k,0)
export const total=s=>Object.keys(s).length?sum(s)+' / '+Object.keys(s).length*3:'—'
export const complete=r=>!r.reason && r.items.every(i=>i.doneAt&&i.feedback)
export const danger=r=>['worse','stop'].includes(r.reason)
const paths={
 home:'M3 10 12 2l9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
 week:'M4 20V10h3v10zm7 0V4h3v16zm7 0v-7h3v7z',
 book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
 user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21c0-9 16-9 16 0',
 close:'M5 5l14 14M19 5 5 19',
 right:'m9 5 7 7-7 7',left:'m15 5-7 7 7 7',arrow:'M4 12h16m-6-6 6 6-6 6',
 down:'m6 9 6 6 6-6',plus:'M5 12h14M12 5v14',check:'m4 12 5 5L20 6',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1m-7 8v3m-3 0h6',
 file:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',
 edit:'M4 20l1-5L17 3l4 4L9 19zM14 6l4 4',
 swap:'M3 8h17l-4-4M21 16H4l4 4',
 search:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Zm-2 6 5 5',
 speaker:'M4 9h4l5-4v14l-5-4H4zm13-1q4 4 0 8m3-11q6 7 0 14',
 clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 6v6l4 3',
 cal:'M4 5h16v16H4zM4 10h16M8 3v4m8-4v4M8 15h2m4 0h2',
 back:'M20 12H4m6-6-6 6 6 6',stop:'M5 5h14v14H5z',
 star:'m12 2 3.1 6.5 7.1 1-5.1 5 1.2 7L12 18l-6.3 3.5 1.2-7-5.1-5 7.1-1Z',
 heart:'M12 21 4 13C-2 6 7-1 12 6c5-7 14 0 8 7Z'
}
export const icon=(k,n=20)=>`<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`
export const logo=`<svg width="26" height="26" viewBox="0 0 36 36" fill="currentColor" aria-hidden="true"><path d="M16 31C5 31 2 20 3 14c9 1 14 8 13 17M19 31c0-14 10-20 16-20-1 12-6 20-16 20M17 20Q8 10 19 1q8 11-2 19"/><circle cx="28" cy="5" r="3" fill="#b8442c"/></svg>`
const drawings={
 nut:'<path fill="#f3d394" d="M7 26h34q-2 14-17 14T7 26Z"/><path d="M18 41h12M5 25h38M10 24q1-9 9-7a7 7 0 0 1 13 1q7-2 7 6M22 15Q11 15 12 6q11 1 10 9Zm4 0Q26 6 38 5q-2 9-12 10Z"/><path d="M18 30q1 4 7 5" stroke="#fff9e5"/>',
 mov:'<path d="m14 12-5 12q-6 7-3 11l30 5q9 1 8-5l-12-7-7-13-3 4q-7 2-8-7Z" fill="#c7dfc7"/><path d="m7 30 36 6M24 22l5-3m-2 7 5-3M3 9h6M2 15h4M33 9l5-5m-1 11 7-2"/>',
 rec:'<path fill="#c4cae7" d="M26 6A17.7 17.7 0 1 0 42 30C25 36 14 21 26 6Z"/><path d="M36 5q0 8 7 8-7 0-7 8 0-8-7-8 7 0 7-8ZM8 7v6m-3-3h6"/>'
}
export const art=k=>`<svg class="ill" viewBox="0 0 48 48" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${drawings[k]}</svg>`
export const tag=k=>`<span class="tag ${k}">${names[k]}</span>`
export const btn=(op,txt,cls='minor',v='',attrs='')=>`<button type="button" data-op="${op}" data-v="${esc(v)}" class="${cls}" ${attrs}>${txt}</button>`
export const arrow=(op,label,v,cls='rowbtn')=>btn(op,`<span>${label}</span>${icon('right',16)}`,cls,v)
export const head=(label,title,sub='')=>`<div class="step">${label}</div><h1>${title}</h1>${sub?`<p class="sub">${sub}</p>`:''}`
export const action=(r,i)=>i.card||(i.planned&&!i.alt&&r[i.code].follow)||r[i.code].choices[Number(i.alt)]
export const stamp=(word='成')=>`<span class="seal" aria-hidden="true">${word}</span>`
export const notice=(text,cls='')=>`<p class="note ${cls}">${text}</p>`
export function latest(rounds){
 const data={}
 for(const r of rounds) for(const i of r.items){
    if(!i.initial)continue
    const k=i.engine
    for(const [date,value] of [[r.created,i.initial],[i.ratedAt,i.after?.[k]]]){
      if(!date)continue
      const day=date.slice(0,10)
      data[day]??={}
      if(!data[day][k]||data[day][k].date<date)data[day][k]={value,date}
    }
 }
 return data
}
export function journal(r,rules){
 const isDone=complete(r),has=Object.keys(r.initial).length>0
 const cells=s=>dims.map(k=>`<td>${s[k]??'—'}</td>`).join('')
 const rows=r.items.filter(i=>i.doneAt||i.skipped).map(i=>{
    const pending=i.doneAt&&!i.feedback, stopped=pending&&r.stage==='closed'
    const cols=dims.map(k=>{
      if(i.engine!==k||i.skipped||!i.initial)return `<td>${i.before[k]??'—'}</td>`
      return `<td class="impact">${i.before[k]}→${i.after?.[k]??(stopped?'—':'待评')}</td>`
    }).join('')
    const t=!has||stopped?'—':pending?'待评':i.skipped?sum(i.before):sum(i.before)+'→'+sum(i.after)
    return `<tr><th scope="row">${esc(action(rules,i).title)}${i.skipped?'<small>已跳过</small>':stopped?'<small>已停止</small>':pending?'<small>待反馈</small>':''}</th>${cols}<td>${t}</td></tr>`
 }).join('')
 return `<section class="box ledger"><div class="line"><h2>${isDone?'打卡前后':'本轮进度'}</h2><small>已完成 ${r.items.filter(i=>i.doneAt).length} / ${r.items.length} 件</small></div>
 <table><thead><tr><th>事项</th><th>营养</th><th>运动</th><th>恢复</th><th>合计</th></tr></thead><tbody>
 <tr><th scope="row">初始</th>${cells(r.initial)}<td>${total(r.initial)}</td></tr>${rows}
 ${isDone&&has?`<tr class="final"><th scope="row">最终</th>${cells(r.scores)}<td>${total(r.scores)}</td></tr>`:''}
 </tbody></table><p class="fine">${has?'仅对照自己的生活目标。':'这轮没有初始自评，只记行动与感受。'}“—”表示未计分。</p></section>`
}
