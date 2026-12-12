# -*- coding: utf-8 -*-
"""漫游 · 格子就是界面

用户三句话定了这一层：
    「不能你想进就进」
    「也不是你想到就到」
    「被截杀、到门口不让进、不请自进了被机关弄死，都是合理的」

所以这里没有「进入场景」这个函数。只有四个判定：

    march()     走。A* 算天数，超过一拍就在路上，路上每拍掷一次截杀
    admit()     到门口。查身份、查夜、查械、查名望。拒了就真进不去
    trespass()  不请自入。先踩机关，再撞守卫
    advance()   在路上过一拍。扣天数、掷截杀、到了再走 admit

每个判定返回一个 Decision，带四样东西：结果、概率、依据、细节。
**依据必须指到 58_门禁 的某一行** —— 没有依据的判定不许写进来。

所有掷骰都是 确定性哈希（种子+拍+人+事），不用 random。
同一份存档重跑，谁在哪天被谁堵在门口，一模一样。
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEO = os.path.join(os.path.dirname(HERE), "geo")
for _p in (HERE, GEO):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ent import h   # noqa: E402
from terrain import SAFE_OF_地, RISKY_地   # noqa: E402

RISKY = RISKY_地


class Decision(object):
    __slots__ = ("结果", "概率", "依据", "细节", "chg")

    def __init__(self, 结果, 概率, 依据, 细节="", chg=None):
        self.结果 = 结果
        self.概率 = round(概率, 3)
        self.依据 = 依据
        self.细节 = 细节
        self.chg = chg or []

    def line(self):
        return "%s（p=%.2f ｜ %s）%s" % (self.结果, self.概率, self.依据,
                                       ("：" + self.细节) if self.细节 else "")

    def __repr__(self):
        return "<%s>" % self.line()


def gate_of(ld):
    return {r.s("项"): r.f("值") for r in ld.t["门禁"].rows}


def place_type(ld, name):
    for r in ld.t["聚落"].rows:
        if r.s("名") == name:
            return r.s("性质")
    return "村"


def admit(ld, ent, place, seed, tick, hour="昼", armed=False, gate=None):
    """到门口。不请自入不走这里，走 trespass。"""
    gate = gate or gate_of(ld)
    ptype = place_type(ld, place)
    p = gate.get("%s·查验" % ptype, 0.05)
    why = ["%s·查验 %.2f" % (ptype, p)]
    if hour == "夜":
        p += gate["夜·加成"]
        why.append("夜 +%.2f" % gate["夜·加成"])
    if armed:
        p += gate["械·加成"]
        why.append("带械 +%.2f" % gate["械·加成"])
    if ent.名望 >= 0.6:
        p -= gate["名·减免"]
        why.append("名望 %.2f −%.2f" % (ent.名望, gate["名·减免"]))
    p = max(0.0, min(0.95, p))

    r = h(seed, tick, ent.id, "admit", place)
    if r < p:
        detail = "守门的问了三句，没问出你是谁。" + ("刀被收了。" if armed else "")
        return Decision("拒入", p, "58_门禁/%s·查验" % ptype, "；".join(why) + "。" + detail)
    return Decision("放行", p, "58_门禁/%s·查验" % ptype, "；".join(why))


def trespass(ld, ent, place, seed, tick, gate=None):
    """不请自入：先机关，再守卫。"""
    gate = gate or gate_of(ld)
    r1 = h(seed, tick, ent.id, "机关", place)
    if r1 < gate["机关·死"]:
        ent.状态 = "死"
        return Decision("死于机关", gate["机关·死"], "58_门禁/机关·死",
                        "翻墙落脚的地方，埋着东西")
    if r1 < gate["机关·死"] + gate["机关·伤"]:
        a = ent.伤
        ent.伤 = min(1.0, ent.伤 + 0.45)
        return Decision("被机关所伤", gate["机关·伤"], "58_门禁/机关·伤",
                        "夹子咬住小腿，爬出来的", [("伤", a, ent.伤)])

    guard = gate["强闯·守卫"]
    p_win = max(0.05, min(0.9, 0.5 + (ent.力 - guard) * 1.4))
    r2 = h(seed, tick, ent.id, "守卫", place)
    if r2 < p_win:
        return Decision("闯入", p_win, "58_门禁/强闯·守卫",
                        "力 %.2f 对守卫 %.2f" % (ent.力, guard))
    if r2 < p_win + gate["强闯·被擒"]:
        ent.在途 = None
        ent.状态 = "在"
        a = ent.债
        ent.债 += 200.0
        return Decision("被擒", p_win, "58_门禁/强闯·被擒", "押了三天，罚了二百",
                        [("债", a, ent.债)])
    a = ent.伤
    ent.伤 = min(1.0, ent.伤 + 0.5)
    return Decision("被打伤", p_win, "58_门禁/强闯·守卫", "力 %.2f 不够" % ent.力,
                    [("伤", a, ent.伤)])


# 治安表搬去 geo/terrain.py 了：它是**地表**的属性，不是某一次判定的参数。
# 洲图上的裸岩和县图上的裸岩，得是同一个价 —— 所以只能有一份。表在 terrain.SAFE_OF_地。


def way_of(geo, src, dst):
    """一趟路的三个数。geo 是两层合成的，就让它自己合；是单张县图，就在这儿算。"""
    if hasattr(geo, "way"):
        return geo.way(src, dst)
    cost, cells, path = geo.route(src, dst)
    return {"days": geo.days(src, dst), "safety": safety_of(geo, path),
            "risky": _worst(geo, path) > 0}


def safety_of(geo, path):
    """这一趟路上，最没人管的那一格有多安全（0~1）。"""
    if not path:
        return 0.70
    s = 1.0
    for x, y in path:
        c = geo.at(x, y)
        v = SAFE_OF_地.get(getattr(c, "地", ""), 0.60) if c else 0.60
        s = min(s, v)
    return s


def _worst(geo, path):
    """路上最坏的一格。没有路就按平地算。"""
    bad = 0.0
    for x, y in path:
        c = geo.at(x, y)
        if c and c.地 in RISKY:
            bad = 1.0
    return bad


def road_p(geo, ent, src, dst, gate):
    """这一段路的遇匪概率。算清楚加了几项，才好写在流水里。"""
    w = way_of(geo, src, dst)
    p = gate["截杀·基准"]
    why = ["基准 %.2f" % gate["截杀·基准"]]
    if ent.钱 > 400 or ent.柴 > 300:
        p += gate["截杀·携财"]
        why.append("携财 +%.2f" % gate["截杀·携财"])
    if not getattr(ent, "结伴", False):
        p += gate["截杀·独行"]
        why.append("独行 +%.2f" % gate["截杀·独行"])
    else:
        why.append("结伴 −0")
    # 治安：这一趟走的是官道还是荒滩，价不一样
    sfa = w["safety"]
    p *= max(0.4, min(1.6, 1.55 - sfa))
    why.append("治安 %.2f" % sfa)
    # 路越长，撞上的机会越多：按天数折算，不是走一趟就算一次
    days = max(1.0, float(w["days"]))
    p *= max(0.5, min(3.0, days / 2.0))
    # 匪地：按"这条路上有多少里是匪地"加，不按"过没过"加。
    # 一条三天的路擦边一片林子，跟整段穿过断魂岭，不是一回事
    rf = max(0.0, min(1.0, float(w.get("risky_frac", 0.0))))
    if rf > 0:
        add = gate["截杀·匪地"] * min(1.0, rf * 3.0)
        p += add
        why.append("匪地 %.0f%% +%.3f" % (rf * 100, add))
    return p, "；".join(why)


def onshort(ld, ent, src, dst, geo, seed, tick, gate=None):
    """当天来回的路，也会遇上人。不掷这一下，世界上就没有匪。"""
    gate = gate or gate_of(ld)
    p, why = road_p(geo, ent, src, dst, gate)
    r = h(seed, tick, ent.id, "截杀", 0)
    if r < p:
        return _fight(ld, ent, gate, seed, tick, why, p)
    return None


def march(ent, dst, geo, seed, tick, ld=None, gate=None):
    """出发。返回 Decision；天数超过一拍就进「在路上」。"""
    src = ent.场景
    days = geo.days(src, dst)
    if days == float("inf"):
        return Decision("无路可走", 0.0, "geo/terrain.route", "%s 到 %s" % (src, dst))
    if days <= 0:
        return Decision("本就在此", 0.0, "geo/terrain.route", dst)

    ent.在途 = {"目标": dst, "剩余": round(days, 2), "起点": src, "段": 0}
    if days <= 15:
        ent.场景 = dst
        ent.在途 = None
        return Decision("走到", 1.0, "geo/terrain.days",
                        "%s→%s %.1f 天" % (src, dst, days))
    ent.状态 = "路上"
    return Decision("上路", 1.0, "geo/terrain.days",
                    "%s→%s %.1f 天，一拍走不完" % (src, dst, days))


def advance(ld, ent, geo, seed, tick, gate=None):
    """在路上过一拍：扣天数、掷截杀、到了再 admit。"""
    gate = gate or gate_of(ld)
    if not ent.在途:
        return []
    out = []
    it = ent.在途
    it["剩余"] = round(it["剩余"] - 15.0, 2)
    it["段"] += 1

    # ── 截杀 ─────────────────────────────────────────────
    p, why = road_p(geo, ent, it["起点"], it["目标"], gate)
    r = h(seed, tick, ent.id, "截杀", it["段"])
    if r < p:
        out.append(_fight(ld, ent, gate, seed, tick, "；".join(why), p))

    if ent.状态 == "死":
        ent.在途 = None
        return out

    # ── 到达 ─────────────────────────────────────────────
    if it["剩余"] <= 0:
        dst = it["目标"]
        d = admit(ld, ent, dst, seed, tick, hour="昼", gate=gate)
        ent.在途 = None
        ent.状态 = "在"
        if d.结果 == "放行":
            ent.场景 = dst
        else:
            ent.场景 = dst          # 人在门口，进不去，也算到了这一格
        out.append(d)
    return out


def _fight(ld, ent, gate, seed, tick, why, p):
    """路上遇匪。赢了也要掉一层皮。"""
    foe = 0.45 + 0.2 * h(seed, tick, ent.id, "匪")
    p_win = max(0.1, min(0.95, 0.5 + (ent.力 - foe) * 1.2))
    r = h(seed, tick, ent.id, "斗")
    if r < p_win:
        if r < p_win * gate["截杀·失财"]:
            c0, b0 = ent.钱, ent.柴
            loss = ent.钱 * 0.4
            ent.钱 -= loss
            ent.柴 *= 0.6
            return Decision("打赢，丢了财", p, "58_门禁/截杀·失财",
                            "匪退了，包袱没抢回来 %s ｜ %.0f 元" % (why, loss),
                            [("钱", c0, ent.钱), ("柴", b0, ent.柴)])
        a = ent.伤
        ent.伤 = min(1.0, ent.伤 + 0.15)
        return Decision("打赢，带伤", p, "58_门禁/截杀·基准", why, [("伤", a, ent.伤)])
    if r < p_win + (1 - p_win) * gate["截杀·死"]:
        ent.状态 = "死"
        return Decision("死在路上", p, "58_门禁/截杀·死", why)
    a, c0 = ent.伤, ent.钱
    ent.伤 = min(1.0, ent.伤 + 0.45)
    ent.钱 *= 0.3
    return Decision("打输，重伤", p, "58_门禁/截杀·重伤", why,
                    [("伤", a, ent.伤), ("钱", c0, ent.钱)])


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(HERE, "..", "geo"))
    from template import Loader
    from tables import load_tables
    from terrain import load_geo
    from ent import spawn_all

    root = os.path.join(HERE, "..")
    ld = Loader(os.path.join(root, "defs"))
    ld.t.update(load_tables(os.path.join(root, "data")))
    geo, _ = load_geo(os.path.join(root, "defs"))
    g = gate_of(ld)
    print("门禁表 %d 行" % len(g))
    for place in ("天澜城", "白石镇", "青牛村", "断魂岭"):
        e = spawn_all(ld, geo, 7)[0]
        print("  %-4s %s" % (place, admit(ld, e, place, 7, 1, gate=g).line()))
    e = spawn_all(ld, geo, 7)[0]
    print("  强闯天澜城：" + trespass(ld, e, "天澜城", 7, 1, gate=g).line())
    e = spawn_all(ld, geo, 7)[0]
    print("  青牛村→断魂岭：" + march(e, "断魂岭", geo, 7, 1).line())