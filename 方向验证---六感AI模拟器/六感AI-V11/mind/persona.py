# -*- coding: utf-8 -*-
"""人格 = 认知 + 偏好/欲望 + 环境。

这三样缺一个，人就不成立：
    只有偏好 → 一个悬空的性格标签，没有来处（"他很暴躁"，为什么？）
    只有认知 → 一个数据库，知道很多事，但不想做任何事
    只有环境 → 一个反应函数，风往哪吹往哪倒

认知隔断是这里的硬规矩：**每个人只有自己那一本。**
Mind 之间不共享 beliefs，也不共享 memory。
问 A 一件事，A 答不上来就是答不上来 —— 不是"其实他知道但没说"，
是这个进程里他确实没有那条数据。

记忆 → 欲望的耦合也在这：
被抢过的人，"复仇"的缺口不是常数，是**记忆亮度 × 系数**。
所以同一件事，三个月前提是 0.3，十一年前提是 0.8 —— 因为那次被抢，
到今天还被反复提起（点亮次数多），或者这个人记性特别好（半衰期长）。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "core"))

from memory import Memory   # noqa: E402


class Belief:
    """他相信的一条消息。和他的记忆不是一回事：
    记忆是"我经历过"；认知是"我听说了"。"""

    __slots__ = ("fid", "text", "cred", "source", "month", "number")

    def __init__(self, fid, text, cred, source, month, number=None):
        self.fid = fid
        self.text = text
        self.cred = cred          # 他有多信（0~1）
        self.source = source      # "亲眼" / "听 X 说" / "传闻"
        self.month = month
        self.number = number

    def __repr__(self):
        return "<信 %s %.2f>" % (self.fid, self.cred)


class Mind:
    def __init__(self, name, place, traits, ability, base_gaps,
                 half=18.0, tone="平"):
        self.name = name
        self.place = place
        self.traits = traits              # 偏好：对各类欲望的先天权重
        self.ability = ability            # 力/财/名/情/智
        self.base_gaps = base_gaps        # 处境缺口（不含记忆影响）
        self.memory = Memory(half=half)   # 认知之一：经历
        self.beliefs = {}                 # 认知之二：听说。只有他自己这一本
        self.tone = tone                  # 说话的样子
        self.log = []

    # ---------- 认知 ----------
    def hear(self, fid, text, cred, month, source="听人说", number=None):
        old = self.beliefs.get(fid)
        if old and old.cred >= cred:
            return old                     # 先信的算数，后来的改不动
        b = Belief(fid, text, cred, source, month, number)
        self.beliefs[fid] = b
        return b

    def knows(self, fid):
        return self.beliefs.get(fid)

    def tell(self, fid):
        b = self.beliefs.get(fid)
        if b is None:
            return None
        return "%s（%s，信 %.2f）" % (b.text, b.source, b.cred)

    # ---------- 记忆 → 缺口 ----------
    def gaps_at(self, month):
        """缺口 = 处境 + 记忆里还烧着的东西。

        这就是"为什么是今天":不是今天出的事，是今天**想起来了**。
        """
        g = dict(self.base_gaps)
        for m in self.memory.items:
            b = m.bright(month, self.memory.half)
            if b < 0.12:
                continue                    # 灰区以下不驱动行为，只留痕迹
            if m.y <= -0.5:                 # 大害 → 复仇、安全
                g["复仇"] = min(1.0, g.get("复仇", 0) + b * 0.62)
                g["安全"] = min(1.0, g.get("安全", 0) + b * 0.30)
            elif m.y >= 0.5:                # 大利 → 财富、亲缘
                g["财富"] = min(1.0, g.get("财富", 0) + b * 0.25)
                g["亲缘"] = min(1.0, g.get("亲缘", 0) + b * 0.30)
        return g

    def state(self, month):
        return {"人": self.name, "在地": self.place,
                "记忆": self.memory.state(month),
                "知道的事": len(self.beliefs),
                "最记挂": self.top_memory(month)}

    def top_memory(self, month):
        r = self.memory.recall(month, floor=0.12)
        if not r:
            return "没什么还记得的"
        b, m = r[0]
        return "%s（%.2f）" % (m.what, b)


def _selftest():
    a = Mind("陈九", "枯骨原",
             traits={"复仇": 1.4, "食欲": 1.1},
             ability={"力": 0.42, "财": 0.18, "名": 0.1, "情": 0.3, "智": 0.35},
             base_gaps={"饱腹": 0.3, "复仇": 0.0, "安全": 0.2},
             half=24, tone="闷")
    b = Mind("李二", "枯骨原",
             traits={"复仇": 0.6},
             ability={"力": 0.2, "财": 0.1, "名": 0.1, "情": 0.2, "智": 0.3},
             base_gaps={"饱腹": 0.3, "复仇": 0.0},
             half=6, tone="怯")

    for m in (a, b):
        m.memory.put("白石镇来抢，我哥死在那天", 0.55, -0.95, 0.9, month=1)

    a.hear("f1", "白石镇抢了枯骨原，死 316 人", 1.0, 1, "亲眼", 316)
    b.hear("f1", "听青牛村来的货郎说，西边死了好几百", 0.6, 14, "听货郎说", 500)

    print("同一件事，两个人：")
    for m in (a, b):
        print("  %s —— %s" % (m.name, m.tell("f1")))
    print()
    print("记忆怎么变成缺口（复仇）：")
    for t in (3, 12, 36, 60):
        print("  第 %2d 月：陈九 %.2f ｜ 李二 %.2f" % (
            t, a.gaps_at(t)["复仇"], b.gaps_at(t)["复仇"]))
    print()
    print("第 60 月，有人当着陈九再提一次 ——")
    a.memory.light("我哥死在那天", 60)
    print("  复仇缺口：%.2f" % a.gaps_at(60)["复仇"])


if __name__ == "__main__":
    _selftest()