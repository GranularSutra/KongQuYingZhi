# -*- coding: utf-8 -*-
"""一个人：欲望从六根进来，经过乘法，落成一个动作或一个"没动"。

三个东西要分开，混在一起就什么都算不清：
    缺口  —— 处境（我现在缺什么，0~1）
    权重  —— 性格（我天生多在意这条，0~2）
    能力  —— 我做得到什么（力 / 财 / 名 / 情 / 智，0~1）

于是：欲望项 = 缺口 × 权重（封顶 1），行为强度 = 欲望项 × 能力 × 环境。

**六根在这里的作用是"闸门"**：场景没给你这根的信息，挂在这根上的欲望就不进候选。
听不见那句话说你的人，就不会因为那句话心生恨意 —— 除非有别的东西点着你。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import act                     # noqa: E402
import roots                   # noqa: E402

# 一条欲望要落地，主要靠哪样本事。缺口 → 能力种类
# 注意：饿肚子靠的是"力"（种地、做工、抢），不是"财"—— 没钱的人也要吃饭。
ABILITY_OF_GAP = {
    "安全": "力", "复仇": "力", "地位": "力", "超越": "力", "健康": "力",
    "亲缘": "力", "安宁": "力", "饱腹": "力",
    "财富": "财", "快感": "财",
    "名望": "名", "归属": "名",
    "情爱": "情",
    "真相": "智",
}


# 欲望落到动作上。形态说"能不能做"，动作说"做的是什么"。
ACTION = {
    "逃离": "连夜走人", "避险": "躲开", "求生": "想办法活下去",
    "食欲": "弄吃的", "渴": "找水", "味享": "吃顿好的",
    "攻击": "动手", "复仇": "寻仇", "憎恨": "记恨", "毁灭": "同归于尽",
    "贪婪": "多占", "占有": "夺过来", "窥探": "去看", "真相": "去查",
    "求爱": "去追", "性": "去争", "看美色": "多看两眼", "被爱": "试探",
    "争胜": "比一场", "好胜": "争", "嫉妒": "使坏", "支配": "压一头",
    "求尊重": "要个说法", "自我证明": "做出个样子", "立威": "杀鸡儆猴",
    "守护": "护住", "护人": "挡在前面", "寻亲": "去找人", "报恩": "还人情",
    "结盟": "找靠山", "背叛": "反水", "忠诚": "守着",
    "求道": "闭关", "超越": "硬闯", "长生": "寻续命之法", "执念": "不放手",
    "自由": "不受这份管", "求安": "求个稳", "赎罪": "还债",
    "求知": "去问、去翻", "听秘": "去听", "猎奇": "去看看",
    "归乡": "回家", "合群": "凑过去", "被喜欢": "讨好",
    "被看见": "露一手", "被羡慕": "炫", "被认可": "求一句好话",
    "名望": "扬名", "被服从": "下令", "被服气": "逼人服软",
    "被畏惧": "立个威", "威慑": "吓住他", "领地": "守住地盘",
    "健康": "找药", "避痛": "护着伤处", "避寒暑": "找地方躲",
    "避臭": "绕开", "青春": "驻颜", "舒适": "置办",
    "香气": "寻那味道", "审美": "看个够", "寻欢": "找乐子",
    "抵抗": "硬顶", "掌控": "攥在手里", "征服": "打服", "统治": "定规矩",
    "控制": "拿住", "驯服": "调教", "殉道": "以身殉之", "信念": "守着",
    # —— 按《欲望理论·分析用》补的终端标签，原来的表里没有 ——
    "睡": "躺一会儿", "囤积": "攒着", "渠道": "探门路", "奢侈": "想要件好的",
    "好奇": "追着问", "新鲜": "换个花样", "预测": "算接下来的事",
    "信息优势": "打听内幕", "被需要": "让人离不开", "被亏欠": "记下这笔人情",
    "亲和": "找人说话", "模仿": "照着学", "利他": "帮一把",
    "自律": "管住自己", "清心": "静一静", "挑战": "试一把狠的",
    "意义": "想为什么活", "信仰": "信点什么", "不朽": "留个名",
    "正义": "管这桩闲事", "信义": "答应了就办", "思念": "想那个人",
    "幽默": "说个笑话",
}


def action_of(label: str) -> str:
    return ACTION.get(label, "做点什么")


class Scene:
    """一个局部场景：这一刻，六根各收到了什么，环境允不允许。

    env 按「缺口」给（整类欲望的机会）；env_label 按「标签」覆盖单条
    —— 因为"逃离"这类欲望，环境的含义跟"食欲"是反的：
    越危险越该走，而不是越危险越走不了。
    """

    def __init__(self, name, senses, env, env_label=None):
        self.name = name
        self.senses = senses          # {"眼": "溪边有个女子在洗手", ...}
        self.env = env                # {"情爱": 0.7, "地位": 0.8, ...}
        self.env_label = env_label or {}

    def env_of(self, desire) -> float:
        if desire.标签 in self.env_label:
            return float(self.env_label[desire.标签])
        return float(self.env.get(desire.缺口, 0.0))

    def opened_roots(self):
        return [r for r in roots.ROOTS if self.senses.get(r)]


class Person:
    def __init__(self, name, traits, ability, gaps, book=None,
                 license=None, default_trait=1.0):
        """license = 我的处境允许我做什么（0~1，按缺口分）。

        场景给的是"机会"（有没有那个人、那件东西）；license 给的是"许可"
        （宗门压不压我、我惹不惹得起）。环境项是这两个相乘 ——
        同一个溪边，少主去得，被压制的天才去不得。
        """
        self.name = name
        self.traits = traits          # {"性": 1.0, "占有": 0.8, ...}
        self.default_trait = default_trait   # 表里没写的标签用这个权重
        self.ability = ability        # {"力": 0.4, "财": 0.2, "名": 0.1, "情": 0.3, "智": 0.5}
        self.gaps = gaps              # {"情爱": 0.9, "地位": 0.6, ...}
        self.license = license or {}  # 缺省 1.0：没有额外限制
        self.book = book or roots.load()

    # ---------- 核心：这一刻会想什么 ----------
    def wants(self, scene: Scene, lim=5):
        out = []
        opened = scene.opened_roots()
        for label, d in self.book.items():
            # 闸门：这根没收到信息，这条欲望就点不着（辅根也算，但从辅根进来会浅一点）
            if d.主根 in opened:
                depth = 1.0
                root = d.主根
            elif d.辅根 in opened:
                depth = 0.65
                root = d.辅根
            else:
                continue
            gap = self.gaps.get(d.缺口, 0.0)
            if gap <= 0:
                continue
            trait = self.traits.get(label, self.default_trait)
            if trait <= 0:
                continue
            want = min(1.0, gap * trait * depth)
            a = self.ability.get(ABILITY_OF_GAP.get(d.缺口, "力"), 0.0)
            e = scene.env_of(d) * self.license.get(d.缺口, 1.0)
            r = act.behavior(want, a, e)
            out.append({"欲望": label, "根": root, "缺口": d.缺口,
                        "想要": round(want, 3), "能力": a, "环境": round(e, 2),
                        "强度": r["强度"], "形态": r["形态"], "一句": r["一句"],
                        "动作": action_of(label), "投影": d.投影})
        # 排序按"多想要"，不按"多能做到"。
        # 按强度排的话，人永远只做自己擅长的事 —— 那不是人，那是技能表。
        # 饿汉最想的是吃饱，哪怕他根本抢不过；做不到是后面的事，不是不想。
        out.sort(key=lambda x: (-x["想要"], -x["强度"]))
        return out[:lim]

    def report(self, scene: Scene):
        xs = self.wants(scene, lim=99)
        if not xs:
            return "六根没收到任何能点着他的东西。"
        top = xs[0]
        moved = [x for x in xs if x["形态"] == "动手"]
        line = "%s：%s（%s%s）→ %s" % (
            self.name, top["欲望"], root_text(top["根"]), scene.senses.get(top["根"], ""),
            top["形态"])
        if not moved:
            # 一条都没能落地，说清楚卡在哪
            blockers = {}
            for x in xs[:6]:
                blockers.setdefault(x["形态"], 0)
                blockers[x["形态"]] += 1
            line += "；能落地的：无（%s）" % "、".join(
                "%s×%d" % (k, v) for k, v in blockers.items())
        else:
            line += "；能落地的 %d 条，最狠的是「%s」%.2f" % (
                len(moved), moved[0]["欲望"], moved[0]["强度"])
        return line


def root_text(r: str) -> str:
    return "%s根%s" % (r, roots.SENSE[r])