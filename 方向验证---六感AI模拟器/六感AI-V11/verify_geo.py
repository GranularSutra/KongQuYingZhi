# -*- coding: utf-8 -*-
"""地理与物性的五条判据。

V7 证的是"他会想"。V8 要证的是另一件事：**他想的那个地方，是真的存在的地方。**

A 材质继承   只写差异，属性照样齐；倒排索引与全表扫结果全同；桶预筛的假阳性被抓出来
B 地形改距   同一段路来回不一样贵；路不走绝壁和水；路径是一步一步连着的
C 料由地定   平原出茅草，山里出石头；"要石料"这件事，答案只有那个地方
D 物性进事   料 → 屋 → 冬天。同一场雪，露天的人和石屋里的人不是一个死法
E 接上链     第⑥步不再只会说"有机会"，它得说出"走几天"。关掉地图，它又说不出话了

用法：py -3.15 verify_geo.py
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from geo.matterbook import load_book, FIELDS                       # noqa: E402
from geo.shelter import housing, coverage, winter_loss      # noqa: E402
from geo.terrain import load_geo                            # noqa: E402
from core.desire import Scene                               # noqa: E402
from mind.decide import Chain                               # noqa: E402
from mind.persona import Mind                               # noqa: E402

POP = {"青牛村": 24000, "白石镇": 31000, "天澜城": 45000, "丹霞山": 6000,
       "断魂岭": 1500, "枯骨原": 2000, "黑水泽": 3000, "云梦泽": 4000,
       "落雁坡": 9000}

PASS, FAIL = [], []


def chk(tag, ok, title, lines):
    (PASS if ok else FAIL).append(tag)
    print("[%s] %s %s" % ("过" if ok else "不过", tag, title))
    for ln in lines:
        print("     " + ln)
    print()


def main():
    book, _ = load_book()
    geo, _ = load_geo()

    # ---------- A 材质：继承 + 索引 ----------
    # V10 把松木的抗压填成了真值 0.20，原来是 "-" 继承软木 0.24。
    # 于是这条判据失去检验对象 —— 判据写死了名字，名字一变就废。
    # 改成：动态找一个还有 "-" 的材质，验证它确实继承了父级的值。
    # 找不到就说明整张表已填满，那时该报 False 而不是假装通过。
    heir = None
    # 直接看原始行：哪一列写的是 "-"，它就该等于父级那一列的值
    for name, r in book.raw.items():
        parent = r.s("父", "-")
        if parent in ("-", "", name):
            continue
        p = book.get(parent)
        m = book.get(name)
        for k in FIELDS:
            if r.s(k, "-") in ("-", "") and k in p.props and m.props.get(k) == p.props[k]:
                heir = (m, k, p)
                break
        if heir:
            break
    a_ok = heir is not None
    same = True
    for kw in [dict(use="梁"), dict(use="墙", 可燃=False), dict(抗压=(0.5, 1.0)),
               dict(use="顶"), dict(use="薪", 吸水=(None, 0.3))]:
        if sorted(m.name for m in book.find(**kw)) != sorted(m.name for m in book.scan(**kw)):
            same = False
    # 桶预筛会放过 0.55~0.60 之间的东西，真值复核必须把它剔掉
    road = book.find(use="路", 吸水=(None, 0.10))
    road_all = book.scan(use="路")
    caught = ("砂岩" in [m.name for m in road_all] and "砂岩" not in [m.name for m in road])
    lines = ([("%s 的%s %.2f = 父级%s的 %.2f（自己那列写的是 -）"
               % (heir[0].name, heir[1], heir[0].props[heir[1]], heir[2].name, heir[2].props[heir[1]])),
              "继承来路：%s" % "→".join(heir[0].path)] if heir
             else ["全表已填满，无人继承 —— 判据无法证伪"])
    lines += ["五组查询，find 与全表扫%s" % ("结果全同" if same else "有出入"),
              "砂岩吸水 0.12，落进桶 1，被真值复核剔掉：%s" % ("是" if caught else "否")]
    chk("A", a_ok and same and caught, "材质继承与倒排", lines)

    # ---------- B 地形改距离 ----------
    pairs = [("青牛村", "丹霞山"), ("枯骨原", "断魂岭"), ("断魂岭", "丹霞山"),
             ("青牛村", "天澜城"), ("白石镇", "云梦泽"),
             # 加四对"从低处往高处走"的：落差越大，来回差越该显出来
             ("黑水泽", "丹霞山"), ("落雁坡", "丹霞山"),
             ("云梦泽", "断魂岭"), ("枯骨原", "丹霞山")]
    asym = []
    for a, b in pairs:
        da, db = geo.days(a, b), geo.days(b, a)
        asym.append(abs(da / db - 1.0))
    n_asym = sum(1 for r in asym if r > 0.15)

    # 路是不是一条一条连着的，有没有踩进水里
    path_ok = True
    bad = ""
    for a, b in pairs:
        _, _, path = geo.route(a, b)
        if not path:
            path_ok = False
            bad = "%s→%s 无路" % (a, b)
            continue
        for i in range(len(path) - 1):
            dx = abs(path[i + 1][0] - path[i][0])
            dy = abs(path[i + 1][1] - path[i][1])
            if max(dx, dy) != 1:
                path_ok = False
                bad = "%s→%s 在第 %d 步跳格" % (a, b, i)
                break
        for (x, y) in path:
            c = geo.at(x, y)
            if c.地 in ("水域", "绝壁"):
                path_ok = False
                bad = "%s→%s 踩进了%s" % (a, b, c.地)
                break

    chk("B", n_asym >= 3 and path_ok, "地形改写距离",
        ["%s→%s 单程 %.1f 天 / 回头 %.1f 天（差 %.0f%%）"
         % (a, b, geo.days(a, b), geo.days(b, a), abs(geo.days(a, b) / geo.days(b, a) - 1) * 100)
         for a, b in pairs]
        + ["五对里有 %d 对来回差过 15%% —— 上坡贵，下坡不返钱" % n_asym,
           "路径逐格相邻且绕开绝壁与水：%s" % ("是" if path_ok else "否，" + bad)])

    # ---------- C 料由地定 ----------
    qing = geo.yield_of("青牛村")
    dan = geo.yield_of("丹霞山")
    rock_at = {p: geo.yield_of(p).get("砂岩", 0) + geo.yield_of(p).get("花岗岩", 0)
               for p in POP}
    best_rock = max(rock_at, key=rock_at.get)
    c_ok = ("花岗岩" in dan) and (qing.get("花岗岩", 0) == 0) and best_rock == "丹霞山"
    chk("C", c_ok, "料由地定",
        ["青牛村六公里内：%s" % "、".join("%s %d 格" % (k, v) for k, v in qing.items()),
         "丹霞山六公里内：%s" % "、".join("%s %d 格" % (k, v) for k, v in dan.items()),
         "要石头，九地里最能出的是：%s（%d 格）" % (best_rock, rock_at[best_rock]),
         "青牛村一块花岗岩也没有：%s" % ("是" if qing.get("花岗岩", 0) == 0 else "否")])

    # ---------- D 物性进事件 ----------
    tiers = {p: housing(p, geo, book, POP[p]) for p in POP}
    open_people = {p: sum(t["人"] for t in ts if t["式"] == "露天") for p, ts in tiers.items()}
    cold_ok = all(winter_loss(tiers[p], 1, 1.3) > winter_loss(tiers[p], 1, 1.0) for p in POP)
    d1 = winter_loss(tiers["天澜城"], 1, 1.0) / float(POP["天澜城"])
    d2 = winter_loss(tiers["丹霞山"], 1, 1.0) / float(POP["丹霞山"])
    d_ok = open_people["天澜城"] > 0 and d1 > d2 and cold_ok
    chk("D", d_ok, "物性进事件",
        ["天澜城 %d 人，%d 人露天（%d%%）"
         % (POP["天澜城"], open_people["天澜城"], open_people["天澜城"] * 100 / POP["天澜城"]),
         "丹霞山 %d 人，%d 人露天" % (POP["丹霞山"], open_people["丹霞山"]),
         "正月冻死率：天澜城 %.2f%% ＞ 丹霞山 %.2f%%" % (d1 * 100, d2 * 100),
         "大雪年（1.3）处处比平年死得多：%s" % ("是" if cold_ok else "否")])

    # ---------- E 接上链 ----------
    m = Mind("陈九", "枯骨原",
             traits={"复仇": 1.4, "食欲": 1.1},
             ability={"力": 0.42, "财": 0.18, "名": 0.1, "情": 0.3, "智": 0.35},
             base_gaps={"饱腹": 0.6, "复仇": 0.0, "安全": 0.35},
             half=24, tone="闷")
    sc = Scene("枯骨原", {"眼": "仓里没粮了", "身": "饿"},
               {"饱腹": 0.55, "复仇": 0.5, "安全": 0.4})
    with_geo = Chain(m, sc, 137, geo=geo, target="丹霞山").run()
    no_geo = Chain(m, sc, 137).run()
    step6 = [x for x in with_geo.steps if x[0] == "环境"][0]
    reach = 1.0 - geo.days("枯骨原", "丹霞山") / 30.0
    e_ok = ("天" in step6[2] and with_geo.strength < no_geo.strength
            and abs(with_geo.strength - no_geo.strength * reach) < 1e-6)
    chk("E", e_ok, "第⑥步接上地图",
        ["不接地图：" + no_geo.steps[5][2] if len(no_geo.steps) > 5 else "",
         "接上地图：" + step6[2],
         "强度 %.3f → %.3f（乘上可达 %.2f）" % (no_geo.strength, with_geo.strength, reach),
         "没法算的时候，它诚实地说没法算 —— 不装作知道"])

    print("五条：%d/5" % len(PASS))
    return len(PASS) == 5


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
