<script setup>
import { ref, computed, onMounted, nextTick } from 'vue'
import { Button as VButton } from 'vant'
import StatePanel from './StatePanel.vue'
let assessment
const pairedEvent=ref('')
const props=defineProps({session:Function})
let [token,device]=props.session()
const names={nut:'营养',mov:'运动',rec:'恢复'}
const steps=['说一句','先听懂','一张卡','打卡完成']
const examples=[
 ['nut','我忙起来总忘记喝水。'],
 ['mov','我今天坐了一下午。'],
 ['rec','我睡前总是刷手机。']
]
const labels={capturing:'等待设备转写…',partial:'转写中，请稍候。',sending:'正在核对这句话…',
  pause:'已暂停普通行动，请联系医护人员核对限制。',urgent:'已停止普通行动。',
  refused:'好的，本轮不安排。',clarify:'我还没听明白，愿意再说具体一点吗？',
  sleep:'已识别睡眠意图。本次体验不保存睡眠记录。',cancelled:'本轮已停止。',
  confirming:'正在等候完成回执…',credited:'已收到服务端完成回执。',
  closed:'本页已清屏，正在撤销会话。','offline-closed':'已清屏，撤销尚未确认。请勿交接此会话。',
  unavailable:'暂时无法核对，旧行动已停用。请使用紧急求助或退出。'}
const el=id=>document.getElementById(id)
const draft=ref(''), step=ref(1), state=ref('initial'), card=ref(null)
const closed=ref(false), progress=ref(null), ledger=ref(null), issue=ref(false)
const barrier=computed(()=>['urgent','pause','unavailable'].includes(state.value))
const personalReview=computed(()=>step.value===2 && /午[睡休]/.test(draft.value))
const busy=computed(()=>['sending','confirming','capturing','partial'].includes(state.value))
const locked=computed(()=>closed.value||barrier.value||busy.value)
const trace=computed(()=>{
  const points=ledger.value?.curve||[]
  const hi=Math.max(...points,1)
  return points.map((v,i)=>[points.length===1?145:10+i*270/(points.length-1),80-65*v/hi])
})
let expiry,idle,epoch=0,reading=0
const events=new Map()
const validateCount=d=>Number.isSafeInteger(d.count)&&d.count>=0&&d.cells===Math.floor(d.count/3)
function meter(data){
  if(!validateCount(data)) throw Error()
  progress.value={count:data.count,cells:data.cells}
}
let departure=''
async function call(path,body){
  const r=await fetch(path,{method:body?'POST':'GET',cache:'no-store',credentials:'omit',redirect:'error',
    signal:AbortSignal.timeout(5000),keepalive:['/interrupt','/logout'].includes(path),
    headers:{Authorization:'Bearer '+token,'X-Device':device,'Content-Type':'application/json',
      Accept:path==='/ledger'?'text/event-stream':'application/json'},
    body:body?JSON.stringify(body):undefined})
  if(!r.ok) throw Error()
  if(path==='/progress'&&!closed.value)departure=r.headers.get('X-Departure')||''
  if(path==='/ledger'){
    const raw=await r.text()
    if(!r.headers.get('content-type')?.startsWith('text/event-stream') ||
       !/^event: ledger\ndata: [^\n]+\n\n$/.test(raw)) throw Error()
    return JSON.parse(raw.split('\n')[1].slice(6))
  }
  return r.status===204?null:r.json()
}
function valid(r){
  return /^[a-f0-9]{32}$/.test(r.decision)&&Object.hasOwn(names,r.engine)
    && Number.isInteger(r.seconds)&&r.seconds>=1&&r.seconds<=60
    && [r.title,r.action,r.intro].every(t=>typeof t==='string'&&t.trim()&&t.length<=120)
    && ['static','substitute','fallback'].includes(r.source)
    && ['按自己的节奏来。','可以随时跳过。','只选这一件。'].includes(r.intro)
    && /^(通用|(示例|受控) · (KE|MAT)-\d{3})$/.test(r.reference)
}
const api={
  start:kind=>call('/turn',{kind}),valid,
  decide:(turn,original,edited,self_confirmed)=>call('/decision',{turn,original,edited,self_confirmed,assessment}),
  restrict:(status,text)=>call('/interrupt',{status,text:text.slice(0,1600)}),
  finish:async decision=>{
    if(!events.has(decision))events.set(decision,crypto.randomUUID().replaceAll('-',''))
    const event=events.get(decision)
    const r=await call('/finish',{decision,event,confirmed:true})
    if(!validateCount(r)||r.event!==event)throw Error()
    return r
  },
  logout:async safety=>{
    const data=safety?{safety}:{}
    const first=call('/logout',data)
    const unit=device, ticket=departure
    token=device=departure=''
    events.clear()
    try{await first}
    catch(error){
      if(/^[a-f0-9]{64}$/.test(ticket))queueDeparture(unit,ticket,data)
      throw error
    }
    el('status').textContent='已清屏，服务端已撤销会话。'
  }
}
// In-memory, logout-only retry. Never queue text, completion or the bearer token.
function queueDeparture(unit,ticket,data){
  const until=Date.now()+240000
  let timer,attempts=0,sending=false,ended=false
  const dispose=()=>{
    ended=true
    clearTimeout(timer)
    removeEventListener('online',send)
    unit=ticket=''
  }
  async function send(){
    if(ended||sending)return
    if(Date.now()>=until||attempts>=3){dispose();return}
    if(!navigator.onLine)return
    clearTimeout(timer)
    sending=true
    ++attempts
    try{
      const r=await fetch('/logout',{method:'POST',credentials:'omit',redirect:'error',
        cache:'no-store',keepalive:true,signal:AbortSignal.timeout(5000),
        headers:{Authorization:'Leave '+ticket,'X-Device':unit,'Content-Type':'application/json'},
        body:JSON.stringify(data)})
      if(r.status===204){
        dispose()
        el('status').textContent='已清屏，服务端已撤销会话。'
        return
      }
      if(r.status===401||r.status===403){dispose();return}
    }catch{/* Keep the unconfirmed warning until a real server receipt. */}
    finally{sending=false}
    if(attempts>=3){dispose();return}
    timer=setTimeout(send,attempts*1500)
  }
  addEventListener('online',send)
  timer=setTimeout(send,500)
  setTimeout(dispose,240000)
}
async function refresh(){
  const key=++reading, rev=epoch
  issue.value=false
  try{
    const data=await call('/ledger')
    if(closed.value||rev!==epoch||reading!==key||step.value!==4)return
    if(!validateCount(data)||!Array.isArray(data.curve)||!data.curve.length||
       data.curve.length>14||data.curve.at(-1)!==data.count||
       ![...data.curve,...Object.keys(names).map(k=>data.today[k])].every(x=>Number.isSafeInteger(x)&&x>=0)||
       Object.values(data.today).reduce((a,b)=>a+b,0)>data.count||
       typeof data.tip!=='string')throw Error()
    ledger.value=data
    meter(data)
  }catch{if(!closed.value&&epoch===rev&&reading===key){issue.value=true;ledger.value=null}}
}
function heading(){
  nextTick(()=>{const n=document.querySelector('h1:not([hidden])');n?.focus({preventScroll:true});window.scrollTo(0,0)})
}
function paint(view){
  const s=view.status
  ++epoch
  clearTimeout(expiry)
  card.value=null
  ledger.value=null
  state.value=s
  if(['closed','offline-closed','pause','urgent','clarify','refused','cancelled','unavailable','sleep'].includes(s)){
    assessment=undefined
    pairedEvent.value=''
  }
  el('status').textContent=(labels[s]||'')+(view.unsynced?' 服务端尚未确认，请勿继续操作。':'')
  if(s==='closed'||s==='offline-closed'){
    closed.value=true
    draft.value=''
    progress.value=null
    clearTimeout(idle)
    return
  }
  if(['urgent','pause','cancelled','credited','sending','unavailable','waiting'].includes(s)){
    if(s!=='waiting'||step.value>2)draft.value=''
  }
  if(s==='urgent'){
    el('help').hidden=false
    el('urgent').focus()
  }
  if(s==='verify'){draft.value=view.text;step.value=2;heading()}
  if(s==='cancelled'||s==='capturing'||(s==='waiting'&&step.value>2))step.value=1
  if(s==='card'){
    card.value=view
    step.value=3
    expiry=setTimeout(()=>control.cancel(),85000)
    heading()
  }
  if(s==='credited'){
    meter(view)
    pairedEvent.value=assessment?view.event:''
    assessment=undefined
    step.value=4
    refresh()
    heading()
  }
  if(['pause','urgent'].includes(s))progress.value=null
  if(['clarify','refused','sleep'].includes(s)){draft.value='';step.value=1;heading()}
}
const control=window.createController(api,paint,()=>window.speechSynthesis?.cancel())
const leave=()=>control.close()
function heartbeat(){
  if(!closed.value){clearTimeout(idle);idle=setTimeout(leave,270000)}
}
function type(text){
  if(closed.value)return
  if(['urgent','pause'].includes(window.bedsideGate(text))){control.edit(text);return}
  if(!locked.value&&step.value<=2){draft.value=text;control.edit(text)}
}
function remember(key){
  if(step.value===1&&!closed.value&&!barrier.value)assessment=key
}
function useTopic(text){
  if(draft.value||locked.value||step.value!==1)return
  type(text)
  nextTick(()=>el('draft')?.focus())
}
function review(){
  if(step.value!==1||locked.value||!draft.value.trim())return
  if(!control.review(draft.value))return
  step.value=2
  heading()
}
function confirmText(){
  if(step.value===2&&!locked.value&&draft.value.trim())control.submit(draft.value,'text',personalReview.value)
}
function again(){
  const prior=step.value
  if(prior===4){pairedEvent.value='';step.value=1;draft.value='';ledger.value=null;state.value='initial';el('status').textContent='';++epoch}
  else control.cancel()
  heading()
}
function simulate(){
  if(locked.value)return
  const id=control.device.beginVoice()
  control.device.ready(id).then(ok=>{if(ok)control.device.transcript(id,examples[2][1],true)})
}
onMounted(async()=>{
  window.BedsideDevice=Object.freeze(control.device)
  el('status').textContent=''
  for(const kind of ['pointerdown','keydown'])addEventListener(kind,heartbeat)
  document.addEventListener('visibilitychange',()=>{if(document.hidden)leave()})
  for(const n of ['pagehide','offline','freeze'])addEventListener(n,leave)
  heartbeat()
  try{
    const q=await call('/progress')
    if(!closed.value&&!barrier.value&&!progress.value)meter(q)
  }catch{if(!closed.value)leave()}
})
defineExpose({help:()=>control.help()})
</script>

<template>
<div v-if="!closed" id="space">
 <nav v-if="!barrier" aria-label="当前进度">
  <span v-for="(name,i) in steps" :key="name" :class="{current:i+1===step,past:i+1<step}" :aria-current="i+1===step?'step':undefined">
    <b>{{i+1<step?'✓':i+1}}</b>{{name}}</span>
 </nav>
 <p v-if="!barrier" class="operation">本机隔离体验 · 规则判断 · 大模型未连接</p>
 <section v-show="!barrier && step<=2" id="entry">
  <div class="hero">
   <span class="index">0{{step}} — 04　/　{{steps[step-1]}}</span>
   <h1 tabindex="-1" :hidden="step>2 || barrier">{{step===1?'今天，想改善点什么？':'我听懂了'}}</h1>
   <p>{{step===1?'像跟朋友吐槽那样说就行':'这句，是不是你想说的？'}}</p>
   <svg class="scenery" viewBox="0 0 150 66" aria-hidden="true">
    <circle cx="100" cy="31" r="22" fill="#efcb83"/>
    <path d="M0 66Q34 46 62 48T111 31T159 20V69" fill="#c6d6bc"/>
    <path d="M10 68Q52 38 80 51T150 29V69" fill="#6a9481"/>
    <g fill="none" stroke="#215848" stroke-width="1.6" stroke-linecap="round"><path d="M124 66q10-25 0-44M121 53q-7-15-18-18M125 48q5-10 14-15"/><path d="M119 13q-4 16 8 21q5-14-8-21M97 32q0 14 20 17q-5-16-20-17M143 28q-16 4-15 18q16-3 15-18" fill="#245f4c"/></g>
   </svg>
  </div>
  <StatePanel v-if="step===1&&!barrier&&!busy" :call="call" :names="names" :examples="examples"
    :has-text="!!draft" @saved="remember" @topic="useTopic" />
  <div class="paper">
   <label for="draft">{{step===1?'说一句':'核对这句话'}}</label>
   <textarea id="draft" rows="3" :value="draft" :disabled="busy||barrier" @input="type($event.target.value)" autocomplete="off" maxlength="1600" placeholder="写下今天的一个小烦恼…" />
   <div class="hint" v-if="step===1"><button class="voice" id="simulate" @click="simulate" :disabled="busy">
    <svg width="19" height="19" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 8v4m4-8v12m4-15v18m4-15v12m4-8v4"/></svg>模拟说一句</button>
    <span>麦克风已关闭</span></div>
   <p class="hint" v-else>写错了可以改 · 不给建议</p>
  </div>
  <div class="actions">
   <v-button v-show="step===1" type="primary" id="review" @click="review" :disabled="locked||!draft.trim()">先听懂 <span aria-hidden="true">→</span></v-button>
   <v-button v-show="step===2" type="primary" id="send" :disabled="step!==2||locked||!draft.trim()" @click="confirmText">{{personalReview?'确认是我本人的感受':'确认这句话'}} <span aria-hidden="true">→</span></v-button>
  </div>
  <div v-if="step===1 && !busy" class="examples">
   <p>点例句直接填入 · 也可自己写一句</p>
   <button v-for="([k,text],i) in examples" :key="k" :data-choice="k" @click="type(text)">
    <span :class="k">{{names[k]}}</span>{{text}}<i aria-hidden="true">↖</i>
   </button>
  </div>
  <button v-if="step===2||busy" class="quiet" id="cancel" @click="again">取消，重新说</button>
 </section>
 <section id="card" v-show="step===3&&!barrier&&card">
  <div class="hero"><span class="index">03 — 04　/　一张卡</span>
   <h1 tabindex="-1" :hidden="!card">现在能做的 · 就一件</h1><p>一件 1 分钟级的小事 · 做完就算</p></div>
  <article v-if="card">
    <div class="engine-line"><span id="engine">{{names[card.engine]}}引擎 · 约 {{card.seconds}} 秒</span><small>{{card.reference}}</small></div>
    <svg width="84" height="65" viewBox="0 0 96 72" class="symbol" aria-hidden="true" fill="none" stroke="#f7d891" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="48" cy="36" r="34" fill="#ffffff0e" stroke="none"/>
      <g v-if="card.engine==='nut'"><path d="M22 35h52q-4 24-26 24T22 35m17 26h18M48 35q-4-21 19-20q-1 15-19 17M47 34Q25 32 30 18Q47 17 47 34"/></g>
      <g v-else-if="card.engine==='mov'"><circle cx="51" cy="19" r="5"/><path d="M19 31h57M44 31l-3 12 12 5-2 14M42 42L25 58M60 22l12-7M35 21l-10-6"/></g>
      <path v-else d="M49 14A23 23 0 1 0 70 43A22 22 0 0 1 49 14M65 13v14m-7-7h14M52 30v6m-3-3h6"/>
    </svg>
    <h2 id="title">{{card.title}}</h2><p id="task">{{card.action}}</p>
    <p id="intro">{{card.intro}}<small>{{({static:'固定文案',fallback:'降级文案',substitute:'离线替身'})[card.source]}}</small></p>
  </article>
  <v-button id="done" type="primary" :disabled="!card||locked" @click="card&&control.complete(card.decision)">我做完了，打卡</v-button>
  <button class="quiet" id="skip" @click="again">先不做，重新说</button>
 </section>
 <section v-if="step===4&&!barrier" id="receipt">
  <div class="hero"><span class="index">04 — 04　/　打卡完成</span>
   <h1 tabindex="-1" :hidden="step!==4">今日三引擎 · 记录格</h1><p>能量 +1 · 集三件亮一格</p></div>
  <template v-if="ledger">
   <div class="engine-totals"><div v-for="(name,k) in names" :key="k" :class="k"><span>{{name}}</span><strong>{{ledger.today[k]}}</strong> 件</div></div>
   <StatePanel v-if="pairedEvent" :event="pairedEvent" :call="call" :names="names" :examples="examples" />
   <p v-else class="note">这次没有行动前自评，只记录完成次数。</p>
   <div class="paper summary"><h2>健康账本 <span>已点亮 {{ledger.cells}} 格</span></h2>
    <div class="earned" v-if="ledger.cells" aria-label="已点亮的记录格">
     <b v-for="n in Math.min(ledger.cells,9)" :key="n" aria-hidden="true">✦</b>
     <span v-if="ledger.cells>9">+{{ledger.cells-9}}</span>
    </div>
    <div class="cells" aria-label="下一格进度"><i v-for="n in 3" :class="{glow:ledger.count%3>=n}" :key="n"></i></div>
    <p>累计完成 {{ledger.count}} 件 · 下一格还差 {{3-ledger.count%3}} 件</p>
    <h3>复利曲线 <small>累计件数 · 最近 {{trace.length}} 笔</small></h3>
    <svg viewBox="0 0 290 90" role="img" :aria-label="'累计件数 '+ledger.curve.join('、')">
      <path stroke="#d2dbd2" d="M0 16H290M0 48H290M0 80H290" stroke-dasharray="3,4"/>
      <polyline :points="trace.map(p=>p.join(',')).join(' ')" fill="none" stroke="#166a51" stroke-width="3"/>
      <circle v-for="(p,i) in trace" :cx="p[0]" :cy="p[1]" r="4" :key="i" fill="#bd853c"/>
    </svg>
    <p>{{ledger.tip}}</p>
   </div>
  </template>
  <p v-else>{{issue?'记录详情暂不可用，请核对进度，不要重复打卡。':'正在核对账本…'}}</p>
  <v-button id="again" type="primary" @click="again">再说一句</v-button>
  <button id="reload" class="quiet" @click="refresh">核对进度</button>
 </section>
 <footer>
  <span id="progress">{{progress?'已完成 '+progress.count+' 件 · 点亮 '+progress.cells+' 格':''}}</span>
  <button id="exit" @click="leave">离席并退出</button>
 </footer>
 <p class="notice">隔离体验 · 仅用虚构示例 · 自评不作诊断<br>持续不适请就医。请勿试拨急救电话。</p>
</div>
</template>
