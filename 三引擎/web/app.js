import {$,esc,logo,icon,btn,head,art,tag,formatDay,weekday,offset,action} from './ui.js'
import {example,examples,home,message,confirmView,work,results,notices} from './pages.js'
import {week,library,storyList,detail} from './more.js'

const screen=$('screen'),sheet=$('sheet')
const random=n=>Array.from(crypto.getRandomValues(new Uint8Array(n)),b=>b.toString(16).padStart(2,'0')).join('')
const key='one.family.v1'
function personal(){return {rounds:[],plan:null,draft:'',page:'home',review:null,after:0,rid:null,week:0,dim:'all',intros:{},query:'',category:'全部',selection:null,time:null}}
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
 if(['/state','/rounds','/plan'].some(p=>path.startsWith(p)))headers['X-Profile']=s.owner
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
 const owner=s.owner,data=await api('/state')
 if(s.owner===owner)Object.assign(s,data)
}
function cancel(){
 pending?.abort();pending=null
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
 const date=s.today
 $('header').innerHTML=`<div class="brand">${logo}<span>三引擎 <em>·</em> 就这一件</span></div>
 <div class="profile"><span>${formatDay(date)} 周${'一二三四五六日'[weekday(date)]}</span>${btn('family',esc(Array.from(me().name)[0]),'avatar','','aria-label="个人中心与家庭组"')}</div>`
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
 if(sheet.open)sheet.close()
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
 show('模型与记录',`<p>家庭主动健康伙伴 · 就这一件</p><p>${s.configured?'已配置模型。提交后以本轮回执为准。':'模型未配置，可从内容库手动选择。'}</p>
 <p>模型从你的话中找出当前目标，动作从规则库选取。每次只展开一张卡，换一个做法也可以。</p>
 <h2>离你想要的状态有多近？</h2>
 <p>1 分还差挺远，2 分有点差距，3 分基本满意。点亮的星对应今天最后一次自评，空白不参与合计。</p>
 <p>只有本人确认完成才记一件。每个维度只看本轮目标，不能用来判断体质或诊断疾病。</p>
 <p class="fine">${s.hosted?'服务器':'本机'}保存动作、感受、时间与计划，可在个人中心清除。应用不保存日记原文与录音。${window.BedsideVoiceApi?(s.hosted?'录音会上传到服务器转写。':'语音由本机转写。'):'语音可能使用浏览器厂商服务。'}提交的文字会发给外部模型，请只用虚构内容。</p>
 ${btn('dismiss','知道了','primary')}`)
}
function help(){
 cancel()
 show('紧急求助',`<p>如果有人严重呼吸困难、昏迷，或突然一侧无力，请立即联系当地急救服务。请身边的人协助。</p><a class="primary" href="tel:120">在中国内地拨打 120</a><p class="fine">拨号由你操作，本页无法确认是否接通。</p>
 ${s.page==='work'?btn('event','中止本轮打卡','alt','stop'):''}`)
}
async function interpret(){
 if(!s.draft.trim()){announce('先写一句，或点上方的维度填入例句。');$('sharing').focus();return}
 if(s.draft.trim().length>500){announce('请将文字缩短到 500 字以内。');return}
 const text=s.draft.trim()
 cancel()
 const job=pending=new AbortController()
 screen.innerHTML=`<div class="loading">${logo}<h2>正在听你说…</h2><p class="sub">先分清此刻想做的事</p>${btn('edit','取消，回去修改','alt')}</div>`
 const limit=setTimeout(()=>{if(pending===job){go('home');announce('模型响应较慢，保留了原话，请重试。')}},45000)
 try{
   const res=await api('/signals','POST',{text},job.signal)
   if(pending!==job)return
   const items=res.signals.map((a,i)=>({code:a.code,quote:a.quote,initial:a.level_hint,alt:res.cards[i].alternate,fixed:res.cards[i].alternate}))
   const event=items.length?'present':res.status
   s.review={...res,items,words:'',id:random(16)}
   if(!['urgent','pause'].includes(event)){
     const words=new AbortController()
     const stop=setTimeout(()=>words.abort(),5000)
     job.signal.addEventListener('abort',()=>words.abort(),{once:true})
     try{
       const first=items[0]
       const r=await api('/words','POST',{event,text:items.length>1?first.quote:text,code:first?.code,focus:first?.quote},words.signal)
       if(pending===job)s.review.words=r.text
     }catch{/* The approved direction and local notices remain available. */}
     finally{clearTimeout(stop)}
   }
   if(pending!==job)return
   pending=null
   if(items.length&&/现在.{0,4}(做什么|怎么办|能做|怎么做)|先给.{0,5}(动作|办法)|不想打分|不评分/.test(text)){
     go('confirm')
     await transact(()=>lock(true))
   }else go(items.length?'confirm':'message')
 }catch(err){
   if(pending===job){
     go('home')
     show('这次没能听清',`<p>${esc(err.status?err.message:'无法连接服务，请检查网络。')}原话还在，未创建动作。</p>${btn('dismiss','返回日记','primary')}${btn('library','先看内容库','plain')}`)
   }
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
 s.after=0;s.selection=null;s.time=null
 if(['stop','worse'].includes(r.reason))s.plan=null
 go(r.stage==='closed'?'result':'work')
}
async function lock(skip){
 const {id,items,words}=s.review
 const payload=items.map(({code,alt,fixed,initial,planned})=>({code,alt,fixed,planned,initial:skip?null:initial}))
 const r=await api('/rounds','POST',{id,items:payload})
 s.intros[id]=[items[0].planned?'':words];s.draft='';s.review=null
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
 const buttons=[...document.querySelectorAll('button:not(:disabled)')]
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
 s.plan=await api('/plan','PUT',{rid:s.rid,index:+i,time:input.value})
 go('home');announce('七天计划已放到首页。')
}
async function run(el){
 const {op,v}=el.dataset
 if(writing)return
 const [i,n]=v.split(':').map(Number)
 switch(op){
 case 'home':case 'week':case 'library':go(op);break
 case 'about':about();break
 case 'help':help();break
 case 'family':if(pending)go('home');cancel();family();break
 case 'logout':cancel();await api('/logout','POST');location.replace('/');break
 case 'profile':await transact(()=>switchPerson(s.profiles[i]));break
 case 'clearAsk':show('清除本人的记录？',`<p>会删除「${esc(me().name)}」所有打卡和计划。删除后无法撤销。</p>${btn('clear','确认清除','primary dangerBtn') }${btn('dismiss','保留记录','plain')}`);break
 case 'clear':await transact(async()=>{await api('/state','DELETE');Object.assign(s,personal());go('home');announce('当前成员的记录已清除。')});break
 case 'dismiss':sheet.close();break
 case 'edit':go('home');$('sharing').focus();break
 case 'fresh':s.review=null;s.draft='';go('home');break
 case 'erase':setText('');break
 case 'example':setText(examples[v]);break
 case 'triple':setText(example);break
 case 'mic':if(voice?.phase)voice.finish();else voice?.start();break
 case 'file':voice?.start('file');break
 case 'interpret':if(!pending&&!voice?.phase)await interpret();break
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
