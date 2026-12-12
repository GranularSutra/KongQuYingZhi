# -*- coding: utf-8 -*-
"""情绪 · 一张归因单

用户要的不是「心情 37」，是「他为什么难受」。

所以这个模块只输出**条目**：
    饥  -14  粮<1（实际 0.40 个月）
    伤  -12  伤>0（实际 0.35）
    工   +4  干了活
    ─────────
    情绪 28（基准 50）

三条硬规矩：
    1. 每一条都能回指 57_情绪 的一行。表里没有的情绪，不许出现
    2. 条件里写的键，必须在 CTX_KEYS 里。写错字 = 加载失败，不是静默失效
    3. 情绪 = 基准 + 各条之和，不再乘系数。乘了系数就说不清是谁的错

情绪只做一件事：影响这个半月他更可能干什么。
低于崩溃线，极端动作权重上升；高于昂扬线，多做一件小事。
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 归因单能用到的全部处境键。57_情绪 里出现别的，加载时报错。
CTX_KEYS = {
    "粮", "衣", "水", "拥挤", "债", "伤", "病", "丧", "仇", "役",
    "季节", "田", "市", "工", "家口", "灵", "名",
}

_TERM = re.compile(r"^(.+?)([<>=])(.+)$")


class Bill(object):
    """一次归因的结果。items 是条目，score 是总分。"""

    def __init__(self, base, items):
        self.base = base
        self.items = items
        self.score = max(0.0, min(100.0, base + sum(i["值"] for i in items)))

    def total(self):
        return round(sum(i["值"] for i in self.items), 2)

    def top(self, n=3):
        return sorted(self.items, key=lambda x: -abs(x["值"]))[:n]

    def lines(self):
        out = []
        for i in self.items:
            out.append("    %-4s %+5.0f  %s  ｜ %s" % (i["源"], i["值"], i["因为"], i["依据"]))
        out.append("    %-4s %+5.0f  （基准 %.0f）" % ("合计", self.total(), self.base))
        return out

    def why(self):
        return "、".join("%s%+d" % (i["源"], i["值"]) for i in self.top())


def _cmp(v, op, target):
    try:
        a, b = float(v), float(target)
    except (TypeError, ValueError):
        a, b = str(v), str(target)
    if op == "<":
        return a < b
    if op == ">":
        return a > b
    return a == b


def test(expr, ctx):
    """只支持 键<数 / 键>数 / 键=值，& 连接。"""
    for term in expr.split("&"):
        term = term.strip()
        if not term:
            continue
        m = _TERM.match(term)
        if not m:
            raise SystemExit("57_情绪 的条件看不懂：%s" % term)
        k, op, v = m.group(1), m.group(2), m.group(3)
        if k not in CTX_KEYS:
            raise SystemExit("57_情绪 的条件用了没定义的键「%s」（%s）" % (k, term))
        if not _cmp(ctx.get(k), op, v):
            return False
    return True


def context(ent, season, vein=1.0, flags=None):
    """把一个人此刻的处境翻成一张可判定的字典。"""
    flags = flags or {}
    beat = flags.get("_节拍") or {}
    per = beat.get("口粮月耗", 45.0)
    mouths = max(1, int(ent.家口 or 1))
    grain_months = ent.粮 / (mouths * per) if per else 0.0
    return {
        "粮": round(grain_months, 2),
        "衣": 1 if (season != "冬" or ent.钱 >= 300) else 0,
        "水": 1,
        "拥挤": round(mouths / 4.0, 2),
        "债": round(ent.债, 2),
        "伤": round(ent.伤, 2),
        "病": int(ent.病 or 0),
        "丧": flags.get("丧", 99),
        "仇": round(ent.仇, 2),
        "役": flags.get("役", 0),
        "季节": season,
        "田": 1 if ent.职 in ("农夫", "佃户") else 0,
        "市": flags.get("市", 0),
        "工": flags.get("工", 0),
        "家口": mouths,
        "灵": round(vein, 2),
        "名": round(ent.名望, 2),
    }


def bill(ld, ent, ctx, base=None):
    """按 57_情绪 逐条判定。命中的留下，并写清「因为」。"""
    rows = ld.t["情绪"].rows
    if base is None:
        beat = {r.s("项"): r.f("值") for r in ld.t["节拍"].rows}
        base = beat.get("情绪基准", 50.0)
    items = []
    for r in rows:
        cond = r.s("条件")
        if not test(cond, ctx):
            continue
        key = list(_TERM.match(cond).groups())[0]
        actual = ctx.get(key)
        items.append({
            "源": r.s("源"),
            "项": r.s("项"),
            "值": r.f("值"),
            "因为": "%s（实际 %s）" % (cond, actual),
            "依据": "57_情绪/%s" % r.s("源"),
        })
    items.sort(key=lambda x: -abs(x["值"]))
    return Bill(base, items)


def apply(ld, ent, season, vein=1.0, flags=None):
    b = bill(ld, ent, context(ent, season, vein, flags))
    ent.情绪 = round(b.score, 1)
    ent.情绪单 = b.items
    return b


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(HERE, "..", "geo"))
    from template import Loader
    from tables import load_tables
    from ent import spawn_all
    from terrain import load_geo

    root = os.path.join(HERE, "..")
    ld = Loader(os.path.join(root, "defs"))
    ld.t.update(load_tables(os.path.join(root, "data")))
    geo, _ = load_geo(os.path.join(root, "defs"))
    beat = {r.s("项"): r.f("值") for r in ld.t["节拍"].rows}
    e = spawn_all(ld, geo, 7)[0]
    e.粮 = 20
    e.伤 = 0.35
    b = apply(ld, e, "冬", 0.4, {"工": 1, "_节拍": beat})
    print(e.line())
    print("\n".join(b.lines()))
    print("  情绪 %.0f ｜ %s" % (b.score, b.why()))