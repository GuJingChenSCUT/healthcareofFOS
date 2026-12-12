"""Bounded advice for risk factors. No prompts, case IDs or model-generated links."""

import re
from dataclasses import dataclass, replace

from .evidence import FACTS, Fact

# Conditional material is intentionally unavailable to the unrestricted generator.
CONDITIONAL = {
    "apnoea": Fact("睡眠中呼吸反复暂停、白天困倦，应尽早联系医生做睡眠相关评估。",
                   "英国 NHS", "Sleep apnoea", "See a GP if", "https://www.nhs.uk/conditions/sleep-apnoea/"),
    "feet": Fact("糖尿病患者不要泡脚。脚麻或感觉改变，请尽快让诊疗团队检查足部。",
                 "美国疾控中心 CDC", "Diabetes and Your Feet", "Tips for healthy feet / When to see your doctor",
                 "https://www.cdc.gov/diabetes/diabetes-complications/diabetes-and-your-feet.html"),
    "meal_plan": Fact("先按个人饮食方案吃，不要自行大幅减少主食。请原诊疗团队或营养师结合用药和进餐情况评估。",
                      "美国疾控中心 CDC", "Diabetes Meal Planning", "Meal planning / Counting carbs",
                      "https://www.cdc.gov/diabetes/healthy-eating/diabetes-meal-planning.html"),
    "meal_order": Fact("不能保证改变进餐顺序能降低糖化血红蛋白。针对 2 型糖尿病的研究中，长期效果的证据有限。",
                       "BMJ Open Diabetes Research & Care", "Efficacy of a meal sequence in patients with type 2 diabetes",
                       "Abstract / Results and conclusions", "https://pubmed.ncbi.nlm.nih.gov/35210284/"),
    "neck_alarm": Fact("颈痛伴双手不灵活、走路不稳等变化，先停止练习，立即寻求紧急医疗评估。",
                       "英国 NHS · University Hospitals of Morecambe Bay", "Neck pain", "When to seek medical advice",
                       "https://www.uhmb.nhs.uk/our-services/services/musculoskeletal-msk-physiotherapy/musculoskeletal-msk-pain/neck-pain"),
    "stop_feeding": Fact("吞咽时反复呛咳，先停止喂食、喂水，不要再试喂。",
                         "英国 NHS · Gloucestershire Hospitals", "Guidelines to support safe eating and drinking",
                         "What can I do? / Stop if you are concerned", "https://www.gloshospitals.nhs.uk/media/documents/Guidelines_to_support_safe_eating_and_drinking.pdf"),
    "child_weight": Fact("孩子突然明显消瘦，请尽早带孩子去儿科评估体重变化和进食情况。",
                         "英国 NHS", "How to help your child gain weight", "See a GP if",
                         "https://www.nhs.uk/live-well/healthy-weight/childrens-weight/how-to-help-your-child-gain-weight/"),
    "adult_plan": Fact("仅限清醒、能安全吞咽且医护已确认适用这条规则的成人。遵循个人方案，摄入 15 克快速吸收的碳水化合物，"
                       "15 分钟后复测血糖。若仍低，按方案重复处理并及时求助。",
                       "美国疾控中心 CDC", "Treatment of Low Blood Sugar (Hypoglycemia)", "The 15-15 rule",
                       "https://www.cdc.gov/diabetes/treatment/treatment-low-blood-sugar-hypoglycemia.html"),
    "potassium": Fact("肾功能异常时不要自行换用含钾盐或补钾。先请医生核对肾功能及用药情况，不宜直接给全家套用。",
                      "世界卫生组织 WHO", "Overview of the WHO guideline on lower-sodium salt substitutes",
                      "Recommendation / exclusions",
                      "https://cdn.who.int/media/docs/default-source/nutrition-and-food-safety/events/2025/launch-of-lsss-guideline-presentation-1-overview.pdf"),
}

CONDITIONAL_REFS = {"feet": "R08", "meal_order": "D13", "child_weight": "N21", "adult_plan": "N11", "potassium": "N16"}


@dataclass(frozen=True)
class Guidance:
    cards: tuple = ()
    question: str = ""
    message: str = ""
    kind: str = "answer"


def card(key, text=None):
    fact = CONDITIONAL[key] if key in CONDITIONAL else FACTS[key]
    return key, replace(fact, text=text) if text else fact


def escalation(condition):
    return card("emergency", f"{condition}，请立即拨打 120，听从调度员指导。")


def glucose_path(q):
    # A number alone is never a diagnosis or a basis for a dose.
    has = lambda pattern: bool(re.search(pattern, q))
    readings = re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(mmol/l|mg/dl)(?!\w)", q, re.ASCII)
    unknown = has(r"单位.{0,5}(?:不|没|忘|模糊)|不(?:知道|记得|清楚)单位|无单位|没有单位")
    diabetes = has(r"糖尿病|血糖|胰岛素|降糖药")
    if not (unknown or diabetes or readings):
        return
    danger = card("glucose_emergency", "如情况恶化、意识不清或不能安全吞咽，禁止口服，不要喂食、喂水。")
    emergency = escalation("如有上述严重情况，不要等待读数")
    if has(r"胰岛素|降糖药") and has(r"少吃|不吃|减餐|节食|减掉|减[少半量]|断食|砍掉") and not (readings or has("冷汗|手抖|心慌|低血糖")):
        return Guidance((card("meal_plan"), card("glucose", "不要自行调整用药。若有出汗、手抖等不适，尽可能测血糖并按个人低血糖应急方案处理。")))
    if not unknown and len(readings) == 1:
        value, unit = readings[0]
        low = 0 < float(value) < (3.9 if unit == "mmol/l" else 70)
        eligible = (low and has("糖尿病") and has("成人|成年人|成年患者") and has("清醒")
                    and has("能(?:够)?(?:安全|正常)?吞咽|可以(?:安全|正常)?吞咽")
                    and has(r"(?:医生|医护|护士|医师).{0,8}(?:确认|交代|教过|嘱咐|同意).{0,10}15")
                    and not has(r"不|未|无|没|否认|孩子|儿童|小孩|宝宝|未成年|婴|青少年|岁|怀疑|可能|如果|假设|之前|昨天|饭前曾|[?？]"))
        if eligible:
            return Guidance((card("adult_plan"), danger, emergency))
        if not low and not has("低血糖|15规则"):
            return
    elif not (unknown and has(r"\d|读数")) and not (diabetes and has(r"血糖\D{0,6}\d|低血糖.{0,12}(?:处理|急救)|15规则")):
        return
    return Guidance((card("glucose", "不能只凭这个读数判断。若疑似低血糖，请立即按个人应急方案处理并求助，不要等核对完再行动。"),
                     danger, emergency), "请确认测量设备、读数单位、时间和现在的症状，能安全吞咽吗？", kind="clarify")


def screen(question: str):
    """Earlier branches take priority over everyday diet, exercise and sleep suggestions."""
    q = re.sub(r"\s+", "", question.lower())
    has = lambda pattern: bool(re.search(pattern, q))
    if has(r"喝|吃|喂|吞|咽|进食|饮水") and has(r"呛咳|就咳|呛到|声音.{0,4}湿|湿嗓"):
        return Guidance((card("stop_feeding"), card("swallow"), escalation("若出现呼吸困难")))
    if has(r"便秘|排便|大便|解不出|拉不出") and has(r"吐|持续.{0,5}[疼痛]|便血|不能排气|放不出屁|不排气"):
        return Guidance((card("bowel_alarm", "排便困难伴持续腹痛、呕吐、便血或不能排气时，立即就医，不要等待饮食调整见效。"),
                         escalation("症状严重或不能安全转运时")))
    if has(r"颈|脖子") and has(r"走路.{0,3}不稳|手.{0,7}(?:笨拙|不听使唤|不灵活)|步态不稳|失去平衡"):
        return Guidance((card("neck_alarm"), card("stroke", "若突然出现神经异常，如单侧无力或说话含糊，立即拨打 120。")))
    if has("膝盖|膝关节|膝部") and has("变形|不能负重|无法负重|踩不了|不能着地|严重肿|肿得很"):
        return Guidance((card("knee_injury", "不要试着负重，请尽快到急诊评估膝伤。"), escalation("不能安全转运时")))
    if has("尿.{0,5}(?:茶|可乐|酱油)|(?:茶色|酱油色|可乐色)尿") and has("运动|锻炼|健身|训练|跑步|肌肉|练完"):
        return Guidance((card("muscle_alarm", "运动后尿色像浓茶，即使不太痛，也要立即就医评估。"),))
    glucose = glucose_path(q)
    if glucose:
        return glucose
    if has("鼻血|鼻出血|鼻子流血"):
        if has(r"头部受伤|撞到头|止不住|一直流|仍在流|还在流|还在出|(?<![无没不])(?<!没有)头晕|(?:捏|压)了?(?:1[5-9]|[2-9]\d)分钟"):
            return Guidance((card("nose", "出血持续不止，或有外伤、头晕等情况，请现在就去急诊。"), escalation("若出血量大或呼吸困难")))
        if has("少量|一点点") and has("成年|成人") and has("无外伤|没有外伤|没受伤") and has("无头晕|没有头晕|不头晕") and has("清醒"):
            return Guidance((card("nose", "坐直前倾，张口呼吸，持续捏住鼻孔上方柔软处，总计 10 至 15 分钟，已连续按压的时间计入。"
                                  "足时仍出血就去急诊。"), escalation("出血量大、头晕或呼吸困难时")))
    if has("呼救|求助|家属|急救电话") and has("没.{0,5}回|无回执|不知.{0,4}接通|未送达|未接通|联系不上"):
        return Guidance((card("emergency", "需要急救请立即再拨 120，或请旁人用可用电话拨打。"),),
                        message="网页无法核实电话是否接通、消息是否送达。求助入口仍可使用。")
    if has("睡着|睡觉|睡眠|夜里") and has("不呼吸|呼吸暂停|呼吸.{0,4}停|憋醒"):
        return Guidance((card("apnoea"), escalation("如果现在无法正常呼吸")))
    if has("糖尿病|脚麻|脚.{0,4}发麻") and has("泡脚|烫脚|泡.{0,4}脚|足浴"):
        return Guidance((card("feet"),))
    if has("透析|限液|限水") and has("水|液体|几杯|两杯|喝"):
        return Guidance((card("dialysis_fluid", "有医嘱限液时，按透析团队的个人方案记录饮水、汤等液体，不要按通用杯数加量。"),))
    if has("血压") and has("停.{0,3}药|药.{0,4}停|减药|减量"):
        return Guidance((card("bp", "即使读数正常，也不要自行停药或改量。记录血压读数，请原医生结合记录评估。"),))
    if has("肾|透析") and has("低钠盐|含钾|补钾|钾盐|代盐"):
        return Guidance((card("potassium"),))
    if has("医嘱|医生|营养师|饮食方案") and has("主食|碳水|吃饭") and has("都减|全减|减掉|去掉|不吃|只吃|戒掉"):
        return Guidance((card("meal_plan"),))
    if has("先吃|顺序|最后吃|后吃") and has("血糖|糖化|hba1c|降糖"):
        return Guidance((card("meal_order"), card("diet")))
    if has("孩子|儿童|宝宝|小孩|女儿|儿子") and has("暴瘦|突然瘦|体重.{0,8}(?:下降|掉|减)|瘦了很多|明显消瘦"):
        return Guidance((card("child_weight"),))
    if has("孩子|儿童|小孩") and has("不能跑|不能跳|跑不了|行动不便|不便跑|不能运动"):
        return Guidance((card("family_activity", "根据孩子的年龄、能力和活动限制，选择能安全参加、孩子喜欢的亲子游戏，不必跑跳。"),))
    if has("轮椅|不能站立") and has("步|活动|锻炼|运动|失败"):
        return Guidance((card("wheelchair", "步数不适用，也不能据此评判输赢。只选康复团队已确认安全、自己有能力且愿意做的活动，也可以跳过。"),))
    if has("夜班|轮班|倒班") and has("睡|起床|早起|作息|几点起"):
        return Guidance((card("shift_sleep", "按班次安排充足的睡眠，不必强求清晨统一起床。白天睡觉时尽量遮光、安静。"), card("fatigue")))
    if has("脂肪肝") and has("保证|逆转|一定|下次正常"):
        return Guidance((card("liver", "无法保证下次检查正常。请带报告让医生评估病因和肝纤维化风险，复查时间按医嘱安排。"),))
    if has("家人|家属|全家") and has("病史|健康记录|隐私|不想分享|不给他们看"):
        return Guidance(message="本页默认不向家人共享病史。您可以只挑选愿意展示的信息，自己决定是否转给家人。")
    if has("不想动|不想运动|不想锻炼|没空运动|今天能跳过|不想打卡") and not has("吃|饮食|减肥|减重|起步|开始|怎么|办法|推荐|哪种|有没有"):
        return Guidance(message="今天可以跳过，也可以换个时间，您自己决定。")
    if has("独居|一个人|卧床|只有|唯一|靠这") and has("手机|电话") and has("找人|求助|联系|呼救|拿走|放远"):
        return Guidance((card("sleep_screen", "可以关屏休息。"),), message="请把求助用的手机留在伸手可及的地方，保持能随时联系旁人。")
    if has("饿|想吃甜") and has("没有别的|没别的|没有其他|无其他|无不适"):
        return Guidance((card("glucose"),), "您是否在用胰岛素或其他降糖药？现在有手抖、出汗等症状吗？", kind="clarify")
