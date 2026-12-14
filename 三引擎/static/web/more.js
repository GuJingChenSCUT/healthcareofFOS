import {esc,icon,art,dims,names,colors,tag,btn,arrow,head,latest,formatDay,offset,weekday} from './ui.js'

const sources={
 nut:['世界卫生组织 · 健康饮食','https://www.who.int/news-room/fact-sheets/detail/healthy-diet'],
 mov:['美国疾控中心 · 日常活动','https://www.cdc.gov/physical-activity-basics/guidelines/adults.html'],
 rec:['美国疾控中心 · 睡眠习惯','https://www.cdc.gov/sleep/about/index.html']
}
export const stories=[
 ['食谱','nut','一碗番茄青菜面','想给午餐添点蔬菜','选你平时能吃的面、番茄和青菜。番茄切块煮出汤汁，加入面条，临近煮好时放进洗净的青菜，煮熟后按自己的口味调味。点外卖时，也可以直接找一份带蔬菜的面。','MEAL_VEG'],
 ['运动','mov','会议间隙，换个坐姿','久坐后还要继续开会','坐着也可以换个舒服的姿势。活动的机会可以很小，先从方便的间隙开始。如果有明显受伤、突然活动受限或不适加重，暂停活动并及时就医。','SIT_LONG'],
 ['指南','rec','给刷屏留个结束提示','把睡前的一点时间留给自己','想早点放下手机，又舍不得睡前的自由时间，可以先选一个你愿意停下来的时刻。睡前减少电子设备使用，是给休息留空间的一种做法。','BED_PHONE'],
 ['食谱','nut','水果燕麦酸奶杯','给下午加餐备个选择','如果这些食材适合你，把洗净切好的水果和即食燕麦放入原味酸奶，拌匀即食。避开自己过敏或不耐受的食材，有饮食限制时遵从医嘱。','SNACK_CHOICE'],
 ['指南','nut','让水杯更显眼','记不住时，借一个日常提示','把水杯放到不易碰倒又容易看见的位置，让环境提醒你。这里只讨论怎样记得，不规定喝多少。有饮水限制时先按医嘱。','WATER_CUE'],
 ['运动','mov','下班后的第一步','给活动一个容易的开头','先选回家后不太忙的一刻。活动应在舒适、安全的范围内进行，觉得不舒服就停下。短暂尝试用来寻找容易开始的办法。','MOVE_START'],
 ['运动','mov','出门前少一步准备','把下一次活动的线索留下','出门前总找不到鞋，有时就错过了活动的空档。把运动鞋放到显眼又不挡路的地方，让下次准备简单一点。','MOVE_ROUTINE'],
 ['指南','rec','给明天留个备忘','睡前还惦记着工作','一件事如果今晚不用处理，可以先给明天留几个关键词。持续受到睡眠问题困扰时，建议向医务人员咨询。','MIND_BUSY'],
 ['运动','rec','给训练画个句号','轻微疲劳时，给自己留段休息','这张卡只适用于训练后轻微疲劳还想加练的情况。有受伤、疼痛加重或新出现的严重活动受限，请先停下并寻求专业帮助。','POST_TRAIN'],
 ['指南','rec','为今晚留出收尾时间','把作息安排放进日程','规律作息可以从选一个合适的收尾时刻开始。把它当作试一试的时间点，根据工作和家庭情况调整。','SLEEP_SHORT']
]
export function library(s){
 return `${head('随手翻翻','内容库','按自己的节奏，找一个用得上的办法。')}
 <label class="search">${icon('search',19)}<input type="search" id="search" aria-label="搜索内容库" placeholder="搜食谱、运动、睡前放松…" value="${esc(s.query)}"></label>
 <div class="filter">${['全部','指南','食谱','运动'].map(c=>btn('category',c,'pill',c,`aria-pressed="${c===s.category}"`)).join('')}</div>
 <div id="stories">${storyList(s)}</div>`
}
export function storyList(s){
 const rows=stories.map(([c,k,title,note,body,code],i)=>{
   if((s.category!=='全部'&&s.category!==c)||![c,names[k],title,note,body,s.rules[code].situation].join('').includes(s.query.trim()))return ''
   return btn('story',`${art(k)}<span><small>${c===names[k]?'运动指南':c+' · '+names[k]}</small><b>${title}</b><span>${note}</span></span>${icon('right',18)}`,'story '+k,i)
 }).join('')
 return rows||`<div class="box"><p>没有找到这个内容。</p>${btn('all','查看全部','alt')}</div>`
}
export function detail(i){
 const [c,k,title,note,body,code]=stories[i], ref=sources[k]
 return `<div class="article ${k}">${art(k)}<p class="soft">${c===names[k]?'运动指南':c+' · '+names[k]}</p><h2>${title}</h2><p>${body}</p>
 <a class="link" href="${ref[1]}" target="_blank" rel="noopener noreferrer">延伸阅读 · ${ref[0]} ↗</a>
 <p class="fine">选一件适合自己的事。身体不适时，请暂停行动，及时寻求专业帮助。</p>
 ${btn('choose','我想试这一件','primary',code)}</div>`
}
const pts=(cx,cy,r,i)=>[cx+r*Math.sin(i*2*Math.PI/3),cy-r*Math.cos(i*2*Math.PI/3)]
function radar(avg){
 const point=(v,i)=>pts(157,91,59*v/3,i).join(',')
 const full=avg.every(x=>x!=null)
 return `<svg viewBox="0 0 314 157" role="img" aria-label="引擎平衡雷达图">
 ${[1,2,3].map(v=>`<polygon points="${dims.map((k,i)=>point(v,i)).join(' ')}" fill="none" stroke="#d8cebb"/>`).join('')}
 ${dims.map((k,i)=>`<path d="M157 91L${point(3,i)}" stroke="#d8cebb"/>`).join('')}
 ${full?`<polygon points="${avg.map(point).join(' ')}" fill="#1f5c4a22" stroke="#1f5c4a" stroke-width="2"/>`:''}
 ${dims.map((k,i)=>{
 const [x,y]=pts(157,91,59*avg[i]/3,i)
 return `${avg[i]!=null?`<circle cx="${x}" cy="${y}" r="4.5" fill="${colors[k]}"/>`:''}<text x="${[157,68,246][i]}" y="${[18,137,137][i]}" fill="${colors[k]}" text-anchor="middle">${names[k]} ${avg[i]?.toFixed(1)??'—'}</text>`
 }).join('')}</svg>`
}
function trend(s,days,data){
 const x=i=>29+i*44,y=v=>103-(v-1)*42
 return `<svg viewBox="0 0 314 140" role="img" aria-label="周一到周日每日最后一次已确认自评">
 ${[1,2,3].map(v=>`<text x="3" y="${y(v)+4}">${v}</text><path d="M21 ${y(v)}H306" stroke="#dbd3bf" stroke-dasharray="4 4"/>`).join('')}
 ${days.map((d,i)=>`<text text-anchor="middle" x="${x(i)}" y="130" fill="${d===s.today?'#b8442c':'#696352'}">周${'一二三四五六日'[i]}</text>`).join('')}
 ${dims.map((k,n)=>{
 if(s.dim!=='all'&&s.dim!==k)return ''
 const dx=s.dim==='all'?(n-1)*6:0
 return days.map((d,i)=>{
   const v=data[d]?.[k]?.value, prev=data[days[i-1]]?.[k]?.value
   if(!v)return ''
   return `${prev?`<path stroke="${colors[k]}" stroke-width="2" d="M${x(i-1)+dx} ${y(prev)}L${x(i)+dx} ${y(v)}"/>`:''}<circle cx="${x(i)+dx}" cy="${y(v)}" r="3.4" fill="${colors[k]}"><title>${formatDay(d)} ${names[k]} ${v} 分</title></circle>`
 }).join('')
 }).join('')}</svg>`
}
export function week(s){
 const first=offset(s.today,-weekday(s.today)+s.week*7)
 const days=Array.from({length:7},(_,i)=>offset(first,i)),data=latest(s.rounds)
 const done=s.rounds.flatMap(r=>r.items.filter(i=>days.includes(i.doneAt?.slice(0,10))))
 const records=s.rounds.filter(r=>days.includes(r.created.slice(0,10))||r.items.some(i=>days.includes(i.doneAt?.slice(0,10))||days.includes(i.ratedAt?.slice(0,10))))
 const avg=dims.map(k=>{
   const values=days.map(d=>data[d]?.[k]?.value).filter(Boolean)
   return values.length?values.reduce((a,b)=>a+b)/values.length:null
 })
 const dates=new Set(done.map(i=>i.doneAt.slice(0,10)))
 return `<div class="line"><span class="step">一周回顾</span>${s.week?btn('thisWeek','回到本周','link compact'):''}</div>
 <h1>${s.week?'往期周报':'我的周报'}</h1>
 <div class="line dates">${btn('moveWeek',icon('left'),'square',-1,'aria-label="上一周"')}<b>${first.slice(0,4)} 年 ${formatDay(first)} — ${formatDay(days[6])}</b>${btn('moveWeek',icon('right'),'square',1,'aria-label="下一周" '+(s.week===0?'disabled':''))}</div>
 <div class="stats"><span>打卡 <b>${dates.size}</b> 天</span><span>完成 <b>${done.length}</b> 件</span><span>已反馈 <b>${done.filter(i=>i.feedback).length}</b> 件</span></div>
 <section class="box chart"><h2>本周趋势图</h2><div class="legend">
 ${['all',...dims].map(k=>btn('dim',names[k]||'全部','pill '+k,k,`aria-pressed="${s.dim===k}"`)).join('')}</div>
 ${trend(s,days,data)}<p class="fine">${avg.some(x=>x!==null)?'每天取该维度最后一次已确认的自评。空白日不连线。':'这周暂时没有自评。完成动作也可以不打分。'}</p></section>
 <section class="box chart"><h2>引擎平衡雷达图</h2>${radar(avg)}
 <p class="fine">只统计有自评的日期，取每个维度的周均值。三项都有记录时才连成面。</p></section>
 <div class="sect">这周的记录</div>
 ${records.map(r=>arrow(r.stage==='closed'?'result':'resume',`${formatDay(r.updated.slice(0,10))}　${esc(r.items[0].card?.title||s.rules[r.items[0].code].choices[+r.items[0].alt].title)} <small>· ${r.stage==='closed'?'回顾':'继续'}</small>`,r.id)).join('')||'<p class="sub">还没有打卡记录。</p>'}
 ${btn('home','回到今日日记','alt')}`
}
