# -*- coding: utf-8 -*-
"""洲 · 五千里见方的一张粗图（一格五十公里）

县图一格一公里，六十格六十公里 —— 那是一个县。
一个人一辈子不出县是常事，但"出县"必须是真事：
走出去几十天，回来几十天，路上会死。

这一层只负责距离，不模拟人。人还在县里。
从天澜城到沧浪城多少天，是 A* 在这张图上走出来的，
不是我在表里写的一个数。

    py -3.15 geo/continent.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(os.path.dirname(HERE), "core")
for p in (HERE, CORE):
    if p not in sys.path:
        sys.path.insert(0, p)

from tables import load_tables          # noqa: E402
from terrain import Terrain, WALK_KM_DAY  # noqa: E402

CONT_N = 100            # 一百格
CONT_KM = 50.0          # 一格五十公里 → 图幅 5000 公里 = 一万里见方

# 洲图上的"一公里算几公里"。
# 为什么不直接用地表原价：那一套价是给一公里一格的县图用的，走路的人看得见沟坎；
# 五十公里一格看不见沟坎，只看得见"这一带是林子还是官道"。
# 洲图上也没画驿道，所以按大路估：
HARD_KM = {
    "官道": 1.00, "农田": 1.10, "聚落": 1.05, "草甸": 1.20,
    "灌丛": 1.35, "林地": 1.55, "沼泽": 1.80, "沙地": 1.50,
    "裸岩": 1.70, "雪线": 2.10, "绝壁": 2.60, "水域": 2.20,
}


def load_continent(folder=None):
    """读 21_洲 表，按海拔插值出一张洲图。

    和县图同一套算法（插值 → 坡度 → 分带 → A*），只是换了格子大小。
    同一套算法换尺度还能用，这才说明它是地理，不是摆样子。
    """
    folder = folder or os.path.join(CORE, "..", "defs")
    t = load_tables(folder)
    rows = t["洲"].rows
    elev = {r.s("名"): r.f("海拔", 400.0) for r in rows}
    foot = {r.s("名"): r.s("地表", "草甸") for r in rows}
    cont = Terrain(rows, t["地表"].rows, n=CONT_N, km=CONT_KM, scale=1,
                   key="名", elev=elev, foot=foot)
    cont.nature = {r.s("名"): r.s("性质") for r in rows}
    # 价重标：地表原价是给一公里一格的县图用的，五十公里一格不能照抄
    for col in cont.grid:
        for c in col:
            c.价 = 2.0 * HARD_KM.get(c.地, 1.40)
    return cont, t


if __name__ == "__main__":
    c, t = load_continent()
    print(c.render())
    print()
    print("  洲图：%d 格 × %.0f 公里 = %d 公里见方（一万里）"
          % (CONT_N, CONT_KM, CONT_N * CONT_KM))
    print()
    print("  从天澜城出发（不算县里那一段）：")
    hub = "天澜城"
    for name in c.mark:
        if name == hub:
            continue
        w = c.way(hub, name)
        print("    %-4s  %5.0f 公里  %5.1f 天（%.1f 个月）  治安 %.2f%s"
              % (name, w["km"], w["days"], w["days"] / 30.0, w["safety"],
                 "  过匪地" if w["risky"] else ""))