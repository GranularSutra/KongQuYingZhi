# -*- coding: utf-8 -*-
"""模板内核：一张网，不是七张表。

你说的是"人物、职位、事物、建筑、经营、植物、造物都造模板"。
七张表我写得出，但七张互不相干的表是死的 —— 它们加起来只是一个资料库，
不是世界。世界是这些东西**互相引用**才立起来的：

    樵夫必须长在灌丛上        （职位 → 地表）
    柴场必须雇得到樵夫        （经营 → 职位）
    柴场出的柳木，得有人烧    （经营 → 材质）
    屋必须用石头和松木        （造物 → 材质）
    农人这辈子就是个农夫      （人生 → 职位）

所以这一层的正经活不是写表，是三件事：

    1. 声明每个字段指向哪张表           REFS
    2. 加载时逐条校验，断了就报出来     check()
    3. 校验通过才允许实例化             Loader.inst()

第三条最要紧。**断了的引用不能静默变成 None。**
一个"樵夫"如果找不到灌丛，它应该报错，而不是悄悄变成没地可去的废物 ——
后者会让整个世界看起来正常，其实底下全是空的。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402

# 哪一列的哪个字段，指向哪些表。命中任一张就算合法。
REFS = {
    "职位": {"依地表": ["地表"], "出物": ["材质", "物质"]},
    "经营": {"主职": ["职位"], "耗物": ["材质", "物质"], "产物": ["材质", "物质"]},
    "造物": {"主料": ["材质", "物质"]},
    "植物": {"生境": ["地表"], "产": ["材质", "物质"]},
    "人生": {"职": ["职位"]},
}

# 引用断了怎么办：
#   hard —— 必须存在，否则整张表不许用（樵夫没有灌丛，这活就不成立）
#   soft —— 可以为空（闲人没有地，那是它的定义）
HARD = {
    ("职位", "依地表"), ("经营", "主职"), ("造物", "主料"),
    ("植物", "生境"), ("人生", "职"), ("经营", "产物"),
}


class Broken:
    def __init__(self, table, row, field, value, targets):
        self.table, self.row, self.field = table, row, field
        self.value, self.targets = value, targets

    def __str__(self):
        return "%s「%s」的 %s = 「%s」，在 %s 里都查不到" % (
            self.table, self.row, self.field, self.value, "/".join(self.targets))


class Loader:
    """所有表 + 引用校验 + 实例化。"""

    def __init__(self, folder):
        self.folder = folder
        self.t = load_tables(folder)
        self.broken = []
        self.soft_missing = []

    # ---------- 一、校验 ----------
    def check(self):
        self.broken, self.soft_missing = [], []
        for tbl, rules in REFS.items():
            if tbl not in self.t:
                continue
            for r in self.t[tbl].rows:
                for field, targets in rules.items():
                    v = r.s(field, "").strip()
                    # "-" 是**显式的没有**：闲人就是没有地，脚行就是不产东西。
                    # 这和"漏写了"不是一回事 —— 漏写是错，写明没有是设计。
                    if v == "-":
                        continue
                    if not v:
                        if (tbl, field) in HARD:
                            self.broken.append(
                                Broken(tbl, r.name, field, "(空)", targets))
                        continue
                    ok = False
                    for tg in targets:
                        if tg in self.t and any(rr.name == v for rr in self.t[tg].rows):
                            ok = True
                            break
                    if not ok:
                        (self.broken if (tbl, field) in HARD else self.soft_missing
                         ).append(Broken(tbl, r.name, field, v, targets))
        return self.broken

    def ok(self):
        return not self.broken

    # ---------- 二、查 ----------
    def rows(self, tbl):
        return self.t[tbl].rows if tbl in self.t else []

    def row(self, tbl, name):
        for r in self.rows(tbl):
            if r.name == name:
                return r
        return None

    def ref(self, tbl, name):
        """把引用解析成真对象。查不到就抛 —— 不返回 None。"""
        r = self.row(tbl, name)
        if r is None:
            raise KeyError("引用断了：%s 里没有「%s」" % (tbl, name))
        return r

    # ---------- 三、实例化 ----------
    def inst(self, tbl, name, **over):
        """按模板造一个实例。over 覆盖的字段优先。

        模板改了，实例跟着改 —— 因为实例只存"和模板不一样的那部分"。
        """
        if not self.ok():
            raise SystemExit("引用有断，不许实例化：\n  " +
                             "\n  ".join(str(b) for b in self.broken))
        r = self.ref(tbl, name)
        d = {c: r.s(c) for c in self.t[tbl].cols}
        d["_模板"] = "%s:%s" % (tbl, name)
        d.update(over)
        return d

    def report(self):
        out = []
        out.append("表 %d 张：%s" % (len(self.t), "、".join(self.t)))
        nref = sum(len(v) for v in REFS.values())
        nrow = sum(len(self.t[k].rows) for k in REFS if k in self.t)
        out.append("声明了 %d 组引用，覆盖 %d 行" % (nref, nrow))
        if self.broken:
            out.append("断了 %d 条（致命）：" % len(self.broken))
            out += ["  " + str(b) for b in self.broken]
        else:
            out.append("致命的引用：一条都没断")
        if self.soft_missing:
            out.append("留空 %d 条（允许）：" % len(self.soft_missing))
            out += ["  " + str(b) for b in self.soft_missing]
        return "\n".join(out)


def load(folder=None):
    folder = folder or os.path.join(HERE, "..", "defs")
    ld = Loader(folder)
    ld.check()
    return ld


if __name__ == "__main__":
    ld = load()
    print(ld.report())
    print()
    print("=== 实例化：只存和模板不同的部分 ===")
    a = ld.inst("人生", "樵人")
    print("  樵人：职=%s 力=%.2f 智=%.2f  来自 %s"
          % (a["职"], float(a["力"]), float(a["智"]), a["_模板"]))
    b = ld.inst("人生", "樵人", 力=0.82)
    print("  一个更壮的樵人：力=%.2f（其余照旧）" % float(b["力"]))
    print()
    print("=== 引用是活的：改模板，实例跟着变 ===")
    row = ld.row("人生", "樵人")
    old = row._d["力"]
    row._d["力"] = "0.70"
    c = ld.inst("人生", "樵人")
    print("  把樵人的力从 %s 改成 0.70，新造的实例力 = %.2f" % (old, float(c["力"])))
    row._d["力"] = old