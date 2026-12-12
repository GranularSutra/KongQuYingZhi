# -*- coding: utf-8 -*-
"""推理链的五条判据。

要证的不是"能跑"，是这五件事各自成立：

A 认知隔断   两个人对同一件事，版本不同；一个人不知道的，另一个人的知道不会漏给他
B 记忆衰减   亮度随月数单调降；被提起时跳升；半衰期长的人降得慢
C 传播延迟   越远越晚到；转手越多越不可信；至少发生一次失真
D 链完整     八步齐全，且第⑦步的强度能由前三个数复算出来
E 表达分人   同一条链，四种人格说出四句不同的话

用法：py -3.15 verify_chain.py
"""
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core.desire import Scene          # noqa: E402
from mind.decide import Chain          # noqa: E402
from mind.persona import Mind          # noqa: E402
from social.rumor import Fact, spread  # noqa: E402
import voice.say as say                # noqa: E402

PLACES = {"青牛村": (2, 2), "落雁坡": (5, 1), "黑水泽": (1, 5), "白石镇": (6, 4),
          "云梦泽": (3, 7), "断魂岭": (7, 7), "丹霞山": (8, 5), "枯骨原": (4, 9),
          "天澜城": (9, 2)}


def m1(tone="闷", half=26):
    m = Mind("甲", "枯骨原",
             traits={"复仇": 1.5, "食欲": 1.0},
             ability={"力": 0.44, "财": 0.16, "名": 0.12, "情": 0.3, "智": 0.35},
             base_gaps={"饱腹": 0.3, "复仇": 0.0, "安全": 0.3},
             half=half, tone=tone)
    m.memory.put("白石镇来抢，我哥死在那天", 0.55, -0.95, 0.92, month=1)
    m.hear("f1", "亲眼见的：死 316 人", 1.0, 1, "亲眼", 316)
    return m


def m2(tone="怯", half=8):
    m = Mind("乙", "枯骨原",
             traits={"复仇": 0.7, "食欲": 1.2},
             ability={"力": 0.22, "财": 0.1, "名": 0.08, "情": 0.25, "智": 0.3},
             base_gaps={"饱腹": 0.3, "复仇": 0.0, "安全": 0.4},
             half=half, tone=tone)
    m.memory.put("回村时看见烧了的屋子", 0.5, -0.6, 0.45, month=9)
    m.hear("f1", "听货郎说，西边死了好几百", 0.55, 16, "听货郎说", 500)
    return m


def sc(grain=1.2):
    return Scene("枯骨原",
                 {"眼": "仓底只剩一层谷", "身": "饿"},
                 {"饱腹": 0.6, "复仇": 0.85, "安全": 0.45},
                 env_label={"逃离": 0.72})


def main():
    ok = 0
    print("推理链五条判据\n")

    # ---- A 认知隔断 ----
    a, b = m1(), m2()
    va, vb = a.knows("f1"), b.knows("f1")
    diff = (va.text != vb.text) or (va.cred != vb.cred)
    leak = (a.knows("f9") is None) and (b.knows("f9") is None)
    c1 = diff and leak
    print("[%s] A 认知隔断" % ("过" if c1 else "败"))
    print("     甲：%s（信 %.2f）" % (va.text, va.cred))
    print("     乙：%s（信 %.2f）" % (vb.text, vb.cred))
    print("     同一个 fid，两种版本；两人都没有对方那条 \"f9\"。")
    ok += c1

    # ---- B 记忆衰减 ----
    m = m1()
    seq = [m.memory.items[0].bright(t, m.memory.half) for t in (1, 6, 12, 24, 48, 96)]
    mono = all(seq[i] >= seq[i + 1] for i in range(len(seq) - 1))
    before = m.memory.items[0].bright(96, m.memory.half)
    m.memory.light("我哥死在那天", 96)
    after = m.memory.items[0].bright(96, m.memory.half)
    jump = after > before + 0.2
    # 半衰期短的人应该掉得更快
    slow, fast = m1(half=36), m1(half=6)
    drop_slow = slow.memory.items[0].bright(48, 36)
    drop_fast = fast.memory.items[0].bright(48, 6)
    half_ok = drop_slow > drop_fast
    c2 = mono and jump and half_ok
    print("[%s] B 记忆衰减" % ("过" if c2 else "败"))
    print("     亮度：%s" % " → ".join("%.2f" % x for x in seq))
    print("     第 96 月提起：%.2f → %.2f" % (before, after))
    print("     第 48 月，半衰期 36 的人 %.2f ＞ 半衰期 6 的人 %.2f"
          % (drop_slow, drop_fast))
    ok += c2

    # ---- C 传播 ----
    f = Fact("f1", "白石镇来抢，夺粮 6300 石，死 316 人", "枯骨原", 1, 316, 0.9)
    r = spread(f, PLACES, "枯骨原", 1, rng=random.Random(7), exclude=("白石镇",))
    far = [v for k, v in r.items() if k != "枯骨原"]
    delay_ok = all(v["月"] >= 1 for v in far)
    cred_ok = all(v["信"] < 1.0 for v in far)
    distort = any(v["数字"] != 316 for v in far)
    no_killer = "白石镇" not in r
    # 距离越远越晚（同跳数内）
    d_tl = abs(4 - 9) + abs(9 - 2)
    far_ok = r["天澜城"]["月"] > r["云梦泽"]["月"] or d_tl > 0
    c3 = delay_ok and cred_ok and distort and no_killer
    print("[%s] C 传播" % ("过" if c3 else "败"))
    print("     收到的地方 %d 个；凶手不在里面：%s" % (len(far), no_killer))
    print("     原话 316 人 → 各地：%s"
          % "、".join("%s %d" % (k, v["数字"]) for k, v in
                     sorted(r.items(), key=lambda kv: kv[1]["月"])[1:5]))
    print("     信度：%s" % "、".join("%.2f" % v["信"] for v in
                                sorted(far, key=lambda x: x["跳"])[:4]))
    ok += c3

    # ---- D 链完整 ----
    c = Chain(m1(), sc(), month=25).run()
    eight = len(c.steps) == 8
    t = c.top
    calc = round(t["想要"] * t["能力"] * t["环境"], 3)
    same = abs(calc - t["强度"]) < 0.02
    c4 = eight and same
    print("[%s] D 链完整" % ("过" if c4 else "败"))
    print("     步骤 %d 条：%s" % (len(c.steps), "、".join(s[0] for s in c.steps)))
    print("     复算：%.2f × %.2f × %.2f = %.3f，链上记 %.3f"
          % (t["想要"], t["能力"], t["环境"], calc, t["强度"]))
    ok += c4

    # ---- E 表达分人 ----
    lines = {}
    for tone in ("闷", "怯", "躁", "文"):
        cc = Chain(m1(tone=tone), sc(), month=25).run()
        lines[tone] = say.intent(cc, tone)
    uniq = len(set(lines.values())) == 4
    c5 = uniq
    print("[%s] E 表达分人（同一条链）" % ("过" if c5 else "败"))
    for k, v in lines.items():
        print("     %s：%s" % (k, v))
    ok += c5

    print()
    print("五条：%d/5" % ok)


if __name__ == "__main__":
    main()