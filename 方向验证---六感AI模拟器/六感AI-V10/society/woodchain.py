# -*- coding: utf-8 -*-
"""木作：从立木到成品，一条链跑到底。

    ┌ 立木（这一格长什么树）
    │   ↓ 采伐
    ├ 木材（分材种，各带物性）
    │   ↓ 按门槛去配
    ├ 用途（燃木/房材/船材/弓材/棺材/桩材/琴面……）
    │   ↓
    ├ 制品（椽、梁、船板、弓、棺、琴、炭……）
    │   ↓
    └ 复合（屋、船、车、家具套、弓队、乐队）

**用途是门槛，不是品类。** 这是整条链的轴。

"船材"不是"船用的木头"，是「耐腐 ≥0.55、密度 ≤0.62、韧 ≥0.35」。
写完这一行，谁能造船就是算出来的：松木进不来（耐腐 0.15），杉木进来了。
不需要我列名单，也不需要谁记得住。

反过来说，如果写成标签，就会出现"松木被标成船材"这种没人能发现的错——
因为它听起来像那么回事。门槛不会说谎，标签会。
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "geo"))

from tables import load_tables   # noqa: E402

# 一平方公里一年能出多少木料（单位 = 一百斤）。
# 林地最密，草甸只有四旁树，裸岩石缝里几棵。
PER_CELL = {"林地": 8000, "灌丛": 4000, "草甸": 800, "农田": 600,
            "裸岩": 300, "雪线": 500, "沼泽": 2000, "水域": 1500, "沙地": 100}

BURN_PER_HEAD = 24.0    # 一人一年烧掉多少单位（两千四百斤柴，一天六七斤）
R = 12                  # 樵采半径十二公里

# 为什么是十二公里，不是六公里？
# 因为柴和梁不是一回事。一担柴八十斤，挑着走十二里路还算划算；
# 一根梁两千斤，六公里外就运不动了。
# 所以这张图上的"腹地"其实有两个：**柴走十二公里，梁走六公里。**
# 这里先用大的那个算总量，账本里再分开说。

# 木作这条链只认木和竹。石头、金属也满足某些门槛（铁确实能造船），
# 但那是另一条链的事，不能混进来 —— 一混，账就乱了。
WOOD_ROOTS = ("木", "竹")

# 竹能过这些门槛，但它不该过。
# 竹是"条"，不是"材"：一根毛竹抗压 0.55，比杉木还硬，
# 于是门槛放它进来当梁 —— 可谁见过拿毛竹当房梁的？竹楼用的是整根立柱，
# 不是锯成方料的梁。门槛算得出材性，算不出"这东西怎么用"。
# 所以这一条是硬规矩：结构性的用途，不用竹。
# 竹该去的方向是工材、箭杆、乐器、家具、竹筏。
NO_BAMBOO = {"房材", "棺材", "车材", "桩材"}

# 用途的价值顺序：越靠前越舍得用好料。
# 一种料先看它够不够格做最值钱的东西，不够再往下退，退到底就是烧了。
USE_ORDER = ["弓材", "乐器", "琴面", "雕材", "棺材", "船材", "车材",
             "箭材", "杆材", "桩材", "家具", "窗材", "房材", "工材",
             "香材", "炭材", "杂材", "燃木"]


# 每种用途一年要多少（单位/人/年）。
# 没有这一列，所有木料都会往"最值钱的用途"上冲，
# 一个两千人的村子能算出十二万单位的弓材 —— 荒唐。
# **没有需求，就没有经济。** 这一列才是需求的锚。
DEMAND = {
    "棺材": 0.0625,    # 年死 2.5%，一口棺 2.5 单位
    "房材": 0.060,     # 五口一户，二十年翻修一次，一间屋六单位
    "家具": 0.020,
    "炭材": 0.010,
    "箭材": 0.010,
    "船材": 0.005,
    "工材": 0.004,
    "窗材": 0.004,
    "车材": 0.003,
    "弓材": 0.002,
    "桩材": 0.002,
    "香材": 0.002,
    "乐器": 0.0005,
    "琴面": 0.0003,
    "雕材": 0.0002,
}


def parse_limit(s):
    """把「抗压0.20、纹0.30、下密0.62」拆成 {属性:(下限, 上限)}。"""
    out = {}
    for part in s.replace("，", "、").split("、"):
        part = part.strip()
        if not part:
            continue
        cap = part.startswith("下")
        if cap:
            part = part[1:]
        i = 0
        while i < len(part) and not (part[i].isdigit() or part[i] == "."):
            i += 1
        if i == 0 or i >= len(part):
            continue
        k, v = part[:i], float(part[i:])
        lo, hi = out.get(k, (None, None))
        out[k] = (lo, v) if cap else (v, hi)
    return out


class Wood:
    def __init__(self, folder=None):
        folder = folder or os.path.join(ROOT, "defs")
        t = load_tables(folder)
        self.t = t
        self.uses = {r.name: r for r in t["用途"].rows}
        self.limits = {r.name: parse_limit(r.s("限")) for r in t["用途"].rows}
        self.make = {r.name: r for r in t["制品"].rows}
        self.trees = t["树种"].rows
        self.by_ground = {}
        for r in self.trees:
            g = r.s("键").split("·")[0]
            self.by_ground.setdefault(g, []).append(r)
        for g in self.by_ground:
            self.by_ground[g].sort(key=lambda r: -r.f("丰度"))

    # ---------- 一格长什么树 ----------
    def tree_at(self, ground, x, y):
        pool = self.by_ground.get(ground)
        if not pool:
            return None
        h = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
        h = (h - math.floor(h)) * 100.0
        acc = 0.0
        for r in pool:
            acc += r.f("丰度")
            if h < acc:
                return r
        return pool[-1]

    # ---------- 这地能出多少木 ----------
    def supply(self, place, geo):
        gx, gy = geo.mark[place]
        out = {}
        for dx in range(-R, R + 1):
            for dy in range(-R, R + 1):
                if dx * dx + dy * dy > R * R:
                    continue
                c = geo.at(gx + dx, gy + dy)
                if not c:
                    continue
                tr = self.tree_at(c.地, gx + dx, gy + dy)
                if not tr:
                    continue
                per = PER_CELL.get(c.地, 0)
                out[tr.s("树")] = out.get(tr.s("树"), 0) + per
        return out

    # ---------- 门槛：这料能干什么 ----------
    def is_wood(self, book, name):
        """是不是木/竹。石和铁也满足某些门槛，但不归这条链管。"""
        m = book.get(name)
        return bool(m.path) and m.path[0] in WOOD_ROOTS

    def can(self, book, tree, use):
        lim = self.limits.get(use)
        if lim is None:
            return False
        if tree not in book.resolved or not self.is_wood(book, tree):
            return False
        if use in NO_BAMBOO:
            p = book.get(tree).path
            if p and p[0] == "竹":
                return False
        m = book.get(tree)
        return all(book._ok(m.props.get(k, 0), lo, hi) for k, (lo, hi) in lim.items())

    def best_use(self, book, tree):
        for u in USE_ORDER:
            if self.can(book, tree, u):
                return u
        return None

    # ---------- 分料 ----------
    def allocate(self, book, pool, pop):
        """这堆木料怎么分：先满足最值钱的用途（有上限），剩下的进灶。

        两步，顺序不能反：
          先按需求上限分给"能做成东西的用途"，便宜的料先用；
          全部需求满足之后，剩下的才进灶。
        灶不够烧的时候，才轮到烧成材 —— 那是这一步最疼的地方。
        """
        pool = dict(pool)
        by_use = {}
        for use in USE_ORDER:
            if use in ("燃木", "杂材"):
                continue
            cap = pop * DEMAND.get(use, 0.0)
            if cap <= 0:
                continue
            cands = [t for t in pool if pool[t] > 0 and self.can(book, t, use)]
            # 便宜的先用：能用榆木就不动楠木
            cands.sort(key=lambda t: book.get(t).props.get("斤价", 9))
            for t in cands:
                if cap <= 0:
                    break
                take = min(cap, pool[t])
                pool[t] -= take
                cap -= take
                by_use.setdefault(use, {})[t] = by_use.get(use, {}).get(t, 0.0) + take
            if cap > 0:
                by_use.setdefault(use, {})["(缺)"] = cap

        need_burn = pop * BURN_PER_HEAD
        left = {t: q for t, q in pool.items() if q > 0}
        avail = sum(left.values())
        burned = min(need_burn, avail)
        gap = max(0.0, need_burn - avail)
        # 柴还不够，就把已经分出去的成材也拿来烧
        if gap > 0:
            for use in reversed(USE_ORDER):
                if gap <= 0 or use not in by_use:
                    continue
                for t in list(by_use[use]):
                    if t == "(缺)":
                        continue
                    take = min(gap, by_use[use][t])
                    by_use[use][t] -= take
                    burned += take
                    gap -= take
                    if by_use[use][t] <= 1e-6:
                        del by_use[use][t]
                if not [k for k in by_use[use] if k != "(缺)"]:
                    by_use.pop(use, None)
        by_use["燃木"] = {"(剩料)": round(burned, 1)}
        return by_use, gap, need_burn

    # ---------- 能做到几件 ----------
    def products(self, book, by_use):
        out = []
        for r in self.t["制品"].rows:
            u = r.s("用途")
            if u not in by_use:
                continue
            qty = sum(by_use[u].values())
            if qty <= 0:
                continue
            need = r.f("耗")
            n = int(qty / need) if need > 0 else int(qty)
            if n > 0:
                pick = max(by_use[u], key=lambda k: by_use[u][k])
                out.append({"品": r.name, "用": u, "料": pick, "件": n,
                            "值": round(n * r.f("值"), 1)})
        return sorted(out, key=lambda d: -d["值"])

    # ---------- 三级 ----------
    def compound(self, book, products):
        have = {p["品"]: p["件"] for p in products}
        out = []
        for r in self.t["复合"].rows:
            spec = r.s("需")
            n = None
            for part in spec.split("+"):
                part = part.strip()
                if "×" not in part:
                    continue
                name, k = part.split("×")
                name, k = name.strip(), float(k.strip())
                cap = int(have.get(name, 0) / k)
                n = cap if n is None else min(n, cap)
            if n and n > 0:
                out.append({"物": r.name, "件": n, "值": round(n * r.f("值"), 1),
                            "需": spec})
        return out


if __name__ == "__main__":
    from matterbook import load_book
    from terrain import load_geo

    book, _ = load_book(os.path.join(ROOT, "defs"))
    geo, _ = load_geo(os.path.join(ROOT, "defs"))
    wd = Wood()

    print("=== 一、用途是门槛，不是品类 ===")
    for u in ("船材", "棺材", "弓材", "琴面", "桩材"):
        hit = [m.name for m in book.resolved.values() if wd.can(book, m.name, u)]
        print("  %-4s %s" % (u, "、".join(hit)))
    print()
    print("  松木：能当房材？%s｜能当船材？%s｜能当桩材？%s"
          % (wd.can(book, "松木", "房材"), wd.can(book, "松木", "船材"),
             wd.can(book, "松木", "桩材")))
    print("  桑木：能当弓材？%s｜能当棺材？%s"
          % (wd.can(book, "桑木", "弓材"), wd.can(book, "桑木", "棺材")))

    print()
    print("=== 二、四个地方的木头，最后去了哪儿 ===")
    POP = {"青牛村": 24000, "枯骨原": 2000, "丹霞山": 6000, "断魂岭": 1500}
    for place, pop in POP.items():
        pool = wd.supply(place, geo)
        total = sum(pool.values())
        by_use, gap, need = wd.allocate(book, pool, pop)
        made = sum(q for u, v in by_use.items() if u != "燃木" for q in v.values())
        burn = by_use.get("燃木", {}).get("(剩料)", 0)
        print("  %s（%d 人）供 %.0f / 需 %.0f" % (place, pop, total, need))
        print("    烧掉 %.0f（%.1f%%）｜做成东西 %.0f（%.1f%%）｜缺柴 %.0f"
              % (burn, 100 * burn / max(total, 1), made, 100 * made / max(total, 1), gap))
        top = sorted(((u, sum(v.values())) for u, v in by_use.items() if u != "燃木"),
                     key=lambda kv: -kv[1])[:6]
        print("    最有样子的六样：" + "、".join("%s %.0f" % kv for kv in top))
        print()
