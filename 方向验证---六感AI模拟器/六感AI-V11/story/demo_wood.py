# -*- coding: utf-8 -*-
"""V10 演示：一根桑木的去向，和一个村子的木料账。

不讲道理，只出数。所有账本里的数字都从这里来。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "geo"))
sys.path.insert(0, os.path.join(ROOT, "society"))

from matterbook import load_book       # noqa: E402
from terrain import load_geo           # noqa: E402
from woodchain import Wood, DEMAND, BURN_PER_HEAD  # noqa: E402

book, _ = load_book(os.path.join(ROOT, "defs"))
geo, _ = load_geo(os.path.join(ROOT, "defs"))
wd = Wood(os.path.join(ROOT, "defs"))

POP = {"青牛村": 24000, "白石镇": 31000, "天澜城": 45000, "丹霞山": 6000,
       "断魂岭": 1500, "枯骨原": 2000, "黑水泽": 3000, "云梦泽": 4000,
       "落雁坡": 9000}


def line(c="─", n=64):
    print(c * n)


print()
print("  六感 AI · V10 · 木作账本")
line("═")

# ---------- 一、一根桑木 ----------
print("\n【一】一根桑木，能变成什么\n")
print("  桑木：密度 %.2f｜硬度 %.2f｜抗压 %.2f｜韧 %.2f｜纹 %.2f｜耐腐 %.2f｜斤价 %.3f"
      % tuple(book.get("桑木").props[k] for k in
              ("密度", "硬度", "抗压", "韧", "纹", "耐腐", "斤价")))
print()
for u in ("弓材", "箭材", "家具", "棺材", "船材", "燃木"):
    lim = wd.limits.get(u)
    print("  %-4s %s" % (u, "能" if wd.can(book, "桑木", u) else "不能"),
          end="  ")
    print("门槛：" + "、".join("%s%s%.2f" % (k, "≥" if lo else "≤", lo or hi)
                            for k, (lo, hi) in (lim or {}).items()))
print("\n  桑木进不了棺材 —— 它韧，但耐腐只有 %.2f，埋三年就烂。"
      % book.get("桑木").props["耐腐"])
print("  桑木进得了弓材 —— 韧性 %.2f 是全场最高，弯到快断了还能弹回来。"
      % book.get("桑木").props["韧"])

# ---------- 二、四个村子的账 ----------
print()
line()
print("\n【二】四个地方，一年的木头去了哪儿\n")
print("  %-8s %6s %10s %10s %8s %10s %8s" % ("地方", "人口", "年生长", "年消耗", "烧掉", "成器", "缺柴"))
line("·")
rows = []
for place, pop in POP.items():
    pool = wd.supply(place, geo)
    total = sum(pool.values())
    by, gap, need = wd.allocate(book, pool, pop)
    burn = by.get("燃木", {}).get("(剩料)", 0)
    made = sum(q for u, v in by.items() if u != "燃木" for q in v.values())
    rows.append((place, pop, total, need, burn, made, gap))
    print("  %-8s %6d %10.0f %10.0f %7.1f%% %9.1f%% %8.0f"
          % (place, pop, total, need, 100 * burn / max(total, 1),
             100 * made / max(total, 1), gap))
line("·")
print("  「年生长」= 十二公里内所有林地草甸灌丛一年能长出来的量。")
print("  「年消耗」= 人烧的柴。两者一比，才是森林真正承受的压力。")

# ---------- 三、青牛村细账 ----------
print()
line()
print("\n【三】青牛村：两万四千人的木头，九成进了灶\n")
pool = wd.supply("青牛村", geo)
total = sum(pool.values())
by, gap, need = wd.allocate(book, pool, 24000)
print("  十二公里内能长的木料：%.0f 单位（%s 等）"
      % (total, "、".join(t for t, _ in sorted(pool.items(), key=lambda kv: -kv[1])[:5])))
print("  其中前八：%s" % "、".join("%s %.0f" % kv for kv in
                            sorted(pool.items(), key=lambda kv: -kv[1])[:8]))
print()
print("  这 %.0f 单位的去处：" % total)
for u, v in sorted(by.items(), key=lambda kv: -sum(kv[1].values())):
    s = sum(v.values())
    if s <= 0:
        continue
    print("    %-4s %9.0f 单位  %5.2f%%   %s"
          % (u, s, 100 * s / total,
             "、".join("%s %.0f" % (t, q) for t, q in
                      sorted(v.items(), key=lambda kv: -kv[1])[:3])))
print()
prods = wd.products(book, by)
print("  二级制品（真做出来的东西）：")
for p in prods[:12]:
    print("    %-5s %6d 件   料：%s   值 %d" % (p["品"], p["件"], p["料"], p["值"]))
comps = wd.compound(book, prods)
print("\n  三级（装配起来的东西）：")
for c in comps:
    print("    %-5s %4d 件   要 %s" % (c["物"], c["件"], c["需"]))

print("\n  一口棺 2.5 单位。青牛村一年出 600 口，正好等于两万四千人按 2.5% 的死亡率。")
print("  这不是巧合 —— 需求量本来就是从死亡人数算出来的。")

# ---------- 四、换一个地方 ----------
print()
line()
print("\n【四】丹霞山：山里人少，木头多\n")
pool_d = wd.supply("丹霞山", geo)
by_d, gap_d, need_d = wd.allocate(book, pool_d, 6000)
print("  生长 %.0f，烧 %.0f（%.1f%%），成器 %.0f（%.1f%%）"
      % (sum(pool_d.values()), by_d.get("燃木", {}).get("(剩料)", 0),
         100 * by_d.get("燃木", {}).get("(剩料)", 0) / sum(pool_d.values()),
         sum(q for u, v in by_d.items() if u != "燃木" for q in v.values()),
         100 * sum(q for u, v in by_d.items() if u != "燃木" for q in v.values()) / sum(pool_d.values())))
print("  前六样：%s" % "、".join("%s %.0f" % (u, sum(v.values())) for u, v in
                            sorted(((u, v) for u, v in by_d.items() if u != "燃木"),
                                   key=lambda kv: -sum(kv[1].values()))[:6]))
print("  丹霞山有楠木柏木檀木 —— 这三样是唯一能进棺材和船板的料。")
print("  青牛村一棵也没有。所以平原上的死人，只能用杉木薄棺。")

# ---------- 五、谁在抢 ----------
print()
line()
print("\n【五】两个用途抢同一批料\n")
uses = [u for u in DEMAND if u != "燃木"]
sets = {u: set(m.name for m in book.resolved.values() if wd.can(book, m.name, u))
        for u in uses}
best = []
for i, u in enumerate(uses):
    for v in uses[i + 1:]:
        a, b = sets[u], sets[v]
        if a and b:
            best.append((len(a & b) / len(a | b), u, v, a & b))
best.sort(reverse=True)
for j, u, v, inter in best[:3]:
    print("  %s 与 %s：重合 %.2f，抢的是 %s" % (u, v, j, "、".join(sorted(inter)[:4])))
print("\n  箭杆要直、轻、有弹性；琴箫也要直纹轻木。这不是设计失误，是稀缺。")
print("  一个村子能造多少箭，取决于它舍不舍得砍那几棵能做琴的树。")

line("═")
print()
