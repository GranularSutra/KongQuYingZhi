# -*- coding: utf-8 -*-
"""流水 · 先有事实，后有故事

矮人要塞的原话（Toady One）：
    「有一场巨大的零玩家策略游戏在跑，历史只是它的记录。」

这一层只做记录，不做叙述。
一条流水长这样：

    第1年 4月下 ｜ 周根(青牛村) 卖柴 → 白石镇 ｜ 钱 612→882 (+270) 柴 300→0 (−300)
    依据 11_动作/卖 + 56_节拍/柴价

三件必须成立的事：
    1. **只追加**。谁都别改旧行。改了，历史就是假的
    2. **每行带账**。哪本账、从多少到多少、差多少。没有账的流水是日记
    3. **每行带依据**。哪个模块、哪张表的哪一行。没有依据的流水是编的

文案从流水渲染，不许反过来。先有「谁卖了多少柴」，
才有「他把柴捆往肩上一甩」—— 后者可以换十种说法，前者只能有一个数。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def stamp(tick):
    """拍 → 第几年几月上半月/下半月。一拍十五天。"""
    tick = int(tick)
    m = (tick - 1) // 2 + 1
    half = "上" if tick % 2 == 1 else "下"
    y = (m - 1) // 12 + 1
    return y, (m - 1) % 12 + 1, half


class Fact(object):
    __slots__ = ("拍", "年", "月", "半", "主体", "主体id", "动作",
                 "客体", "场景", "变动", "依据")

    def __init__(self, tick, 主体, 动作, 客体="", 场景="", 变动=None, 依据=""):
        self.拍 = tick
        self.年, self.月, self.半 = stamp(tick)
        self.主体 = 主体
        self.主体id = ""
        self.动作 = 动作
        self.客体 = 客体
        self.场景 = 场景
        self.变动 = 变动 or []      # [(账, 前, 后), ...]
        self.依据 = 依据

    def delta(self):
        return {k: round(b - a, 2) for k, a, b in self.变动}

    def line(self):
        t = "第%d年 %d月%s" % (self.年, self.月, self.半)
        body = "%s(%s) %s" % (self.主体, self.场景, self.动作)
        if self.客体:
            body += " → %s" % self.客体
        acct = ""
        if self.变动:
            acct = " ｜ " + " ".join(
                "%s %.0f→%.0f(%+.0f)" % (k, a, b, b - a) for k, a, b in self.变动)
        return "%s ｜ %s%s ｜ 依据 %s" % (t, body, acct, self.依据)

    def as_dict(self):
        return {"拍": self.拍, "年": self.年, "月": self.月, "半": self.半,
                "主体": self.主体, "主体id": self.主体id, "动作": self.动作,
                "客体": self.客体, "场景": self.场景,
                "变动": [list(x) for x in self.变动], "依据": self.依据}


class Ledger(object):
    def __init__(self):
        self.facts = []
        self._sealed = False

    def add(self, fact):
        if self._sealed:
            raise RuntimeError("流水已封账，不许再写")
        self.facts.append(fact)
        return fact

    def seal(self):
        self._sealed = True

    # ---------- 查 ----------
    def of(self, name):
        return [f for f in self.facts if f.主体 == name]

    def at(self, tick):
        return [f for f in self.facts if f.拍 == tick]

    def scene(self, place):
        return [f for f in self.facts if f.场景 == place]

    def about(self, word):
        return [f for f in self.facts if word in f.动作 or word in f.客体]

    # ---------- 出 ----------
    def dump(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for x in self.facts:
                f.write(json.dumps(x.as_dict(), ensure_ascii=False) + "\n")
        return path

    def stats(self):
        act = {}
        for f in self.facts:
            if f.动作.startswith("·"):     # ·吃粮 这类结算行不进摘要
                continue
            act[f.动作] = act.get(f.动作, 0) + 1
        return dict(sorted(act.items(), key=lambda kv: -kv[1]))

    def text(self, n=None):
        xs = self.facts[-n:] if n else self.facts
        return "\n".join(f.line() for f in xs)


if __name__ == "__main__":
    L = Ledger()
    L.add(Fact(3, "周根", "卖柴", "白石镇", "青牛村",
               [("钱", 612, 882), ("柴", 300, 0)], "11_动作/卖"))
    L.add(Fact(4, "周根", "被拒入", "天澜城", "天澜城", [], "58_门禁/城·查验"))
    print(L.text())
    print()
    print("周根的事：", len(L.of("周根")))
    print(L.stats())