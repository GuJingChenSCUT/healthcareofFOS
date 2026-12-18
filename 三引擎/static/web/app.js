import {$,esc,logo,icon,btn,head,art,tag,formatDay,weekday,offset,action} from './ui.js'
import {example,examples,home,message,confirmView,work,results,notices} from './pages.js'
import {week,library,storyList,detail} from './more.js'
import {recognize} from './recognize.js'
import {guard} from './guard.js'
import {rules} from './catalog.js'
import {openJournal,journal,today} from './diary.js'
import {speech} from './speech.js'

const screen=$('screen'),sheet=$('sheet')
const random=n=>Array.from(crypto.getRandomValues(new Uint8Array(n)),b=>b.toString(16).padStart(2,'0')).join('')
const key='one.family.v1'
function personal(){return {rounds:[],plan:null,draft:'',page:'home',review:null,after:0,rid:null,week:0,dim:'all',intros:{},query:'',category:'全部',selection:null,time:null}}
const s={...personal(),today:today(),profiles:[],owner:'',rules,persistent:false}
let voice,timer,writing=false,lastSpeech,speechText
const me=()=>s.profiles.find(p=>p.token===s.owner)
const current=()=>s.rounds.find(r=>r.id===s.rid)
function announce(text){
 clearTimeout(timer);$('toast').hidden=false;$('toast').textContent=text
 timer=setTimeout(()=>$('toast').hidden=true,3500)
}
function persist(){
 if(s.persistent)localStorage.setItem(key,JSON.stringify({profiles:s.profiles,owner:s.owner}))
}
async function reload(){
 const owner=s.owner
 let paused=false
 try{paused=!!localStorage.getItem('one.pause.'+owner)}catch{}
 if(paused)await pauseJournal()
 const data=await journal(owner,'load')
 if(s.owner===owner){
   Object.assign(s,data)
   if(paused){s.plan=null;for(const r of s.rounds){r.planBlocked=true;if(r.stage!=='closed')Object.assign(r,{stage:'closed',reason:'stop'})}}
 }
}
function cancel(){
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
function mountVoice(){
 const mic=screen.querySelector('[data-op="mic"]'),field=$('sharing'),note=$('micNote')
 const send=screen.querySelector('[data-op="interpret"]')
 const changed=()=>{
    const active=voice.phase
    mic.innerHTML=active?icon('stop',14)+'说完了':icon('mic',16)+'说一句'
    send.disabled=!!active
 }
 voice=speech({changed,hint:t=>note.textContent=t,submit:t=>{
    if(!field.isConnected)return
    field.value=s.draft=t
    $('length').textContent=t.length+' / 500'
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
 const date=s.today=today()
 $('header').innerHTML=`<div class="brand">${logo}<span>三引擎 <em>·</em> 就这一件</span></div>
 <div class="profile">${btn('help','立即求助','link warn')}${btn('family',esc(Array.from(me().name)[0]),'avatar','','aria-label="个人中心与家庭组"')}</div>`
 const active=['week','library'].includes(s.page)?s.page:'home'
 $('nav').innerHTML=[['home','首页','home'],['week','周报','week'],['library','内容库','book']].map(([id,n,k])=>btn(id,icon(k,21)+n,'navitem','',active===id?'aria-current="page"':'')).join('')
 const views={home,confirm:confirmView,week,library,message,work:t=>work(t,current()),result:t=>results(t,current())}
 screen.innerHTML=views[s.page](s)
 if(s.page==='home')mountVoice()
 if(!keep)screen.focus({preventScroll:true})
 screen.scrollTop=keep?y:0
}
function go(page,keep=false){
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
 <p class="fine">同一浏览器中的档案可以互相切换。${s.persistent?'清除站点数据后，记录将无法恢复。':'当前为临时体验，关闭或刷新页面后记录将丢失。'}</p>
 ${btn('clearAsk','清除当前成员的记录','plain warn')}`)
}
async function switchPerson(profile){
 cancel()
 Object.assign(s,personal(),{owner:profile.token})
 persist();sheet.close();screen.textContent='正在打开个人记录…'
 try{await reload();go('home')}catch(e){show('暂时无法读取档案',btn('reload','重新加载','primary'));throw e}
}
function about(){
 show('规则与记录',`<p>这里用十条内置规则识别饮食、活动和休息习惯。可以试试“我一忙就忘喝水”，或从内容库选一件想做的事。</p>
 <p>规则可能漏掉或误解你的意思。请核对原话和目标，身体不适时先停下并联系专业人员。</p>
 <h2>离你想要的状态有多近？</h2>
 <p>1 分还差挺远，2 分有点差距，3 分基本满意。点亮的星对应今天最后一次自评，空白不参与合计。</p>
 <p>只有本人确认完成才记一件。每个维度只看本轮目标，不能用来判断体质或诊断疾病。</p>
 <p class="fine">文字在浏览器内匹配，不调用外部语言模型。使用语音时，浏览器可能把声音发送给其识别服务。本应用不保存日记原文和录音。</p>
 <p class="fine">${s.persistent?'打卡、感受和计划仅保存在当前浏览器，不跨设备同步。可在个人中心清除。':'浏览器未开启存储，当前记录仅在本页有效。'}</p>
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
 return journal(owner,'interrupt').then(()=>{try{localStorage.removeItem(key)}catch{}})
   .catch(()=>{if(owner===s.owner)announce('已在本页暂停，联网后再同步。')})
}
function help(){
 cancel();pauseJournal();go('home')
 show('紧急求助','<p>呼吸困难、胸口压榨感、突然说话不清或一侧无力，请立即求助。即使说话或肢体异常已缓解也要立即求助。</p><a class="primary" href="tel:120">在中国内地拨打 120</a><p class="fine">未自动拨号。请说明地址、主要表现和发作时间。</p>')
}
async function interpret(){
 if(!s.draft.trim()){announce('先写一句，或点上方的维度填入例句。');$('sharing').focus();return}
 if(s.draft.trim().length>500){announce('请将文字缩短到 500 字以内。');return}
 const text=s.draft.trim()
 cancel()
 const res=recognize(text)
 if(['urgent','pause'].includes(res.status)&&!guard.aboutAnother(text))pauseJournal()
 s.review={...res,id:random(16)}
 if(res.items.length&&/现在.{0,4}(做什么|怎么办|能做|怎么做)|先给.{0,5}(动作|办法)|不想打分|不评分/.test(text)){
   go('confirm')
   await transact(()=>lock(true))
 }else go(res.items.length?'confirm':'message')
}
function choose(code,alt=false,fixed=false,planned=false){
 const r=s.rules[code]
 s.review={items:[{code,alt,fixed,planned,quote:planned?'每日计划 · '+s.plan.time:r.situation,initial:null}],id:random(16),words:planned?(alt?r.choices[1].action:r.plan):'想试试“'+r.direction+'”吗？'}
 s.draft=''
 go('confirm')
}
function updateRound(r){
 s.rid=r.id;s.rounds=[r,...s.rounds.filter(x=>x.id!==r.id)]
 s.after=0;s.selection=null;s.time=null
 if(r.reason==='worse'||(r.reason==='stop' && s.plan && (s.plan.rid===r.id ||
   r.items[r.index].planSource===(s.plan.rid||s.plan.start))))s.plan=null
 go(r.stage==='closed'?'result':'work')
}
async function lock(skip){
 const {id,items,words}=s.review
 const payload=items.map(({code,alt,fixed,initial,planned})=>({code,alt,fixed,planned,initial:skip?null:initial}))
 const r=await journal(s.owner,'start',{id,items:payload})
 s.intros[id]=[items[0].planned?'':words];s.draft='';s.review=null
 updateRound(r)
}
async function change(op,fields={}){
 const r=current()
 const res=await journal(s.owner,'update',{rid:r.id,version:r.version,op,...fields})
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
   announce(err.status?err.message:'保存失败，请检查浏览器存储空间。')
 }finally{
   buttons.forEach(b=>{if(b.isConnected)b.disabled=false})
   writing=false;document.body.removeAttribute('aria-busy')
 }
}
function setText(t){s.draft=t;go('home');$('sharing').focus()}
function openRound(id,report){
 s.rid=id;s.after=0;s.selection=null;s.time=null
 if(!current())return go('home')
 go(report||current().stage==='closed'?'result':'work')
}
function rate(){
 const item=current().items[current().index]
 if(!s.after)return
 return change('rate',item.initial?{rating:s.after}:{feeling:['worse','same','better'][s.after-1]})
}
function rating(el,i,n,after){
 const item=s.review?.items?.[i]
 if(after){s.after=n;$('screen').querySelector('[data-op="rate"]').disabled=false}
 else{item.initial=item.initial===n?null:n;n=item.initial}
 for(const b of el.parentElement.children)b.setAttribute('aria-pressed',String(+b.dataset.v.split(':')[1]===n))
}
async function schedule(i){
 const input=$('planTime')
 if(!input.reportValidity())return
 s.plan=await journal(s.owner,'plan',{rid:s.rid,index:+i,time:input.value})
 go('home');announce('七天计划已放到首页。')
}
async function run(el){
 const {op,v}=el.dataset
 if(op==='help'){help();return}
 if(writing)return
 const [i,n]=v.split(':').map(Number)
 switch(op){
 case 'home':case 'week':case 'library':go(op);break
 case 'about':about();break
 case 'family':cancel();family();break
 case 'profile':await transact(()=>switchPerson(s.profiles[i]));break
 case 'clearAsk':show('清除本人的记录？',`<p>会删除「${esc(me().name)}」所有打卡和计划。删除后无法撤销。</p>${btn('clear','确认清除','primary dangerBtn') }${btn('dismiss','保留记录','plain')}`);break
 case 'clear':await transact(async()=>{await journal(s.owner,'clear');Object.assign(s,personal());go('home');announce('当前成员的记录已清除。')});break
 case 'dismiss':sheet.close();break
 case 'edit':go('home');$('sharing').focus();break
 case 'fresh':s.review=null;s.draft='';go('home');break
 case 'erase':setText('');break
 case 'example':setText(examples[v]);break
 case 'triple':setText(example);break
 case 'mic':if(voice?.phase)voice.finish();else voice?.start();break
 case 'interpret':if(!voice?.phase)await interpret();break
 case 'first':s.review.items.unshift(s.review.items.splice(i,1)[0]);s.review.words='';render();break
 case 'before':rating(el,i,n,false);break
 case 'after':rating(el,i,n,true);break
 case 'lock':case 'unscored':await transact(()=>lock(op==='unscored'));break
 case 'event':await transact(()=>change(v));break
 case 'rate':await transact(rate);break
 case 'hold':openRound(s.rid,true);break
 case 'result':case 'resume':openRound(v,op==='result');break
 case 'read':read();break
 case 'savePlan':await transact(()=>schedule(v));break
 case 'repeat':choose(s.plan.code,s.plan.alt,s.plan.fixed,true);break
 case 'unplan':await transact(async()=>{await journal(s.owner,'unplan');s.plan=null;render(true);announce('首页计划已移除。')});break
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
 if(ev.target.id==='sharing'){s.draft=ev.target.value;$('length').textContent=s.draft.length+' / 500'}
 if(ev.target.id==='search'){s.query=ev.target.value;$('stories').innerHTML=storyList(s)}
 if(ev.target.id==='planTime')s.time=ev.target.value
})
document.addEventListener('change',ev=>{
 if(ev.target.id==='planItem'){s.selection=+ev.target.value;s.time=null;render(true)}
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
 let saved
 try{
   saved=JSON.parse(localStorage.getItem(key)||'null')
   localStorage.setItem(key+'.probe','1')
   localStorage.removeItem(key+'.probe')
   s.persistent=await openJournal()
 }catch{s.persistent=false}
 s.profiles=saved?.profiles?.filter(p=>typeof p?.name==='string'&&/^[a-f0-9]{64}$/.test(p.token))||[]
 if(!s.profiles.length)s.profiles.push({name:'我',token:random(32)})
 s.owner=s.profiles.some(p=>p.token===saved?.owner)?saved.owner:s.profiles[0].token
 try{persist();await reload();render()}catch{
   screen.innerHTML=head('就这一件','暂时读不到记录','请检查浏览器存储权限及剩余空间。')+btn('reload','重新加载','primary')
 }
}
init()
