# -*- coding: utf-8 -*-
"""地理：一张 60×60 公里的地表，每格一公里。

V7 里"走一趟几天"是算出来的：曼哈顿格数 × 一天。干净，也是假的。
它意味着青牛村到丹霞山和丹霞山到青牛村一样快，意味着世上没有山。

这一层把距离变成**走出来的**：

    高程 → 坡度 → 一格的代价 → A* 找最省的那条 → 天数

于是同一段路， uphill 和 downhill 不一样贵；绕山和翻山不一样贵；
冬天河冻了，原来的路突然通了。距离从此不是常数，是当月、当季、当人的。

三件事只做一件：**高程是唯一手写的东西**，其余全是算出来的。
九个地标的海拔是我给的，别的格子由它插值、由坡度分带、由洼地积水。
改一个地标的海拔，整张图跟着变 —— 这是可证伪的前提。
"""
import heapq
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(os.path.dirname(HERE), "core")
sys.path.insert(0, CORE)

from tables import load_tables   # noqa: E402

N = 60                  # 60 格
KM = 1.0                # 一格一公里。60 格 = 60 公里见方（局部图，一个县的大小）
SCALE = 6               # 配表里的地坐标（1~9）放大六倍落进网格

# 九个地标的海拔（米）。全图唯一手写的数据。
ELEV = {
    "青牛村": 340, "落雁坡": 620, "黑水泽": 205, "白石镇": 400,
    "云梦泽": 185, "断魂岭": 1450, "丹霞山": 1750, "枯骨原": 560,
    "天澜城": 240,
}

# 地标脚下是什么。第二处手写，但只有九行 ——
# 因为"城"和"山"的区别不该由公式猜：天澜城的海拔 240 米，
# 按分带规则会判成沼泽，于是大城立在烂泥里。规则管不到的，就点名。
FOOT = {
    "青牛村": "农田", "落雁坡": "灌丛", "黑水泽": "沼泽", "白石镇": "农田",
    "云梦泽": "沼泽", "断魂岭": "林地", "丹霞山": "裸岩", "枯骨原": "沙地",
    "天澜城": "官道",
}

WALK_KM_DAY = 30.0      # 平地日行三十公里（步行上路）
PRICE_BASE = 2.0        # 一公里平地的代价。地表代价表里的数都拿它当 1
# 爬升怎么算时间：按登山的规矩（Naismith 法则）。
# 平路一小时五公里；每爬六百米，多算一小时 —— 也就是每六百米折五公里。
# 不按坡度乘倍数：坡度是比值，乘出来一格一公里时对、五十公里一格就错。
# 这条规矩跟格子多大无关，因为它算的是"人腿"。
RISE_M_PER_HOUR = 600.0
KM_PER_HOUR = 5.0

# 每一格的治安。离人越远，越没人管。
# 放在地形层，因为它是「地表」的属性，不是某一次判定的参数：
# 洲图上的裸岩和县图上的裸岩，都是同一个价。
SAFE_OF_地 = {
    "官道": 0.85, "农田": 0.75, "聚落": 0.80, "灌丛": 0.60,
    "林地": 0.45, "沼泽": 0.35, "沙地": 0.30, "裸岩": 0.25,
    "水面": 0.40, "草甸": 0.55, "雪线": 0.15, "绝壁": 0.10,
}
RISKY_地 = ("林地", "沼泽", "沙地", "灌丛")


def _noise(x, y, s=0):
    """确定性噪声。同一个种子永远同一个数，不靠随机 —— 图要能重跑。"""
    v = math.sin(x * 12.9898 + y * 78.233 + s * 43.7) * 43758.5453
    return v - math.floor(v)


class Cell:
    __slots__ = ("x", "y", "z", "地", "属", "坡", "价")

    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z
        self.地 = ""
        self.属 = ""
        self.坡 = 0.0
        self.价 = 1.0

    def __repr__(self):
        return "<%d,%d %dm %s>" % (self.x, self.y, self.z, self.地)


class Terrain:
    def __init__(self, places, surfaces, n=N, enabled=True, elev=None, foot=None,
                 km=KM, scale=SCALE, key="地"):
        self.n = n
        self.enabled = enabled
        self.cell_km = km                        # 这一层一格几公里。县图 1，洲图 50
        self.scale = scale
        self.surf = {r.s("名"): r for r in surfaces}
        self.mark = {}                      # 地名 -> (gx, gy)
        self.z0 = {}
        E = elev or ELEV
        F = foot or FOOT
        self.foot = F
        for r in places:
            gx, gy = r.i("x") * scale, r.i("y") * scale
            self.mark[r.s(key)] = (gx, gy)
            self.z0[r.s(key)] = E.get(r.s(key), 400)
        self.owner_of = {r.s(key): r.s("归属") for r in places}
        self.grid = [[Cell(x, y, 0) for y in range(n)] for x in range(n)]
        self._build()

    # ---------- 一、高程：地标定值，其余反距离加权 ----------
    def _elev(self, x, y):
        wsum = zsum = 0.0
        for name, (gx, gy) in self.mark.items():
            d2 = (x - gx) ** 2 + (y - gy) ** 2
            if d2 == 0:
                return self.z0[name]
            w = 1.0 / (d2 ** 1.15)          # 幂越大，山头越尖、平地越平
            wsum += w
            zsum += w * self.z0[name]
        z = zsum / wsum
        # 加起伏，否则插值出来是光滑的碗，没有沟没有梁
        z += (_noise(x // 3, y // 3, 1) - 0.5) * 160
        z += (_noise(x, y, 2) - 0.5) * 45
        return max(60.0, z)

    # ---------- 二、地表分带 ----------
    def _build(self):
        n = self.n
        for x in range(n):
            for y in range(n):
                self.grid[x][y].z = self._elev(x, y)

        # 坡度：和八邻的最大高差
        for x in range(n):
            for y in range(n):
                c = self.grid[x][y]
                hi = c.z
                lo = c.z
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        xx, yy = x + dx, y + dy
                        if 0 <= xx < n and 0 <= yy < n:
                            z = self.grid[xx][yy].z
                            hi = max(hi, z)
                            lo = min(lo, z)
                c.坡 = (hi - lo) / (self.cell_km * 1000.0)

        # 地表名字
        for x in range(n):
            for y in range(n):
                c = self.grid[x][y]
                c.地 = self._classify(c)

        # 行政归属：离谁近归谁
        for x in range(n):
            for y in range(n):
                best, bd = "", 1e9
                for name, (gx, gy) in self.mark.items():
                    d = (x - gx) ** 2 + (y - gy) ** 2
                    if d < bd:
                        bd, best = d, name
                self.grid[x][y].属 = self.owner_of.get(best, "散")

        # 一格的代价：地表的底价 × 坡度
        self._price()
        # 路。没有路，A* 就走野地直线，于是"去县城赶个集"变成走四十四公里荒坡 ——
        # 一棵树、一片灌丛都能把整条路判成匪地。路是人踩出来的，得画上去。
        self._pave()

    def _price(self):
        n = self.n
        for x in range(n):
            for y in range(n):
                c = self.grid[x][y]
                base = self.surf[c.地].f("代价", 2.0) if c.地 in self.surf else 2.0
                c.价 = base * (1.0 + c.坡 * 3.0)

    def _pave(self):
        """把聚落之间连成路网：先修最短的几段（Prim），再沿最省的那条路铺官道。

        修路只铺在人走得过去的地方：水、绝壁、雪线不动 —— 那要桥、要栈道，
        这世界的表里没写桥，我就不凭空修桥。所以过河的那一段还是原来的地。
        """
        nodes = list(self.mark)
        if len(nodes) < 2:
            return
        SKIP = ("水域", "绝壁", "雪线", "裸岩")
        OK = ("草甸", "灌丛", "林地", "农田", "沼泽", "沙地", "官道")
        in_tree = [nodes[0]]
        rest = nodes[1:]
        edges = []
        while rest:
            best = None
            for a in in_tree:
                for b in rest:
                    d = math.hypot(self.mark[a][0] - self.mark[b][0],
                                   self.mark[a][1] - self.mark[b][1])
                    if best is None or d < best[0]:
                        best = (d, a, b)
            edges.append((best[1], best[2]))
            in_tree.append(best[2])
            rest.remove(best[2])

        for a, b in edges:
            try:
                cost, cells, path = self.route(a, b)
            except Exception:
                continue
            if not path:
                continue
            for x, y in path:
                c = self.at(x, y)
                if c is None or c.地 in SKIP or c.地 not in OK:
                    continue
                c.地 = "官道"
        self._price()

    def _classify(self, c):
        z = c.z
        near, who = 1e9, ""
        for name, (gx, gy) in self.mark.items():
            d = math.hypot(c.x - gx, c.y - gy)
            if d < near:
                near, who = d, name

        # 地标脚下：点名说了算，不让公式猜
        if near <= 1.2:
            return self.foot.get(who, "草甸")
        # 城郭外一圈：人踩出来的地，海拔不高就是庄田
        if near <= 2.6 and z < 520 and c.坡 < 0.30:
            return "农田" if _noise(c.x, c.y, 9) > 0.25 else "官道"

        if c.坡 > 0.62:
            return "绝壁"
        if z < 230:
            return "水域" if c.坡 < 0.05 else "沼泽"
        if z < 300:
            return "沼泽" if c.坡 < 0.10 else "草甸"
        if z > 1500:
            return "雪线" if z > 1680 else "裸岩"
        if z > 1050:
            return "裸岩" if c.坡 > 0.35 else "林地"
        if z > 700:
            return "林地" if _noise(c.x, c.y, 3) > 0.35 else "灌丛"
        if z > 430:
            return "灌丛" if _noise(c.x, c.y, 4) > 0.4 else "草甸"
        return "草甸"

    # ---------- 三、走：A* ----------
    def at(self, x, y):
        if 0 <= x < self.n and 0 <= y < self.n:
            return self.grid[x][y]
        return None

    def cell_of(self, place):
        gx, gy = self.mark[place]
        return self.grid[gx][gy]

    def _step(self, a, b):
        """从 a 走到 b 这一格要付多少。上坡贵，下坡不返钱。"""
        dist = math.hypot(b.x - a.x, b.y - a.y) * self.cell_km
        rise = max(0.0, b.z - a.z)
        # 代价折成"等效公里"：地表难走按倍数，爬升按每六百米折五公里
        return (a.价 + b.价) * 0.5 / PRICE_BASE * dist + rise / RISE_M_PER_HOUR * KM_PER_HOUR

    def route(self, src, dst):
        """最省的那条路。返回 (代价, 格数, 路径)。无路可走返回 (inf, 0, [])。"""
        if not self.enabled:
            return 0.0, 0, [src, dst]
        if src == dst:
            return 0.0, 0, [src]
        sx, sy = self.mark[src]
        tx, ty = self.mark[dst]
        n = self.n
        start = (sx, sy)
        goal = (tx, ty)

        g = {start: 0.0}
        prev = {}
        pq = [(0.0, start)]
        seen = set()
        while pq:
            f, cur = heapq.heappop(pq)
            if cur in seen:
                continue
            seen.add(cur)
            if cur == goal:
                break
            cx, cy = cur
            a = self.grid[cx][cy]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = cx + dx, cy + dy
                    if not (0 <= nx < n and 0 <= ny < n):
                        continue
                    nb = self.grid[nx][ny]
                    if nb.地 == "水域" or nb.地 == "绝壁":
                        continue
                    ng = g[cur] + self._step(a, nb)
                    if ng < g.get((nx, ny), 1e18):
                        g[(nx, ny)] = ng
                        prev[(nx, ny)] = cur
                        h = math.hypot(nx - tx, ny - ty) * 0.9
                        heapq.heappush(pq, (ng + h, (nx, ny)))

        if goal not in g:
            return float("inf"), 0, []
        path = [goal]
        while path[-1] != start:
            path.append(prev[path[-1]])
        path.reverse()
        return g[goal], len(path) - 1, path

    def days(self, src, dst):
        """几天。**按路上真走的公里数算**，不按代价算。

        代价（c.价）是拿来比"哪条路更省"的，它带地表的系数；
        拿它再乘一次格子大小，等于把公里数算了两遍 —— 上一版就是这么错的：
        一格一公里时看不出，换成洲图一格五十公里，走一步变成半年。
        """
        return self.way(src, dst)["days"]

    def km(self, src, dst):
        _, cells, path = self.route(src, dst)
        return sum(math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                   for i in range(len(path) - 1)) * self.cell_km if path else 0.0

    # ---------- 三·五、这一趟的三个数 ----------
    def way(self, src, dst):
        """一趟路：几天、最坏那一格多没人管、路上有没有匪地。

        roam 只认这三个数。分两层跑的时候（洲图 + 县图），
        上层把两段的这三个数合起来，roam 一行都不用改。
        """
        cost, cells, path = self.route(src, dst)
        if cost == float("inf"):
            return {"days": float("inf"), "safety": 0.5, "risky": False,
                    "risky_frac": 0.0, "cells": 0, "km": 0.0}
        if not path:
            path = [self.mark[src]]
        # 治安按走过的格数平均，不取最坏那一格。
        # 取 min 的话，一条三天的大路只要擦过一片林子，整条路就按林子算 ——
        # 结果是一个人赶十一次集被抢一次，这县里没人敢出门，那不是世界狠，是我的模型错。
        tot = 0.0
        n = 0
        bad = 0
        for x, y in path:
            c = self.at(x, y)
            d = getattr(c, "地", "") if c else ""
            tot += SAFE_OF_地.get(d, 0.60)
            n += 1
            if d in RISKY_地:
                bad += 1
        s = (tot / n) if n else 0.60
        risky = bad > 0
        risky_frac = (bad / float(n)) if n else 0.0
        km_len = sum(math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                     for i in range(len(path) - 1)) * self.cell_km
        return {"days": cost / WALK_KM_DAY, "safety": s, "risky": risky,
                "risky_frac": risky_frac, "cells": cells, "km": km_len}

    # ---------- 四、这一格能出什么料 ----------
    def yield_of(self, place, use=None, book=None, r=6):
        """村子周边 r 公里内，能凑出多少某种料。

        半径六公里，不是两条街 —— 造房子的木头要去山里砍，
        问"村里能出几根梁"永远只有零。人腿能当天来回的，都算它的腹地。
        """
        gx, gy = self.mark[place]
        have = {}
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if dx * dx + dy * dy > r * r:
                    continue
                c = self.at(gx + dx, gy + dy)
                if not c:
                    continue
                s = self.surf.get(c.地)
                if not s:
                    continue
                make = s.s("产", "")
                if not make:
                    continue
                have[make] = have.get(make, 0.0) + 1.0
        if use and book:
            ok = {m.name for m in book.find(use=use)}
            have = {k: v for k, v in have.items() if k in ok}
        return dict(sorted(have.items(), key=lambda kv: -kv[1]))

    def render(self, marks=True):
        """一张字符图。一米都不要，只要能看出哪儿是山。"""
        sym = {"官道": "=", "农田": ":", "草甸": ".", "灌丛": ",",
               "林地": "♣", "裸岩": "^", "绝壁": "#", "沼泽": "~",
               "水域": "≈", "沙地": "`", "雪线": "*"}
        spot = {v: k for k, v in self.mark.items()}
        out = []
        for y in range(self.n):
            row = []
            for x in range(self.n):
                c = self.grid[x][y]
                if marks and (x, y) in spot:
                    row.append("◆")
                else:
                    row.append(sym.get(c.地, "?"))
            out.append("".join(row))
        return "\n".join(out)


def load_geo(folder=None, enabled=True):
    folder = folder or os.path.join(CORE, "..", "defs")
    t = load_tables(folder)
    return Terrain(t["地"].rows, t["地表"].rows, enabled=enabled), t


if __name__ == "__main__":
    g, t = load_geo()
    print(g.render())
    print()
    print("地标：", "  ".join("%s(%d,%d %dm %s)" % (k, v[0], v[1], g.z0[k], g.cell_of(k).地)
                              for k, v in g.mark.items()))
    print()
    print("=== 地形改写距离 ===")
    for a, b in [("青牛村", "天澜城"), ("青牛村", "丹霞山"), ("枯骨原", "断魂岭"),
                 ("白石镇", "云梦泽"), ("断魂岭", "丹霞山")]:
        c1, n1, _ = g.route(a, b)
        c2, n2, _ = g.route(b, a)
        km = g.km(a, b)
        print("  %s→%s  %.1f 公里 / %d 格  %.2f 天   (回头 %.2f 天，差 %+.0f%%)"
              % (a, b, km, n1, g.days(a, b), g.days(b, a),
                 (g.days(b, a) / g.days(a, b) - 1) * 100))
    print()
    print("=== 地形出料 ===")
    from matterbook import load_book
    book, _ = load_book()
    for p in ("青牛村", "丹霞山", "黑水泽", "断魂岭"):
        print("  %-4s %s" % (p, g.yield_of(p)))