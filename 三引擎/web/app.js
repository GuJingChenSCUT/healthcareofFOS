import {guard} from './guard.js'
import {$,esc,logo,icon,btn,head,art,tag,formatDay,weekday,offset,action} from './ui.js'
import {example,examples,home,confirmView,work,results,notices} from './pages.js'
import {week,library,storyList,detail} from './more.js'

const screen=$('screen'),sheet=$('sheet')
const random=n=>Array.from(crypto.getRandomValues(new Uint8Array(n)),b=>b.toString(16).padStart(2,'0')).join('')
const key='one.family.v1'
function personal(){return {rounds:[],plan:null,draft:'',page:'home',review:null,chat:[],sending:false,lastModel:null,rid:null,week:0,dim:'all',query:'',category:'全部',selection:null,time:null}}
const s={...personal(),today:'',profiles:[],owner:'',rules:{}}
let voice, pending, timer, writing=false, lastSpeech, speechText
const me=()=>s.profiles.find(p=>p.token===s.owner)
const current=()=>s.rounds.find(r=>r.id===s.rid)
function announce(text){
 clearTimeout(timer);$('toast').hidden=false;$('toast').textContent=text
 timer=setTimeout(()=>$('toast').hidden=true,3500)
}
function persist(){
 localStorage.setItem(key,JSON.stringify({profiles:s.profiles,owner:s.owner}))
}
async function api(path,method='GET',body,signal){
 const headers={}
 if(body)headers['Content-Type']='application/json'
 if(['/state','/rounds','/plan','/signals','/interrupt','/words'].some(p=>path.startsWith(p)))headers['X-Profile']=s.owner
 const response=await fetch('/api'+path,{method,headers,body:body?JSON.stringify(body):undefined,signal,cache:'no-store'})
 if(response.status===401){location.replace('/');throw new Error('请重新进入。')}
 const data=await response.json()
 if(!response.ok){
    const err=new Error(typeof data.detail==='string'?data.detail:'没有保存，请核对输入再试。')
    err.status=response.status
    throw err
 }
 return data
}
async function reload(){
 const owner=s.owner
 let paused=false
 try{paused=!!localStorage.getItem('one.pause.'+owner)}catch{}
 if(paused)await pauseJournal()
 const data=await api('/state')
 if(s.owner===owner){
   Object.assign(s,data)
   if(paused){s.plan=null;for(const r of s.rounds){r.planBlocked=true;if(r.stage!=='closed')Object.assign(r,{stage:'closed',reason:'stop'})}}
 }
}
function cancel(){
 if(pending){pending.abort();pending=null;s.sending=false}
 voice?.cancel('已停止收音。')
 window.speechSynthesis?.cancel()
 lastSpeech=null
}
function show(title,html){
 $('toast').hidden=true
 sheet.innerHTML=`<div class="line sheetHead"><h2 id="sheetTitle">${title}</h2>${btn('dismiss',icon('close'),'square','','aria-label="关闭"')}</div>${html}`
 if(!sheet.open)sheet.showModal()
 sheet.scrollTop=0
}
function sizeDraft(field){
 $('length').textContent=field.value.length+' / 500'
 $('length').hidden=field.value.length<400
 if($('thread')){field.style.height='auto';field.style.height=Math.min(field.scrollHeight,105)+'px'}
}
function mountVoice(){
 if(!window.createBedsideVoice)return
 const mic=screen.querySelector('[data-op="mic"]'),file=screen.querySelector('[data-op="file"]'),field=$('sharing'),note=$('micNote')
 const send=screen.querySelector('[data-op="interpret"]')
 const changed=()=>{
    const active=voice.phase
    mic.innerHTML=active?icon('stop',14)+(active==='listening'?'说完了':'取消'):icon('mic',16)+'说一句'
    send.disabled=!!active
    file.hidden=!voice.canPick||!!active
 }
 voice=window.createBedsideVoice({level:$('level'),changed,hint:t=>note.textContent=t,submit:t=>{
    if(!field.isConnected)return
    field.value=s.draft=t
    sizeDraft(field)
    note.textContent='已转写，请核对后再提交。'
 }})
 changed()
}
function read(){
 if(lastSpeech){lastSpeech=null;speechSynthesis.cancel();updateRead();return}
 const a=action(s.rules,current().items[current().index])
 speechText=new SpeechSynthesisUtterance(a.action+a.done)
 speechText.lang='zh-CN';speechText.rate=.94
 const line=lastSpeech=speechText
 line.onend=line.onerror=()=>{if(lastSpeech===line){lastSpeech=null;updateRead()}}
 speechSynthesis.speak(line);updateRead()
}
function updateRead(){
 const button=screen.querySelector('[data-op="read"]')
 if(button)button.innerHTML=icon('speaker',17)+(lastSpeech?' 停止朗读':' 听动作')
}
function render(keep=false){
 const y=screen.scrollTop
 cancel()
 const date=s.today
 $('header').innerHTML=`<div class="brand">${logo}<span>就这一件</span></div>
 <div class="profile">${btn('help','立即求助','link warn')}${btn('family',esc(Array.from(me().name)[0]),'avatar','','aria-label="个人中心与家庭组"')}</div>`
 const active=['week','library'].includes(s.page)?s.page:'home'
 $('nav').innerHTML=[['home','首页','home'],['week','周报','week'],['library','内容库','book']].map(([id,n,k])=>btn(id,icon(k,21)+n,'navitem','',active===id?'aria-current="page"':'')).join('')
 const views={home,confirm:confirmView,week,library,work:t=>work(t,current()),result:t=>results(t,current())}
 screen.classList.toggle('chatting',s.page==='home'&&(s.chat.length>0||s.sending))
 screen.innerHTML=views[s.page](s)
 if($('sharing')){mountVoice();sizeDraft($('sharing'))}
 const thread=$('thread')
 if(thread)thread.scrollTop=thread.scrollHeight
 if(!keep)screen.focus({preventScroll:true})
 screen.scrollTop=keep?y:0
}
function go(page,keep=false){
 if(s.page==='confirm'&&page!=='confirm')resetOffer()
 s.page=page
 if(sheet.open&&$('sheetTitle')?.textContent!=='紧急求助')sheet.close()
 render(keep)
}
function family(){
 const days=new Set(s.rounds.flatMap(r=>r.items.map(i=>i.doneAt?.slice(0,10)).filter(Boolean)))
 let streak=0,d=days.has(s.today)?s.today:offset(s.today,-1)
 while(days.has(d)){streak++;d=offset(d,-1)}
 show('个人中心',`<div class="box"><h2>${esc(me().name)}</h2><p>连续打卡 <b>${streak}</b> 天　累计 <b>${days.size}</b> 天</p></div>
 <div class="sect">家庭组 · 切换本人档案</div>
 ${s.profiles.map((p,n)=>btn('profile',esc(p.name)+(s.owner===p.token?icon('check',18):''),'rowbtn',n)).join('')}
 <form id="member"><div class="line"><input type="text" placeholder="家人的昵称" aria-label="家人的昵称" maxlength="12" required><button class="pill" type="submit">添加成员</button></div></form>
 <p class="fine">共用本浏览器的人都可以切换档案，请让本人操作。清除浏览器数据会失去档案入口。如需删除记录，请先在下方清除。</p>
 ${btn('clearAsk','清除当前成员的记录','plain warn')}
 ${s.gated?btn('logout','退出本次访问','alt'):''}`)
}
async function switchPerson(profile){
 cancel()
 Object.assign(s,personal(),{owner:profile.token})
 persist();sheet.close();screen.textContent='正在打开个人记录…'
 try{await reload();go('home')}catch(e){show('暂时打不开',btn('reload','重新连接','primary'));throw e}
}
function about(){
 show('模型与记录',`<p>家庭主动健康伙伴 · 就这一件</p><p>${s.configured?'已配置模型。':'使用规则匹配，无需模型。'}</p>
 <p>${s.lastModel?'最近一次理解由 '+esc(s.lastModel)+' 完成。':''}有合适的做法就给你看一件。点“收下，去做”才建记录，点“做完了”才算完成。</p>
 <h2>离你想要的状态有多近？</h2>
 <p>1 分还差挺远，2 分有点差距，3 分基本满意。自评由你选择，未选不计分。</p>
 <p>只有本人确认完成才记一件。每个维度只看本轮目标，不能用来判断体质或诊断疾病。</p>
 <p class="fine">${s.hosted?'服务器':'本机'}保存动作、感受、时间与计划，可在个人中心清除。对话只在当前页面内存中。点“新话题”、切换成员或刷新会清空对话。应用不保存原文和录音。${window.BedsideVoiceApi?(s.hosted?'录音会上传到服务器转写。':'语音由本机转写。'):'语音可能使用浏览器厂商服务。'}规则在服务端匹配，选用表达模型时仅传候选开场白。</p>
 ${btn('dismiss','知道了','primary')}`)
}
function pauseJournal(){
 const owner=s.owner
 s.plan=null;s.review=null
 for(const r of s.rounds){
   r.planBlocked=true
   if(r.stage!=='closed')Object.assign(r,{stage:'closed',reason:'stop'})
 }
 const key='one.pause.'+owner
 try{localStorage.setItem(key,'1')}catch{}
 return api('/interrupt','POST').then(()=>{try{localStorage.removeItem(key)}catch{}})
   .catch(()=>{if(owner===s.owner)announce('已在本页暂停，联网后再同步。')})
}
function help(){
 cancel();pauseJournal();go('home')
 show('紧急求助','<p>呼吸困难、胸口压榨感、突然说话不清或一侧无力，请立即求助。即使说话或肢体异常已缓解也要立即求助。</p><a class="primary" href="tel:120">在中国内地拨打 120</a><p class="fine">未自动拨号。请说明地址、主要表现和发作时间。</p>')
}
function recent(){
 return s.chat.slice(-3).map(turn=>{
   const item=turn===s.chat.at(-1)&&s.review?.items[0]
   const offer=item?'展示过的做法是「'+action(s.rules,item).title+'」。':turn.offer
   return {user:turn.user,reply:[turn.reply,offer].filter(Boolean).join(' ').slice(0,240)}
 })
}
function resetOffer(){
 s.review=null
}
function fallback(text,event,items){
 if(event==='present')return '咱们先从这里开始，'+s.rules[items[0].code].goal+'。'
 if(event==='listen')return /累|疲惫/.test(text)?'你说有点累了。嗯，我陪你待一会儿。':notices.listen
 if(event==='clarify'&&/累|疲惫/.test(text))return '今天挺累的。哪一段最费劲呀？'
 return notices[event]||notices.clarify
}
async function interpret(){
 if(!s.draft.trim()){ $('sharing').focus();return }
 if(s.draft.trim().length>500){announce('一次可以发 500 字。');return}
 const text=s.draft.trim(),history=recent()
 const immediate=guard.needsHelp(text), advice=guard.caution(text)
 if(immediate||advice){
   s.review=null
   if(!guard.aboutAnother(text))pauseJournal()
   s.chat.push({user:text,status:immediate?'urgent':'pause',reply:immediate?notices.urgent:advice.text})
   s.draft='';go('home');return
 }
 s.sending=true
 go('home')
 const job=pending=new AbortController()
 const limit=setTimeout(()=>job.abort(),45000)
 try{
   const res=await api('/signals','POST',{text,history},job.signal)
   if(pending!==job)return
   if(['urgent','pause'].includes(res.status)&&!guard.aboutAnother(text))pauseJournal()
   const items=res.signals.map((a,i)=>({code:a.code,quote:a.quote,hint:a.level_hint,initial:null,alt:res.cards[i].alternate,fixed:res.cards[i].alternate}))
   const event=items.length?'present':res.status
   let words=res.words
   if(!words&&!['urgent','pause'].includes(event)){
     const first=items[0]
     try{
       const w=await api('/words','POST',{event,text,history,code:first?.code,focus:first?.quote},job.signal)
       words=w.text
     }catch(err){
       if(!items.length||job.signal.aborted)throw err
     }
   }
   if(pending!==job)return
   const reply=words||fallback(text,event,items)
   s.chat.push({user:text,reply,status:res.status})
   s.review=items.length?{items,words:reply,id:random(16)}:null
   s.lastModel=res.model||null
   s.draft=''
   s.sending=false
   pending=null
   go('home')
 }catch(err){
   if(pending!==job)return
   s.sending=false
   pending=null
   go('home')
   if(!$('micNote'))return
   $('micNote').textContent=err.status===503?err.message:'这次没收到回复。原话还在，可以直接重试。'
   $('sharing').focus({preventScroll:true})
 }finally{clearTimeout(limit)}
}
function choose(code,alt=false,fixed=false,planned=false){
 const r=s.rules[code]
 s.review={items:[{code,alt,fixed,planned,quote:planned?'每日计划 · '+s.plan.time:r.situation,initial:null}],id:random(16),words:planned?(alt?r.choices[1].action:r.plan):'想试试“'+r.direction+'”吗？'}
 s.draft=''
 go('confirm')
}
function updateRound(r){
 s.rid=r.id;s.rounds=[r,...s.rounds.filter(x=>x.id!==r.id)]
 const turn=s.chat.find(t=>t.round===r.id)
 if(turn){
    const done=r.items.filter(i=>i.doneAt).map(i=>action(s.rules,i).title)
    if(done.length)turn.offer='已做完「'+done.join('」「')+'」'
    else if(r.stage==='closed')turn.offer='这次先到这里。'
 }
 s.selection=null;s.time=null
 if(r.reason==='worse'||(r.reason==='stop' && s.plan && (s.plan.rid===r.id ||
   r.items[r.index].planSource===(s.plan.rid||s.plan.start))))s.plan=null
 go(r.stage==='closed'?'result':'work')
}
async function lock(){
 const {id,items}=s.review
 const payload=items.map(({code,alt,fixed,initial,planned})=>({code,alt,fixed,planned,initial}))
 const r=await api('/rounds','POST',{id,items:payload,accept:true})
 if(s.page==='home'){
   s.chat.at(-1).round=r.id
   s.chat.at(-1).offer='收下了「'+action(s.rules,r.items[0]).title+'」'
 }
 resetOffer()
 updateRound(r)
}
async function change(op,fields={}){
 const r=current()
 const res=await api('/rounds/'+r.id+'/events','POST',{version:r.version,op,...fields})
 updateRound(res)
}
async function transact(fn){
 if(writing)return
 writing=true
 const buttons=[...document.querySelectorAll('button:not(:disabled):not([data-op=help])')]
 buttons.forEach(b=>b.disabled=true)
 document.body.setAttribute('aria-busy','true')
 try{await fn()}catch(err){
   if(err.status===409||err.status===404){
     await reload()
     if(current())updateRound(current());else go('home')
   }
   announce(err.status?err.message:'连接失败，请重新连接后核对进度。')
 }finally{
   buttons.forEach(b=>{if(b.isConnected)b.disabled=false})
   writing=false;document.body.removeAttribute('aria-busy')
 }
}
function setText(t){s.draft=t;go('home');$('sharing').focus()}
function openRound(id,report){
 s.rid=id;s.selection=null;s.time=null
 if(!current())return go('home')
 go(report||current().stage==='closed'?'result':'work')
}
function rate(value){
 const item=current().items[current().index]
 return change('rate',item.initial?{rating:value}:{feeling:['worse','same','better'][value-1]})
}
function rating(el,i,n){
 const item=s.review.items[i]
 item.initial=item.initial===n?null:n
 for(const b of el.parentElement.children)b.setAttribute('aria-pressed',String(+b.dataset.v.split(':')[1]===item.initial))
}
async function schedule(i){
 const input=$('planTime')
 if(!input.reportValidity())return
 s.plan=await api('/plan','PUT',{rid:s.rid,index:+i,time:input.value})
 go('home');announce(s.chat.length?'计划已保存。点“新话题”可以在首页查看。':'七天计划已放到首页。')
}
async function run(el){
 const {op,v}=el.dataset
 if(op==='help'){help();return}
 if(writing)return
 const [i,n]=v.split(':').map(Number)
 switch(op){
 case 'home':case 'week':case 'library':go(op);break
 case 'about':about();break
 case 'family':if(pending){cancel();go('home')}cancel();family();break
 case 'logout':cancel();await api('/logout','POST');location.replace('/');break
 case 'profile':await transact(()=>switchPerson(s.profiles[i]));break
 case 'clearAsk':show('清除本人的记录？',`<p>会删除「${esc(me().name)}」所有打卡和计划。删除后无法撤销。</p>${btn('clear','确认清除','primary dangerBtn') }${btn('dismiss','保留记录','plain')}`);break
 case 'clear':await transact(async()=>{await api('/state','DELETE');Object.assign(s,personal());go('home');announce('当前成员的记录已清除。')});break
 case 'dismiss':sheet.close();break
 case 'edit':cancel();go('home');$('sharing')?.focus();break
 case 'fresh':s.chat=[];s.lastModel=null;resetOffer();s.draft='';cancel();go('home');break
 case 'erase':setText('');break
 case 'example':setText(examples[v]);break
 case 'triple':setText(example);break
 case 'mic':if(voice?.phase)voice.finish();else voice?.start();break
 case 'file':voice?.start('file');break
 case 'interpret':if(!pending&&!voice?.phase)await interpret();break
 case 'first':{
   s.review.items.unshift(s.review.items.splice(i,1)[0])
   if(s.page==='home')s.chat.at(-1).reply='好，先聊你说的“'+s.review.items[0].quote+'”。'
   render()
   break
 }
 case 'swap':{
   const item=s.review.items[0]
   if(!item.fixed){item.alt=!item.alt;render()}
   break
 }
 case 'decline':
   if(s.page==='home'){
     s.chat.at(-1).offer='先不做这件事。'
     resetOffer()
     go('home')
     $('sharing').focus({preventScroll:true})
   }else{resetOffer();go('home')}
   break
 case 'correct':s.chat.at(-1).status='correcting';go('home');$('sharing').focus();break
 case 'before':rating(el,i,n);break
 case 'after':await transact(()=>rate(n));break
 case 'lock':await transact(lock);break
 case 'event':await transact(()=>change(v));break
 case 'hold':openRound(s.rid,true);break
 case 'result':case 'resume':openRound(v,op==='result');break
 case 'read':read();break
 case 'savePlan':await transact(()=>schedule(v));break
 case 'repeat':choose(s.plan.code,s.plan.alt,s.plan.fixed,true);break
 case 'unplan':await transact(async()=>{await api('/plan','DELETE');s.plan=null;render(true);announce('首页计划已移除。')});break
 case 'moveWeek':s.week=Math.min(0,s.week+i);render(true);break
 case 'thisWeek':s.week=0;render(true);break
 case 'dim':s.dim=v;render(true);break
 case 'category':s.category=v;render(true);break
 case 'all':s.category='全部';s.query='';render();break
 case 'story':show('内容库',detail(i));break
 case 'choose':choose(v);break
 case 'reload':location.reload();break
 }
}
document.addEventListener('click',ev=>{
 const b=ev.target.closest('button[data-op]')
 if(b)run(b).catch(e=>announce(e.status?e.message:'请刷新页面，核对这次操作。'))
})
document.addEventListener('input',ev=>{
 if(ev.target.id==='sharing'){s.draft=ev.target.value;sizeDraft(ev.target)}
 if(ev.target.id==='search'){s.query=ev.target.value;$('stories').innerHTML=storyList(s)}
 if(ev.target.id==='planTime')s.time=ev.target.value
})
document.addEventListener('change',ev=>{
 if(ev.target.id==='planItem'){s.selection=+ev.target.value;s.time=null;render(true);const fold=$('planTime')?.closest('details');if(fold)fold.open=true}
})
document.addEventListener('keydown',ev=>{
 if(ev.target.id==='sharing'&&ev.key==='Enter'&&!ev.shiftKey&&!ev.isComposing){
   ev.preventDefault()
   screen.querySelector('[data-op="interpret"]')?.click()
 }
})
sheet.addEventListener('submit',ev=>{
 ev.preventDefault()
 if(writing)return
 const name=ev.target.querySelector('input').value.trim()
 if(!name)return
 const p={name,token:random(32)}
 s.profiles.push(p)
 transact(()=>switchPerson(p))
})
window.addEventListener('pagehide',cancel)
async function init(){
 try{
   const saved=JSON.parse(localStorage.getItem(key)||'null')
   s.profiles=saved?.profiles||[{name:'我',token:random(32)}];s.owner=saved?.owner||s.profiles[0].token
   persist()
   const [catalog]=await Promise.all([api('/catalog'),reload()])
   Object.assign(s,catalog)
   render()
 }catch{
   screen.innerHTML=head('就这一件','暂时没有连上','请检查网络连接和浏览器的存储权限。')+btn('reload','重新连接','primary')
 }
}
init()
