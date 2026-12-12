# -*- coding: utf-8 -*-
"""两层合成一张路网：县图（一格一公里）+ 洲图（一格五十公里）

为什么要合成而不是"把县图放大"：
  一格改十公里试过一次 —— 天澜城到丹霞山走不完一拍，人在路上饿死五十多个。
  尺度是假的，因为地形的分带（绝壁 0.62 的坡、雪线 1680 米）是按公里写死的。

所以分层，不是放大：
    县里的事，走县图（精确到公里，A* 挑最省的一条）
    出县的事，走洲图（五十公里一格，只认大路和山口）
    跨层时，从县里的门（天澜城）出去，回来也从那儿进

对外只暴露 roam 需要的三个数：几天、治安、有没有匪地。
roam 一行都不用改。

    py -3.15 geo/tiered.py
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(os.path.dirname(HERE), "core")
for p in (HERE, CORE):
    if p not in sys.path:
        sys.path.insert(0, p)

from continent import load_continent      # noqa: E402

INF = float("inf")

# 洲图上的「性质」翻成六感认的地方种类
KIND_OF_FAR = {
    "城": "市", "驿": "市", "渡": "市",
    "宗": "山", "峡": "山", "野": "山",
    "关": "门口",
}
KIND_OF_LOCAL = {"城": "市", "镇": "市", "寨": "山", "村": "家"}


class Tiered:
    def __init__(self, local, cont, nature=None, pops=None, hub="天澜城"):
        self.local = local
        self.cont = cont
        self.hub = hub
        self.nature = nature or {}          # 洲图上的性质：城/驿/渡/宗/峡/野/关
        self.pops = pops or {}              # 县图上的性质：城/镇/寨/村
        self.n = local.n
        self.cell_km = local.cell_km
        self.surf = local.surf
        self.mark = dict(local.mark)
        self.mark.update(cont.mark)
        self.far = sorted(set(self.cont.mark) - set(self.local.mark))
        self._cache = {}

    # ---------- 在哪一层 ----------
    def is_local(self, place):
        return place in self.local.mark

    def kind_of(self, place):
        """这地方摆着什么。县里按聚落性质，县外按洲图性质。"""
        if place in self.pops:
            return KIND_OF_LOCAL.get(self.pops[place], "家")
        if place in self.nature:
            return KIND_OF_FAR.get(self.nature[place], "家")
        return "家"

    # ---------- 一趟路 ----------
    def way(self, a, b):
        if a == b:
            return {"days": 0.0, "safety": 0.90, "risky": False,
                    "risky_frac": 0.0, "cells": 0, "km": 0.0}
        la, lb = self.is_local(a), self.is_local(b)
        if la and lb:
            return self.local.way(a, b)
        if not la and not lb:
            return self.cont.way(a, b)

        out = {"days": 0.0, "safety": 0.0, "risky": False, "risky_frac": 0.0,
               "cells": 0, "km": 0.0, "_w": 0.0}
        legs = []
        legs.append((self.local, a, self.hub) if la else (self.cont, a, self.hub))
        legs.append((self.local, self.hub, b) if lb else (self.cont, self.hub, b))
        for g, s, d in legs:
            if s == d or s not in g.mark or d not in g.mark:
                continue
            w = g.way(s, d)
            if w["days"] == INF:
                return {"days": INF, "safety": 0.5, "risky": True,
                        "risky_frac": 1.0, "cells": 0, "km": INF}
            out["days"] += w["days"]
            out["km"] += w["km"]
            out["cells"] += w["cells"]
            # 两段按天数加权：走了五十天，治安该由这五十天里的大部分路说了算
            wgt = max(0.01, w["days"])
            out["safety"] += w["safety"] * wgt
            out["_w"] += wgt
            out["risky_frac"] += w.get("risky_frac", 0.0) * wgt
            out["risky"] = out["risky"] or w["risky"]
        if out["_w"]:
            out["safety"] /= out["_w"]
            out["risky_frac"] /= out["_w"]
        out.pop("_w", None)
        return out

    def days(self, a, b):
        key = (a, b)
        v = self._cache.get(key)
        if v is None:
            v = self.way(a, b)["days"]
            self._cache[key] = v
        return v

    def km(self, a, b):
        return self.way(a, b)["km"]

    def at(self, x, y):
        return self.local.at(x, y)

    def yield_of(self, place, *a, **kw):
        if self.is_local(place):
            return self.local.yield_of(place, *a, **kw)
        return {}

    # ---------- 挑地方 ----------
    def near_kind(self, place, kinds):
        """要上山：县里的人去最近的寨，县外的人就地找山。

        kinds 是聚落性质那套词（"寨"、"山"）。县外的宗/峡/野 都算山。
        """
        if place in self.pops:
            if self.pops[place] in kinds:
                return place
            names = [n for n, k in self.pops.items() if k in kinds]
            return self._closest(place, names)
        # 已经在县外：先在县外找，找不到才回县里
        if self.nature.get(place) in ("宗", "峡", "野"):
            return place
        names = [n for n, k in self.nature.items() if k in ("宗", "峡", "野")]
        return self._closest(place, names)

    def near_city(self, place):
        """要赶集：县里的人去最近的城或镇，县外的人就地找城驿渡。"""
        if place in self.pops:
            if self.pops[place] in ("城", "镇"):
                return place
            names = [n for n, k in self.pops.items() if k in ("城", "镇")]
            return self._closest(place, names)
        if self.nature.get(place) in ("城", "驿", "渡"):
            return place
        names = [n for n, k in self.nature.items() if k in ("城", "驿", "渡")]
        return self._closest(place, names)

    def neighbor(self, place):
        return self._closest(place, [n for n in self.mark if n != place])

    def far_target(self, place, r=0.5):
        """出县。往哪个方向走，看手上还剩什么：只挑城、驿、渡。

        r 是 [0,1) 的确定性数 —— 不是 random，重跑一遍还是去同一个地方。
        """
        names = [n for n, k in self.nature.items() if k in ("城", "驿", "渡")]
        names = [n for n in names if n != place]
        if not names:
            return place
        names.sort(key=lambda n: self.days(place, n))
        idx = min(len(names) - 1, int(r * len(names)))
        return names[idx]

    def _closest(self, place, names):
        best, bd = place, INF
        for n in names:
            d = self.days(place, n)
            if d < bd:
                bd, best = d, n
        return best

    def render(self):
        return self.local.render()


def wrap(local, ld, folder=None, hub="天澜城"):
    cont, t = load_continent(folder)
    nature = {r.s("名"): r.s("性质") for r in t["洲"].rows}
    pops = {r.s("名"): r.s("性质") for r in ld.t["聚落"].rows}
    return Tiered(local, cont, nature=nature, pops=pops, hub=hub)


if __name__ == "__main__":
    from template import Loader
    from tables import load_tables
    from terrain import load_geo

    root = os.path.join(HERE, "..")
    ld = Loader(os.path.join(root, "defs"))
    ld.t.update(load_tables(os.path.join(root, "data")))
    geo, _ = load_geo(os.path.join(root, "defs"))
    t = wrap(geo, ld)

    print("  两层合成：县图一格 %.0f 公里，洲图一格 %.0f 公里"
          % (t.local.cell_km, t.cont.cell_km))
    print("  县里 %d 个地方，县外 %d 个：%s"
          % (len(t.local.mark), len(t.far), "、".join(t.far)))
    print()
    print("  从县里的村出去，和从县外走回来：")
    for a, b in [("青牛村", "天澜城"), ("青牛村", "丹霞山"), ("青牛村", "沧浪城"),
                 ("青牛村", "落霞渡"), ("沧浪城", "青牛村"), ("沧浪城", "石鼓驿")]:
        w = t.way(a, b)
        print("    %-5s→%-5s %6.0f 公里  %6.1f 天  治安 %.2f%s"
              % (a, b, w["km"], w["days"], w["safety"], "  过匪地" if w["risky"] else ""))
    print()
    print("  一路远行（往返，按旬计）：")
    for far in t.far:
        d = t.days("天澜城", far)
        print("    天澜城→%-4s 单程 %5.1f 天，往返 %5.1f 天（%.1f 个月）"
              % (far, d, d * 2, d * 2 / 30.0))