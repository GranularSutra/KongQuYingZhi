# -*- coding: utf-8 -*-
"""
空曲映智 · 智力核心 v2 —— 在迷你内核底座上改造，完成 demo目标 五项职能
  ①分词  ②NVAF词性标注  ③识别句子表意框架(24条指纹)  ④语料→三元组  ⑤资料问答+日常聊天
规格出处（全部来自用户上传文档，零自创规则）：
  [demo]  demo目标.txt                → 智力核心五职能；不守旧语法，只认 NVAF+指纹
  [词性]  词性分类思考13.txt           → L0(NVAF)/L1/L2 三级枚举，禁止自创标签；
                                         词条单行={L0,L1,L2,备注}，多义拆多行保留备选；
                                         N_default/V_default/F_default 兜底；歧义由微语境定，不由分词定
  [指纹]  典型句法粗指纹.txt           → 24条表意指纹：只看字面排布；嵌套/流水拼接/补充成分；
                                         歧义与引申语感写进Ext，不改框架；成语俗语固化成单元
  [案例]  小说案例.txt                 → 网文验证：流水拼接【24】、固化四字短语、"让得/使得/便是"
                                         只是词汇变体、字面模板不变；被=【17】字面必须出现
  [笔记1] 笔记整理-词位与切分.txt      → 右边是注意力着陆点；正反两遍切分不一致即报
  [笔记2] 笔记整理-句法指纹与专名识别.txt → 谁通过/把/被…；读+书名 → 高概率专名；N N 堆叠归专名候选
  [笔记3] 笔记整理-表意指纹和框架·其一.txt → 或为云雾=FN；"而我的"=省略了"水"；但我的=省略了"笔"
  [流程]  流程说明.txt                 → cutwords 唯一分词源，统计/读取不改切分结果；
                                         繁简归一属预处理；交叉校验不过即告警
  [总纲]  迷你内核.py 头注             → 信源七类、置信0~7整数；编号UniqueID动态绑定回收；
                                         槽位口径 subj/pred/obj/at/loc/quant/deg/neg/cond/nest/appel
  [待做]  待做1/待做2                  → 指代后置/正反切分/否定锚定/因果省略/虽然纵然/老=频率/时序/编号
[批示2026-12-06]（逐条裁决，见 demo 输出与 TESTS）：
  · 否定只锚紧跟词（已完成，neg_on=@pred/@attr）
  · 不≠无：不=范围否定¬P（1→-1）；无=缺无¬∃（→0）。不等价、不模糊，代价=1标志位可承受 → neg_kind
  · 槽位口径逐一短释（SLOT_DEF）；结论：够作表意框架元素标记——指纹管字面结构，槽位管语义落点，正交
  · V了V（笑了笑）固定用法：一条事实+Ext记录，不再碎成两条
  · 常用公式（构词层·常用≠必用≠必对）：NN=N/AN=N/VN=N/VV=V/AA=A/A·N·F=N/NA/NV，实现落点见 COMPOUND 注释
  · 古早语法残留不穷举，必要时直接作固定词（渐渐/惟/以为/确实/在理/推敲 已收；词语=共识的产物）
  · 形容词堆叠通常≤2：一高就乱，有的左有的右，各时代不同（AA=A 仅作常用公式）
  · 聊天≠RAG：当前聊天仅占位（问则答/述则记）；真聊天=语料统计择答，后期做，前提=三元组抽取过关
  · 推理：is_a 做成可传递边+类规则，数学逻辑可推（雨燕∈鸟 ∧ 鸟→飞 ⊢ 雨燕飞）——不是只有存储
  · 目标：未给目标不自答；问答只走固定枚举方向（缺目标≠神经病）
  · 事件锚点：Fact 从无主次，一条事件装满全部锚点（帮我订明天去北京的票=订{助:帮,托:我,时:明天,终:北京,宾:票}），不碎5片
  · 剧情标签：暂不加，稳定度由 source(信源七类)+conf(0~7) 承载（可靠=低成本稳定可复现），留待定夺
  · 五维定语义：时间|空间|交互|实体|逻辑 → 收束于 N|V|A|F（四象定词性，人和AI都能用）
  · 词表动态拆分/组合/重组、黑板+行为树（快照+逻辑，4D）：记入 TODO，暂不实现
"""
import re
import copy

# ==================== ① 词表：NVAF 三级（L0/L1/L2），多义项保留备选 ====================
# 词条单行 = {L0, L1, L2, usage, 备注}；多义 → 同词多行（词性分类思考13 标注约束）
#
# 五维定语义（粗分类·人工审阅用，目前不给AI）：世界=时间|空间|交互|实体|逻辑 → 收束四象：
#   实体+空间载体→N；交互→V；属性(含时间刻画/频率)→A；逻辑/结构→F。四象定词性（人和AI都能用）。
#
# 【常用公式】（构词法/词源层。组合规则告诉你词汇由来与古代语法/口语组合方式。常用≠必用≠必对）
#   NN=N  南京大学/小米手机（分级定位/限定）      → 实现：指纹F8 + read名词堆叠合并
#   AN=N  长发（怎么样的事物）                    → 实现：指纹F7（固化则F10）
#   VN=N  踢球（做了什么事情）                    → 实现：指纹F6/F9
#   VV=V  推敲/生长（连续并列动作）               → 固定词直收；笑了笑=V了V固定用法记Ext
#   AA=A  极冷/真高（连续并列修饰）               → A分支追加；堆叠通常≤2（批示：一高就乱）
#   A/N/F=N 指代即名词                           → N分支兜底
#   NA    面黄肌瘦/海枯石烂（定语后置）           → 指纹F4/F11
#   NV    王立于沼上（定语后置）                  → 指纹F12
LEX = {}
def _w(ws, l0, l1, l2, usage=None, note=None):
    for w in ws.split():
        LEX.setdefault(w, []).append((l0, l1, l2, usage or {}, note or ''))

# ---- F：虚词/标记（F_tone/F_modal/F_aspect/F_struct/F_Prep/F_Logic）----
_w("不 别 非", 'F', 'F_Logic', 'F_neg', None, '范围否定 ¬P（1的反面是-1）')
_w("没", 'F', 'F_Logic', 'F_neg', None, '否定（没去=¬去）')
_w("无", 'F', 'F_Logic', 'F_neg', {'exist': True}, '缺无 ¬∃（→0，无可取反的命题）——与不不等价，不模糊')
_w("因为 由于", 'F', 'F_Logic', 'F_because', None, '接原因')
_w("所以", 'F', 'F_Logic', 'F_so', None, '结果')
_w("如果 若", 'F', 'F_Logic', 'F_condition', None, '条件')
_w("虽然 纵然 纵使", 'F', 'F_modal', 'F_modal_although', {'expect_but': True}, '反概率标记+预告省略But（待做1#7）')
_w("但 但是 不过", 'F', 'F_Logic', 'F_but', None, '转折')
_w("还是 仍 反倒 居然", 'F', 'F_modal', 'F_modal_instead', {'anti_expect': True}, '情态·反预期')
_w("幸亏 多亏", 'F', 'F_modal', 'F_modal_lucky', None, '情态')
_w("该 应当 理当", 'F', 'F_modal', 'F_modal_should', None, '主张/建议')
_w("能 可", 'F', 'F_modal', 'F_modal_able', None, '能力')
_w("或", 'F', 'F_Logic', 'F_or', None, '选择')
_w("和 与 及 并", 'F', 'F_Logic', 'F_and', None, '并列')
_w("而", 'F', 'F_Logic', 'F_and', None, '承接/并列（软）')
_w("每", 'F', 'F_Logic', 'F_every', None, '每')
_w("就 于是", 'F', 'F_Logic', 'F_then', None, '次第')
_w("然后 之后 以后 以前", 'F', 'F_Logic', 'F_then', {'seq': True}, '时序指针，非条件（待做1#9）')
_w("的 地 之", 'F', 'F_struct', 'F_struct_de', {'de': '的'}, '结构助词')
_w("得", 'F', 'F_struct', 'F_struct_de', {'de': '得'}, 'V得A 引出（指纹5）')
_w("把 将", 'F', 'F_struct', 'F_struct_make', {'voice': '把'}, '把字处置（指纹18，就一个）')
_w("被 受 遭", 'F', 'F_struct', 'F_struct_be', None, '被动字面（指纹17）')
_w("在 从 到 于 至", 'F', 'F_Prep', 'F_Prep_space', {'loc': True}, '介词·接空间')
_w("对 就而言", 'F', 'F_Prep', 'F_Prep_obj', None, '引出论述对象')
_w("了", 'F', 'F_aspect', 'F_aspect', {'asp': '了'}, '完成体')
_w("着 过 正 曾", 'F', 'F_aspect', 'F_aspect', None, '体标记')
_w("要", 'F', 'F_aspect', 'F_aspect', {'asp': '将来'}, '将来（他明天要来）——多义项之一')
_w("吗 呢 吧", 'F', 'F_tone', '-', {'quest': True}, '语气·疑问')
_w("哦 嗯 唉", 'F', 'F_tone', '-', None, '语气')

# ---- N：名词/实体 ----
_w("我 我们", 'N', 'N_pron', 'N_pron_self')
_w("你 你们", 'N', 'N_pron', 'N_pron_you')
_w("他 她 它 其", 'N', 'N_pron', 'N_pron_ta')
_w("这 那", 'N', 'N_pron', 'N_pron_this', {'post': True}, '指代后置，语义落右核（待做1#2）')
_w("谁", 'N', 'N_query', 'N_query_who', None, '问主体')
_w("什么", 'N', 'N_query', 'N_query_what', None, '问事物')
_w("哪里 哪儿", 'N', 'N_query', 'N_query_where', None, '问处所')
_w("为什么 凭什么", 'N', 'N_query', 'N_query_why', None, '因果、目的')
_w("怎么 怎样 如何", 'N', 'N_query', 'N_query_how', None, '问方式状态')
_w("昨天 今天 明天 今晚", 'N', 'N_time', '-', None, '时间')
_w("萧炎 薰儿 云韵 纳兰", 'N', 'N_name', 'N_name_person', None, '人名（演示）')
_w("小米", 'N', 'N_name', 'N_name_org', None, '组织名（演示）')
_w("春秋", 'N', 'N_name', 'N_name_item', None, '作品名（读+书名，笔记2）')
_w("家族 队伍", 'N', 'N_name', 'N_name_org', None, '组织')
_w("人 学生 少年 中年 男子", 'N', 'N_entity', 'N_body', None, '个体')
_w("爸 妈", 'N', 'N_entity', 'N_body', {'kin': True}, '亲属')
_w("哥哥 姐姐 小姐 公子", 'N', 'N_entity', 'N_body', {'appel': True}, '亲属称呼（萧炎哥哥）')
_w("指甲 唇角 掌心 眸子 小脸 呼吸 腰", 'N', 'N_entity', 'N_body', None, '器官/组织')
_w("鸟 雨燕 鱼 猫 狗", 'N', 'N_entity', 'N_animal', None, '动物')
_w("松树 幼苗", 'N', 'N_entity', 'N_plant', None, '植物')
_w("苹果 青苹果 酸辣白菜 饭 酱油 醋 粮食", 'N', 'N_entity', 'N_food', None, '食物')
_w("钢笔 手机 鞋子", 'N', 'N_entity', 'N_cloth', None, '工具/衣物')
_w("药 票", 'N', 'N_entity', '-', None, '物')
_w("水 云雾 海啸 蒸汽 溪流", 'N', 'N_entity', 'N_nature_env', None, '自然')
_w("家 教室 北京", 'N', 'N_entity', 'N_house', {'place': True}, '建筑/处所')
_w("石碑 铁锅", 'N', 'N_entity', '-', None, '物名·专名候选（笔记2）')
_w("自嘲 疼痛 信息 代名词 实力 废物 法 天下 作业", 'N', 'N_abstract', '-', None, '抽象')
_w("信息", 'N', 'N_abstract', 'N_signal', None, '信号/信息')
_w("一 二 三 十 百 千 万", 'N', 'N_number', '-', None, '整数')
_w("种 个 位 张 桌 抹 阵 杯 袋 匹 坛 碗", 'N', 'N_unit', 'N_unit_blurry', {'unit': True}, '量词')
_w("米 元 年 月 日 时 分 秒", 'N', 'N_unit', 'N_unit_stand', None, '标准单位')
_w("上 下 里 中 之中 内 外", 'N', 'N_space', 'N_space_direction', {'loc_post': True}, '方位后置')
_w("你好 请 谢谢", 'N', 'N_default', '-', None, '固化短语·单元素成句（指纹23）')
# 固定词（批示：古早残留/惯用语不穷举语法，直接作固定词。词语=共识的产物）
_w("渐渐", 'A', 'A_abstract', '-', None, '渐变·时间流式刻画')
_w("确实", 'A', 'A_abstract', '-', None, 'really（现代口语）')
_w("在理", 'A', 'A_abstract', '-', None, '固定评价（说的在理）')
_w("惟", 'F', 'F_tone', '-', None, '古语气词·固定（惟王建国）')
_w("以为", 'V', 'V_default', '-', None, '固词（古文：凭此作为）')
_w("推敲", 'V', 'V_think', '-', None, 'VV=V 固定词（历史遗留，不拆）')

# ---- A：形词/属性（系统内无副词）----
_w("很 非常 太 微微", 'A', 'A_degree', 'A_Very', None, '程度')
_w("更 越", 'A', 'A_degree', 'A_More', {'deg_post': True}, '更')
_w("最", 'A', 'A_degree', 'A_Most', None, '最')
_w("极", 'A', 'A_degree', 'A_extreme', {'deg_post': True}, '极')
_w("常 老是 总 经常 通常 从来", 'A', 'A_default', 'A_frequency', None, '频率（老≈often，待做1#8）')
_w("曾经 早就 早晚 已经", 'A', 'A_default', 'A_time', None, '时间性属性')
_w("一些 许多 巨量 仅仅 只 多", 'A', 'A_default', 'A_much', {'deg_post': True}, '多少')
_w("都 全 所有 一半 少数 多数", 'A', 'A_Proportion', '-', None, '占比（全称）')
_w("可能 也许 大概 必", 'A', 'A_possible', '-', None, '概率')
_w("好 傻 聪明 亲民 实惠 漠然 木然 落寞 安静 苦涩 急促 无奈 自嘲 努力 钻心 清", 'A', 'A_abstract', '-', None, '兜底评价/状态')
_w("绿 红 黄 蓝 黑 白", 'A', 'A_stat', 'A_color', None, '颜色')
_w("大 小 巨 微 细", 'A', 'A_stat', 'A_size', None, '大小')
_w("高 低", 'A', 'A_stat', 'A_height', None, '高低')
_w("深 浅", 'A', 'A_stat', 'A_depth', None, '深浅')
_w("快 慢", 'A', 'A_default', 'A_quick', None, '快慢')
_w("面无表情 意气风发 倾国倾城", 'A', 'A_abstract', '-', None, '固化四字短语（小说案例·不拆框架）')

# ---- V：动词/交互 ----
_w("吃", 'V', 'V_act', 'V_eat')
_w("扔 击 拿 提", 'V', 'V_act', 'V_hand')
_w("压 挤 加热", 'V', 'V_act', 'V_Phys', {'物理': True}, '可反复验证→可靠/7')
_w("放", 'V', 'V_act', 'V_Put')
_w("做 烹饪", 'V', 'V_act', 'V_Cook')
_w("玩 扮演", 'V', 'V_act', 'V_Play')
_w("检查 批改", 'V', 'V_act', 'V_check')
_w("制造 制作 生产", 'V', 'V_act', 'V_produce')
_w("打碎 摧毁", 'V', 'V_act', 'V_destroy')
_w("打 驱赶 读 写 笑 迟到 滚 订 依 买 讨论 浪费", 'V', 'V_act', '-')
_w("帮 替", 'V', 'V_act', '-', {'aux': True}, '服务标记：附于下一个V，不独立成事件（批示·事件不碎片化）')
_w("带来", 'V', 'V_act', 'V_produce')
_w("思考 预料", 'V', 'V_think', '-')
_w("觉得 想", 'V', 'V_think', 'V_think_Emotion', {'nest': True}, 'nest引小句')
_w("喜欢 爱 讨厌 恐惧 期待 感到", 'V', 'V_think', 'V_think_Emotion', None, '情感动作')
_w("怕", 'V', 'V_think', 'V_think_Emotion', None, '恐惧忧虑（待做1）')
_w("知道 了解 理解 得知", 'V', 'V_think', 'V_think_know', {'nest': True})
_w("说 喊 问", 'V', 'V_act', 'V_speak', {'nest': True})
_w("会", 'F', 'F_modal', 'F_modal_able', None, '能力（他会做饭）')
_w("会", 'V', 'V_think', '-', None, '预判/陈述（今天会下雨）')
_w("要", 'V', 'V_choose', '-', None, '选择（我要那个）——多义项之二')
_w("要", 'V', 'V_Need', '-', None, '需要——多义项之三')
_w("选择 挑", 'V', 'V_choose', '-')
_w("是 为", 'V', 'V_is', '-', None, '判断系词')
_w("去 来 到 回", 'V', 'V_move', '-', {'goal': True}, '位移；谓词已落再+去X=目的/终点补充，不碎新事件')
_w("走 转身 扫过 站 摔 跑 刺进 后退 升起 飞 游", 'V', 'V_move', '-')
_w("出", 'V', 'V_move', '-', {'post_verb': True}, '附于前V：驱赶出')
_w("生 发", 'V', 'V_start', '-')
_w("死 熄 灭", 'V', 'V_stop', '-')
_w("完", 'V', 'V_stop', '-', {'post_verb': True}, '附于前V：写完/吃完')
_w("连 结 附", 'V', 'V_attach', '-')
_w("比 较 量 分", 'V', 'V_compare', '-')
_w("让 使 令", 'V', 'V_Caus', '-', {'caus': True}, '使役（指纹3：N1 V N2 VP）')
_w("导致 引发", 'V', 'V_Cause', '-', {'caus': True}, '致使（小说案例：同一指纹）')
_w("希望 盼望", 'V', 'V_think', 'V_think_Emotion', {'caus': True, 'nest': True}, '致使‑愿望通用框架')
_w("需要", 'V', 'V_Need', '-')
_w("有 存在", 'V', 'V_exist', '-')
_w("有着", 'V', 'V_abstract', 'V_Poss')
_w("拥有", 'V', 'V_abstract', 'V_Poss')
_w("获得 得到", 'V', 'V_abstract', 'V_Get')
_w("给 送给", 'V', 'V_abstract', 'V_Give')
_w("变 变成 成为", 'V', 'V_abstract', 'V_change', {'物理': True}, '可反复验证→可靠/7')
_w("看 听 嗅 闻", 'V', 'V_sense', '-')
_w("用 通过", 'V', 'V_func', '-')
_w("用来", 'V', 'V_func', '-', None, '固式：用来X')
_w("同意 接受 反对 拒绝", 'V', 'V_agree', '-')
_w("下雨", 'V', 'V_exist', '-', None, '气象存现事件')
_w("狠", 'A', 'A_abstract', '-', None, '程度评价')

# 多义项微语境挑选（词性分类思考13：语境不同，含义不同；歧义不由分词定）
# 返回值 = 义项下标；要: 0将来体(V前) 1选择(N前) 2需要；会: 0预判(时间前) 1能力
SENSE_RULES = {
    '要': lambda nxt: (0 if nxt is not None and nxt.l0 == 'V' else
                       1 if nxt is not None and nxt.l0 == 'N' else 2),
    '会': lambda nxt: (1 if nxt is not None and nxt.l1 == 'N_time' else 0),
    # 会: 0=能力F_modal_able(默认) / 1=预判V_think(会+时间：今天会下雨)
}

SURNAMES = {"萧", "云", "纳兰", "薰"}       # 姓氏表·演示子集（笔记2：专名识别）
TITLE_VERBS = {"读", "看", "写", "听"}      # 读+书名 → 高概率专名（笔记2 例句1）
POST_NUM = {"种", "个", "位", "张", "桌", "人", "抹"}   # 这/那 + 量 + 核
PRON_SET = {"我", "你", "他", "她", "它"}

def load_extra_dict(path):
    """接入本地词库（为规模化作好接口，对齐流程说明的主词典+扩展词典口径）：
    TSV 每行 = 词\\tL0\\tL1\\tL2[\\t备注]，#开头为注释行，空行跳过；多义项=同词多行。
    纪律：词典只增不改切分/读取逻辑；usage 标志由核心词表承担，扩展词默认无标志。
    返回并入词条数。"""
    n = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) < 4 or not cols[0].strip():
                continue
            w, l0, l1, l2 = (c.strip() for c in cols[:4])
            note = cols[4].strip() if len(cols) > 4 else ""
            LEX.setdefault(w, []).append((l0, l1, l2, {}, note))
            n += 1
    return n

# ==================== ② 切词：正反两遍，不一致即报（待做1#3 / 笔记1） ====================
def _cut_fwd(text, maxlen=4):
    out, i = [], 0
    while i < len(text):
        hit = None
        for L in range(min(maxlen, len(text) - i), 1, -1):
            if text[i:i+L] in LEX:
                hit = text[i:i+L]; break
        hit = hit or text[i]
        out.append(hit); i += len(hit)
    return out

def _cut_bwd(text, maxlen=4):
    out, i = [], len(text)
    while i > 0:
        hit = None
        for L in range(min(maxlen, i), 1, -1):
            if text[i-L:i] in LEX:
                hit = text[i-L:i]; break
        hit = hit or text[i-1]
        out.append(hit); i -= len(hit)
    return out[::-1]

def cut(text):
    f, b = _cut_fwd(text), _cut_bwd(text)
    return f, (f == b)

# ==================== ③ 标注：NVAF L0/L1/L2；未登录兜底不阻断 ====================
class Tok:
    __slots__ = ("w", "l0", "l1", "l2", "usage", "note", "unknown")
    def __init__(self, w, unknown=False):
        self.w, self.unknown = w, unknown

def _mk(w, l0, l1, l2, usage=None, note=None):
    t = Tok.__new__(Tok)
    t.w, t.l0, t.l1, t.l2, t.usage, t.note, t.unknown = w, l0, l1, l2, usage or {}, note or '', False
    return t

def _mk_unknown(w):
    t = Tok.__new__(Tok)
    t.w, t.l0, t.l1, t.l2, t.usage, t.note, t.unknown = w, 'N', 'N_default', '-', {}, '兜底', True
    return t

def _pick(words, i):
    """多义项：微语境挑选（词性分类思考13 标注约束·规则2）"""
    w = words[i]
    senses = LEX.get(w)
    if not senses:
        return None
    if len(senses) > 1 and w in SENSE_RULES:
        nxt = _mk_unknown(words[i+1]) if i + 1 < len(words) and words[i+1] not in LEX else (
              Tok(words[i+1]) if i + 1 < len(words) else None)
        if nxt is not None and not getattr(nxt, 'l0', None):
            if nxt.w in LEX:
                nxt = _mk(nxt.w, *LEX[nxt.w][0][:3], LEX[nxt.w][0][3])
        k = SENSE_RULES[w](nxt)
        if 0 <= k < len(senses):
            return senses[k]
    return senses[0]

def tag(words):
    """标注 + 兜底合词：姓+名→人物专名；读/看+双字→作品名（笔记2）；数+量→N_quantity"""
    raw = []
    for i, w in enumerate(words):
        s = _pick(words, i)
        if s:
            raw.append(_mk(w, *s[:3], s[3], s[4]))
        else:
            raw.append(_mk_unknown(w))
    out, i = [], 0
    while i < len(raw):
        t = raw[i]
        if (t.unknown and i + 1 < len(raw) and raw[i+1].unknown
                and len(t.w) == 1 and len(raw[i+1].w) == 1):
            pair = t.w + raw[i+1].w
            prev_w = out[-1].w if out else ''
            if t.w in SURNAMES:
                out.append(_mk(pair, 'N', 'N_name', 'N_name_person', None, '姓氏+名→人物专名'))
            elif prev_w in TITLE_VERBS:
                out.append(_mk(pair, 'N', 'N_name', 'N_name_item', None, '读+双字→作品名专名候选'))
            else:
                out.append(_mk(pair, 'N', 'N_default', '-', None, '兜底合词'))
            i += 2
        elif (t.l1 == 'N_number' and i + 1 < len(raw) and raw[i+1].l1 == 'N_unit'):
            out.append(_mk(t.w + raw[i+1].w, 'N', 'N_quantity', '-', None, '数+量→数量'))
            i += 2
        else:
            out.append(t); i += 1
    return out

# ==================== ④ 表意指纹：24条，只看字面排布（典型句法粗指纹） ====================
def fingerprint(toks):
    """返回 (主框架ID, 备选框架IDs, 说明)。歧义不改框架，可能性记入 Ext/备选。"""
    alts, note = [], ''
    if not toks:
        return ('F24', [], '空')
    l2s = [t.l2 for t in toks]
    l1s = [t.l1 for t in toks]
    def has(x): return x in l2s
    def has_l1(x): return x in l1s

    if has('F_struct_be'):
        return ('F17', alts, 'F-be N V 被动框架（字面出现"被"）')
    if has('F_struct_make'):
        return ('F18', alts, '把字处置框架（字面出现"把/将"）')
    if toks[0].l0 == 'F' and (has('F_because') or has('F_condition') or has('F_modal_although')):
        return ('F20', alts, '逻辑从句框架 F-logic …，主句')
    if has('F_but'):
        return ('F21', alts, '转折接续 主句 F_but 从句')
    if has('F_and'):
        return ('F19', alts, '并列框架 X F_and X')
    if any(t.l1 == 'N_query' for t in toks):
        return ('F22', alts, '问答框架 N_query …？')
    if has_l1('V_Caus') or has_l1('V_Cause'):
        return ('F3', alts, 'N₁ V N₂ VP 致使‑愿望通用框架')
    for i, t in enumerate(toks):
        if t.l2 == 'F_struct_de':
            de = t.usage.get('de')
            prev_v = i > 0 and toks[i-1].l0 == 'V'
            nxt_a = i + 1 < len(toks) and toks[i+1].l0 == 'A'
            if nxt_a and prev_v and (de == '得' or de == '的'):
                if de == '的':
                    note = '"的"为"得"网文变体（小说案例：站的越高）'
                return ('F5', alts, 'V F_de A 动作追加属性' + ('；' + note if note else ''))
    # 或为云雾 → FN（笔记3：图三）
    for i, t in enumerate(toks):
        if t.l2 == 'F_or' and i + 1 < len(toks) and toks[i+1].l1 == 'V_is':
            return ('F13', alts, '"或为"作标记 F + N（笔记3·FN）')
    if has_l1('F_Prep'):
        return ('F13', alts, 'F N 介词片段（环境/范围/条件）')
    # 的字指称
    for i, t in enumerate(toks):
        if t.l2 == 'F_struct_de' and t.usage.get('de') == '的':
            if i > 0 and toks[i-1].l0 == 'A':
                break  # A+的+… → 修饰，不转指称
            if i + 1 < len(toks) and toks[i+1].l0 == 'N':
                return ('F16', ['F7'], 'N1 的 N2 的字归属')
            return ('F15', alts, 'N 的 指称转换（X的=省略中心词）')
    # 体标记 VF（V开头且无主语N，如：笑了 / 走过）
    if has('F_aspect') and [t for t in toks if t.l0 == 'V'] and \
       (not [t for t in toks if t.l0 == 'N']):
        return ('F14', alts, 'V F 动词+后置体标记')
    # 核心：内容词字面序列（去掉 F 标记）
    core = [t for t in toks if t.l0 in ('N', 'V', 'A')]
    c = ''.join(t.l0 for t in core)
    if 'NVN' in c or (has_l1('V_is') and c.count('N') >= 2):
        return ('F1', ['F9'], '核心交互框架 谁-V-什么（判定系词填入NVN槽；宾语可嵌套）')
    if c and c[0] == 'N' and 'V' in c[1:]:
        return ('F1', ['F24'], '核心交互框架（含否定/程度/补充成分插入）')
    if c == 'NV':
        return ('F2', ['F12'], '主体自发生交互（无宾语）')
    if c.startswith('VN') or 'VN' in c:
        return ('F6', ['F9'], '无主语述宾短语')
    if c == 'VNA':
        return ('F9', ['F6'], 'VN=N 动作事件整体指称 + A 评述')
    if c == 'VA':
        return ('F12', ['F23'], 'V A（定语后置NV/独立）')
    if c.startswith('NA'):
        return ('F4', ['F11'], '主体追加属性描述（无系动词）；F11 同字面')
    if c == 'AN':
        return ('F7', ['F10'], '属性修饰实体；AN 固化则 F10')
    if c == 'NN':
        return ('F8', alts, '名词堆叠 N N=N（分级限定/专名构成）')
    if len(core) == 1:
        return ('F23', alts, f'单元素独立成句（{core[0].l0}）')
    return ('F24', alts, '流水拼接/未归入基础框架（记 Ext，不新造框架）')

# ==================== ⑤ 事实与实体（交接书槽位 + 待做2编号） ====================
class Fact:
    __slots__ = ("subj", "pred", "obj", "attr", "vattr", "neg", "neg_on", "neg_kind",
                 "deg", "freq", "quant", "quant_neg",
                 "at", "loc", "cond", "concess", "concess_ok", "seq", "nest", "appel",
                 "alt", "voice", "perfect", "aspect", "mode", "query", "qword",
                 "source", "conf", "ext", "_phys", "_nest_pred", "_in_nest", "_caus", "_caus_n2", "_goal", "_pred_l1")
    def __init__(self):
        for s in Fact.__slots__:
            setattr(self, s, None)
        self.ext = {}
        self.source, self.conf = "记载", 6      # [总纲] 信源七类；默认记载/6
    def ok(self):
        return self.subj or self.pred

class Store:
    """实体编号：动态生成、绑定、回收（待做2#1）"""
    def __init__(self):
        self.ents, self.by_name = [], {}
    def ent(self, name):
        if name is None: return None
        if name not in self.by_name:
            self.ents.append({"id": f"E{len(self.ents)+1}", "name": name, "cls": None, "facts": 0})
            self.by_name[name] = self.ents[-1]
        return self.by_name[name]

# ==================== ⑥ 流式读句（低功耗追加：锚点先落地、不建树、不移位） ====================
def read(toks, store, ctx):
    facts, cur = [], Fact()
    pend_neg = pend_negk = pend_cond = pend_concess = pend_post = pend_loc = pend_de = False
    pend_vattr = pend_de_ref = pend_aux = pend_skip_v = False
    post_prefix = ''
    prev_t = None

    def resolve_de_ref():
        """F15：X的 → 指称转换，中心词省略记 Ext（笔记3：但我的=省略笔；而我的=省略水）"""
        nonlocal pend_de, pend_de_ref
        if pend_de_ref and cur.subj and cur.pred is None and cur.obj is None:
            cur.subj = cur.subj + "的"
            head = ctx.get("last_core")
            if head:
                cur.ext["省略"] = head
            pend_de = pend_de_ref = False

    def flush(f):
        nonlocal pend_de, pend_de_ref
        if pend_de_ref:
            resolve_de_ref(); pend_de_ref = False
        if not f.ok():
            ctx.pop("conj", None)
            return
        if ctx.get("cause") is not None:                 # 待做1#6：因果省略→弱标记+置信降档
            f.cond = "因:" + ctx["cause"]
            f.conf = 6 if ctx.get("saw_suoyi") else 4
            ctx["cause"] = None
        if ctx.get("concess") is not None:               # 待做1#7：虽然=纵然
            f.concess = "纵然:" + ctx["concess"]
            f.concess_ok = bool(ctx.get("but_seen"))
            f.conf = min(f.conf, 5)
            ctx["concess"] = None
        if ctx.get("seq_next"):                          # 待做1#9：时序承接，非条件
            f.seq = "承:" + ctx["seq_next"]; ctx["seq_next"] = None
        if f.voice == "被" and f.subj is None and ctx.get("last_subj"):
            f.subj = ctx["last_subj"]                    # 指纹17：话题承前（这种废物，…被驱赶出家族）
        if getattr(f, "_phys", False):                   # [总纲] 可反复验证的物理事实 → 可靠/7
            f.source, f.conf = "可靠", 7
        if f.subj:
            store.ent(f.subj)["facts"] += 1
        facts.append(f)
        conj = ctx.pop("conj", None)                     # 指纹19：并列框架展开
        if conj:
            for s in conj:
                if s:
                    f2 = copy.copy(f); f2.subj = s
                    if s: store.ent(s)["facts"] += 1
                    facts.append(f2)

    for idx, t in enumerate(toks):
        w, l0, l1, l2, usage = t.w, t.l0, t.l1, t.l2, t.usage
        nxt = toks[idx+1] if idx + 1 < len(toks) else None

        if l0 == "F":
            if l2 == "F_neg":
                pend_neg = w                              # 待做1#5：否定词字面
                pend_negk = "exist" if usage.get("exist") else "scope"   # 不=¬P ≠ 无=¬∃（批示：不模糊）
            elif l2 in ("F_because", "F_condition"):
                pend_cond = True
            elif l2 == "F_so":
                ctx["saw_suoyi"] = True
            elif l2 == "F_modal_although":
                pend_concess = True
            elif l2 == "F_but" or usage.get("anti_expect"):
                ctx["but_seen"] = True                    # 预告的But兑现
            elif l2 == "F_then" and usage.get("seq"):
                if cur.ok():                              # 先落前事，时序挂后事
                    subj, pred = cur.subj, cur.pred
                    flush(cur)
                    cur = Fact(); cur.subj = subj
                    ctx["seq_next"] = pred
            elif l2 == "F_struct_make":
                cur.voice = usage.get("voice", "把")
            elif l2 == "F_struct_be":
                cur.voice = "被"
            elif l2 == "F_struct_de":
                if usage.get("de") == "得":
                    if cur.pred is not None and getattr(cur, "_caus", False):
                        cur.ext["变体"] = cur.pred + "得=" + cur.pred + "（小说案例：让得/使得）"
                    elif cur.pred is not None:
                        pend_vattr = True                 # 指纹5：V得A（跑得快）
                    else:
                        cur.ext["变体"] = "得前无动词，记Ext不阻断"
                else:  # 的
                    if prev_t is not None and prev_t.l0 == 'A':
                        cur.ext["状语"] = "A+的（修饰，不转指称）"
                    elif (prev_t is not None and prev_t.l0 == 'V' and nxt is not None
                          and nxt.l0 == 'A'):
                        pend_vattr = True                 # "的"为"得"变体（站的越高）
                    elif cur.pred is not None and (nxt is None or nxt.l0 != 'N'):
                        # V的 指代·衍生推论（批示·句法辨析）：打的就是你 / 拿的是酱油 /
                        # 打你的不是我 / 来的是谁 / 回家的是…… —— 前事件整体转指称，作后句主语
                        if pend_de_ref:
                            resolve_de_ref()
                        base = (cur.obj if (cur.pred in ("是", "为") and cur.obj)
                                else (cur.pred + (cur.obj or "")))
                        nom = base + "的"
                        flush(cur)
                        cur = Fact(); cur.subj = nom
                        cur.ext["V的"] = f"{nom}（指代·由前事件衍生）"
                        pend_de = False; pend_de_ref = False
                        prev_t = t; continue
                    else:
                        pend_de = True
                        if (prev_t is not None and prev_t.l0 == 'V' and nxt is not None
                                and nxt.l1 != 'N_query'):
                            cur.ext["定语"] = f"{cur.pred}+的→本体:{nxt.w}"  # 我打的天下：天下=补正本体
                        if cur.subj and cur.pred is None and cur.obj is None:
                            pend_de_ref = True            # 指纹15：N 的 → 指称转换
            elif l2 == "F_aspect":
                if usage.get("asp") == "了":
                    if cur.pred:
                        cur.perfect = True
                        if nxt is not None and nxt.l0 == "V" and nxt.w == cur.pred:
                            cur.ext["V了V"] = f"{cur.pred}了{cur.pred}（固定用法·短暂体）"
                            pend_skip_v = True            # 笑了笑：并入一条事实（批示·固定用法）
                else:
                    cur.aspect = usage.get("asp") or w    # 将来/进行/经历，存体值
            elif l2 == "F_modal_able":
                cur.ext["能"] = w                         # 会/能：能力情态
            elif l1 == "F_modal":
                cur.ext["情态"] = w                       # 该/幸亏/居然…
            elif l1 == "F_Prep" and usage.get("loc"):
                pend_loc = True                           # 指纹13：在教室 / 在加热下
            elif l2 == "F_tone":
                if usage.get("quest"): cur.mode = "疑问"
            elif l2 == "F_or":
                cur.alt = True
                if ctx.get("last_subj") and cur.subj is None:
                    cur.subj = ctx["last_subj"]           # 笔记3：水→或为云雾（承前省略）
            elif l2 == "F_and":
                if cur.subj and cur.pred is None:
                    ctx.setdefault("conj", []).append(cur.subj)
                    cur.subj = None

        elif l0 == "A":
            resolve_de_ref()
            if pend_neg:                                  # 否定只锚紧跟词：不+A → 属性否定
                if l1 == "A_Proportion":                  # 不都 → 全称否定（不是所有 同口径）
                    cur.quant_neg = w; pend_neg = False
                    prev_t = t; continue
                cur.neg = pend_neg; cur.neg_on = "attr"
                cur.neg_kind = pend_negk
                pend_neg = False
            if pend_vattr:
                cur.vattr = (cur.vattr or "") + w         # 指纹5：V得(越)高
            elif l2 in ("A_Very", "A_More", "A_Most", "A_extreme") or \
                    (usage.get("deg_post") and l2 == "A_much"):
                cur.deg = (cur.deg or "") + w if usage.get("deg_post") else w
            elif l2 == "A_frequency":
                cur.freq = w                              # 待做1#8：老=频率
            elif l2 == "A_Proportion" or l1 == "A_Proportion":
                cur.quant = w
            elif l2 == "A_time":
                cur.at = w if cur.at is None else cur.at + w
            else:
                if cur.subj: cur.attr = (cur.attr or "") + w   # 待做1#4：修饰后置 N+A
                else: cur.attr = w

        elif l0 == "V":
            resolve_de_ref()                              # 我的不是你的：X的 先转指称再落谓词
            if pend_skip_v and w == cur.pred:
                pend_skip_v = False; prev_t = t; continue  # V了V 的第二个V并入，不另起事件
            if usage.get("aux"):
                pend_aux = w; prev_t = t; continue         # 帮/替：服务标记，等下一个V合并
            if pend_loc:                                  # 在加热…：处所标记收V
                cur.loc = w; prev_t = t; continue
            if pend_cond or pend_concess:                 # 因为下雨 / 虽然下雨：事件句独立落地
                facts.append(_mkfact(pred=w))
                if pend_cond: ctx["cause"] = w
                if pend_concess: ctx["concess"] = w
                pend_cond = pend_concess = False
                cur = Fact(); prev_t = t; continue
            if getattr(cur, "_caus_n2", False):           # 指纹3：N1 V-Caus N2 VP → 内层VP独立
                outer_pred = cur.pred
                n2 = cur.obj
                flush(cur)
                cur = Fact()
                cur.subj = n2
                cur.nest = outer_pred
                cur.pred = w
                cur._in_nest = True
                prev_t = t; continue
            if cur.pred is None:
                if pend_neg:                              # 待做1#5：否定锚定
                    if l1 == "V_is" and nxt is not None and nxt.l1 == "A_Proportion":
                        cur.quant_neg = nxt.w             # 不是所有 → 否定挂全称
                        pend_neg = False
                        continue
                    cur.neg = pend_neg                    # 否定只锚紧跟词：不/没+V → 谓词否定
                    cur.neg_on = "pred"
                    cur.neg_kind = pend_negk
                    pend_neg = False
                cur.pred = w
                cur._pred_l1 = l1
                if pend_aux:
                    cur.ext["助"] = pend_aux; pend_aux = None   # 帮+订 → 订{助:帮}，不碎事件
                if usage.get("物理"): cur._phys = True
                if usage.get("nest"): cur._nest_pred = True
                if usage.get("caus") or l1 in ("V_Caus", "V_Cause"):
                    cur._caus = True                      # 指纹3：致使‑愿望通用框架
            else:
                if usage.get("goal"):
                    cur._goal = w; prev_t = t; continue   # 去X：目的/终点补充，不碎新事件（批示）
                if usage.get("post_verb") and cur._pred_l1 not in ("V_is",):
                    cur.pred += w                         # 驱赶+出 → 驱赶出（守卫：不粘判断系词）
                else:                                     # 事件闭环，新动作=补充事件（我去你家→玩）
                    old_subj = cur.obj if cur.obj is not None else cur.subj
                    flush(cur)
                    cur = Fact(); cur.subj, cur.pred, cur.nest = old_subj, w, "补"
                    if pend_neg:                          # 否定只锚紧跟词：补事件谓词同锚
                        cur.neg = pend_neg; cur.neg_on = "pred"; cur.neg_kind = pend_negk
                        pend_neg = False
            prev_t = t; continue

        elif l0 == "N":
            if usage.get("post"):                         # 待做1#2：这/那，等右核
                pend_post = True; post_prefix = w; prev_t = t; continue
            if pend_post:
                if l1 == 'N_unit':
                    post_prefix += w; prev_t = t; continue   # 量词计入前缀，继续等核
                e = store.ent(cur.obj or cur.subj)
                if e:
                    e["cls"] = l2 + ("(物种名)" if l2 == "N_animal" else "")   # 右核：给前实体落类
                else:
                    cur.subj = post_prefix + w            # 无先行词：这/那+核 作主语
                pend_post = False; post_prefix = ''; prev_t = t; continue
            if l1 == "N_query":                           # 指纹22：问答框架
                cur.query = l2; cur.qword = w; cur.mode = "疑问"
                prev_t = t; continue
            if l1 == "N_time":
                cur.at = w if cur.at is None else cur.at
                prev_t = t; continue
            if usage.get("loc_post"):                     # 方位后置：加热下 / 掌心之中
                if cur.loc: cur.loc += w
                elif cur.obj: cur.loc = cur.obj + w; cur.obj = None
                pend_loc = False                          # 方位核已落，清处所标记
                prev_t = t; continue
            if getattr(cur, "_goal", False):
                cur.ext["终"] = w; cur._goal = None       # 终点锚：去北京的票 → 终:北京
                prev_t = t; continue
            if usage.get("place"):
                if cur.obj in PRON_SET:
                    cur.loc = cur.obj + w; cur.obj = None  # 指代+处所 → 你家
                else:
                    cur.loc = w
                prev_t = t; continue
            if usage.get("appel") and cur.subj and not cur.pred:
                cur.appel = w                             # 称呼槽（萧炎哥哥）
                prev_t = t; continue
            if pend_de:                                   # 指纹16：N1 的 N2
                cur.obj = w; pend_de = False; pend_de_ref = False
                store.ent(w)
                if cur.obj and not t.unknown:
                    store.ent(w).setdefault("cls", None)
                prev_t = t; continue
            if (cur.pred is None and cur.subj is not None and prev_t is not None
                    and prev_t.l0 == 'N' and l1 not in ('N_unit', 'N_time', 'N_query')
                    and not usage.get('loc_post')):
                cur.subj += w                             # 指纹8：N N 堆叠（小米手机/你钢笔）
                ctx["last_core"] = w
                prev_t = t; continue
            if getattr(cur, "_caus_n2", False):           # 指纹3：致使内层 N2 起新小句
                outer = cur
                flush(outer)
                cur = Fact(); cur.subj = w
                cur._in_nest = True
                prev_t = t; continue
            if (cur.pred is not None and getattr(cur, "_caus", False)
                    and cur.subj is None and not getattr(cur, "_caus_n2", False)):
                cur.obj = w; cur._caus_n2 = True          # 指纹3：N1 V-Caus N2 (VP)
                store.ent(w)
                prev_t = t; continue
            if getattr(cur, "_nest_pred", False) and not getattr(cur, "_in_nest", False):
                outer_pred = cur.pred                     # 觉得/说 + 小句 → nest
                flush(cur)
                cur = Fact(); cur.subj, cur.nest, cur._in_nest = w, outer_pred, True
                prev_t = t; continue
            if cur.pred is not None:
                cur.obj = w                               # 谓词已落 → 受事入宾位
                store.ent(w)
                if not t.unknown and l1 not in ('N_default', 'N_pron'):
                    store.ent(w)["cls"] = l2
                    ctx["last_core"] = w
                pend_de = False
                if getattr(cur, "_caus", False):
                    cur._caus_n2 = True                   # 指纹3：N1 V N2 (VP)
                prev_t = t; continue
            if cur.subj is None:
                cur.subj = w
                if not t.unknown and l1 not in ('N_default', 'N_pron'):
                    store.ent(w)["cls"] = l2
                if not t.unknown and l1 != 'N_pron':
                    ctx["last_core"] = w
                prev_t = t; continue
            if t.unknown:
                cur.attr = w                              # 兜底：N 否 AN（水无常形）
                if pend_neg:
                    cur.neg = pend_neg; cur.neg_on = "attr"
                    cur.neg_kind = pend_negk; pend_neg = False   # 无 → 只锚紧跟属性
            else:
                cur.obj = w                               # 已知N，谓词未到（…的鱼_吃了）
        prev_t = t

    flush(cur)
    for f in facts:
        if f.subj: ctx["last_subj"] = f.subj
    return facts

def _mkfact(pred=None, src="记载"):
    f = Fact(); f.pred = pred; f.source = src
    return f

# ==================== ⑦ 三元组导出（A → 标签若干+指针 → B） ====================
# 设计备忘（批示·纠结中裁定倾向）：剧情/稳定度不另加标签，由 source(信源七类)+conf(0~7) 承载——
# "可靠"的定义=低成本、稳定、随时可复现。语料规模上来后再定夺是否加"剧情"标签。
def triples(facts, store):
    out = []
    for f in facts:
        a = store.ent(f.subj) or {"id": "∅", "name": f.subj}
        attr_neg = f.neg and (f.neg_on is None or f.neg_on == "attr")
        rel = f.attr and ("has_attr" + ("_否定" if attr_neg else "")) or (f.pred or "")
        # 不=否定(¬P) / 无=缺无(¬∃)：标签直接区分，不模糊（批示2026-12-06）
        neg_tag = (f.neg and (f"{'缺无' if f.neg_kind == 'exist' else '否定'}"
                              f"锚={f.neg}(@{f.neg_on or 'pred'})"))
        tags = [t for t in [
            rel,
            neg_tag,
            f.quant and f"全称={f.quant}", f.quant_neg and f"全称否定={f.quant_neg}",
            f.at and f"时={f.at}", f.loc and f"地={f.loc}", f.deg and f"度={f.deg}",
            f.freq and f"频={f.freq}", f.cond, f.concess, f.seq, f.nest,
            f.appel and f"称呼={f.appel}", f.alt and "或=选择",
            f.voice and f"voice={f.voice}", f.perfect and "完成",
            f.aspect and f"体={f.aspect}", f.vattr and f"动作属性={f.vattr}",
            f.mode, f.source, str(f.conf)] if t]
        if f.ext:
            tags.append("Ext{" + ",".join(f"{k}={v}" for k, v in f.ext.items()) + "}")
        b = f.obj if f.obj is not None else (f.attr or f.pred)
        if b is None:
            b = "∅"; tags.append("仅锚点")           # 纯话题锚点（锚点先落地，不丢弃）
        b_ent = store.by_name.get(b)
        out.append((a["id"], tags, b_ent["id"] if b_ent else b))
    return out

# ==================== ⑧ 解析入口：cutwords 唯一分词源；句→逗号小句（指纹24流水） ====================
SENT_SPLIT = r"[。！？；\n]+"
CLAUSE_SPLIT = r"[，、…：]+"

def parse(text, store=None, ctx=None):
    store = store or Store(); ctx = ctx or {}
    ctx.setdefault("last_subj", None)
    ctx.setdefault("last_core", None)
    all_facts, mism, frames = [], [], []
    for sent in [s for s in re.split(SENT_SPLIT, text) if s.strip()]:
        clauses = [c for c in re.split(CLAUSE_SPLIT, sent) if c.strip()]
        sent_facts = []
        for c in clauses:
            words, same = cut(c)                       # 正反两遍切分校验（待做1#3）
            if not same: mism.append(c)
            toks = tag(words)
            fp, alts, note = fingerprint(toks)
            frames.append((sent, c, fp, alts, note))
            sent_facts.extend(read(toks, store, ctx))
        if len(clauses) > 1:                           # 指纹24：流水拼接（不新造框架）
            for f in sent_facts:
                if f.ext.get("流水") is None:
                    f.ext["流水"] = f"F24×{len(clauses)}"
        all_facts.extend(sent_facts)
    return all_facts, store, mism, frames

# ==================== ⑨ 知识库 + 资料问答 + 日常聊天（demo目标 ④⑤） ====================
class KB:
    def __init__(self, corpus="", name="资料"):
        self.store, self.facts, self.ctx = Store(), [], {"last_subj": None, "last_core": None}
        self.name = name
        self.mism = []
        self.is_a = {}      # 可传递的类属边：雨燕→鸟→动物…（不是字符串，是边）
        self.rules = {}     # 类规则：鸟→{飞}（所有鸟都会飞）
        if corpus:
            self.ingest(corpus)
    def ingest(self, corpus):
        facts, _, mism, _ = parse(corpus, self.store, self.ctx)
        self.facts.extend(facts)
        self.mism.extend(mism)
        self.learn(facts)
        return facts
    def learn(self, facts):
        """存储即逻辑原料：是→is_a 边；全称/频率→类规则。推断靠图遍历，数学逻辑可推。"""
        for f in facts:
            if f.pred in ("是", "为") and f.subj and f.obj and not f.query:
                self.is_a[f.subj] = f.obj                       # 雨燕∈鸟
            if f.pred and f.subj and not f.neg and (f.quant or f.freq):
                self.rules.setdefault(f.subj, set()).add(f.pred)  # 所有鸟→飞

def infer(kb, ent, props):
    """数学逻辑推断：ent∈C ∧ C→P ⊢ ent有P。is_a 沿边传递，直到命中类规则。"""
    seen, cur = set(), ent
    while cur in kb.is_a and cur not in seen:
        seen.add(cur)
        cur = kb.is_a[cur]
        if cur in kb.rules and (kb.rules[cur] & props):
            return (cur, kb.rules[cur] & props)
    return None

QUERY_SLOT = {'N_query_who': '谁', 'N_query_what': '什么', 'N_query_where': '哪里',
              'N_query_why': '为什么', 'N_query_how': '怎样'}

def answer(question, kb):
    """给资料回答问题：N_query 路由（指纹22），置信/信源随答案给出，未记载不编造"""
    qfacts, store, _, frames = parse(question)
    qtype = None
    for f in qfacts:
        if f.query: qtype = f.query
    qtoks_all = []
    for c in [c for c in re.split(SENT_SPLIT + "|" + CLAUSE_SPLIT, question) if c.strip()]:
        words, _ = cut(c)
        qtoks_all.extend(tag(words))
    q_idx = next((i for i, t in enumerate(qtoks_all) if t.l1 == 'N_query'), -1)
    content = [(i, t.w) for i, t in enumerate(qtoks_all)
               if t.l0 in ('N', 'V', 'A') and t.l1 != 'N_query']
    if not content and qtype is None:
        return "（问句无实词，无法定位资料）0/7"

    # 是+实体 → 查实体类（雨燕是什么 → 鸟）
    if qtype == 'N_query_what' and '是' in question:
        for i, w in content:
            e = kb.store.by_name.get(w)
            if e and e.get("cls") and not e["cls"].startswith("N_pron"):
                return f"{w}：{e['cls']}（实体编号 {e['id']}，源=记载/6）"

    def score(f):
        s = 0
        for i, w in content:
            for field in (f.subj, f.pred, f.obj, f.attr, f.loc, f.at, f.deg, f.freq, f.vattr):
                if field and w == field: s += 2
                elif field and w in field: s += 1
        return s
    scored = sorted(((score(f), i, f) for i, f in enumerate(kb.facts)), key=lambda x: -x[0])
    if not scored or scored[0][0] == 0:
        return f"资料未记载（{kb.name}中无匹配事实）0/7"
    _, _, f = scored[0]
    src = f"{f.source}/{f.conf}"

    pred_idx = next((i for i, w in content if f.pred and (w == f.pred or w in f.pred)), None)
    if qtype == 'N_query_who':
        if f.subj: return f"{f.subj}（源={src}）"
        return f"资料未记载主语（源={src}）0/7"
    if qtype == 'N_query_what':
        if pred_idx is not None and q_idx < pred_idx and f.subj:
            return f"{f.subj}（源={src}）"             # 什么+V → 问主体
        slot = f.obj or f.attr
        if slot: return f"{slot}（源={src}）"
        return f"资料未记载宾语（源={src}）0/7"
    if qtype == 'N_query_where':
        if f.loc: return f"{f.loc}（源={src}）"
        return f"资料未记载地点（源={src}）0/7"
    if qtype == 'N_query_why':
        if f.cond: return f.cond.replace("因:", "") + f"（因果{'显' if f.conf >= 6 else '省略·弱标记'}，源={src}）"
        return f"资料未记载原因（源={src}）0/7"
    if qtype == 'N_query_how':
        d = f.attr or f.vattr or (f.deg or "")
        if f.freq: d = (f.freq + d) if d else f.freq
        if d: return f"{d}（源={src}）"
        if f.pred: return f"{f.pred}（动作本身，源={src}）"
        return f"资料未记载状态（源={src}）0/7"
    # 是非问（吗/呢，无N_query）——先走推理（雨燕∈鸟 ∧ 鸟→飞 ⊢ 雨燕飞），再查记载
    props = {w for i, w in content}
    for i, w in content:
        if w in kb.is_a:
            hit = infer(kb, w, props - {w})
            if hit:
                return (f"是——推得：{w}∈{hit[0]} 且 {hit[0]}→{'、'.join(sorted(hit[1]))}"
                        f"（推断/5）")
    neg = f.neg or f.quant_neg
    if neg:
        return f"否——资料记载为否定（{neg}，源={src}）"
    return f"是——{kb.name}有此记载（源={src}）"

GREET = {"你好", "您好", "hello", "hi"}

def chat_reply(text, kb):
    """【占位·非RAG】当前仅"问则答/述则记"。
    真聊天后期做（批示）：先有语料库 → 抽取常见回答并统计 → 理解世界运转的逻辑与概率
    → 类似问题按设定择一作答。前提：三元组抽取能力过关。
    原则：未给目标不自答；问答只走固定枚举方向。"""
    t = text.strip().rstrip("。！？?！")
    if t in GREET:
        return "你好！（固化短语·指纹23）已就绪：给我资料我记三元组，有问题直接问。"
    if text.rstrip().endswith(("吗", "呢", "？", "?")) or any(w in text for w in ("谁", "什么", "哪里", "为什么", "怎么", "怎样", "如何")):
        return answer(text, kb)          # 问句：直接作答，不入库
    facts, _, mism, frames = parse(text, kb.store, kb.ctx)
    kb.facts.extend(facts)
    kb.mism.extend(mism)
    lines = []
    for a, tags, b in triples(facts, kb.store):
        lines.append(f"  {a} →[{', '.join(tags)}]→ {b}")
    if not lines:
        return "（未形成有效事实锚点）已接收，等你的下一句。"
    note = ""
    ells = [f.ext.get("省略") for f in facts if f.ext.get("省略")]
    if ells:
        note = f"\n  ⚿ 指称转换（指纹15）：承前省略「{ells[0]}」"
    fps = {fp for _, _, fp, _, _ in frames}
    return "已记入知识库（框架 " + "/".join(sorted(fps)) + "）：\n" + "\n".join(lines) + note

# ==================== ⑩ 回归：例句全部取自用户文档原文 ====================
TESTS = [
    ("我去你家玩",                       "口语·图例"),
    ("水无常形，或为云雾，或为海啸",       "三篇笔记·图三"),
    ("我很不喜欢吃青苹果吗",              "三篇笔记·图一"),
    ("松树常绿，幼苗怕冻",                "待做1#4"),
    ("我不喜欢他那人",                    "待做1#2"),
    ("我喜欢雨燕这种鸟",                  "待做1#2"),
    ("我不觉得他聪明",                    "待做1#5"),
    ("不是所有学生都来",                  "待做1#5"),
    ("因为下雨，他没去",                  "待做1#6"),
    ("虽然下雨，他还是去了",              "待做1#7"),
    ("他吃了药以后好多了",                "待做1#9"),
    ("他老是迟到",                        "待做1#8"),
    ("我爸把昨天的鱼吃了",                "交接书"),
    ("我妈说我明天不来",                  "交接书"),
    ("萧炎哥哥笑了笑",                    "交接书"),
    ("水在加热下变成蒸汽",                "总纲·洞察"),
    # ---- v2 新增：指纹/变体/堆叠/省略（出处见右注）----
    ("小米手机曾经是亲民实惠的代名词",     "笔记2·例句2（F8堆叠+F16的字）"),
    ("我今晚要读春秋",                    "笔记2·例句1（要+V=将来体；读+书名专名）"),
    ("杯子被孩子打碎了",                  "指纹17·被动字面框架"),
    ("跑得快",                            "指纹5·V得A"),
    ("站的越高，摔得越狠",                "小说案例9（的=得变体）"),
    ("你钢笔很好，但我的更好",            "笔记3（F21转折；F15省略'钢笔'）"),
    ("让得少年呼吸微微急促",              "小说案例5（F3致使；让得=变体）"),
    ("猫和狗都跑了",                      "指纹19·并列框架"),
    ("这种废物，早就被驱赶出家族",        "小说案例4（F17；这+量+核作主语）"),
    ("少年面无表情，唇角有着一抹自嘲",     "小说案例1（固化四字短语；数量合并；F24流水）"),
    # ---- 否定锚定批示：不 只修饰紧跟的那个词（笔记·词位与切分 图一）----
    ("我不喜欢吃苹果",                    "批示·否+动词（不喜欢=单元，否定不传给吃）"),
    ("他不好",                            "批示·否+形（不落紧跟属性，不外传）"),
    ("我说他不聪明",                      "批示·nest小句内 否+形"),
    ("萧炎笑了笑",                        "批示·V了V固定用法（一条事实+Ext记录）"),
    ("帮我订明天去北京的票",              "批示·一条事件装满锚点（订{助,时,终,宾}，不碎5片）"),
    # ---- 批示·无=0 与「X的Y」句法辨析（衍生推论家族）----
    ("无法可依，有法可依",                "批示·无=0(¬∃法依) 对 有=∃(有法)；neg_kind=exist"),
    ("我打的天下",                        "辨析·V的N=定语，天下=补正本体"),
    ("打的就是你",                        "辨析·V的≈指代，作后句主语"),
    ("他拿的是酱油不是醋",                "辨析·V的+是/不是（否定锚补事件谓词）"),
    ("打你的不是我",                      "辨析·V N的 相对指代"),
    ("来的是谁",                          "辨析·V的+N_query"),
    ("我的鞋子",                          "辨析·归属（我=限定）"),
    ("我的不是你的，分得清？",            "辨析·归属指代对照"),
    ("他不是你能讨论的",                  "辨析·是/不是…的"),
    ("回家的是作业已经写完的",            "辨析·长链V的"),
    ("你今天买的什么",                    "辨析·V的+疑问"),
]

def check(idx, text, facts, store):
    F = facts
    if idx == 0:  return (len(F) == 2 and F[0].pred == "去" and F[0].loc == "你家"
                          and F[1].nest == "补")
    if idx == 1:  return (len(F) == 3 and all(f.subj == "水" for f in F)
                          and F[1].obj == "云雾" and F[2].obj == "海啸"
                          and F[1].alt and F[0].attr == "形" and F[0].neg == "无"
                          and F[0].neg_kind == "exist")   # 无=缺无¬∃，不与不=¬P混淆
    if idx == 2:  return any(f.neg == "不" and f.pred == "喜欢" for f in F)
    if idx == 3:  return (len(F) == 2 and F[0].subj == "松树" and F[0].attr == "绿"
                          and F[0].neg is None and F[0].freq == "常" and F[1].pred == "怕")
    if idx == 4:  return (any(f.neg == "不" and f.obj == "他" for f in F)
                          and store.by_name.get("他", {}).get("cls") == "N_body")
    if idx == 5:  return "N_animal" in (store.by_name.get("雨燕", {}).get("cls") or "")
    if idx == 6:
        inner = [f for f in F if f.subj == "他"]
        return (any(f.pred == "觉得" and f.neg == "不" for f in F)
                and inner and inner[0].neg is None and inner[0].attr == "聪明")
    if idx == 7:  return (F and F[0].quant_neg == "所有" and F[0].neg is None
                          and F[0].pred == "来" and F[0].subj == "学生")
    if idx == 8:
        f2 = F[-1]
        return (F[0].pred == "下雨" and f2.cond == "因:下雨"
                and f2.neg == "没" and f2.pred == "去" and f2.conf == 4)
    if idx == 9:
        f2 = F[-1]
        return (f2.concess == "纵然:下雨" and f2.concess_ok
                and f2.pred == "去" and f2.neg is None and f2.perfect)
    if idx == 10:
        f1, f2 = F[0], F[-1]
        return (f1.perfect and f1.obj == "药" and f2.seq == "承:吃"
                and f2.cond is None and f2.attr == "好" and f2.deg == "多")
    if idx == 11: return F and F[0].freq == "老是" and F[0].pred == "迟到"
    if idx == 12:
        f = F[0]
        return f.subj == "我爸" and f.voice == "把" and f.obj == "鱼" and f.at == "昨天"
    if idx == 13:
        inner = F[1]
        return (F[0].pred == "说" and inner.nest == "说" and inner.at == "明天"
                and inner.neg == "不" and inner.pred == "来")
    if idx == 14: return (F[0].subj == "萧炎" and F[0].appel == "哥哥"
                          and F[0].pred == "笑" and store.by_name["萧炎"]["cls"] == "N_name_person")
    if idx == 15:
        f = F[0]
        return (f.subj == "水" and f.obj == "蒸汽" and f.loc == "加热下"
                and f.source == "可靠" and f.conf == 7)
    if idx == 16:
        f = F[0]
        return (f.subj == "小米手机" and f.pred == "是" and f.attr == "亲民实惠"
                and f.obj == "代名词" and f.at == "曾经")
    if idx == 17:
        f = F[0]
        return (f.subj == "我" and f.at == "今晚" and f.aspect == "将来"
                and f.pred == "读" and f.obj == "春秋"
                and store.by_name.get("春秋", {}).get("cls") == "N_name_item")
    if idx == 18:
        f = F[0]
        return f.subj == "杯子" and f.voice == "被" and f.obj == "孩子" and f.pred == "打碎"
    if idx == 19: return F and F[0].pred == "跑" and F[0].vattr == "快"
    if idx == 20:
        return (F[0].pred == "站" and F[0].vattr == "越高"
                and F[-1].pred == "摔" and F[-1].vattr == "越狠")
    if idx == 21:
        f2 = F[-1]
        return (F[0].subj == "你钢笔" and F[0].attr == "好" and F[0].deg == "很"
                and f2.subj == "我的" and f2.attr == "好" and f2.deg == "更"
                and f2.ext.get("省略") == "钢笔")
    if idx == 22:
        f1 = F[0]
        return (f1.pred == "让" and f1.obj == "少年"
                and F[-1].subj == "呼吸" and F[-1].attr == "急促" and F[-1].deg == "微微")
    if idx == 23:
        return (len(F) == 2 and {f.subj for f in F} == {"猫", "狗"}
                and all(f.pred == "跑" and f.quant == "都" for f in F))
    if idx == 24:
        f2 = F[-1]
        return (F[0].subj == "这种废物" and f2.subj == "这种废物" and f2.voice == "被"
                and f2.pred == "驱赶出" and f2.obj == "家族" and f2.at == "早就")
    if idx == 25:
        f0, f1 = F[0], F[1]
        return (f0.subj == "少年" and f0.attr == "面无表情"
                and f1.subj == "唇角" and f1.pred == "有着" and f1.obj == "自嘲"
                and f0.ext.get("流水") == "F24×2")
    if idx == 26:   # 否定只锚紧跟词：吃苹果 小句不得带否定；不=scope
        return (any(f.neg == "不" and f.neg_on == "pred" and f.neg_kind == "scope"
                    and f.pred == "喜欢" for f in F)
                and any(f.pred == "吃" and f.obj == "苹果" and f.neg is None for f in F))
    if idx == 27:   # 不+A：否定落紧跟属性
        f = F[0]
        return (f.subj == "他" and f.attr == "好" and f.neg == "不" and f.neg_on == "attr"
                and f.pred is None)
    if idx == 28:   # nest小句内 否+形，否定不出小句
        inner = [f for f in F if f.subj == "他"]
        return (F[0].pred == "说" and F[0].neg is None
                and inner and inner[0].attr == "聪明"
                and inner[0].neg == "不" and inner[0].neg_on == "attr")
    if idx == 29:   # V了V 固定用法：不另起补事件，Ext 留痕
        return (len(F) == 1 and F[0].pred == "笑" and F[0].perfect
                and str(F[0].ext.get("V了V", "")).startswith("笑了笑"))
    if idx == 30:   # 一条事件多锚点：订{助:帮, 时:明天, 终:北京, 宾:票}——Fact无主次，锚点全落
        f = F[0]
        return (len(F) == 1 and f.pred == "订" and f.obj == "票" and f.at == "明天"
                and f.ext.get("助") == "帮" and f.ext.get("终") == "北京")
    if idx == 31:   # 无=0：¬∃(法依)；有=∃：有法
        return (F[0].subj == "法" and F[0].pred == "依" and F[0].neg == "无"
                and F[0].neg_kind == "exist"
                and any(f.pred == "有" and f.obj == "法" for f in F))
    if idx == 32:   # V的N=定语，天下=补正本体
        f = F[0]
        return (f.subj == "我" and f.pred == "打" and f.obj == "天下"
                and "天下" in str(f.ext.get("定语", "")))
    if idx == 33:   # V的≈指代，作后句主语
        return (F[0].pred == "打" and F[-1].subj == "打的"
                and F[-1].pred == "是" and F[-1].obj == "你")
    if idx == 34:   # 是/不是…的，否定锚补事件谓词
        return (F[0].subj == "他" and F[0].pred == "拿"
                and F[1].subj == "拿的" and F[1].pred == "是" and F[1].obj == "酱油"
                and F[-1].neg == "不" and F[-1].obj == "醋")
    if idx == 35:   # V N的 相对指代
        return (F[0].pred == "打" and F[0].obj == "你"
                and F[-1].subj == "打你的" and F[-1].pred == "是"
                and F[-1].neg == "不" and F[-1].obj == "我")
    if idx == 36:   # V的+疑问
        return F[-1].subj == "来的" and F[-1].query == "N_query_who"
    if idx == 37:   # 归属：我=限定
        return F[0].subj == "我" and F[0].obj == "鞋子"
    if idx == 38:   # 归属指代对照
        return (F[0].subj == "我的" and F[0].neg == "不" and F[0].pred == "是"
                and any(f.subj == "你的" for f in F))
    if idx == 39:   # 是/不是…的（短语+的≈adj）
        return (F[0].subj == "他" and F[0].neg == "不" and F[0].pred == "是" and F[0].obj == "你"
                and any(f.subj == "讨论的" for f in F))
    if idx == 40:   # 长链V的：回的→是→作业→写完→的
        return (any(f.subj == "回的" and f.pred == "是" and f.obj == "作业" for f in F)
                and any(f.pred == "写完" for f in F))
    if idx == 41:   # V的+疑问代词用法
        return (F[0].subj == "你" and F[0].pred == "买" and F[0].at == "今天"
                and F[0].query == "N_query_what")
    return False

def _fmt_fact(f):
    parts = [f"{k}={getattr(f, k)}" for k in
             ("subj", "pred", "obj", "attr", "vattr", "neg", "neg_on", "neg_kind",
              "deg", "freq", "quant", "quant_neg",
              "at", "loc", "cond", "concess", "concess_ok", "seq", "nest", "appel",
              "alt", "voice", "perfect", "aspect", "mode") if getattr(f, k) is not None]
    if f.ext:
        parts.append("Ext{" + ",".join(f"{k}={v}" for k, v in f.ext.items()) + "}")
    parts.append(f"源={f.source}/{f.conf}")
    return " ".join(parts)

# ==================== ⑪ 演示：五项职能逐一对准 demo目标 ====================
POS_TABLE_SHOW = ["要", "会", "这", "的", "得", "把", "被", "在", "了", "吗", "老", "常",
                  "很", "越", "都", "让", "导致", "喜欢", "说", "是", "去", "变", "谁",
                  "苹果", "萧炎", "种", "下"]

# 槽位口径（批示：每个单词精准含义，简短说清，不许让人猜）
SLOT_DEF = [
    ("subj",     "实体锚点：谁/什么。可缺省——句子从不需要完整主谓宾"),
    ("pred",     "交互/谓词：做了什么（V，或判定 是/为）"),
    ("obj",      "交互对象：对什么（受事）"),
    ("attr",     "属性：N+A 追加描述（腰细）；否+形也落这里"),
    ("vattr",    "动作补语：V得A（跑得快）"),
    ("neg",      "否定词字面，只锚紧跟的那个词"),
    ("neg_on",   "否定落点：pred=¬交互 / attr=¬属性"),
    ("neg_kind", "否定种类：scope=范围否定¬P(不) / exist=缺无¬∃(无)。不等价，不模糊"),
    ("deg",      "程度：很/更/最/极/多"),
    ("freq",     "频率：常/老是/从来"),
    ("quant",    "全称/占比：都/所有/一半"),
    ("quant_neg","全称否定：不是所有"),
    ("at",       "时间锚：昨天/今晚/曾经"),
    ("loc",      "空间锚：在加热下/你家/教室"),
    ("cond",     "原因/条件：因:下雨"),
    ("concess",  "纵予：虽然X→纵然:下雨；concess_ok=转折是否兑现"),
    ("seq",      "时序承接：吃药以后→承:吃"),
    ("nest",     "嵌套：说/觉得引小句；补=补充事件；使=致使内层"),
    ("appel",    "称呼：萧炎+哥哥"),
    ("alt",      "选择：或为云雾"),
    ("voice",    "施受标记：把/被"),
    ("perfect",  "完成体：了"),
    ("aspect",   "体：将来(要)/着/过"),
    ("mode",     "语气：疑问"),
    ("query",    "问句指向（N_query 路由用）"),
    ("source",   "信源七类；conf=置信0~7整数（即稳定度：可靠=低成本稳定可复现）"),
    ("ext",      "Ext扩展：歧义/引申/省略/变体/固定用法(V了V)，不污染框架"),
]

def demo_slots():
    print("\n" + "-" * 78)
    print("槽位口径（一句话一个含义）+ 够用性结论")
    print("-" * 78)
    for k, d in SLOT_DEF:
        print(f"  {k:10s} {d}")
    print("  够不够作表意框架元素标记？——够。分工正交：")
    print("    指纹(24条)只看字面排布，管结构；槽位承接语义落点，管内容；")
    print("    框架元素 = N/V/A + F关键字（被/把/的/和/逻辑词/疑问词），装不下的进 Ext，不新造框架。")

def demo_pos_table():
    print("-" * 78)
    print("职能② NVAF 标注表样例（词条单行={L0, L1, L2, 备注}，多义拆多行·保留备选）")
    print("-" * 78)
    for w in POS_TABLE_SHOW:
        for (l0, l1, l2, usage, note) in LEX.get(w, []):
            print(f"  {w}\t{l0}\t{l1}\t{l2 or '-'}\t{note or '-'}")

def demo_segment():
    print("\n" + "-" * 78)
    print("职能① 分词（cutwords 唯一分词源；正反两遍，不一致即报）")
    print("-" * 78)
    for s in ["我很不喜欢吃青苹果", "小米手机曾经是亲民实惠的代名词", "萧炎哥哥笑了笑",
              "指甲深深的刺进了掌心之中", "他吃了药以后好多了"]:
        words, same = cut(s)
        toks = tag(words)
        print(f"  {'✔' if same else '⚠'} {s}")
        print(f"      切：{' / '.join(words)}")
        print(f"      标：{' '.join(f'{t.w}:{t.l0}/{t.l1}' for t in toks)}")

def demo_fingerprint():
    print("\n" + "-" * 78)
    print("职能③ 表意框架识别（24条指纹·只看字面排布；歧义记备选，不改框架）")
    print("-" * 78)
    cases = [
        "我吃苹果", "你滚", "这件事让大家感到无奈", "腰细", "跑得快", "吃饭",
        "漂亮的衣服", "小米手机曾经是亲民实惠的代名词", "我的", "我的书",
        "杯子被孩子打碎了", "我把杯子打碎了", "猫和狗", "如果下雨，", "他很努力，但是结果不好",
        "谁来了？", "苹果！", "或为云雾", "在教室", "指甲深深的刺进了掌心之中，带来一阵阵钻心的疼痛",
    ]
    for s in [c for c in re.split(SENT_SPLIT, "。".join(cases)) if c.strip()]:
        for clause in [c for c in re.split(CLAUSE_SPLIT, s) if c.strip()]:
            words, same = cut(clause)
            toks = tag(words)
            fp, alts, note = fingerprint(toks)
            alt_s = f"（备选：{'/'.join(alts)}）" if alts else ""
            print(f"  {clause}  →【{fp}】{note}{alt_s}")

QA_CORPUS = ("我爸把昨天的鱼吃了。因为下雨，他没去。水在加热下变成蒸汽。"
             "我喜欢雨燕这种鸟。松树常绿，幼苗怕冻。他老是迟到。萧炎哥哥笑了笑。"
             "萧炎以前说过他怕冻。所有鸟都会飞。雨燕是鸟。")

def demo_qa():
    print("\n" + "-" * 78)
    print("职能④⑤ 资料问答（先灌资料→三元组；再提问→N_query 路由；未记载不编造）")
    print("-" * 78)
    kb = KB(QA_CORPUS, "小说语料")
    if kb.mism:
        print(f"  ⚠ 切分校验告警：{kb.mism}")
    print("  资料三元组：")
    for a, tags, b in triples(kb.facts, kb.store):
        print(f"    {a} →[{', '.join(tags)}]→ {b}")
    print("  问答：")
    for q in ["谁吃了鱼？", "他为什么没去？", "水在哪里变成蒸汽？", "雨燕是什么？",
              "什么怕冻？", "你喜欢什么？", "谁笑了？", "谁老是迟到？", "月亮为什么是方的？"]:
        print(f"    Q: {q}")
        print(f"    A: {answer(q, kb)}")
    print("  推理（is_a 可传递边 + 类规则 ⊢ 数学逻辑推断，不是只有存储）：")
    kb2 = KB("所有鸟都会飞。雨燕是鸟。", "推理资料")
    a = answer("雨燕会飞吗？", kb2)
    print(f"    Q: 雨燕会飞吗？")
    print(f"    A: {a}  {'✔' if a.startswith('是——推得') else '✘'}")
    return kb

def demo_chat():
    print("\n" + "-" * 78)
    print("职能⑤ 日常AI聊天（追加式口语：锚点先落地、承接省略、问则答述则记）")
    print("-" * 78)
    kb = KB("我很不喜欢吃青苹果。", "聊天资料")
    for turn in ["你好", "我去你家玩", "你钢笔很好，但我的更好",
                 "我很不喜欢吃青苹果吗", "我明天要读春秋"]:
        print(f"  用户：{turn}")
        print(f"  核心：{chat_reply(turn, kb)}")

def run():
    print("=" * 78)
    print("空曲映智·智力核心 v2 回归（例句全部来自用户文档原文）")
    print("=" * 78)
    npass = 0
    for i, (text, src) in enumerate(TESTS):
        facts, store, mism, frames = parse(text)
        ok = check(i, text, facts, store)
        npass += ok
        print(f"\n[{i+1:02d}] {'✔' if ok else '✘'} {text}   ←{src}")
        if mism: print(f"     ⚠ 正反切分不一致：{mism}")
        for f in facts:
            print("     Fact:", _fmt_fact(f))
        fps = sorted({fp for _, c, fp, _, _ in frames})
        print(f"     框架: {'/'.join(fps)}")
    print("\n" + "-" * 78)
    print(f"回归：{npass}/{len(TESTS)}")

    print("\n三元组导出（A → 标签若干+指针 → B）：")
    facts, store, _, _ = parse("水在加热下变成蒸汽。萧炎哥哥笑了笑。我喜欢雨燕这种鸟。因为下雨，他没去。你钢笔很好，但我的更好。")
    for a, tags, b in triples(facts, store):
        print(f"  {a} →[{', '.join(tags)}]→ {b}")

    demo_pos_table()
    demo_slots()
    demo_segment()
    demo_fingerprint()
    demo_qa()
    demo_chat()

if __name__ == "__main__":
    run()
