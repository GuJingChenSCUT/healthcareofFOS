<script setup>
import {computed, onMounted, onBeforeUnmount, ref} from 'vue'
const props = defineProps({call:Function, event:String, names:Object, examples:Array, hasText:Boolean})
const emit = defineEmits(['saved','topic'])
const keys=['nut','mov','rec']
const form='state-1', page=ref(0), data=ref(null), active=ref(false), pending=ref(false)
const failed=ref(false), done=ref(false), dismissed=ref(false), answers=ref(Array(6).fill(null))
const after=computed(()=>!!props.event)
const complete=computed(()=>answers.value.every(v=>v!==null))
const axis=computed(()=>keys[page.value])
const indices=computed(()=>[page.value*2,page.value*2+1])
const n=computed(()=>answers.value.filter(v=>v!==null).length)
const title=computed(()=>after.value?'做完后，感觉如何？':data.value?.initial?'现在感觉怎么样？':'先了解此刻的你')
const shown=computed(()=>data.value?.saved||data.value?.latest)
const compare=computed(()=>data.value?.delta||data.value?.change)
const selected=computed(()=>data.value?.topic?.keys||[])
const topics=computed(()=>props.examples.filter(([k])=>selected.value.includes(k)))
const signed=v=>v>0?'+'+v:String(v)
const id=()=>crypto.randomUUID().replaceAll('-','')
let key, disposed=false
function check(d,save=false){
  const valid=(obj,min=0)=>obj&&keys.every(k=>Number.isInteger(obj[k])&&obj[k]>=min&&obj[k]<=10)
  if(d?.form!==form||!Array.isArray(d.methods)||!keys.every(k=>d.items?.[k]?.length===2)||
     (d.latest!==null&&(!valid(d.latest)||!valid(d.initial)||!valid(d.change,-10)||
       !keys.every(k=>d.change[k]===d.latest[k]-d.initial[k])||
       !Array.isArray(d.topic?.keys)||!d.topic.keys.every(k=>keys.includes(k))))||
     (save&&(!valid(d.saved)||!keys.every((k,i)=>d.saved[k]===answers.value[i*2]+answers.value[i*2+1])))||
     (save&&after.value&&(!valid(d.before)||!valid(d.delta,-10)||
       !keys.every(k=>d.delta[k]===d.saved[k]-d.before[k]))))throw Error()
  return d
}
function expand(){
  answers.value=Array(6).fill(null)
  key=id()
  page.value=0
  active.value=true
  dismissed.value=failed.value=false
}
function skip(){
  active.value=false
  answers.value=Array(6).fill(null)
  dismissed.value=true
}
function next(){
  if(complete.value)return submit()
  for(let i=1;i<=3;i++){
    const other=(page.value+i)%3
    if(answers.value.slice(2*other,2*other+2).includes(null)){page.value=other;return}
  }
}
async function submit(){
  if(!active.value||!complete.value||pending.value||done.value||disposed)return
  failed.value=false
  pending.value=true
  try{
    const result=await props.call('/assessment',{key,form,consent:true,answers:answers.value,
      stage:after.value?'after':'before',event:props.event||null})
    if(disposed)return
    data.value=check(result,true)
    active.value=false
    done.value=true
    answers.value=Array(6).fill(null)
    if(!after.value)emit('saved',key)
  }catch{if(!disposed)failed.value=true}
  finally{if(!disposed)pending.value=false}
}
onMounted(async()=>{
  try{
    const d=await props.call('/assessment')
    if(disposed)return
    data.value=check(d)
    if(after.value||(!d.initial&&!props.hasText))expand()
  }catch{if(!disposed)failed.value=true}
})
onBeforeUnmount(()=>{disposed=true;data.value=null;answers.value=[];key=null})
</script>

<template>
<div class="survey" :class="{compact:dismissed}" :id="after?'recheck':'baseline'" aria-label="自评与变化">
 <p v-if="failed" role="alert" class="problem">{{data?'未确认保存，请勿重复打卡。可跳过或退出后核对。':'暂时无法读取自评，不影响求助。'}}</p>
 <template v-if="data">
  <button v-if="dismissed" type="button" class="inline" @click="expand">{{after?'补做本次复测':'填写三维自评'}} · 6 题</button>
  <template v-else-if="active">
   <div class="between"><b>{{title}}</b><button type="button" class="minor" data-skip-rating :disabled="pending" @click="skip">先跳过</button></div>
   <p class="note">{{after?'仍按此刻的感受作答。':'按此刻感受作答，不用尝试动作。'}}仅用虚构示例。</p>
   <div class="choices" aria-label="自评维度">
    <button v-for="(k,i) in keys" :key="k" :data-axis="k" :aria-pressed="i===page" :disabled="pending" @click="page=i">
     {{names[k]}} <span>{{answers.slice(i*2,i*2+2).filter(v=>v!==null).length}}/2</span>
    </button>
   </div>
   <p class="between scale"><span>0　很不满意</span><span>很满意　5</span></p>
   <fieldset v-for="i in indices" :key="i" :disabled="pending||failed">
    <legend>{{data.items[axis][i%2]}}</legend>
    <div class="options">
     <label v-for="j in 6" :key="j">
      <input v-model="answers[i]" type="radio" :name="'item'+i" :value="j-1">
      <span>{{j-1}}</span>
     </label>
    </div>
   </fieldset>
   <button class="save" type="button" data-next-rating :disabled="pending||indices.some(i=>answers[i]===null)" @click="next">
    {{pending?'正在核对…':complete?(failed?'重试原提交':after?'同意保存并比较变化':'同意保存并查看三维评分'):'继续填写 · '+n+' / 6'}}
   </button>
   <p class="note">{{complete?'只保存三项分数及行动关联。自评不计打卡，不作诊断。':'可跳过，不会自动派卡或计分。'}}</p>
  </template>
  <template v-else-if="shown">
   <div class="between"><b>{{after?'这一次的变化':done?'本次自评':'上次自评'}}</b><span class="meta">每项 10 分</span></div>
   <div class="scores" aria-live="polite">
    <div v-for="k in keys" :key="k" :class="k" :data-score="k">
     <b>{{names[k]}}</b>
     <strong>{{shown[k]}}</strong>
     <div class="track"><i :style="{width:(shown[k]*10)+'%'}"></i></div>
     <small v-if="after">行动前 {{data.before[k]}}</small>
     <small v-else>首次 {{data.initial[k]}}</small>
     <b v-if="after||data.methods.length||keys.some(x=>compare[x]!==0)" class="change">{{compare[k]===0?'持平':signed(compare[k])+' 分'}}</b>
    </div>
   </div>
   <p v-if="after" class="note">较首次自评　{{keys.map(k=>names[k]+' '+signed(data.change[k])).join('　')}}</p>
   <p v-else class="note">每项两题相加，分高表示当下更满意。打卡不加自评分。</p>
   <template v-if="!after">
    <button v-if="!done" class="save" data-new-rating @click="expand">重新自评，作为本次行动前记录</button>
    <template v-else-if="topics.length">
     <p class="prompt">{{selected.map(k=>names[k]).join('、')}}{{data.topic.reason==='drop'?'比首次下降较多':'在这次自评中相对偏低'}}。愿意聊聊吗？</p>
     <button v-for="[k,t] in topics" v-if="!hasText" :key="k" class="topic" :data-topic="k" @click="emit('topic',t)">
      <b>填入例句</b>{{t}}
     </button>
     <p class="note">只选符合本人情况的例句，也可以写自己的话。</p>
    </template>
    <p v-else class="prompt">三项得分相近，按自己的意愿选一件。</p>
   </template>
   <div v-if="data.methods.length" class="history">
    <h3>我的行动观察</h3>
    <div v-for="(m,i) in data.methods" :key="i" class="method">
     <p><b>{{m.title}}</b> · {{names[m.engine]}}</p>
     <p>{{m.days}} 天 {{m.samples}} 次，典型变化 {{signed(m.median)}} 分</p>
     <p class="note">上升 {{m.improved}} 天 · 下降 {{m.lower}} 天 · 持平 {{m.days-m.improved-m.lower}} 天</p>
     <p v-if="m.highlight" class="highlight">你在这个方法后的自评提升更明显。下次可优先和顾问讨论它。</p>
    </div>
    <p class="note" v-if="!data.methods.some(m=>m.highlight)">当前记录不足以选出提升更明显的方法。</p>
    <details><summary>怎么看这些变化</summary>
      <p class="note">仅比较最近 200 次有前后测的有效记录。同一天先取变化的中位数，再取各天的中位数。同一维度至少两种方法各有 3 天记录，变化较大、过半天数上升且没有下降日才提示。并列时不选。</p>
    </details>
   </div>
   <p class="note">分数只反映主观感受，变化也可能有其他原因。</p>
  </template>
 </template>
 <p v-else-if="!failed" class="note">正在读取自评…</p>
</div>
</template>
