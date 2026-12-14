import {esc,icon,art,dims,names,tag,btn,arrow,head,stamp,notice,labels,latest,formatDay,journal,action,complete,danger} from './ui.js'
export const example='午饭点外卖总是没菜，坐了一下午有点僵，睡前总忍不住刷手机。'
export const examples={nut:'我忙起来总是忘记喝水。',mov:'我今天坐了一下午，肩膀有点僵，还得接着开会。',rec:'睡前总忍不住刷手机，我想早点放下。'}
export const notices={
 urgent:'请现在联系当地急救服务。在中国内地请拨打 120，请身边的人帮忙。',
 pause:'这件事先停下来。请及时联系医务人员，确认适合你的处理方式。',
 listen:'我听着。今天可以只说说，不用安排任务。',
 clarify:'你最想先让一天里的哪个时刻轻松一些？',
 other:'你想帮家人。可以聊聊怎么支持对方，打卡和感受需要由本人确认。'
}
const rateButtons=(op,i,val,from=labels)=>`<div class="rates">${from.map((title,n)=>btn(op,`${title}${from===labels?`<small>${n+1} 分</small>`:''}`,'rate',i+':'+(n+1),`aria-pressed="${val===n+1}"`)).join('')}</div>`
export function goBack(text='返回首页'){return btn('home',icon('back',16)+text,'back')}
export function home(s){
 const snapshots=latest(s.rounds)[s.today]||{}, p=s.plan
 const open=s.rounds.find(r=>r.stage!=='closed')
 const recent=s.rounds.find(r=>r.stage==='closed')
 const engines=dims.map(k=>{
    const v=snapshots[k]?.value
    return btn('example',`${art(k)}<b>${names[k]}</b><span class="stars" aria-label="${v?v+'分':'未评分'}">${v?[1,2,3].map(i=>`<span class="${v>=i?'solid':''}">${icon('star',13)}</span>`).join(''):'—'}</span>`,'engine '+k,k,`aria-label="${names[k]} ${v?v+'分':'未评分'}，填入例句"`)
 }).join('')
 const history=open?arrow('resume',`<b>继续上次打卡</b><small> · ${open.items.filter(i=>i.doneAt).length} / ${open.items.length} 件</small>`,open.id,'rowbtn pin'):''
 return `<div class="line"><div class="step">今日手记</div>${btn('about','三档自评说明','link compact')}</div>
 <h1>今天，想改善点什么？</h1><p class="sub">像跟朋友聊天那样，说一句就好。</p>
 <div class="engines">${engines}</div>
 <div class="between soft"><span>点一个维度填入例句</span><span>— 未自评</span></div>
 ${history}
 <label class="sect" for="sharing">${icon('edit',16)} 今日日记</label>
 <div class="field"><textarea id="sharing" maxlength="500" rows="3" placeholder="例如，坐了一下午，有点僵，还得接着开会…" aria-describedby="privacy">${esc(s.draft)}</textarea>
 <div class="line"><div class="voice">${btn('mic',icon('mic',16)+'说一句','pill') || ''}${btn('file',icon('file',17),'square','','aria-label="选择录音" hidden')}<meter id="level" min="0" max="100" hidden></meter></div><span class="soft" id="length">${s.draft.length} / 500</span></div>
 <p id="micNote" role="status"></p></div>
 <div class="line try">${btn('triple',icon('swap',15)+' 用这三件事试一轮','link') }${btn('erase','清空','minor compact')}</div>
 ${btn('interpret','看看能为你做什么 '+icon('arrow',19),'primary')}
 <p id="privacy" class="fine center">${s.configured?'提交的文字会发给模型，请只用虚构内容。':'模型未配置，可在内容库手动选择。'}<br>${s.hosted?(window.BedsideVoiceApi?'录音上传转写。服务器只保存打卡与计划。':'语音可能使用浏览器厂商服务。服务器保存打卡与计划。'):'本机只留打卡与计划，不保存日记原文。'}</p>
 ${p?`<section class="box"><div class="line"><h2>${p.time} · ${p.end<s.today?'七天回顾':'每天一件'}</h2>${btn('unplan','移除','link compact')}</div><p>${planText(s.rules,p)}</p>
 <p class="fine">${formatDay(p.start)} – ${formatDay(p.end)} · 只在首页展示，不推送</p>
 ${p.end<s.today?btn('week','看看这周的感受','alt'):btn('repeat','开始今天的计划','alt')}</section>`:''}
 ${recent?arrow('result','最近一轮 · 查看反馈',recent.id):''}
 <div class="line foot">${btn('about','模型与记录','link compact') }${btn('help','急需求助','link compact warn')}</div>`
}

export function message(s){
 const m=s.review, urgent=m.status==='urgent', safe=urgent||m.status==='pause'
 const title={listen:'我在听',other:'想帮家人一把',clarify:'再说一点就好',urgent:'请立即求助',pause:'先暂停打卡'}[m.status]
 return `${goBack()}${head(safe?'先照顾好自己':'说一句',title)}
 <section class="box talk ${safe?'danger':''}"><p>${esc(m.words||notices[m.status])}</p></section>
 ${urgent?'<a class="primary" href="tel:120">拨打 120（中国内地）</a>':''}
 ${!safe?btn('edit',m.status==='clarify'?'补充这句话':'接着说','alt'):''}
 ${btn('fresh','结束这次分享','plain')}
 ${source(m)}`
}
function source(m){
 return m?.model?`<p class="fine center">本轮理解 · ${esc(m.model)}${m.receipt?.trace?' · '+m.receipt.trace.slice(0,6):''}</p>`:''
}
export function confirmView(s){
 const m=s.review
 return `${goBack('返回修改')}${head('先听懂 · 再动手','我听到的是…')}
 <div class="quote">${esc(m.words||'你想先从“'+s.rules[m.items[0].code].direction+'”开始。')}</div>
 <h2>在这件事上，你现在离自己想要的状态有多近？</h2>
 <p class="fine">预选只是建议，点选可改，再次点击取消选择。留空也能开始。</p>
 ${m.items.map((it,i)=>{
 const rule=s.rules[it.code]
 return `<section class="box ${rule.engine}"><div class="line">${tag(rule.engine)}${i>0?btn('first','先做这件','link compact',i):'<small>先做这一件</small>'}</div>
 <p class="orig">“${esc(it.quote)}”</p><b>${esc(rule.direction)}</b>
 ${rateButtons('before',i,it.initial)}</section>`
 }).join('')}
 ${btn('lock','确认，给我一件事','primary')}
 <div class="pair">${btn('unscored','不评分，直接看动作') }${btn('edit','改一下原话')}</div>
 <p class="fine center">确认后将本轮选择记在${s.hosted?'服务器上的当前档案中':'这台电脑上'}。</p>${source(m)}`
}

export function work(s,r){
 const i=r.items[r.index], rule=s.rules[i.code], item=action(s.rules,i), doing=r.stage==='doing'
 const seq=`<div class="line"><span class="step">第 ${r.index+1} 件 · 共 ${r.items.length} 件</span>${btn('hold','先到这里','link compact')}</div>`
 if(r.stage==='between'){
    return `${seq}${head(i.skipped?'先放一放':'这一件已记下',i.skipped?'这次先跳过。':i.feedback==='same'?'感受没变，也做到了。':'你感觉更接近目标了。')}
    <p class="sub">下一件和${names[r.items[r.index+1].engine]}有关。你愿意继续吗？</p>
    ${btn('event','看看下一件','primary','next') }${btn('hold','先看本轮进度','plain')}${journal(r,s.rules)}`
 }
 if(r.stage==='rating'){
    return `<div class="line">${tag(i.engine)}${stamp()}</div><h1>“${esc(item.title)}”完成了。</h1>
    <h2>和刚才比，离你想要的状态有多近？</h2>
    <p class="sub">${esc(rule.direction)}。${i.initial?'开始时选了「'+labels[i.initial-1]+'」。':'这次只记感受。'}没变化也算完成。</p>
    ${rateButtons('after',0,s.after,i.initial?labels:['更远了','没变化','更近了'])}
    <div class="gap"></div>
    ${btn('rate','记录这次感受','primary','',s.after?'':'disabled')}
    <div class="pair">${btn('hold','稍后再评') }${btn('event','更不舒服了','minor warn','worse')}</div>
    ${journal(r,s.rules)}`
 }
 return `${seq}<h1>${esc(i.planned||i.alt?rule.direction:rule.goal)}</h1>
 <p class="sub">${esc(s.intros[r.id]?.[r.index]||(i.planned?'按自己的节奏，舒服最重要。':i.alt?'换一个更容易的做法。':rule.direction+'。'))}</p>
 <section class="task ${rule.engine}"><div class="line">${tag(i.engine)}<span class="duration">${icon('clock',15)} 约 ${item.seconds} 秒</span></div>
 <div class="poster">${art(i.engine)}<div><span>${doing?'已收下，做完再打卡':'今天这一件'}</span><h2>${esc(item.title)}</h2></div></div>
 <p>${esc(item.action)}</p><p class="criterion">${icon('check',17)}${esc(item.done)}</p>
 ${window.speechSynthesis?btn('read',icon('speaker',17)+' 听动作','link compact'):''}</section>
 ${btn('event',doing?'做完了，打卡':'收下，去做','primary',doing?'finish':'accept')}
 <div class="pair">${!i.fixed&&!doing?btn('event',icon('swap',16)+(i.alt?'换回原动作':'换个做法'),'minor','swap'):''}${btn('event','跳过这一件','minor','skip')}</div>
 <div class="pair">${btn('event','不舒服，先停下','minor warn','worse') }${btn('help','急需求助','minor warn')}</div>
 ${r.items.length>1?journal(r,s.rules):''}`
}
export function planText(rules,p){
 const a=rules[p.code]
 return p.alt?a.choices[1].action:a.plan
}
export function results(s,r){
 const done=r.items.filter(i=>i.doneAt), closed=r.stage==='closed', risk=danger(r)
 const options=r.items.map((it,n)=>({it,n})).filter(x=>x.it.feedback&&x.it.feedback!=='worse')
 const selected=options.find(o=>o.n===s.selection)||options[0]
 let plan=''
 if(selected&&!risk&&closed){
   const {it,n}=selected
   const time=s.time||s.rules[it.code].time
   plan=`<section class="box plan">
   <h2>接下来七天，每天一件</h2>
   ${options.length>1?`<label class="line">从做过的事里选<select id="planItem">${options.map(o=>`<option value="${o.n}" ${o.n===n?'selected':''}>${esc(action(s.rules,o.it).title)}</option>`).join('')}</select></label>`:''}
   <label class="line">留个时间<input id="planTime" type="time" required value="${esc(time)}"></label>
   <p>${esc(planText(s.rules,it))}</p>
   <p class="fine">以方便、舒适为前提。七天后回看感受，再决定保持或调整。${s.plan?'保存会替换当前计划。':''}只在首页显示，不会自动提醒。</p>
   ${btn('savePlan',s.plan?'更新首页计划':'放到首页','alt',n)}</section>`
 }
 return `${goBack()}<div class="line"><div class="step">打卡反馈</div>${done.length&&!risk?stamp('记'):''}</div>
 <h1>${risk?'先停下来，照顾好自己。':complete(r)?'这一轮，做完了。':done.length?'先记到这里。':'这次先到这里。'}</h1>
 ${risk?`<p class="note danger">你现在还好吗？暂停动作和计划。如果不适持续、加重或影响日常活动，请及时就医。</p>${btn('help','查看紧急求助','alt')}`:`<p class="sub">本轮完成 ${done.length} / ${r.items.length} 件。${done.some(i=>i.feedback==='same')?'感觉和刚才一样，完成印记也保留。':''}</p>`}
 ${!closed?`${btn('resume',r.stage==='rating'?'补上感受':'继续这一轮','primary',r.id)}${btn('event','结束本轮','plain','end')}`:''}
 ${journal(r,s.rules)}
 ${done.length&&!risk?`<div class="sect">这件事对你有什么帮助</div>${done.map(i=>`<div class="benefit ${i.engine}">${art(i.engine)}<div><b>${esc(action(s.rules,i).title)}</b><p>${esc(action(s.rules,i).benefit)}</p><small>${i.feedback?({same:'感受没变',better:'感觉更近了'})[i.feedback]:'待反馈'}</small></div></div>`).join('')}
 <p class="fine">这些是习惯上的可能帮助。自评反映自己的感受，不能判定体质或疾病变化。</p>`:''}
 ${plan}
 ${!risk&&done.length?notice('如果不适没有缓解或越来越重，暂停计划并及时就医。'):''}
 ${btn('week','查看周报','alt') }${btn('fresh','回到首页','plain')}`
}
