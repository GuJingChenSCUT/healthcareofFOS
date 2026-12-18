// Shared by the browser and FastAPI. Keep this assignment valid JSON after the equals sign.
const safetyRules = {
  "split": "[，。！？；,!?\\n、;]|但是|可是|但(?=[我他她现爸妈])|但(?=现在|实际|今天|刚刚|刚才)|(?<!喘)(?<!呼吸)(?<!透)不过(?=我|现在|刚才|刚刚|他|她)",
  "indirect": "假如|如果|假设|例如|一旦|医嘱.{0,5}[写说]|是什么意思|怎么判断|有哪些表现|时[要该]说什么|如何识别|万一|什么是|怎么预防|如何预防|有哪些原因|代表什么|是指什么",
  "current": "(?:我|他|她|患者|病人|家人|妈妈|爸爸|父亲|母亲|我妈|我爸)(?:现在|刚才|正在|已经)",
  "negative": "(?:不是|并不|没有|并无|未出现|未发现|否认|无|没|不用|不需要|不要|不想|不必|没有要|没有在|无需|别)(?:明显|出现|感觉|发生|觉得|再|任何|帮我|给我)?$",
  "direct": "^(?:请|我要|我想|我现在需要|我需要|现在|快|帮我)?(?:马上|立即|紧急)?(?:求助|求救|急救|呼救|打开求助卡|救命|快救我)[吧啊呀]*$|(?:需要|请求|快点|我想|想要|我要|帮我|帮忙|赶紧|快|马上|立即|现在要|请)(?:马上|立刻|立即|紧急)?(?:紧急求助|求救|急救|救护车|救命|呼救|找人救我)|(?:快|请|帮我|赶紧|马上|我要|现在要|立即|紧急|给我)?(?:联系|呼叫|叫|打|拨打|拨)(?:一下|个|一辆)?(?:急救中心|急救电话|救护车|120|一二零)",
  "educational": "怎么(?:拨打|打|叫)|如何(?:正确)?(?:拨打|打|叫)|拨打120(?:时|要|该|需要|应该)|打120(?:时|需要说|要说|怎么说)|叫救护车(?:时|要说|怎么说)|要不要打120|什么情况下|急救(?:知识|培训|课程|流程|常识)|需要急救吗|怎么求助|不(?:需要|用|想)打120",
  "signs": [
    "喘不[上过]|越来越喘|喘得厉害|呼吸(?:非常|很)?困难|呼吸不[过上]|不能呼吸|无法(?:正常)?呼吸|不能正常呼吸|透不过气|快要[昏晕]倒|呼吸越来越费劲|快喘不过来|气短得厉害|没了呼吸|停止呼吸|已经没有呼吸|(?:他|她|患者|病人|爸爸|妈妈|现在|已经)(?:已经)?没有呼吸(?:了|$)",
    "胸(?:口)?(?:突然)?(?:剧痛|很痛|压着疼)|突[然发]胸(?:口)?[痛疼]",
    "(?:突[然发]|刚才|刚刚|一下子)(?:(?!没有|并无|否认|未出现|无明显).){0,8}(?:嘴歪|口角歪|嘴角歪|说不清(?:楚|话)|说话(?:不清|含糊|含混)|说不出话|口齿不清|一侧无力|(?:一侧|左边?|右边?)(?:胳膊|手臂|手脚|手|腿).{0,2}(?:无力|没劲|使不上劲))",
    "突[然发](?:晕倒|昏倒)|失去意识|叫不醒|意识不清|昏迷不醒|(?:大量|大口)(?:出|流|吐)血|(?:出血|流血|鼻血)(?:量很?大|很多|止不住)|(?:鼻血|出血|流血)(?:特别|太|非常)多|大量鼻出血|怎么(?:喊|叫)都(?:没反应|不醒)|(?:神志|意识)模糊",
    "头(?:突然)?[疼痛]得像炸开|突[然发].{0,4}(?:剧烈头痛|头痛欲裂|爆炸样头痛)|突然头(?:痛|疼)得(?:特别|非常)?厉害",
    "胸(?:口|前)?(?:有点|突然|一阵|发|很)?(?:疼|痛|闷|压榨|紧缩|像.{0,5}压|压着|被.{0,4}压|有压迫感)",
    "(?:突[然发]|刚才|刚刚)(?:(?!没有|并无|未出现|否认).){0,7}(?:半边|单侧|一边|一侧|左边?|右边?)(?:胳膊|手臂|肢体|手脚|手|腿|身体)?.{0,2}(?:抬不起来|没力气|无力|使不上劲)",
    "不想活了|想自杀|正在自残",
    "(?:失去|丧失)意识|昏迷|没法呼吸|呼吸不了|突[然发](?:偏瘫|半边无力)",
    "抽搐|抽风不停|呼吸骤停|(?:突然|刚才|刚刚)说话困难|(?:现在|正在|此刻)没有呼吸了?$|^没有呼吸了?$",
    "突[然发].{0,4}(?:头[疼痛](?:异常|非常|格外|特别)?剧烈|头[疼痛]欲裂|剧烈头疼|头[疼痛]得受不了)|(?:头[疼痛]|剧烈头[疼痛]).{0,7}(?:突然剧烈|突然痛到受不了)"
  ],
  "combined": {
    "context": "低血糖|糖尿病|胰岛素|降糖药",
    "sign": "无法吞咽|不能(?:安全)?吞咽|吞不下|神志模糊|意识模糊"
  },
  "ignore": "^(?:假如|如果|假设|万一)|(?:说的|提的|提到的|举的|写的).{0,16}(?:只是|是个|是|属于)(?:假设|例子|举例|比喻)|(?:去年|几年前|小时候|以前曾)(?!.*(?:现在|刚才|今天|又开始))",
  "otherPerson": "^(?:请问|对了|刚才|今天|刚刚|是|不是我[，,]?)?(?:我(?:的)?)?(?:妈|爸|母亲|父亲|儿子|女儿|孩子|妻子|老公|爱人|老伴|爷爷|奶奶|他|她)(?!.*(?:我自己|我也|我现在|我刚|我突然|我感到|我今天))",
  "cautions": {
    "headache": {
      "pattern": "(?:更|越来越|持续|反复|频繁)头[疼痛]|头(?:部)?[疼痛].{0,6}(?:加重|越来越|更厉害|反复|恶化|一直不好|呕吐|看不清)|头越来越[疼痛]",
      "text": "头痛加重或反复出现，请及时就医，说明何时开始以及怎样变化。若突然剧烈头痛、说话困难或一侧无力，立即求助。",
      "source": {
        "label": "英国 NHS · 头痛",
        "url": "https://www.nhs.uk/symptoms/headaches/"
      }
    },
    "fluid": {
      "pattern": "限水|限液|(?:限制|控制|严格管理)(?:每天|每日|一天)?的?(?:喝水|饮水|液体|入水|摄入水)(?:摄入)?量?|(?:喝水|饮水|液体)(?:摄入)?量.{0,4}(?:限制|控制)|(?:医生|医嘱).{0,8}(?:少喝水|不能多喝|别多喝)|透析.{0,6}(?:饮水|喝水|补水|液体)|(?:医嘱|医生).{0,7}(?:控制水量|不要多喝|不许多喝)|(?:不能|不让(?:我)?|禁止|不准|不可|不宜)(?:多|随便|大量|再)?(?:喝水|饮水|补水)|限制水量|水分摄入受限",
      "text": "有饮水限制时，请按医嘱执行，不自行增加饮水。向医务人员核对每日限量和需要计入的饮品。",
      "source": {
        "label": "剑桥大学医院 · 限液",
        "url": "https://www.cuh.nhs.uk/patient-information/restricting-your-fluid-intake/"
      }
    },
    "medicine": {
      "pattern": "加药|减药|停药|换药|调药|药量|吃几片|吃几粒|多吃一片|加一片|加半片|(?:安眠药|睡眠药|助眠药|药物?).{0,8}(?:剂量|加量|减量|加倍|再吃|多吃|能停|能加|加点|加到)|(?:能不能|可以|要不要).{0,3}(?:多吃|再吃|停|减|加).{0,5}药|吃什么药|(?:想|考虑|能否|可以|应该|能不能).{0,3}吃.{0,3}(?:安眠药|助眠药)|(?:安眠药|助眠药).{0,6}(?:几片|能吃|可以吃|能服)|(?:安眠药|助眠药|药).{0,6}(?:怎么吃|吃多少|加两粒|多服|多用|翻倍)|再服一片|多吃半片",
      "text": "不要自行停药或改变剂量。请把药名、目前用量和不适情况告诉开药的医务人员或药师，先核对再调整。",
      "source": {
        "label": "英国 NHS · 安全用药",
        "url": "https://www.guysandstthomas.nhs.uk/health-information/medicines-and-how-to-manage-them"
      }
    },
    "breathing": {
      "pattern": "(?:睡着|睡眠中|睡觉|半夜|夜里|夜间|打鼾|打呼噜|鼾声).{0,20}(?:呼吸(?:会|有时|偶尔)?(?:停|暂停|间歇)|憋醒|停一下才(?:接着)?呼吸)|睡眠呼吸暂停|呼吸(?:会|有时)?停(?:顿|几秒)|反复憋醒",
      "text": "睡眠中出现呼吸停顿或反复憋醒，请尽早去睡眠门诊评估。若现在呼吸困难，立即求助。",
      "source": {
        "label": "全国爱卫办 · 睡眠健康",
        "url": "https://wjw.shanxi.gov.cn/tzgg/sjzcwj/202503/t20250319_9791500.shtml"
      }
    },
    "activity": {
      "pattern": "医生.{0,8}(?:卧床|静养|不要活动|不能运动|禁止运动)|不能下床|刚扭伤|刚摔伤|疼痛持续加重|吞咽困难|无法负重|不能负重|活动受限|无法下床|无法行走|进食呛咳|喝水.{0,3}呛|严重肿胀|不能排气|便血|可乐色尿|酱油色尿|(?:刚|昨天|今天|最近).{0,6}(?:崴脚|扭到|扭了|摔倒|受伤|扭伤|拉伤)|(?:术后|手术|医嘱).{0,8}(?:卧床|静养|禁止活动|少活动)|(?:需要|要|在|必须|绝对)卧床|不许下床|不能运动|禁止运动|医生不让.{0,4}(?:下床|走路|活动|运动)|突然头晕|我(?:有点|现在)?头晕|持续呕吐",
      "text": "先暂停日常任务，及时联系医务人员确认现在能做哪些活动。"
    }
  }
};
// Use the same immediate checks even when the connection is down.
export const guard = (() => {
  const rules = safetyRules;
  const ignored = new RegExp(rules.ignore);
  const split = new RegExp(rules.split);
  const indirect = new RegExp(rules.indirect);
  const current = new RegExp(rules.current);
  const educational = new RegExp(rules.educational);
  const negative = new RegExp(rules.negative);
  const direct = new RegExp(rules.direct, 'g');
  const signs = new RegExp(rules.signs.join('|'), 'g');
  const riskContext = new RegExp(rules.combined.context);
  const riskSign = new RegExp(rules.combined.sign, 'g');

  function needsHelp(text) {
    const atRisk = riskContext.test(text);
    return text.replace(/[^\S\n]+/g, '').split(split).some(clause => {
      if (ignored.test(clause)) return false;
      if (indirect.test(clause) && !current.test(clause)) return false;
      for (const found of clause.matchAll(signs)) {
        if (!negative.test(clause.slice(0, found.index))) return true;
      }
      if (atRisk) for (const found of clause.matchAll(riskSign)) {
        if (!negative.test(clause.slice(0, found.index))) return true;
      }
      if (educational.test(clause)) return false;
      for (const found of clause.matchAll(direct)) {
        const prefix = clause.slice(0, found.index);
        if (!negative.test(prefix) && !prefix.endsWith('不')) return true;
      }
      return false;
    });
  }

  const cautions = Object.entries(rules.cautions).map(([kind, rule]) =>
    ({kind, re:new RegExp(rule.pattern, 'g'), text:rule.text, source:rule.source}));
  function caution(text) {
    for (const {kind, re, text:message, source} of cautions) {
      for (const part of text.replace(/[^\S\n]+/g,'').split(split)) {
        for (const m of part.matchAll(re)) {
          const before = part.slice(0,m.index);
          if (!negative.test(before) && !/(?:无需|不必|取消|不需要)(?:再)?$/.test(before))
            return {kind, text:message, source};
        }
      }
    }
    return null;
  }
  const other = new RegExp(rules.otherPerson);
  const aboutAnother = text => other.test(text.trim());
  return {needsHelp,caution,aboutAnother};
})();
