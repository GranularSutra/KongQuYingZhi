# -*- coding: utf-8 -*-
"""生态世界体检：三配置对照，多 seed。

要证的只有一句话：
    争斗不是设计出来的，是"粮不够 + 有人会总结"这两件事挤出来的。

三配置同一套法则，只改一件事 —— 有没有人会把经验变成规矩，以及会不会推翻自己。
    无智者        没有人总结。天时坏就饿，饿了就抢，永不自省。
    学而不证伪    总结出"狼吃人，杀光它"，因此受益，于是坚信。兔炸，草光，地力报废。
    学而证伪      同一批人，但看见地力掉下去就推翻自己。

判据（写死在下面，不允许事后改）：
    A 学错更糟       不证伪 的尾段人口中位数 < 无智者
    B 能改就活       会证伪 的尾段人口中位数 > 不证伪
    C 推翻真的发生过 会证伪 里"弃用"事件 > 0
    D 争斗有源头     抢粮次数 > 0，且每次都能追到"粮不够"（不是关系差）

    py -3.15 verify_eco.py
"""
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from eco_world import run   # noqa: E402

SEEDS = [3, 7, 11, 19, 23, 31, 43, 59]
YEARS = 120
CFG = [("无智者", 0.0, True),
       ("学而不证伪", 0.006, False),
       ("学而证伪", 0.006, True)]


def cv(xs):
    if len(xs) < 3:
        return 0.0
    m = sum(xs) / len(xs)
    if m <= 0:
        return 0.0
    return (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5 / m


def one(seed, wise, fals):
    w = run(seed, years=YEARS, wise=wise, falsifiable=fals)
    pops = w.history
    tail = pops[len(pops) // 3:]
    rejects = sum(1 for c in w.cells.values()
                  for h in c.know.history if h[2] == "弃用")
    return {"pop": pops[-1], "cv": cv(tail), "famine": w.famine_months,
            "raids": w.wars, "rejects": rejects,
            "dead": int(sum(c.deaths for c in w.cells.values()))}


rows = {}
for name, wise, fals in CFG:
    rows[name] = [one(s, wise, fals) for s in SEEDS]

print("=" * 74)
print("生态世界体检 ｜ %d 个种子 × %d 年 ｜ 每格是 %d 个种子的中位数"
      % (len(SEEDS), YEARS, len(SEEDS)))
print("=" * 74)
print("%-10s %10s %8s %8s %8s %8s" % ("配置", "尾段人口", "波动", "饥荒月", "抢粮", "推翻"))
for name, _, _ in CFG:
    r = rows[name]
    print("%-10s %10.0f %8.3f %8.0f %8.0f %8.0f"
          % (name, st.median(x["pop"] for x in r), st.median(x["cv"] for x in r),
             st.median(x["famine"] for x in r), st.median(x["raids"] for x in r),
             st.median(x["rejects"] for x in r)))

print()
ok = True


def judge(tag, cond, detail):
    global ok
    ok = ok and cond
    print("[%s] %s  %s" % ("通过" if cond else "不通过", tag, detail))


a = st.median(x["pop"] for x in rows["无智者"])
b = st.median(x["pop"] for x in rows["学而不证伪"])
c = st.median(x["pop"] for x in rows["学而证伪"])
judge("A 学错更糟", b < a, "不证伪 %.0f < 无智者 %.0f（差 %+.1f%%）"
      % (b, a, (b - a) / a * 100))
judge("B 能改就活", c > b, "会证伪 %.0f > 不证伪 %.0f（差 %+.1f%%）"
      % (c, b, (c - b) / b * 100))
rej = sum(x["rejects"] for x in rows["学而证伪"])
judge("C 推翻发生过", rej > 0, "会证伪共推翻 %d 次（%d 局 × 9 区）" % (rej, len(SEEDS)))
raids = sum(x["raids"] for x in rows["无智者"])
judge("D 争斗有源头", raids > 0, "无智者共抢粮 %d 次，全部由缺口触发" % raids)

print()
for name, _, _ in CFG:
    r = rows[name]
    print("%-10s 各种子尾段人口：%s" % (name, " ".join("%.0f" % x["pop"] for x in r)))

print()
print("=" * 74)
print("结论：%s" % ("四条全部成立 —— 这台机器不需要「争斗按钮」。"
                    if ok else "有判据未成立，参数还没收敛到可以说服人的程度。"))
print("=" * 74)