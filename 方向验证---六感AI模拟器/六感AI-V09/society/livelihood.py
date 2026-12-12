# -*- coding: utf-8 -*-
"""生计：一个村子，一个月，怎么活的。

模板本身不会过日子。这一层才让它落地：

    地形  →  有多少格什么地
    地    →  每种职位能开几个岗（樵夫得先有灌丛）
    岗    →  要几个人，产多少东西
    人    →  先填产粮的岗，剩下的填别的，还不够就闲着

跑出来的第一件事，是**没有哪个村子是自给自足的**。

这不是我调出来的。是"每格地能站多少劳力"和"一个人一个月吃多少"
这两个数一乘，就摆在那儿了。V6 给的那批人口（青牛村 24000、天澜城 45000）
是凭空写的，这里一算就露馅：它们的地在物理上养不活那么多人。

露馅不是坏消息。**"不够"才是一切争斗的起点** ——
你不缺，你不会去抢。V6 说的"争斗来自不平均"，这里是它的下一句：
不平均的前提是总量不够。
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "geo"))

# 一格（一平方公里）能站多少劳力。一千五百亩，一人种十亩上下。
CROWD = 300.0
EATEN = 1.0          # 一人一月吃一石
R = 6                # 腹地半径，六公里


class Village:
    def __init__(self, name, pop, geo, ld):
        self.name = name
        self.pop = pop
        self.geo = geo
        self.ld = ld

    # ---------- 一、脚下有多少地 ----------
    def land(self):
        gx, gy = self.geo.mark[self.name]
        c = {}
        for dx in range(-R, R + 1):
            for dy in range(-R, R + 1):
                if dx * dx + dy * dy > R * R:
                    continue
                cell = self.geo.at(gx + dx, gy + dy)
                if cell:
                    c[cell.地] = c.get(cell.地, 0) + 1
        return c

    # ---------- 二、每种活能开几个岗 ----------
    def posts(self):
        land = self.land()
        out = {}
        for j in self.ld.rows("职位"):
            ground = j.s("依地表")
            per = j.i("每岗人", 1)
            if ground == "-" or per <= 0:
                out[j.name] = 0
                continue
            cells = land.get(ground, 0)
            out[j.name] = int(cells * CROWD / per)
        return out

    # ---------- 三、人往哪儿放 ----------
    def assign(self):
        """先填产粮的岗 —— 人得先吃饭。再填出料的，再填不出东西的。

        这个顺序不是道德，是饿。最后一轮才轮到"闲人"。
        """
        posts = self.posts()
        left = self.pop
        fill = {}
        for j in self.ld.rows("职位"):
            cap = posts.get(j.name, 0)
            yield_kind = j.s("出物")
            # 优先级：出粮 0，出料 1，什么都不出 2
            pri = 0 if yield_kind == "粮" else (1 if yield_kind and yield_kind != "-" else 2)
            j._pri = pri
        for j in sorted(self.ld.rows("职位"), key=lambda x: (x._pri, -x.f("月出"))):
            cap = posts.get(j.name, 0)
            if cap <= 0 or left <= 0:
                fill[j.name] = 0
                continue
            take = min(cap, left)
            fill[j.name] = take
            left -= take
        return fill, left

    # ---------- 四、一个月 ----------
    def month(self):
        fill, idle = self.assign()
        out = {}
        grain = 0.0
        for j in self.ld.rows("职位"):
            n = fill.get(j.name, 0)
            if n <= 0:
                continue
            good = j.s("出物")
            if good in ("", "-"):
                continue
            q = n * j.f("月出")
            out[good] = out.get(good, 0.0) + q
            if good == "粮":
                grain += q
        need = self.pop * EATEN
        return {"地": self.name, "人口": self.pop,
                "岗": fill, "闲人": idle,
                "产出": {k: round(v, 1) for k, v in out.items()},
                "粮": round(grain, 1), "需粮": need,
                "缺口": round(need - grain, 1),
                "自给": round(grain / need, 2) if need else 0}

    # ---------- 五、这片地到底养得活几个 ----------
    def capacity(self):
        """岗全坐满时，产出的粮够几个人吃。这是地理给的上限，和现在有几个人无关。"""
        posts = self.posts()
        grain = 0.0
        for j in self.ld.rows("职位"):
            if j.s("出物") == "粮":
                grain += posts.get(j.name, 0) * j.f("月出")
        return grain / EATEN


POP = {"青牛村": 24000, "白石镇": 31000, "天澜城": 45000, "丹霞山": 6000,
       "断魂岭": 1500, "枯骨原": 2000, "黑水泽": 3000, "云梦泽": 4000,
       "落雁坡": 9000}


if __name__ == "__main__":
    from template import load
    from terrain import load_geo

    ld = load(os.path.join(ROOT, "defs"))
    geo, _ = load_geo(os.path.join(ROOT, "defs"))

    print("=== 每个村先看脚下是什么地 ===")
    for p in ("青牛村", "丹霞山", "天澜城", "枯骨原"):
        v = Village(p, POP[p], geo, ld)
        land = v.land()
        top = sorted(land.items(), key=lambda kv: -kv[1])[:4]
        print("  %-4s %s" % (p, "、".join("%s%d" % kv for kv in top)))

    print()
    print("=== 岗从地里长出来，人往产粮的地方去 ===")
    print("  %-6s %7s %7s %7s %8s %8s %6s" % ("地", "人口", "上岗", "闲人", "产粮", "需粮", "自给"))
    for p in POP:
        v = Village(p, POP[p], geo, ld)
        m = v.month()
        work = sum(m["岗"].values())
        print("  %-6s %7d %7d %7d %8.0f %8.0f %5.0f%%"
              % (p, m["人口"], work, m["闲人"], m["粮"], m["需粮"], m["自给"] * 100))

    print()
    print("=== 地理给的上限，和现在有几个人 ===")
    print("  %-6s %8s %8s %6s" % ("地", "承载", "人口", "倍数"))
    for p in POP:
        v = Village(p, POP[p], geo, ld)
        cap = v.capacity()
        ratio = POP[p] / cap if cap > 0 else 99
        print("  %-6s %8.0f %8d %6.1f" % (p, cap, POP[p], ratio))

    print()
    print("=== 丹霞山怎么活的 ===")
    v = Village("丹霞山", POP["丹霞山"], geo, ld)
    m = v.month()
    print("  岗：%s" % m["岗"])
    print("  产出：%s" % m["产出"])
    print("  粮 %.0f，需 %.0f —— 缺口 %.0f" % (m["粮"], m["需粮"], m["缺口"]))
    print("  它一块地都不种。六千人的嘴，全靠山门那点东西换。")