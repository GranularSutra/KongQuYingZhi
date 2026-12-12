# -*- coding: utf-8 -*-
"""看这台生态机器转不转：三种世界，同一套法则。

    py -3.15 eco_check.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from eco_world import run   # noqa: E402

CFG = [("无智者", 0.0, True),
       ("有智者·不证伪", 0.006, False),
       ("有智者·会证伪", 0.006, True)]


def cv(xs):
    if len(xs) < 3:
        return 0.0
    m = sum(xs) / len(xs)
    if m <= 0:
        return 0.0
    v = sum((x - m) ** 2 for x in xs) / len(xs)
    return (v ** 0.5) / m


for name, wise, fals in CFG:
    w = run(3, years=120, wise=wise, falsifiable=fals)
    pops = w.history
    tail = pops[len(pops) // 3:]
    print("=" * 66)
    print("%s ｜ 120 年" % name)
    print("  人口：起 %s → 终 %s ｜ 波动系数 %.3f ｜ 饥荒月 %d ｜ 抢粮 %d 次"
          % ("{:,}".format(pops[0]), "{:,}".format(pops[-1]),
             cv(tail), w.famine_months, w.wars))
    for n, c in w.cells.items():
        print("   %-6s 人 %6s 草 %.2f 兔 %.2f 狼 %.2f 粮 %4.1f月 亡%5s 抢%3d 被抢%3d ｜ %s"
              % (n, "{:,}".format(int(c.pop)), c.eco.g, c.eco.R, c.eco.W,
                 c.months_of_grain, "{:,}".format(int(c.deaths)),
                 c.raids_out, c.raided,
                 "、".join(sorted(c.know.adopted)) or "—"))
    print("  学会的顺序：")
    for n, c in w.cells.items():
        h = c.know.history[:6]
        if h:
            print("   ", n, ["%d月%s(%s)" % (m, r, a) for m, r, a, _ in h])
    if w.chronicle:
        print("  最近三件：")
        for line in w.chronicle[-3:]:
            print("   ", line)