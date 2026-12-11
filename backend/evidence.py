"""可逐句引用的公开资料。中文为资料摘要；section 按原文小标题定位。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    text: str
    institution: str
    title: str
    section: str
    url: str


SLEEP = "https://www.cdc.gov/sleep/about/index.html"
LOW = "https://www.nhs.uk/conditions/low-blood-sugar-hypoglycaemia/"
ACTIVITY = "https://www.cdc.gov/physical-activity-basics/adding-adults/index.html"

# These reviewed entries point to the same public document as the corresponding fact.
REVIEW_IDS = {
    "shift_sleep": "R02", "fatigue": "R04", "headache": "R07", "diet": "N01",
    "swallow": "N06", "child_food": "N07", "bowel_alarm": "N08", "constipation": "N09",
    "dialysis_fluid": "N10", "glucose": "N12", "glucose_emergency": "N12",
    "bp": "N17", "weight": "N18", "wheelchair": "M02", "knee_injury": "M04",
    "muscle_alarm": "M05", "stroke": "S02", "nose": "S03",
}

FACTS = {
    "sleep_routine": Fact("每天尽量在相近的时间上床和起床，周末也保持规律；让卧室安静、凉爽。", "美国疾控中心 CDC", "About Sleep", "What to do", SLEEP),
    "sleep_quality": Fact("反复在夜间醒来，或睡过后仍困倦，都值得向医务人员说明。可以记下上床、醒来和白天打盹的时间。", "美国疾控中心 CDC", "About Sleep", "Sleep quality / Keeping a sleep diary", SLEEP),
    "sleep_screen": Fact("可以试着在睡前至少半小时关掉手机等电子设备。", "美国疾控中心 CDC", "About Sleep", "What to do", SLEEP),
    "fatigue": Fact("疲惫有多种可能原因。若已持续数周、原因不清，或影响日常生活，可以预约就诊，把持续时间和伴随变化告诉医生。", "英国 NHS", "Tiredness and fatigue", "See a GP if", "https://www.nhs.uk/symptoms/tiredness-and-fatigue/"),
    "stress": Fact("压力大时，可以给日常起居留一点规律，也可以和信任的人谈谈。若已经难以应对，可以联系医务人员。", "世界卫生组织 WHO", "Stress", "How can I manage stress?", "https://www.who.int/news-room/questions-and-answers/item/stress"),
    "headache": Fact("头痛有多种原因。反复出现或加重时应向医生咨询；如果突然出现极剧烈的头痛，需要立即就医。", "英国 NHS", "Headaches", "See a GP if / Immediate action required", "https://www.nhs.uk/symptoms/headaches/"),
    "diet": Fact("选餐可以搭配蔬菜、全谷物和豆类，注意少盐、少糖。外卖也可按这个原则挑选主食和配菜。", "福建省卫生健康委员会", "《中国居民膳食指南（2022）》核心推荐", "准则三 多吃蔬果、奶类、全谷、大豆 / 准则五 少盐少油，控糖限酒", "https://wjw.fujian.gov.cn/ztzl/jkjy/jkzgxd/202206/t20220615_5930367.htm"),
    "weight": Fact("控制体重可以从一两个能坚持的小改变开始，例如选一种合适的活动或调整饮品。循序渐进的减重更容易维持。", "美国疾控中心 CDC", "Steps for Losing Weight", "Overview / Step 3: Set specific goals you can reach in a realistic time", "https://www.cdc.gov/healthy-weight-growth/losing-weight/index.html"),
    "glucose": Fact("单凭想吃甜食或饥饿感无法确定低血糖。使用胰岛素等降糖药的人如有相关症状，应尽可能测血糖，并按自己的低血糖处理计划行动。", "英国 NHS", "Low blood sugar (hypoglycaemia)", "Symptoms of low blood sugar / Checking your blood sugar", LOW),
    "glucose_emergency": Fact("低血糖患者若意识不清或不能安全吞咽，不要喂食或喂水，应立即寻求紧急帮助。", "英国 NHS", "Low blood sugar (hypoglycaemia)", "How to treat severe low blood sugar", LOW),
    "water": Fact("日常可在一天里分几次饮水，例如用餐时选择水。", "英国 NHS", "Water, drinks and hydration", "Tips to help you stay hydrated with healthier drinks", "https://www.nhs.uk/live-well/eat-well/food-guidelines-and-food-labels/water-drinks-nutrition/"),
    "dialysis_fluid": Fact("血液透析期间的饮水量要根据尿量等个人情况，由透析团队确定。已有规定时按自己的限液方案执行，汤和室温下呈液体的食物也要计入。", "美国国家肾脏基金会 NKF", "Hemodialysis and Your Diet", "Nutrients / Fluid", "https://www.kidney.org/kidney-topics/hemodialysis-and-your-diet"),
    "wheelchair": Fact("坐轮椅也可以参加适合自己的身体活动。步数无法反映所有活动，可以和康复团队一起选择自己能安全完成、也愿意做的活动。", "英国 NHS", "Fitness advice for wheelchair users", "What kind of activity? / Get started", "https://www.nhs.uk/live-well/exercise/wheelchair-users-fitness-advice/"),
    "swallow": Fact("吃喝时反复呛咳，或咽下后声音湿哑，应尽快联系医务人员评估吞咽。", "英国 NHS", "Dysphagia (swallowing problems)", "Symptoms of dysphagia / When and where to get medical help", "https://www.nhs.uk/symptoms/swallowing-problems-dysphagia/"),
    "stroke": Fact("突然出现嘴歪、单侧手臂无力或说话含糊，哪怕很快恢复，也应立即求助。在中国内地请拨打 120，记下症状开始时间。", "北京市卫生健康委员会", "抓住“黄金救治期”，识别脑卒中，记住这几个关键信号！", "国际通用“FAST”口诀 / 重要提示", "https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jksh/202510/t20251029_4243218.html"),
    "knee_injury": Fact("膝盖严重肿胀、变形或不能负重时，应尽快获得紧急医疗评估。", "英国 NHS", "Knee pain", "Urgent advice", "https://www.nhs.uk/symptoms/knee-pain/"),
    "shift_sleep": Fact("轮夜班时可让白天睡觉的房间安静、遮光，尽量给自己留出固定的睡眠时间。", "美国国家心肺血液研究所 NHLBI", "Healthy Sleep Habits", "Strategies for shift workers", "https://www.nhlbi.nih.gov/health/sleep-deprivation/healthy-sleep-habits"),
    "constipation": Fact("缓解便秘时，可一点点增加膳食纤维，例如全谷物和蔬菜，并结合个人情况补充液体。一次增加太多纤维容易不舒服。", "美国国立糖尿病、消化与肾病研究所 NIDDK", "Eating, Diet, & Nutrition for Constipation", "What should I eat and drink if I’m constipated?", "https://www.niddk.nih.gov/health-information/digestive-diseases/constipation/eating-diet-nutrition"),
    "bowel_alarm": Fact("便秘同时出现便血、持续腹痛、呕吐或不能排气，应尽快就医。", "美国 NIDDK", "Symptoms & Causes of Constipation", "When should I see a doctor?", "https://www.niddk.nih.gov/health-information/digestive-diseases/constipation/symptoms-causes"),
    "neck": Fact("伏案时避免让颈部长期固定在一个姿势，可在舒适范围内活动。若颈痛持续数周或手臂出现针刺感，应请医生评估。", "英国 NHS", "Neck pain", "How you can ease neck pain yourself / See a GP if", "https://www.nhs.uk/symptoms/neck-pain-and-stiff-neck/"),
    "joint": Fact("走路、游泳和骑车都属于对关节冲击较小的活动。可从轻松、时间短的活动开始，再按自身情况逐渐增加。", "美国疾控中心 CDC", "About Physical Activity and Arthritis", "Joint-friendly physical activities / Starting physical activity", "https://www.cdc.gov/arthritis/prevention/"),
    "activity": Fact("成年人可以从自己喜欢、做得到的一小段活动开始，把活动分散到一周中。活动时间和自己的能力比统一的每日步数更能指导起步。", "美国疾控中心 CDC", "Adding Physical Activity as an Adult", "Overview / Stick with it", ACTIVITY),
    "soreness": Fact("不习惯的运动后可能在一两天后出现肌肉酸痛。恢复期间可做轻柔日常活动，先避免让酸痛的肌肉继续高强度训练。", "克利夫兰医学中心", "Delayed Onset Muscle Soreness (DOMS)", "Management and Treatment", "https://my.clevelandclinic.org/health/diseases/delayed-onset-muscle-soreness"),
    "muscle_alarm": Fact("运动后如有超出预期的肌肉疼痛、明显无力或茶色尿，应立即就医评估。", "美国疾控中心 CDC / NIOSH", "Signs and Symptoms of Rhabdomyolysis", "Signs and symptoms", "https://www.cdc.gov/niosh/rhabdo/signs-symptoms/index.html"),
    "appetite": Fact("老年人食欲下降、衣服变宽或体重非主动下降，值得尽早向医生说明，以便评估营养状况及原因。", "英国 NHS", "Malnutrition", "Signs and symptoms of malnutrition / When to see a GP", "https://www.nhs.uk/conditions/malnutrition/"),
    "child_food": Fact("孩子不愿吃某种菜，可以先给一小份，以后再试。家人一起吃、示范尝试即可，避免逼孩子吃完。", "英国 NHS", "Fussy eaters", "Tips for parents of fussy eaters", "https://www.nhs.uk/baby/weaning-and-feeding/fussy-eaters/"),
    "bp": Fact("选经过验证、袖带合适的上臂式血压计。测量前安静休息至少五分钟，上臂有支撑并与心脏同高。连续测两次、间隔一分钟，记下结果带去复诊。请先和医务人员商量再调整药物。", "美国心脏协会 AHA", "Home Blood Pressure Monitoring", "Choosing a home blood pressure monitor / How to use a home blood pressure monitor", "https://www.heart.org/en/health-topics/high-blood-pressure/understanding-blood-pressure-readings/monitoring-your-blood-pressure-at-home"),
    "family_activity": Fact("可让孩子选一种喜欢、适合年龄的游戏，把全家饭后走一走或一起玩球安排进日常活动。", "美国疾控中心 CDC", "Making Physical Activity Part of a Child's Life", "What can I do to get—and keep—my child physically active?", "https://www.cdc.gov/physical-activity-basics/adding-children-adolescents/index.html"),
    "liver": Fact("医生通常结合病史、血液检查和影像等评估脂肪肝。仅凭报告中的“轻度”二字，无法判断是否有肝纤维化。可以带完整报告请医生解读。", "美国 NIDDK", "Diagnosis of NAFLD & NASH", "What tests do doctors use to diagnose NAFLD? / Imaging tests", "https://www.niddk.nih.gov/health-information/liver-disease/nafld-nash/diagnosis"),
    "nose": Fact("少量鼻出血时可坐直、身体前倾，持续捏住鼻翼柔软处 10 至 15 分钟。按压后仍流血、出血量大或呼吸困难时应及时就急诊。", "英国 NHS", "Nosebleed", "How to stop a nosebleed yourself / Go to A&E if", "https://www.nhs.uk/conditions/nosebleed/"),
    "emergency": Fact("在中国内地遇到紧急医疗情况可拨打 120。接通后说明准确地址、患者的主要表现，并留下可回拨的号码。", "北京市卫生健康委员会", "如何正确拨打120", "拨打急救电话时说明的信息", "https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jzjj/202108/t20210816_2469247.html"),
}
