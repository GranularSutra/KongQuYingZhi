# -*- coding: utf-8 -*-
"""个体 · 世界有的是「类」，玩家要遇的是「个」

`50_人物` 里一行是「一个壮年樵夫」，不是「周根」。
`51_建筑` 里一行是「土坯房」，不是「村东第三间」。
`30_材质` 里一行是「松木」，不是「这根梁」。

中间缺的那一层，就是这里。

三件事：
    一、把模板抽成实例 —— 有 id、有名字、有年纪、有家口、有钱有粮
    二、实例只存「和模板不一样的部分」，模板改了，新生成的人跟着改
    三、同一个种子永远生成同一批人。可复现，才可调试

一条要紧的取舍：**不生成全部人口。**
青牛村一万二，全生成是十二万个对象，跑不动，也没人看。
一个聚落抽 n 个样本，每个样本背后挂一个「权重」= 人口 / n。
于是「周根」不只是周根，他代表村里一千个人里的一个。
这就是三层分辨率里的第一层：世界格按人口算，场景按实例算。

用法：
    from ent import spawn_all
    ents = spawn_all(ld, geo, seed=7)
"""

import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def h(*parts):
    """确定性哈希 → [0,1)。不调 random，换机器、换顺序都一样。"""
    s = "|".join(str(p) for p in parts)
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:12], 16) / float(16 ** 12)


def pick(rows, weights, r):
    """按权重抽一行。r 是 [0,1) 的确定性数。"""
    tot = sum(weights)
    if tot <= 0:
        return rows[0]
    x = r * tot
    for row, w in zip(rows, weights):
        x -= w
        if x <= 0:
            return row
    return rows[-1]


class Ent(object):
    """一个人。字段全是可算的数，没有形容词。"""

    __slots__ = (
        "id", "名", "模板", "出身", "性别", "年龄", "职",
        "力", "智", "德", "技", "家口", "欲主", "欲辅",
        "场景", "x", "y", "权重",
        "钱", "粮", "柴", "伤", "病", "债", "仇", "名望",
        "情绪", "情绪单", "状态", "在途", "待办", "行动", "拒次",
        "mind", "场景_kind", "结伴", "腻", "家",
    )

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        if self.伤 is None:
            self.伤 = 0.0
        if self.病 is None:
            self.病 = 0
        if self.拒次 is None:
            self.拒次 = 0
        if self.债 is None:
            self.债 = 0.0
        if self.仇 is None:
            self.仇 = 0.0
        if self.名望 is None:
            self.名望 = 0.0
        if self.情绪 is None:
            self.情绪 = 50.0
        if self.情绪单 is None:
            self.情绪单 = []
        if self.状态 is None:
            self.状态 = "在"
        if self.柴 is None:
            self.柴 = 0.0
        if self.场景_kind is None:
            self.场景_kind = "家"
        if self.结伴 is None:
            self.结伴 = False
        if self.腻 is None:
            self.腻 = {}          # {欲望标签: [最近满足的拍号]} —— 人不是恒压泵
        if self.家 is None:
            self.家 = self.场景   # 家在哪儿。出县、抓丁、逃荒，最后都要回到这个地名

    @property
    def 活着(self):
        return self.状态 != "死"

    def line(self):
        return "%s（%s·%s·%d岁·%s）" % (self.名, self.场景, self.职, self.年龄, self.模板)

    def __repr__(self):
        return "<Ent %s>" % self.line()


def _name(ld, sex, seed, place, i, used):
    sur = ld.t["姓氏"].rows
    nm = ld.t["名用字"].rows
    for k in range(60):
        s = pick(sur, [max(1.0, float(r.s("频") or 1)) for r in sur],
                 h(seed, place, i, "姓", k)).s("姓")
        cands = [r for r in nm if r.s("用于") == sex]
        g = cands[int(h(seed, place, i, "名", k) * len(cands))].s("字")
        if s + g not in used:
            used.add(s + g)
            return s + g
    return s + g


def spawn_settlement(ld, geo, place, n, seed, beat=None, used=None):
    """在一个聚落里抽 n 个人。n 是样本数，不是人口。"""
    tpl = ld.t["人物"].rows
    pop_row = [r for r in ld.t["聚落"].rows if r.s("名") == place][0]
    pop = float(pop_row.s("人口"))
    gx, gy = geo.mark[place]

    beat = beat or {r.s("项"): r.f("值") for r in ld.t["节拍"].rows}
    grain0 = beat.get("起始存粮", 120.0)
    cash0 = beat.get("起始现钱", 600.0)

    ents = []
    used = used if used is not None else set()
    ptype = pop_row.s("性质")
    non_farm = {"货郎", "账房", "铁匠", "衙役", "说书人", "散修"}
    hill = {"壮年樵夫", "散修", "货郎"}
    for i in range(n):
        def w_of(x):
            w = max(1.0, float(x.s("权重") or 1))
            if ptype == "城" and x.s("模板") in non_farm:
                w *= beat.get("城·非农倍率", 1.0)
            elif ptype == "镇" and x.s("模板") in non_farm:
                w *= beat.get("镇·非农倍率", 1.0)
            elif ptype == "寨" and x.s("模板") in hill:
                w *= beat.get("寨·山倍率", 1.0)
            return w
        r = pick(tpl, [w_of(x) for x in tpl], h(seed, place, i, "模板"))
        age_rng = r.s("年龄").split("-")
        age = int(age_rng[0]) + int(h(seed, place, i, "岁") * (int(age_rng[1]) - int(age_rng[0]) + 1))
        mouths = int(r.s("家口") or 1)
        e = Ent(
            id="%s-%02d" % (place, i),
            名=_name(ld, r.s("性别"), seed, place, i, used),
            模板=r.s("模板"), 出身=r.s("出身"), 性别=r.s("性别"), 年龄=age, 职=r.s("职"),
            力=float(r.s("力")), 智=float(r.s("智")), 德=float(r.s("德")), 技=float(r.s("技")),
            家口=mouths, 欲主=r.s("欲主"), 欲辅=r.s("欲辅"),
            场景=place, 家=place, x=gx, y=gy, 权重=pop / n,
            钱=cash0 * (0.5 + h(seed, place, i, "钱")),
            粮=grain0 * mouths * (0.6 + 0.8 * h(seed, place, i, "粮")),
            柴=80.0 * (0.5 + h(seed, place, i, "柴")),
            伤=0.0, 病=0, 债=0.0, 仇=0.0, 名望=0.1 + 0.3 * h(seed, place, i, "名"),
            情绪=50.0, 情绪单=[], 状态="在", 在途=None, 待办=None, 行动="", 拒次=0,
        )
        ents.append(e)
    return ents


def spawn_all(ld, geo, seed=7):
    """全图的样本。每个聚落 n 个，n 随人口走，但不与人口成正比 —— 大城也只多看几眼。"""
    out = []
    used = set()          # 全图共用一个名字池：同名不同人，流水里就分不清
    for r in ld.t["聚落"].rows:
        pop = float(r.s("人口"))
        n = int(max(6, min(20, 4 + pop // 2000)))
        out += spawn_settlement(ld, geo, r.s("名"), n, seed, used=used)
    return out


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(HERE, "..", "geo"))
    from template import Loader
    from terrain import load_geo

    root = os.path.join(HERE, "..")
    ld = Loader(os.path.join(root, "defs"))
    from tables import load_tables
    ld.t.update(load_tables(os.path.join(root, "data")))
    geo, _ = load_geo(os.path.join(root, "defs"))
    xs = spawn_all(ld, geo, seed=7)
    print("样本 %d 人，代表 %d 口。" % (len(xs), int(sum(e.权重 for e in xs))))
    for e in xs[:12]:
        print("  %-6s %-14s 钱%5.0f 粮%5.0f 权重%6.0f"
              % (e.名, e.line(), e.钱, e.粮, e.权重))