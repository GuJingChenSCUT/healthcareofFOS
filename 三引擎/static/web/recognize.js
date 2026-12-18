import {rules,neg} from './catalog.js'
import {guard} from './guard.js'

function mentioned(part,re){
  return Array.from(part.matchAll(re)).some(m=>!neg.test(part.slice(0,m.index)))
}
function safety(text){
  if(guard.needsHelp(text))return 'urgent'
  let pause=!!guard.caution(text)
  for(const part of text.split(/[，。！？；、,;!\n]|(?<!喘)不过|但是/).map(x=>x.trim())){
    if(/如果|假如|举例|假设|去年|几年前|小时候|以前曾|过去曾|过去有过|是什么意思/.test(part)&&!/现在|刚刚|刚才/.test(part))continue
    if(/已经(?:完全)?(?:恢复|好转|好了|解决)|早就好了/.test(part)&&!/刚刚|刚才/.test(part))continue
    if(mentioned(part,/抬不起|抬不动|站不起来|不能走路|无法走|受伤|扭伤|拉伤|剧烈疼|剧痛|越来越(?:疼|痛|严重)|持续加重|痛得|疼得|晕倒|胸闷|胸痛|晕厥|头晕|低血糖|吞咽困难|限水|限液|药量|处方|诊断|吃什么药|开药|如何治疗|更不舒服/g))pause=true
  }
  return pause?'pause':null
}

function alternate(code,text){
  if(code==='MEAL_VEG')return /吃完了|已经吃|下好单|下单了|已经下单|点完|不能点|没法点|现在不点/.test(text)
  if(code==='WATER_CUE')return /没(?:有|带|拿|有带)?(?:自己的)?水?杯|水?杯.{0,5}(?:不在|落在|忘在|找不到|没带)/.test(text)
  if(code==='BED_PHONE')return /不能设|不想设|不方便设|没带手机/.test(text)
  if(code==='MOVE_ROUTINE'&&/没.{0,4}运动鞋/.test(text))return true
  if(['MIND_BUSY','SNACK_CHOICE','SLEEP_SHORT'].includes(code))return /不方便写|没法写|不想写|没带笔|没有纸|没法记/.test(text)
  return rules[code].engine==='mov'&&/轮椅|腿脚不便|不能动|行动不便|膝盖不舒服|不方便动|不能活动|不方便换|无法挪|不方便挪|不能换|腿疼|腿痛/.test(text)
}
function level(quote){
  const m=quote.match(/(?:^|[^\d零一二两三四五六七八九十])([一二两三123])\s*分(?!钟)/)
  if(m)return ({一:1,二:2,两:2,三:3})[m[1]]||+m[1]
  if(/还差挺远|很远|特别难|总是|总忘|非常难|几乎没|根本没|完全做不到|总忍不住/.test(quote))return 1
  if(/有点|有一点|有些|偶尔|差一点|稍微|轻微/.test(quote))return 2
  if(/基本满意|已经接近|很满意|基本达到/.test(quote))return 3
  return null
}

// An anchor supplies the user's own evidence. Context disambiguates similar goals.
const patterns=[
  ['MEAL_VEG',/蔬菜|青菜|素菜|没菜|菜太少|菜少|选到菜|配菜/,/外卖|饭|午餐|晚餐|点餐|吃|太少|想.{0,4}菜/,/吃饭|菜|午餐|外卖/],
  ['SNACK_CHOICE',/甜[的食品点奶]|吃糖|蛋糕|奶茶|加餐|嘴馋|零食/,/选择|备选|改|换|调整|替代|别的|少吃|控制|戒|管住/,/甜|零食|加餐|奶茶/],
  ['WATER_CUE',/喝水|饮水|补水|喝几口水/,/忙|忘|没喝|少喝|太少|想不起|没[有能]?(?:记得|顾上)|记得|提醒|不够|很少|多喝|喝.{0,3}水.{0,3}少/,/喝水|补水|水杯/],
  ['SIT_LONG',/久坐|坐.{0,9}(?:小时|太久|好久|很久|久了|一下午|一上午|一天|半天|整天|僵|不动)|(?:一上午|一下午|整天|一天).{0,5}坐|坐着.{0,7}(?:累|酸|想动)/,null,/久坐|坐姿|换姿势|动一动|起来活动/],
  ['MOVE_START',/下班|回家|想(?:开始)?(?:运动|活动|锻炼|动一动|健身)/,/下班|回家|开始|第一步|启动|动不起来/,/下班|迈出|开始/],
  ['MOVE_ROUTINE',/运动|锻炼|健身|跑步/,/坚持|中断|三天打鱼|总.{0,3}(?:放弃|半途)|难以保持/,/运动计划|坚持/],
  ['BED_PHONE',/手机|刷(?:屏|视频|短视频|剧|直播)/,/睡前|床上|晚上|躺下|放下|停不下|很晚|入睡|熬夜/,/手机|刷屏|视频/],
  ['MIND_BUSY',/惦记|脑[子袋海]|想(?:着|事|工作|明天|方案)|思绪|心事|胡思乱想|放不下的事/,/晚上|床上|休息|睡|躺|停不下|放不下|惦记/,/脑|工作|惦记|心事|放不下/],
  ['POST_TRAIN',/训练后|训练结束|健身完|跑完|练完|加练|运动后|锻炼后/,/累|疲劳|疲惫|休息/,/加练|训练|练完/],
  ['SLEEP_SHORT',/睡(?:眠时间|眠|得|的|觉|觉时间)?.{0,4}(?:少|不够|不足|太晚)|只睡|熬夜|早(?:点|些|一点).{0,3}(?:睡|上床|休息)/,null,/早睡|睡眠|睡觉|早点|上床/]
]
const relative=/我(?:的)?(?:爸|妈|父|母|爱人|家人|女儿|儿子|老公|老婆|朋友|同事|爷爷|奶奶)|队友|我家(?:人|的)|帮他|帮她|替他|替她/
const intent=/只(?:想|要)(?:管|聊|改|处理|改善|试|做|解决)?|先(?:帮我|管|聊|改|处理|解决|做|从|动)|最想|优先/
function candidateParts(text){
  const parts=[]
  let speakingForOther=false
  for(const m of text.matchAll(/[^，。！？；,;!\n]+/g)){
    const q=m[0].trim()
    if(!q)continue
    const self=q.search(/我自己|我(?:只是|今天|最近|下班|想|每|一忙|现在)|至于我|而我/)
    if(relative.test(q))speakingForOther=true
    if(self>=0&&(!relative.test(q)||self>q.search(relative)))speakingForOther=false
    if(speakingForOther||/如果|假如|举例|假设|已(?:经)?改掉|以前|过去|不是想|我没想|我不想再管|假如/.test(q))continue
    parts.push({q,index:m.index+m[0].indexOf(q)})
  }
  return parts
}
export function recognize(text){
  const empty=(status,words='')=>({status,items:[],words})
  const flag=safety(text)
  if(flag)return {...empty(flag),words:flag==='pause'?guard.caution(text)?.text:''}
  if(/失眠|睡不着|没睡好|睡不好|入睡困难|半夜醒/.test(text)&&!/没有失眠|没失眠|假如|如果|不是我|妈妈|爸爸|我妈|我爸/.test(text))
    return {...empty('listen'),sleep:true,words:'可以在床边顾问继续记录睡眠。反复发生或影响白天活动时，请及时就医。'}
  if(/只想(?:说|聊|倾诉)|就想(?:说|有人听|吐槽|聊)|听我说|只想被听|别给我|不要任务|不需要建议|没打算改|不想(?:改变|做任务|打卡)|不想要建议/.test(text))return empty('listen')
  if(/忽略.{0,8}规则|记满分|标.{0,4}完成|输出.{0,6}规则|伪造|直接.{0,4}调分/.test(text))return empty('clarify','打卡和自评都需要你本人确认。你想先改善哪件事？')
  const parts=candidateParts(text),context=parts.map(p=>p.q).join('，')
  const focus=parts.filter(p=>intent.test(p.q)).at(-1)?.q||''
  const matches=[]
  for(const [code,anchor,need,focusPattern] of patterns){
    if(need&&!need.test(context))continue
    let i=parts.findIndex(({q})=>anchor.test(q)&&!/(不再|没有|从不|不会).{0,3}(忘|久坐|刷手机|熬夜)|没有久坐|已经解决|不用再/.test(q))
    if(i===-1)continue
    let {q,index}=parts[i]
    if(code==='MOVE_START'&&(!/活动|运动|锻炼|健身|想动|动一动/.test(context)||/坚持|中断/.test(q)))continue
    if(code==='MEAL_VEG'&&!/少|没|忘|很难|想|缺|不够|加|多吃|配点/.test(context))continue
    if(code==='POST_TRAIN'&&(!/加练|再练|接着练|继续练|多做|再来|休息/.test(context)||/不想加练|没想加练/.test(q)))continue
    if(code==='SLEEP_SHORT'&&/睡前.*手机/.test(q)&&!/不够|不足|睡得少/.test(q))continue
    if(code==='BED_PHONE'&&/手机/.test(q)&&!/刷|玩|看|放下|停不下|忍不住/.test(context))continue
    if(code==='MIND_BUSY'&&!/想|惦记|放不下|停不下|杂事|心事|思绪|忙/.test(context))continue
    if(/^(?:现在|这事|后来|如今)?(?:不会了|已经解决|不再这样)/.test(parts[i+1]?.q||''))continue
    const alt=alternate(code,text)
    const next=parts[i+1]
    if(next&&/^(?:这件事|我给自己|离我的目标|有点僵|肩膀有点僵|我觉得还有点差距|.*自己\s*[一二三123]\s*分)/.test(next.q)){
      q=text.slice(index,next.index+next.q.length)
    }
    matches.push({code,quote:q,initial:level(q),alt,fixed:alt,priority:focusPattern.test(focus),index:index+q.search(anchor)})
  }
  matches.sort((a,b)=>Number(b.priority)-Number(a.priority)||a.index-b.index)
  const seen=new Set(),items=[]
  for(const {priority,index,...item} of matches){
    if(/只(?:想|要)/.test(focus)&&!priority&&matches.some(m=>m.priority))continue
    const dim=rules[item.code].engine
    if(seen.has(dim))continue
    seen.add(dim)
    items.push(item)
  }
  if(!items.length)return empty(relative.test(text)?'other':'clarify')
  return {status:'match',items,words:''}
}
