# -*- coding: utf-8 -*-
"""屋：料从地里来，命在冬天里。

这里把三张表焊在一起，是整个 V8 唯一真正"接上了"的地方：

    地形  →  这一带出什么料（松木 109、砂岩 4）
    材质  →  这料有多硬、多吸水、烧不烧得着
    屋    →  什么料搭什么房
    冬天  →  什么房死多少人

一个必须说清的选择：**"梁"不是品类，是性能要求。**

材质表里我给硬木打了"梁"这个用途标签。但青牛村的松木没有这个标签
——它就不能当梁了吗？不是。松木不能当梁，是因为它抗压 0.20，撑不住。
标签是人分堆用的，**引擎该问的是数**。

所以这一层的选料逻辑全部按物性提问，不看标签：

    梁：抗压 ≥ 0.45        撑得住顶
    墙：抗压 ≥ 0.30 且 吸水 ≤ 0.55      挡得住风，也挡得住雨
    顶：吸水 ≤ 0.35        不漏

凑不齐就降级。降到底就是"没料"，那人只能露天。
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CORE = os.path.join(os.path.dirname(HERE), "core")
sys.path.insert(0, CORE)

# 一栋房子要的三样，以及各自的及格线
NEEDS = {
    "梁": dict(抗压=(0.45, None)),
    "墙": dict(抗压=(0.30, None), 吸水=(None, 0.55)),
    "顶": dict(吸水=(None, 0.35)),
}

# 凑不出及格料时，退而求其次的档位（分数打折）
FALLBACK = {"梁": 0.45, "墙": 0.35, "顶": 0.30}


class House:
    def __init__(self, place, 梁=None, 墙=None, 顶=None):
        self.place = place
        self.料 = {"梁": 梁, "墙": 墙, "顶": 顶}

    def _p(self, part, k, d=0.0):
        m = self.料.get(part)
        return m.props.get(k, d) if m else 0.0

    # ---------- 三个分 ----------
    def strength(self):
        """撑不撑得住。看梁的抗压，没梁就按烂算。"""
        m = self.料["梁"]
        return m.props["抗压"] if m else 0.08

    def warm(self):
        """保不保暖。墙厚、墙不吸水、顶不漏，三样都要。"""
        return 0.45 * self._p("墙", "密度") \
             + 0.30 * (1 - self._p("墙", "吸水")) \
             + 0.25 * (1 - self._p("顶", "吸水"))

    def burns(self):
        """烧不烧得着。全屋取最容易着的那一样 —— 一间屋子从最弱处烧起来。"""
        vals = [self._p(p, "可燃") for p in ("梁", "墙", "顶") if self.料.get(p)]
        return max(vals) if vals else 1.0

    def label(self):
        """叫它什么，看梁。梁是这个家里最贵的一根木头。"""
        if not any(self.料.values()):
            return "露天"
        beam = self.料.get("梁")
        if not beam:
            return "窝棚（无梁）"
        c = beam.props["抗压"]
        kind = ("石砌" if c >= 0.70 else
                "砖石" if c >= 0.45 else
                "木骨" if c >= 0.25 else
                "草棚" if c >= 0.10 else "窝棚")
        parts = "、".join(m.name for m in self.料.values() if m)
        return "%s（%s）" % (kind, parts)

    def state(self):
        return {"地": self.place, "式": self.label(),
                "结实": round(self.strength(), 3),
                "保暖": round(self.warm(), 3),
                "易燃": round(self.burns(), 3)}


def build(place, geo, book, stock=None):
    """用这一带能弄到的料，搭一栋。

    stock 不给就现算：六公里内的地表出产。
    """
    stock = stock if stock is not None else geo.yield_of(place)
    have = {k: v for k, v in stock.items() if v > 0 and k in book.raw}

    out = {}
    for part, need in NEEDS.items():
        cand = [n for n in have if n in book.resolved]
        cand = [book.get(n) for n in cand]
        ok = [m for m in cand
              if all(book._ok(m.props.get(k, 0), lo, hi)
                     for k, (lo, hi) in need.items())]
        if ok:
            # 够格的里面挑最好的：梁看抗压，顶看防水，墙看密度
            by = {"梁": "抗压", "墙": "密度", "顶": "吸水"}[part]
            pick = max(ok, key=lambda m: m.props.get(by, 0)) if part != "顶" \
                else min(ok, key=lambda m: m.props.get(by, 0))
            out[part] = pick
        else:
            # 降级：挑这一带最像样的那个，心里知道不够格
            if cand:
                out[part] = max(cand, key=lambda m: m.props.get("抗压", 0))
            else:
                out[part] = None
    return House(place, out["梁"], out["墙"], out["顶"])


# ---------- 料够几户 ----------
PER_CELL = 40.0          # 一公里格一年能出的料（单位）
PER_HOUSE = 1.0          # 一栋屋子要几单位料
PER_PEOPLE = 6           # 一栋住几人


def stock_units(place, geo):
    """这一带能出多少料（不是几格，是几单位）。"""
    return {k: v * PER_CELL for k, v in geo.yield_of(place).items()}


def housing(place, geo, book, pop):
    """分房。

    先盖得起的先盖，好料用完就降档，降到底就是露天。
    **阶层不是我写的，是稀缺自己分出来的**：砂岩就五格，谁都想要石屋，
    可只够十之一二，剩下的只能住草棚，再剩下的没地方住。

    这一步也是"物资"第一次真正咬住人：不是账面数字，是这个冬天谁躺在露天。
    """
    stock = stock_units(place, geo)
    # 按当梁的本事排料：花岗岩 > 砂岩 > 松木 > 茅草
    ranked = sorted([(n, u) for n, u in stock.items() if n in book.raw and u > 0],
                    key=lambda kv: -book.get(kv[0]).props.get("抗压", 0))

    left = pop
    tiers = []
    for name, units in ranked:
        if left <= 0:
            break
        m = book.get(name)
        can = int(units // PER_HOUSE)          # 这点料够几栋
        need = int(math.ceil(left / float(PER_PEOPLE)))
        take = min(can, need)
        if take <= 0:
            continue
        # 这一档的屋子：梁墙顶都用同一种料（穷人家就是这样）
        h = House(place, m, m, m)
        got = min(left, take * PER_PEOPLE)
        tiers.append({"式": h.label(), "人": got, "栋": take,
                      "料": name, "结实": round(h.strength(), 2),
                      "保暖": round(h.warm(), 2), "易燃": round(h.burns(), 2)})
        left -= got
    if left > 0:
        tiers.append({"式": "露天", "人": max(0, left), "栋": 0,
                      "料": "", "结实": 0.0, "保暖": 0.0, "易燃": 0.0})
    return tiers


def coverage(tiers, pop):
    housed = sum(t["人"] for t in tiers if t["式"] != "露天")
    return min(1.0, housed / float(pop))


# ---------- 冬天 ----------
WINTER = (12, 1, 2)      # 腊月、正月、二月
BASE_DEATH = 0.030       # 露天过冬，一千人死三十个
FLOOR_DEATH = 0.0015     # 好房子也冻得死人，只是少


def winter_death(house, pop, month, cold=1.0):
    """这个月冻死几个。

    cold 是当年的冷：平年 1.0，大雪年 1.3。房子越暖，冷得越狠也越扛得住
    —— 所以气候变坏，先死的永远是没房的人。
    """
    if month not in WINTER:
        return 0.0
    w = max(0.0, min(1.0, house.warm()))
    rate = max(FLOOR_DEATH, BASE_DEATH - w * 0.028 * cold)
    return int(pop * rate)


def winter_loss(tiers, month, cold=1.0):
    """全村这个月冻死多少 —— 按每档的人数和保暖分加权。

    冷是乘在**基础死亡率**上的，不是减在保暖上。
    写错过一次：`BASE - w*cold`，结果大雪年死得比平年还少 ——
    冷得越狠人越扛冻，荒唐。正确的式子只有一个方向能用：
    天更冷 → 死更多；屋更暖 → 死更少。
    """
    if month not in WINTER:
        return 0
    total = 0.0
    for t in tiers:
        w = max(0.0, min(1.0, t["保暖"]))
        if t["式"] == "露天":
            rate = BASE_DEATH * cold
        else:
            rate = max(FLOOR_DEATH, BASE_DEATH * cold - w * 0.028)
        total += t["人"] * rate
    return int(total)


def fire_loss(house, pop, month, dry=1.0):
    """冬春干，火一起来就是一片。草棚连片，石头房子烧到一家为止。"""
    if month not in (11, 12, 1, 2, 3):
        return 0.0
    b = house.burns()
    if b < 0.5:
        return 0.0
    # 连片：易燃度越高，烧的户数越多（1 户 ~ 人口的 1/60）
    spread = 1.0 + b * 3.0
    return int(pop / 60.0 * spread * 0.02 * dry)


if __name__ == "__main__":
    from terrain import load_geo
    from matterbook import load_book

    geo, _ = load_geo()
    book, _ = load_book()

    POP = {"青牛村": 24000, "白石镇": 31000, "天澜城": 45000,
           "丹霞山": 6000, "断魂岭": 1500, "枯骨原": 2000,
           "黑水泽": 3000, "云梦泽": 4000, "落雁坡": 9000}

    print("=== 分房：好料稀缺，阶层是稀缺分出来的 ===")
    print("  %-6s %7s %6s  %s" % ("地", "人口", "住上屋", "各档"))
    for p, pop in POP.items():
        tiers = housing(p, geo, book, pop)
        cov = coverage(tiers, pop)
        desc = " ｜ ".join("%s %d人" % (t["式"], t["人"]) for t in tiers)
        print("  %-6s %7d %5.0f%%  %s" % (p, pop, cov * 100, desc))

    print()
    print("=== 正月，同样的冷，死的人不一样 ===")
    print("  %-6s %7s %8s %8s" % ("地", "人口", "冻死", "占人口"))
    for p, pop in POP.items():
        tiers = housing(p, geo, book, pop)
        d = winter_loss(tiers, 1, cold=1.0)
        print("  %-6s %7d %8d %7.2f%%" % (p, pop, d, d * 100.0 / pop))

    print()
    print("=== 冷一年：平年 1.0 对大雪年 1.3，多死的是谁 ===")
    for p, pop in POP.items():
        tiers = housing(p, geo, book, pop)
        a = winter_loss(tiers, 1, cold=1.0) * 3
        b = winter_loss(tiers, 1, cold=1.3) * 3
        openp = sum(t["人"] for t in tiers if t["式"] == "露天")
        print("  %-6s 平年 %5d ｜ 大雪年 %5d （+%d）｜ 露天 %d 人"
              % (p, a, b, b - a, openp))