# -*- coding: utf-8 -*-
"""推理链：一个人为什么在这个月做了这件事。

每一环都必须能倒着查回去，查不到就是断链，断链就不许出这个行为。

    ① 感知   六根收到了什么（外面给的 + 自己亮起来的）
    ② 认知   这事我知道吗？我知道的版本是什么（可能和真相不一样）
    ③ 记忆   相关的旧事还记得多清楚（亮度）
    ④ 欲望   哪根在动、缺口多少、想要多少
    ⑤ 能力   我调得动什么
    ⑥ 环境   外面允不允许、够不够得着
    ⑦ 乘法   强度 = 想要 × 能做 × 容得下
    ⑧ 落子   做了 / 没做成也做了（翻车）/ 没动

"没动"也是结果，也要留链 —— 否则玩家永远不知道那个人为什么不理他。

用法：
    c = Chain(mind, scene, month=137)
    c.run()
    print(c.text())
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "core"))

import act                     # noqa: E402
import desire                  # noqa: E402

FLOOR = 0.10                   # 过了这条线叫"成了"
RASH = 0.55                    # 想得这么狠，做不成也会去


class Chain:
    def __init__(self, mind, scene, month, geo=None, target=None):
        self.mind = mind
        self.scene = scene
        self.month = month
        self.geo = geo          # 给了就按地形算"走不走得到"
        self.target = target
        self.steps = []        # [(层, 值, 说明)]
        self.top = None
        self.strength = 0.0
        self.result = ""

    def _add(self, layer, value, note):
        self.steps.append((layer, value, note))

    def run(self):
        m = self.mind

        # ① 感知：外面给的六根 + 记忆自己亮起来的
        senses = dict(self.scene.senses)
        lit = m.memory.recall(self.month, floor=0.30)
        if lit:
            b, mem = lit[0]
            senses["意"] = "忽然想起：%s（亮度 %.2f）" % (mem.what, b)
            # 注意：这里**只读，不改**。
            # 一开始我在这里 touch 了一下，结果每跑一次链，记忆就回一次血，
            # 衰减表越跑越亮，自己把自己污染了。回忆不等于被提起 ——
            # 真正"被提起"是外面有人说话（memory.light），那才该涨。
        self._add("感知", "%d 根" % len(senses),
                  "、".join("%s：%s" % (k, v) for k, v in senses.items()) or "什么也没收到")

        # ② 认知：他知道什么版本
        known = [b for b in m.beliefs.values() if b.cred >= 0.4]
        self._add("认知", "%d 条" % len(known),
                  "；".join("%s（信 %.2f）" % (b.text, b.cred) for b in known) or "什么都不确定")

        # ③ 记忆：还烧着几件
        gaps = m.gaps_at(self.month)
        burning = [(round(mm.bright(self.month, m.memory.half), 2), mm.what)
                   for mm in m.memory.items
                   if mm.bright(self.month, m.memory.half) >= 0.12]
        self._add("记忆", "%d 件" % len(burning),
                  "；".join("%s %.2f" % (w, b) for b, w in burning) or "灰的，没剩下什么")

        # ④ 欲望
        p = desire.Person(m.name, m.traits, m.ability, gaps)
        scene2 = desire.Scene(self.scene.name, senses,
                              self.scene.env, self.scene.env_label)
        xs = p.wants(scene2, 6)
        if not xs:
            self._add("欲望", "无", "六根没点着任何一条")
            self.result = "没动：心里空着"
            return self
        top = xs[0]
        self.top = top
        self._add("欲望", top["欲望"],
                  "%s根；缺口 %s %.2f × 权重 → 想要 %.2f"
                  % (top["根"], top["缺口"], gaps.get(top["缺口"], 0), top["想要"]))

        # ⑤ 能力
        self._add("能力", "%.2f" % top["能力"],
                  "力 %.2f 财 %.2f 名 %.2f 情 %.2f 智 %.2f"
                  % (m.ability.get("力", 0), m.ability.get("财", 0),
                     m.ability.get("名", 0), m.ability.get("情", 0),
                     m.ability.get("智", 0)))

        # ⑥ 环境
        env = top["环境"]
        reach, rnote = 1.0, "不问他去不去得成 —— 没接地图"
        if self.geo is not None and self.target and self.target != m.place:
            d = self.geo.days(m.place, self.target)
            if d == float("inf"):
                reach, rnote = 0.0, "翻不过去，也没有路绕（绝壁或水挡死了）"
            else:
                # 走一天掉一点。三十天以上的路，等于那儿不存在。
                reach = max(0.0, min(1.0, 1.0 - d / 30.0))
                rnote = "%s→%s 走 %.1f 天（可达 %.2f）" % (m.place, self.target, d, reach)
        self._add("环境", "%.2f" % env,
                  "场景机会 %.2f × 许可 %.2f ｜ %s"
                  % (self.scene.env_of(
                      type("D", (), {"标签": top["欲望"], "缺口": top["缺口"]})()),
                     1.0, rnote))

        # ⑦ 乘法
        s = top["强度"]
        if reach < 1.0:
            s = s * reach
        self.strength = s
        self._add("乘法", "%.3f" % s,
                  "%.2f × %.2f × %.2f × %.2f(可达) = %.3f（%s）"
                  % (top["想要"], top["能力"], top["环境"], reach, s, top["形态"]))

        # ⑧ 落子
        if s >= FLOOR:
            self.result = "做了：%s" % top["动作"]
            self._add("落子", "成", "%s（强度 %.2f ≥ %.2f）" % (top["动作"], s, FLOOR))
        elif top["想要"] >= RASH:
            self.result = "翻车：还是去了"
            self._add("落子", "翻车",
                      "做不成（%.3f < %.2f），但想要 %.2f，够狠 —— 去了，然后失败"
                      % (s, FLOOR, top["想要"]))
        else:
            self.result = "没动"
            self._add("落子", "未动",
                      "强度 %.3f，想要 %.2f —— 不够想要，也没本事，算了"
                      % (s, top["想要"]))
        return self

    def text(self):
        out = ["【%s · 第 %d 月 · %s】" % (self.mind.name, self.month, self.mind.place)]
        for i, (layer, value, note) in enumerate(self.steps, 1):
            out.append("  %s %-4s %-6s %s" % ("①②③④⑤⑥⑦⑧"[i - 1], layer, value, note))
        out.append("  → %s" % self.result)
        return "\n".join(out)

    def trace(self):
        """给表达引擎用的结构化版本。"""
        return {"人": self.mind.name, "地": self.mind.place, "月": self.month,
                "步": [{"层": a, "值": b, "说明": c} for a, b, c in self.steps],
                "结果": self.result,
                "头号欲望": self.top["欲望"] if self.top else None,
                "强度": round(self.strength, 3)}


if __name__ == "__main__":
    from persona import Mind
    from desire import Scene

    m = Mind("陈九", "枯骨原",
             traits={"复仇": 1.4, "食欲": 1.1, "求生": 1.2},
             ability={"力": 0.42, "财": 0.18, "名": 0.1, "情": 0.3, "智": 0.35},
             base_gaps={"饱腹": 0.62, "复仇": 0.0, "安全": 0.35},
             half=24, tone="闷")
    m.memory.put("白石镇来抢，我哥死在那天", 0.55, -0.95, 0.9, month=1)
    m.hear("f1", "白石镇抢了枯骨原，死 316 人", 1.0, 1, "亲眼", 316)
    m.hear("f2", "青牛村今年也缺粮", 0.5, 130, "听货郎说")

    sc = Scene("枯骨原", {"眼": "仓底只剩一层谷", "身": "饿", "耳": "有人在说西边的事"},
               {"饱腹": 0.55, "复仇": 0.5, "安全": 0.4},
               env_label={"逃离": 0.7})

    c = Chain(m, sc, month=137).run()
    print(c.text())