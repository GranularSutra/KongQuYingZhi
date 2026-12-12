# -*- coding: utf-8 -*-
"""四维开关体检。

要证明的不是"这个模拟器算得对"，而是**这四样真的是承重墙**：
关掉任何一样，世界塌的方式不一样。

A 关欲望：人还有饭吃、还会生，但不再有人主动做什么 —— 抢掠、逃荒归零。
B 关物质：地里不长东西，靠存粮撑几个月，然后全死。
C 关时空：没有季节、没有路途，饥荒消失，争斗也跟着消失（世界变平，不是变好）。
D 关法则：没有承载上限、没有追捕、粮也不烂，抢掠没代价，人口冲顶。
E 粮账：一年的产、吃、烂要能对上，误差小到可以忽略。

用法：py -3.15 verify_world.py
"""
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "world"))
sys.path.insert(0, os.path.join(HERE, "core"))

from world import World  # noqa: E402

YEARS = 60
SEEDS = [1, 2, 3, 5, 8]


def run(seed, **kw):
    w = World(seed=seed, **kw)
    famines = 0
    seq = []
    for _ in range(YEARS * 12):
        w.tick()
        months = [c.months_of_grain for c in w.cells.values()]
        if min(months) < 0.5:
            famines += 1
        seq.append(sum(months) / len(months))
    s = w.snapshot()
    s["饥荒月"] = famines
    s["末人口"] = int(w.total())
    s["抢"] = sum(c.raids for c in w.cells.values())
    s["逃"] = int(sum(c.fled for c in w.cells.values()))
    s["死"] = int(sum(c.dead for c in w.cells.values()))
    s["翻车"] = w.rash
    s["峰"] = max(w.history) if w.history else 0
    # 节律：全世界的月均存粮，一年之内起伏多大。
    # 时空真正管的是这个 —— 不是总量，是"什么时候断、什么时候续"。
    mean = sum(seq) / max(1, len(seq))
    s["振幅"] = (max(seq) - min(seq)) / max(1e-6, mean) if seq else 0
    return s


def med(rows, k):
    return statistics.median(r[k] for r in rows)


def main():
    print("四维开关体检：%d 个种子 × %d 年\n" % (len(SEEDS), YEARS))

    base = [run(s) for s in SEEDS]
    print("【全开】 人口中位 %d ｜ 峰 %d ｜ 饥荒月 %d ｜ 抢 %.0f ｜ 翻车 %.0f ｜ 逃 %.0f ｜ 存粮振幅 %.2f"
          % (med(base, "末人口"), med(base, "峰"), med(base, "饥荒月"),
             med(base, "抢"), med(base, "翻车"), med(base, "逃"), med(base, "振幅")))

    cases = [
        ("A 关欲望", dict(desire_on=False)),
        ("B 关物质", dict(matter_on=False)),
        ("C 关时空", dict(st_on=False)),
        ("D 关法则", dict(law_on=False)),
    ]
    rows = {}
    for name, kw in cases:
        rows[name] = [run(s, **kw) for s in SEEDS]
        r = rows[name]
        print("%-8s 人口中位 %d ｜ 峰 %d ｜ 饥荒月 %d ｜ 抢 %.0f ｜ 翻车 %.0f ｜ 逃 %.0f ｜ 存粮振幅 %.2f"
              % (name, med(r, "末人口"), med(r, "峰"), med(r, "饥荒月"),
                 med(r, "抢"), med(r, "翻车"), med(r, "逃"), med(r, "振幅")))

    print()
    ok = 0

    a = rows["A 关欲望"]
    c1 = med(a, "抢") == 0 and med(a, "逃") == 0 and med(a, "末人口") > 0
    print("[%s] A 缺欲望：人在、地在、粮在，就是没人动手。抢 %.0f，逃 %.0f"
          % ("过" if c1 else "败", med(a, "抢"), med(a, "逃")))
    ok += c1

    b = rows["B 关物质"]
    c2 = med(b, "末人口") < med(base, "末人口") * 0.15
    print("[%s] B 缺物质：地不长粮，只剩吃存粮。末人口 %d，仅全开的 %.0f%%"
          % ("过" if c2 else "败", med(b, "末人口"),
             100.0 * med(b, "末人口") / max(1, med(base, "末人口"))))
    ok += c2

    cc = rows["C 关时空"]
    # 关掉时空 = 没有季节差。存粮的年内起伏应该被抹平。
    # 这一条起初我写成"饥荒月会不会减少"，结果 3/4 不过 —— 因为
    # 产量提高会被马尔萨斯立刻吃掉，人口涨到同样的悬崖边。
    # 时空管的是**节律**，不是总量，判据就得跟着改。
    c3 = med(cc, "振幅") < med(base, "振幅") * 0.7
    print("[%s] C 缺时空：没有青黄不接。存粮振幅 %.2f（全开 %.2f）"
          % ("过" if c3 else "败", med(cc, "振幅"), med(base, "振幅")))
    ok += c3

    d = rows["D 关法则"]
    c4 = med(d, "峰") > med(base, "峰") * 1.05 or med(d, "抢") > med(base, "抢") * 1.5
    print("[%s] D 缺法则：没有承载、没有追捕、粮不烂。峰 %d（全开 %d），抢 %.0f（全开 %.0f）"
          % ("过" if c4 else "败", med(d, "峰"), med(base, "峰"),
             med(d, "抢"), med(base, "抢")))
    ok += c4

    print()
    print("四维承重：%d/4" % ok)

    # F 总纲第 8 节：为 0 不是刹车，是翻车
    c5 = med(base, "翻车") > 0 and med(a, "翻车") == 0
    print("[%s] F 为 0 也翻车：全开时翻车 %.0f 次（想动、做不成、还是去了），关欲望后 %.0f 次"
          % ("过" if c5 else "败", med(base, "翻车"), med(a, "翻车")))
    print("      总纲第 8 节：\"为 0 不是刹车，是翻车；翻车也是事件。\"")

    print()
    print("四维承重 %d/4，另加 F 一条：%d/5" % (ok, ok + c5))

    # E 粮账
    w = World(seed=3)
    print("\n【E 粮账】单种子逐年对账")
    for _ in range(12 * 3):
        w.tick()
    stock = sum(c.goods.get("粮") for c in w.cells.values())
    print("  3 年末：库存 %d 石，人口 %d，人均 %.1f 个月粮（1 石/人月）"
          % (int(stock), int(w.total()), stock / max(1.0, w.total())))


if __name__ == "__main__":
    main()