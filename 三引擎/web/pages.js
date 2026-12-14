import {esc,icon,art,dims,names,tag,btn,arrow,head,stamp,labels,formatDay,journal,action,complete,danger} from './ui.js'
export const example='午饭点外卖总是没菜，坐了一下午有点僵，睡前总忍不住刷手机。'
export const examples={nut:'我忙起来总是忘记喝水。',mov:'我今天坐了一下午，肩膀有点僵，还得接着开会。',rec:'睡前总忍不住刷手机，我想早点放下。'}
export const notices={
 urgent:'请现在联系当地急救服务。在中国内地请拨打 120，请身边的人帮忙。',
 pause:'这件事需要医务人员帮忙判断，建议及时联系他们。你也可以继续跟我说说最担心的地方。',
 listen:'嗯，我在听。慢慢说就好。',
 clarify:'我在。你可以按自己的节奏慢慢聊。',
 other:'你惦记着家人。咱们可以聊聊，怎样陪着对方会更自在。'
}
const rateButtons=(op,i,val,from=labels)=>`<div class="rates">${from.map((title,n)=>btn(op,`${title}${from===labels?`<small>${n+1} 分</small>`:''}`,'rate',i+':'+(n+1),`aria-pressed="${val===n+1}"`)).join('')}</div>`
export function goBack(text='返回首页'){return btn('home',icon('back',16)+text,'back')}

// A little ink and morning light on the page.
const morning=`<svg class="morning" viewBox="0 0 196 112" aria-hidden="true" fill="none" stroke-linecap="round" stroke-linejoin="round">
 <circle cx="125" cy="42" r="31" fill="#f6ddb0"/>
 <path fill="#e2e7d4" d="M26 92c8-13 34-5 61-7 45-2 62-6 87 6-17 11-125 15-148 1"/>
 <g stroke="#446d55" stroke-width="2.1">
 <path fill="#fffdf7" d="M118 51q33-9 22 13-5 10-23 12l-1-7q15-1 17-10 1-5-14-1z"/>
 <path fill="#96bf9e" d="M49 45q2 36 17 44 17 5 37-1 14-7 17-43Z"/>
 <ellipse cx="84.5" cy="45" rx="35.5" ry="6.7" fill="#fffdf4"/>
 <path d="M55 48q29-7 59 0" fill="#deb268" stroke="#ac824c" stroke-width="1.4"/>
 <path d="M58 58q2 11 6 16" stroke="#fff9e3" stroke-width="3"/>
 <path stroke="#e4ae6a" d="M79 34C69 26 91 19 79 10M93 33q-5-4 0-10"/>
 <path d="M127 90q34-19 42-50M147 73l3-21M154 63l16-3"/>
 <path fill="#7da382" d="M150 65q-14-12-4-23 9 5 4 23ZM165 51q-2-18 14-23 0 13-14 23ZM156 63q10-14 25-6-8 11-25 6Z"/>
 <path fill="#c6dac2" d="M142 80q13-13 27-5-7 9-27 5Z"/>
 </g><path d="M32 44v10m-5-5h10m3-17v4m-2-2h4" stroke="#b36141" stroke-width="2"/>
 </svg>`

function composer(s,chat){
 const privacy=s.offline?'文字在本页处理，语音可能使用浏览器服务。':s.configured?'文字会发送给外部模型，请用虚构内容体验。':'模型暂未连接，可以先看看内容库。'
 return `<div class="composer">
 <div class="field">
 <textarea id="sharing" rows="${chat?1:3}" maxlength="500" aria-label="想说的话" placeholder="${chat?'接着聊…':'比如，今天下班好累……'}" aria-describedby="privacy">${esc(s.draft)}</textarea>
 <div class="line"><div class="voice">${btn('mic',icon('mic',16)+'说一句','pill') }${btn('file',icon('file',17),'square','','aria-label="选择录音" hidden')}<meter id="level" min="0" max="100" hidden></meter></div>
 <span class="soft" id="length" ${s.draft.length<400?'hidden':''}>${s.draft.length} / 500</span>
 ${btn('interpret','发送 '+icon('arrow',17),'primary send')}</div>
 <p id="micNote" role="status"></p></div>
 <div id="privacy" class="fine">${chat?'':privacy}${btn('about',chat?'对话与隐私':'了解详情','link compact')}</div>
 </div>`
}
function entry(s){
 const p=s.plan, open=s.rounds.find(r=>r.stage!=='closed'), recent=s.rounds.find(r=>r.stage==='closed')
 return `<div class="welcome">
 ${morning}
 <h1>今天，感觉怎么样？</h1>
 <p class="sub">可以只聊聊，也可以一起找件小事试试。</p>
 </div>${composer(s,false)}
 <div class="examples">${dims.map((k,i)=>btn('example',art(k)+['忙忘了喝水','坐久了','睡前刷手机'][i],'example '+k,k)).join('')}</div>
 ${open?arrow('resume',`<b>接着做上次那件事</b><small> · ${esc(action(s.rules,open.items[open.index]).title)}</small>`,open.id,'rowbtn pin'):''}
 ${p?`<section class="box"><div class="line"><h2>${p.time} · ${p.end<s.today?'七天回顾':'每天一件'}</h2>${btn('unplan','移除','link compact')}</div><p>${esc(planText(s.rules,p))}</p>
 <p class="fine">${formatDay(p.start)} – ${formatDay(p.end)} · 只在首页展示，不推送</p>
 ${p.end<s.today?btn('week','看看这周的感受','alt'):btn('repeat','看看今天这件事','alt')}</section>`:''}
 ${recent?arrow('result','上次的感受',recent.id):''}
 <div class="foot line">${btn('triple','用三件事试一轮','link compact') }${btn('help','紧急求助','link compact warn')}</div>`
}

function preview(s){
 const m=s.review, it=m.items[0], r=s.rules[it.code], a=action(s.rules,it)
 return `<section class="offer ${r.engine}">
 <div class="line"><h2>${art(r.engine)}${esc(a.title)}</h2><span class="duration">${icon('clock',14)}约 ${a.seconds} 秒</span></div>
 <p>${esc(a.action)}</p>
 <p class="criterion">${icon('check',16)}${esc(a.done)}</p>
 <div class="line choices">${btn('lock','收下，去做','primary start')}
 ${it.fixed||it.planned?'':btn('swap',icon('swap',14)+(it.alt?'换回原做法':'换个做法'),'link')}
 ${btn('decline','先不做','minor')}</div>
 <details class="preferences"><summary>${m.items.length>1?'调整先后顺序或记录自评':'记录一下现在的感受'} <small>可选</small></summary>
 <h3>在这件事上，你现在离自己想要的状态有多近？</h3>
 <p class="fine">点选后随开始保存，再点一次可取消。留空就不计分。</p>
 ${m.items.map((item,i)=>{
 const rule=s.rules[item.code]
 return `<div class="option ${rule.engine}"><div class="line">${tag(rule.engine)}${i>0?btn('first','先做这件','link compact',i):''}</div>
 <p>${esc(rule.direction)}</p>
 ${item.hint?`<small>听上去像“${labels[item.hint-1]}”，由你来选。</small>`:''}
 ${rateButtons('before',i,item.initial)}</div>`
 }).join('')}</details></section>`
}
export function home(s){
 if(!s.chat.length&&!s.sending)return entry(s)
 const urgent=!s.sending&&s.chat.at(-1)?.status==='urgent'
 return `<div class="threadTop line">${s.rounds.some(r=>r.stage!=='closed')&&!urgent&&!s.sending&&s.chat.at(-1)?.status!=='pause'?btn('resume','继续上次打卡','link compact',s.rounds.find(r=>r.stage!=='closed').id):'<span>这次对话</span>'}${btn('fresh',icon('plus',15)+'新话题','link compact')}</div>
 <div id="thread" role="log" aria-live="polite">
 ${s.chat.map(({user,reply,status,offer})=>`<div class="turn">
 <div class="bubble"><p>${esc(user)}</p></div>
 <div class="answer ${status==='urgent'?'danger':''}"><p>${esc(reply)}</p>${offer?`<small>${esc(offer)}</small>`:''}</div>
 </div>`).join('')}
 ${s.sending?`<div class="bubble"><p>${esc(s.draft.trim())}</p></div><div class="line waiting" role="status">正在听你说…${btn('edit','取消','link')}</div>`:urgent?'<a class="primary" href="tel:120">拨打 120（中国内地）</a>':s.review?.items.length?preview(s):''}
 </div>
 ${s.sending?'':urgent?btn('correct','我想更正刚才的话','plain'):composer(s,true)}`
}
export function confirmView(s){
 return `${goBack()}<p class="sub">${esc(s.review.words)}</p>${preview(s)}`
}

export function work(s,r){
 const i=r.items[r.index], rule=s.rules[i.code], item=action(s.rules,i), doing=r.stage==='doing'
 const seq=`<div class="line"><span class="step">${r.items.length>1?'第 '+(r.index+1)+' 件 · 共 '+r.items.length+' 件':'就这一件'}</span>${btn('hold','先到这里','link compact')}</div>`
 if(r.stage==='between'){
    return `${seq}${head(i.skipped?'先放一放':'已记下',i.skipped?'这次先跳过。':i.feedback==='same'?'感受没变，也做到了。':'你感觉更接近目标了。')}
    <p class="sub">下一件和${names[r.items[r.index+1].engine]}有关。愿意接着试吗？</p>
    ${btn('event','看看下一件','primary','next') }${btn('hold','先看本轮进度','plain')}`
 }
 if(r.stage==='rating'){
    return `<div class="line">${tag(i.engine)}${stamp()}</div><h1>“${esc(item.title)}”完成了。</h1>
    <p class="sub">${i.initial?'开始时选了「'+labels[i.initial-1]+'」。':''}没变化也算完成。</p>
    <h2>和刚才比，离你想要的状态有多近？</h2>
    ${rateButtons('after',0,null,i.initial?labels:['更远了','没变化','更近了'])}
    <div class="pair">${btn('hold','先不评') }${btn('event','更不舒服了','minor warn','worse')}</div>`
 }
 return `${seq}<section class="task ${rule.engine}"><div class="line">${tag(i.engine)}<span class="duration">${icon('clock',15)} 约 ${item.seconds} 秒</span></div>
 <div class="poster">${art(i.engine)}<div><span>${doing?'按自己的节奏来':'今天这一件'}</span><h2>${esc(item.title)}</h2></div></div>
 <p>${esc(item.action)}</p><p class="criterion">${icon('check',17)}${esc(item.done)}</p>
 ${window.speechSynthesis?btn('read',icon('speaker',17)+' 听动作','link compact'):''}</section>
 ${btn('event',doing?'做完了，打卡':'收下，去做','primary',doing?'finish':'accept')}
 <div class="pair">${!i.fixed&&!doing?btn('event',icon('swap',16)+(i.alt?'换回原动作':'换个做法'),'minor','swap'):''}${btn('event','跳过这一件','minor','skip')}
 ${btn('event','不舒服，先停下','minor warn','worse') }</div>
 <div class="center">${btn('help','紧急求助','link compact warn')}</div>`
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
   plan=`<details class="fold"><summary>把这件事放进接下来七天</summary><section class="box plan">
   ${options.length>1?`<label class="line">从做过的事里选<select id="planItem">${options.map(o=>`<option value="${o.n}" ${o.n===n?'selected':''}>${esc(action(s.rules,o.it).title)}</option>`).join('')}</select></label>`:''}
   <label class="line">留个时间<input id="planTime" type="time" required value="${esc(time)}"></label>
   <p>${esc(planText(s.rules,it))}</p>
   <p class="fine">以方便、舒适为前提。七天后回看感受，再决定保持或调整。${s.plan?'保存会替换当前计划。':''}只在首页显示，不会自动提醒。</p>
   ${btn('savePlan',s.plan?'更新首页计划':'放到首页','alt',n)}</section></details>`
 }
 const progress=Object.keys(r.initial).length||r.items.length>1
 return `<div class="line"><span class="step">${risk?'先暂停':'本轮记录'}</span>${done.length&&!risk?stamp('记'):''}</div>
 <h1>${risk?'先停下来，照顾好自己。':complete(r)?'这一轮，做完了。':done.length?'先记到这里。':'这次先到这里。'}</h1>
 ${risk?`<p class="note danger">你现在还好吗？动作和计划先暂停。如果不适持续、加重或影响日常活动，请及时就医。</p>${btn('help','查看紧急求助','alt')}`:`<p class="sub">${r.items.length>1?'本轮完成 '+done.length+' / '+r.items.length+' 件。':''}${done.some(i=>i.feedback==='same')?'感觉和刚才一样，做过的这件事也算数。':''}</p>`}
 ${done.length&&!risk?done.map(i=>`<div class="benefit ${i.engine}">${art(i.engine)}<div><b>${esc(action(s.rules,i).title)}</b><p>${esc(action(s.rules,i).benefit)}</p><small>${i.feedback?({same:'感受没变',better:'感觉更近了'})[i.feedback]:'待反馈'}</small></div></div>`).join(''):''}
 ${!closed?`${btn('resume',r.stage==='rating'?'补上感受':'继续这一轮','alt',r.id)}${btn('event','结束本轮','plain','end')}`:''}
 ${progress?`<details class="fold"><summary>查看打卡前后</summary>${journal(r,s.rules)}</details>`:''}
 ${plan}
 <div class="gap"></div>
 ${btn('home',s.chat.length?'回去聊聊':'回到首页','primary')}
 ${btn('week','查看周报','plain')}`
}
