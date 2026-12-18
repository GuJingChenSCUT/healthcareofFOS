import {rules} from './catalog.js'
import {offset} from './ui.js'

// One read/write transaction per action, including plan changes. Never save the draft.
const stamp=()=>new Date(Date.now()+8*3600000).toISOString().replace('Z','+08:00')
export const today=()=>stamp().slice(0,10)
const blank=()=>({rounds:[],plan:null})
const temporary=new Map()
let database
export async function openJournal() {
  try {
    database=await new Promise((resolve,reject)=>{
      const req=indexedDB.open('one.journal',1)
      req.onupgradeneeded=()=>req.result.createObjectStore('members')
      req.onsuccess=()=>resolve(req.result)
      req.onblocked=req.onerror=()=>reject(new Error('Storage unavailable'))
    })
    return true
  } catch { return false }
}
function check(ok,message='记录已更新，请按最新进度继续。',status=409) {
  if(!ok)throw Object.assign(new Error(message),{status})
}
const valid=n=>Number.isInteger(n)&&n>=1&&n<=3
function card(item) {
  const rule=rules[item.code]
  return item.planned&&!item.alt&&rule.follow ? rule.follow : rule.choices[+item.alt]
}
function start(data,{id,items}) {
  const previous=data.rounds.find(r=>r.id===id)
  if(previous)return previous
  check(items.length>0&&items.length<=3)
  const initial={},seen=new Set()
  const entries=items.map(({code,alt=false,fixed=false,planned=false,initial:score=null})=>{
    check(Object.hasOwn(rules,code))
    const engine=rules[code].engine
    check(!seen.has(engine)&&(!fixed||alt)&&(score===null||valid(score)))
    seen.add(engine)
    if(score!==null)initial[engine]=score
    const item={code,engine,initial:score,alt,fixed,planned,doneAt:null,skipped:false,feedback:null}
    if(planned) {
      const p=data.plan
      check(items.length===1&&p&&p.start<=today()&&today()<=p.end&&
        ['code','alt','fixed'].every(k=>p[k]===item[k]),'计划已变更或到期，请重新选择。')
      item.planSource=p.rid||p.start
      check(!data.rounds.some(r=>r.items.some(it=>it.planned && it.code===code &&
        (it.planSource||item.planSource)===item.planSource && (r.stage!=='closed'||it.doneAt?.startsWith(today())))),
        '该计划已在进行或今天已完成，请查看原记录。')
    }
    return {...item,card:card(item)}
  })
  const created=stamp()
  const r={id,items:entries,initial,scores:{...initial},created,updated:created,index:0,version:1,stage:'card',reason:null}
  data.rounds.unshift(r)
  return r
}
function find(data,rid) {
  const r=data.rounds.find(r=>r.id===rid)
  check(r,'这条记录已经清除。',404)
  return r
}
function update(data,rid,{version,op,rating,feeling}) {
  const r=find(data,rid)
  const it=r.items[r.index],stage=r.stage
  check(r.version===version&&stage!=='closed')
  switch(op) {
    case 'swap':
      check(stage==='card'&&!it.fixed&&!it.planned)
      it.alt=!it.alt
      it.card=card(it)
      break
    case 'accept':
      check(stage==='card')
      r.stage='doing'
      break
    case 'finish':
      check(stage==='doing'&&!it.doneAt)
      Object.assign(it,{doneAt:stamp(),before:{...r.scores},after:null})
      r.stage='rating'
      break
    case 'rate':
    case 'skip':
      if(op==='skip'){
        check(stage==='card'||stage==='doing')
        Object.assign(it,{skipped:true,before:{...r.scores},after:{...r.scores}})
      }else{
        check(stage==='rating'&&!it.feedback)
        if(it.initial===null){
          check(['worse','same','better'].includes(feeling)&&rating==null)
          it.feedback=feeling
        }else{
          check(valid(rating)&&feeling==null)
          it.feedback=rating===it.initial?'same':rating>it.initial?'better':'worse'
          r.scores[it.engine]=rating
        }
        it.after={...r.scores}
        it.ratedAt=stamp()
        if(it.feedback==='worse')r.reason='worse'
      }
      r.stage=r.reason||r.index+1===r.items.length?'closed':'between'
      break
    case 'next':
      check(stage==='between')
      r.index++
      r.stage='card'
      break
    case 'worse': case 'stop': case 'end':
      check(op!=='worse'||['card','doing','rating'].includes(stage))
      r.reason=op
      r.stage='closed'
      break
    default: check(false)
  }
  if(r.reason==='worse')interrupt(data)
  if(r.reason==='stop'){
    r.planBlocked=true
    if(data.plan && (data.plan.rid===rid || (it.planSource && it.planSource===(data.plan.rid||data.plan.start))))data.plan=null
  }
  r.version++
  r.updated=stamp()
  data.rounds.splice(data.rounds.indexOf(r),1)
  data.rounds.unshift(r)
  return r
}
function interrupt(data) {
  data.plan=null
  for (const r of data.rounds) {
    if (!r.planBlocked) r.version++
    r.planBlocked=true
    if(r.stage!=='closed')Object.assign(r,{stage:'closed',reason:'stop'})
  }
}
function operate(data,op,body) {
  if(op==='interrupt'){interrupt(data);return data}
  if(op==='load')return {...data,today:today()}
  if(op==='start')return start(data,body)
  if(op==='update')return update(data,body.rid,body)
  if(op==='clear')return Object.assign(data,blank())
  if(op==='unplan'){data.plan=null;return}
  check(op==='plan')
  const {rid,index,time}=body
  const r=find(data,rid),it=r.items[index]
  check(!r.planBlocked&&r.stage==='closed'&&!['worse','stop'].includes(r.reason)&&['same','better'].includes(it?.feedback))
  check(/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time),'请选择有效时间。',422)
  const startDate=today()
  const request=index+'/'+time
  r.usedSchedules??=[]
  if(r.usedSchedules.includes(request)){
    check(data.plan?.rid===rid&&data.plan?.request===request)
    return data.plan
  }
  r.usedSchedules.push(request)
  data.plan={rid,request,code:it.code,alt:it.alt,fixed:it.fixed,time,start:startDate,end:offset(startDate,6)}
  return data.plan
}
export async function journal(owner,op,body) {
  if(!database){
    const data=JSON.parse(JSON.stringify(temporary.get(owner)||blank()))
    const result=operate(data,op,body)
    if(op==='clear')temporary.delete(owner)
    else if(op!=='load')temporary.set(owner,data)
    return result
  }
  return new Promise((resolve,reject)=>{
    const tx=database.transaction('members',op==='load'?'readonly':'readwrite')
    const store=tx.objectStore('members'),req=store.get(owner)
    let result
    tx.oncomplete=()=>resolve(result)
    tx.onabort=()=>reject(tx.error||new Error('无法保存'))
    req.onsuccess=()=>{
      try{
        const data=req.result||blank()
        result=operate(data,op,body)
        if(op==='clear')store.delete(owner)
        else if(op!=='load')store.put(data,owner)
      }catch(err){reject(err);tx.abort()}
    }
  })
}
