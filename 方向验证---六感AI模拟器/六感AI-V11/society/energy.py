# -*- coding: utf-8 -*-
"""V12 · 流量与存量：科技到底改了什么。

上一版我说"科技降低物质的门槛"，那是句废话。
真正要区别的是两件事：

  流量（flow）—— 一年长多少，今年用完，明年还是这么多。
                 林地、麻田、盐井、牧场，全是流量。
                 它不能超采；一超，明年就少了。
                 所以流量文明没有"增长"，只有"波动"和"撞墙"。

  存量（stock）—— 三亿年前攒下来的，压在地底下。
                 煤、石油、铀、矿脉。
                 它可以超采，一年挖多少都行，挖完为止。
                 所以存量文明第一次有了"增长"，也第一次有了"枯竭"。

**科技的本质不是让东西变便宜，是把时间尺度从一年换成一亿年。**

这个脚本只算一件事：一个城，在流量和存量两种规则下，两百年会怎么长。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "geo"))
sys.path.insert(0, os.path.join(ROOT, "society"))

from terrain import load_geo          # noqa: E402
from woodchain import Wood, BURN_PER_HEAD   # noqa: E402

# ---------------- 模型参数 ----------------
GROW = 0.05        # 人口每年向承载力靠近的速度
DECAY_K = 0.35     # 超采时，森林每年退化的强度
FLOOR = 0.30       # 森林退化到原值的三成就不再退（还能长点灌木）
YEARS = 200

COAL_HEAT = 3.0    # 一斤煤顶三斤柴
COAL_STOCK = 5_000_000.0   # 一格煤田的可采量（单位）


def carrying(flow_total, per_head):
    """承载力 = 一年能拿到的总能量 / 每人每年要多少。"""
    return flow_total / per_head if per_head > 0 else 0


def run(place, pop0, flow0, mode, years=YEARS):
    """跑一条人口曲线。mode: 'flow' 只有柴 / 'coal' 加煤 / 'coalx2' 煤+更高能。"""
    pop = float(pop0)
    flow = float(flow0)
    stock = COAL_STOCK if mode in ("coal", "coalx2") else 0.0
    heat = COAL_HEAT if mode == "coal" else (COAL_HEAT * 3 if mode == "coalx2" else 1.0)
    hist = []
    for y in range(years):
        # 有效能量：流量 + 还能挖的存量（按热值折算成"柴当量"）
        stock_cap = stock * heat / 50.0 if stock > 0 else 0.0   # 一年最多挖库存的 2%
        stock_cap = min(stock_cap, stock * heat)
        usable = flow + stock_cap
        cap = carrying(usable, BURN_PER_HEAD)
        # 人口向承载力靠近
        pop += (cap - pop) * GROW
        pop = max(pop, 100.0)
        # 采伐强度：需求 / 流量。超过 1 就退化
        demand = pop * BURN_PER_HEAD
        intensity = demand / flow if flow > 0 else 9
        if intensity > 1.0:
            flow = max(flow0 * FLOOR, flow * (1 - (intensity - 1) * DECAY_K * 0.1))
        else:
            flow = min(flow0, flow * 1.02)      # 采得轻，林子自己长回来
        # 流量不够的，从存量里补
        if demand > flow and stock > 0:
            stock = max(0.0, stock - (demand - flow) / heat)
        hist.append((y, pop, flow, stock))
    return hist


def main():
    geo, _ = load_geo(os.path.join(ROOT, "defs"))
    wd = Wood(os.path.join(ROOT, "defs"))

    place, pop0 = "天澜城", 45000
    flow0 = sum(wd.supply(place, geo).values())

    print("=" * 70)
    print("  V12 · 一个城，两百年，三种能量")
    print("=" * 70)
    print()
    print("  %s：%d 人｜十二公里内一年生长 %.0f 单位" % (place, pop0, flow0))
    print("  每人每年要 %.0f 单位。" % BURN_PER_HEAD)
    print()
    p_max = carrying(flow0, BURN_PER_HEAD)
    print("  **这个城的流量承载力：%.0f 人。**" % p_max)
    print("  它现在住着 %d 人 —— 超了 %.0f%%。" % (pop0, 100 * (pop0 / p_max - 1)))
    print()
    print("  这才是柴荒的数学本质：不是柴不够，是这座城已经比它的林子大太多了。")

    print()
    print("─" * 70)
    print("\n【一】纯柴：它会缩到多少\n")
    h = run(place, pop0, flow0, "flow")
    for y in (0, 5, 10, 20, 40, 80, 150, 199):
        yy, pp, ff, _ = h[y]
        print("  第 %3d 年   人口 %6.0f   森林年生长 %8.0f   人均可用 %5.1f 单位"
              % (yy, pp, ff, ff / max(pp, 1)))
    print()
    print("  → 它没有崩，它是**缩**。缩到 %.0f 人，正好等于它的林子能养的人数。"
          % h[-1][1])
    print("     缩的过程中，森林也退到了 %.0f%%。" % (100 * h[-1][2] / flow0))
    print("     注意这个动作：人少了，林子却没完全长回来 —— 因为退化的那段回不去了。")

    print()
    print("─" * 70)
    print("\n【二】加煤：它能长到多大，能撑多少年\n")
    h2 = run(place, pop0, flow0, "coal")
    peak = max(h2, key=lambda r: r[1])
    print("  第 %3d 年   人口 %6.0f   森林 %8.0f   存煤 %9.0f" % peak)
    print("  → 峰值 %.0f 人，是流量承载力的 %.1f 倍。"
          % (peak[1], peak[1] / p_max))
    # 找煤挖空的那一年
    dead = next((r for r in h2 if r[3] <= 0), None)
    if dead:
        print("  第 %3d 年   煤挖空了。人口 %.0f。" % (dead[0], dead[1]))
    for y in (0, 20, 50, 100, 150, 199):
        yy, pp, ff, ss = h2[y]
        print("  第 %3d 年   人口 %6.0f   森林 %8.0f   存煤 %9.0f" % (yy, pp, ff, ss))
    print()
    print("  → 它长得比纯柴快得多，也大得多。但煤挖完那天，它得跌回去。")

    print()
    print("─" * 70)
    print("\n【三】再翻三倍：仙朝\n")
    h3 = run(place, pop0, flow0, "coalx2")
    peak3 = max(h3, key=lambda r: r[1])
    print("  峰值 %.0f 人（流量承载力的 %.1f 倍）" % (peak3[1], peak3[1] / p_max))
    dead3 = next((r for r in h3 if r[3] <= 0), None)
    if dead3:
        print("  第 %3d 年煤挖空，人口回落到 %.0f" % (dead3[0], h3[-1][1]))
    print("  第 199 年：人口 %.0f" % h3[-1][1])

    print()
    print("─" * 70)
    print("\n【四】三条曲线放在一起\n")
    print("  年份     纯柴       加煤       仙朝")
    for y in (0, 10, 30, 60, 100, 140, 199):
        print("  %4d  %8.0f  %9.0f  %9.0f" % (y, h[y][1], h2[y][1], h3[y][1]))
    print()
    print("  三条线最后都回到同一个地方 —— 流量承载力附近。")
    print("  存量的作用不是让你飞起来不掉，是**让你飞一会儿**。")

    print()
    print("=" * 70)
    print("  所以科技的本质，不是让东西变便宜，是**换了一个时间尺度**：")
    print("    柴烧的是今年的太阳；煤烧的是三亿年前的太阳。")
    print("    前者一年一个循环，后者一亿年一个循环。")
    print()
    print("  一个文明能长多大，取决于它敢透支多久以前的光。")
    print("  一个文明能撑多久，取决于那笔光还剩多少。")
    print("=" * 70)


if __name__ == "__main__":
    main()