# -*- coding: utf-8 -*-
"""物性簿：材质表怎么被查。

你说的两条路，其实不是二选一，是干两件不同的事：

    树形（大文件夹装小文件夹）  →  管"身份"。这东西是什么，它爸是谁。
    倒排（按条目名命中）        →  管"提问"。谁能当梁、什么烧得着。

为什么必须两个都要：

    作者编表的时候想的是身份。"楠木是一种硬木"——所以它该继承硬木的抗压、
    再覆盖自己的耐腐。这是树。没有树，你每写一种木头都要把七个数抄一遍，
    抄到第十种就开始互相矛盾。

    引擎提问的时候想的是用途。"给我一个抗压 ≥0.6、不吸水、能当梁的东西"
    —— 这时候树帮不上忙，你得把整张表扫一遍。这是倒排。

所以：**树是给你写的，倒排是给引擎问的。**同一张表，两种读法。

还有第三件事，是这两个都不管的：**三维里不存物性，只存材质名。**
一堵墙 = 体块 + "松木"。体块不知道松木有多硬，它也不需要知道。
要知道的时候拿着名字来查这张表。一万堵墙共用一个"松木"。
改表不改几何 —— 这是这套东西能撑住精度的唯一原因。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(os.path.dirname(HERE), "core")
sys.path.insert(0, CORE)

from tables import load_tables   # noqa: E402

FIELDS = ["密度", "硬度", "抗压", "韧", "纹", "含油", "可燃", "吸水", "耐腐", "斤价"]
BUCKET = 10                      # 数值分桶：0.62 → 桶 6


class Matter:
    """一种料，物性已经把父类的补齐了。"""

    def __init__(self, name, props, uses, path):
        self.name = name
        self.props = props
        self.uses = uses
        self.path = path         # 继承来路：木 → 硬木 → 楠木

    def __getitem__(self, k):
        return self.props[k]

    def __repr__(self):
        return "<%s %s>" % (self.name, self.props)


class Book:
    def __init__(self, rows):
        self.raw = {r.s("名"): r for r in rows}
        self._memo = {}
        self.resolved = {}
        for name in self.raw:
            self.resolved[name] = self.get(name)
        self._build_index()

    # ---------- 树：继承 ----------
    def get(self, name, _seen=None):
        if name in self._memo:
            return self._memo[name]
        if name not in self.raw:
            raise KeyError("材质表里没有「%s」" % name)
        _seen = _seen or []
        if name in _seen:
            raise SystemExit("材质继承成环：%s" % " → ".join(_seen + [name]))

        r = self.raw[name]
        parent = r.s("父", "-")
        if parent in ("-", "", name):
            props, uses, path = {}, set(), []
        else:
            p = self.get(parent, _seen + [name])
            props, uses, path = dict(p.props), set(p.uses), list(p.path)

        for k in FIELDS:
            v = r.s(k, "-")
            if v not in ("-", ""):
                props[k] = float(v)

        # 用途取并集：楠木写"梁、柱、棺"，不该丢掉硬木的"板"
        for k in r.s("可作", "").split("、"):
            k = k.strip()
            if not k:
                continue
            if k.startswith("-"):            # 写 -梁 表示不要这个用途
                uses.discard(k[1:])
            else:
                uses.add(k)

        m = Matter(name, props, uses, path + [name])
        self._memo[name] = m
        return m

    # ---------- 倒排：从表里长出来，不手写 ----------
    def _build_index(self):
        self.idx = {}
        for name, m in self.resolved.items():
            for u in m.uses:
                self.idx.setdefault("可作:" + u, set()).add(name)
            for f in FIELDS:
                if f == "斤价":
                    continue
                b = int(round(m.props.get(f, 0) * BUCKET))
                self.idx.setdefault("%s:%d" % (f, b), set()).add(name)

    def _keys(self, f, lo, hi):
        blo = int(round(lo * BUCKET)) if lo is not None else 0
        bhi = int(round(hi * BUCKET)) if hi is not None else BUCKET
        return ["%s:%d" % (f, b) for b in range(blo, bhi + 1)]

    @staticmethod
    def _range(v):
        """把用户写的各种形式归一成 (下限, 上限)。"""
        if isinstance(v, bool):
            return (float(v), float(v))
        if isinstance(v, (int, float)):
            return (float(v), None)          # 单个数字 = 下限
        return v

    def find(self, use=None, **rng):
        """按用途和物性提问，只扫命中集。

            b.find(use="梁", 抗压=(0.6, None), 可燃=False)

        rng 里每项是 (下限, 上限)，None 表示不设；也行直接写数字或 True/False。

        注意：桶只是**预筛**，不是判定。抗压 0.56 落在桶 6 里，
        问"≥0.6"会被它混进来 —— 所以最后还要拿真值复核一遍。
        桶负责把表缩小，真值负责把话说准。
        """
        sets = []
        if use:
            sets.append(self.idx.get("可作:" + use, set()))
        rng = {f: self._range(v) for f, v in rng.items()}
        for f, (lo, hi) in rng.items():
            if f not in FIELDS:
                raise KeyError("没有这个物性：%s" % f)
            s = set()
            for k in self._keys(f, lo, hi):
                s |= self.idx.get(k, set())
            sets.append(s)
        if not sets:
            return list(self.resolved.values())
        hit = set.intersection(*sets)

        out = []
        for n in hit:
            m = self.resolved[n]
            if use and use not in m.uses:
                continue
            if not all(self._ok(m.props.get(f, 0), lo, hi) for f, (lo, hi) in rng.items()):
                continue
            out.append(m)
        return sorted(out, key=lambda m: m.name)

    @staticmethod
    def _ok(v, lo, hi):
        if lo is not None and v < lo - 1e-9:
            return False
        if hi is not None and v > hi + 1e-9:
            return False
        return True

    def scan(self, use=None, **rng):
        """老实的全表扫。find 必须和它给出一样的结果 —— 否则索引就是错的。"""
        rng = {f: self._range(v) for f, v in rng.items()}
        out = []
        for m in self.resolved.values():
            if use and use not in m.uses:
                continue
            if all(self._ok(m.props.get(f, 0), lo, hi) for f, (lo, hi) in rng.items()):
                out.append(m)
        return out

    def best(self, use, by="抗压"):
        c = self.find(use=use)
        return max(c, key=lambda m: m.props.get(by, 0)) if c else None

    def cheapest(self, use, by="斤价"):
        c = self.find(use=use)
        return min(c, key=lambda m: m.props.get(by, 0)) if c else None


def load_book(folder=None):
    folder = folder or os.path.join(CORE, "..", "defs")
    t = load_tables(folder)
    return Book(t["材质"].rows), t


if __name__ == "__main__":
    book, t = load_book()

    print("=== 树：只写差异，属性照样齐 ===")
    for n in ("木", "硬木", "楠木", "松木", "茅草"):
        m = book.get(n)
        print("  %-4s %s  ← %s" % (n, " ".join("%s%.2f" % (k, m.props[k]) for k in FIELDS),
                                   "→".join(m.path)))

    print()
    print("=== 倒排：问用途，不问名字 ===")
    for q, kw in [("能当梁的", dict(use="梁")),
                  ("能当梁且抗压≥0.6的", dict(use="梁", 抗压=(0.6, None))),
                  ("能当梁、抗压≥0.6、又不会烂的", dict(use="梁", 抗压=(0.6, None), 耐腐=(0.8, None))),
                  ("能烧的", dict(use="薪")),
                  ("能铺路不吸水的", dict(use="路", 吸水=(None, 0.1)))]:
        hit = book.find(**kw)
        print("  %-18s %d 种：%s" % (q, len(hit), "、".join(m.name for m in hit)))

    print()
    print("=== 索引与全表扫必须一致 ===")
    ok = True
    for kw in [dict(use="梁"), dict(use="墙", 可燃=False), dict(抗压=(0.5, 1.0)),
               dict(use="顶"), dict(use="薪", 吸水=(None, 0.3))]:
        a = sorted(m.name for m in book.find(**kw))
        b = sorted(m.name for m in book.scan(**kw))
        if a != b:
            ok = False
            print("  不一致：%s\n    find=%s\n    scan=%s" % (kw, a, b))
    print("  五组查询，find 与 scan 结果%s" % ("全同" if ok else "有别"))

    print()
    print("=== 表有多大 ===")
    print("  材质 %d 行，其中 %d 行写了至少一个 '-'（只写差异）"
          % (len(book.raw), sum(1 for r in book.raw.values()
                                if any(r.s(k, "-") == "-" for k in FIELDS))))
    print("  索引键 %d 个" % len(book.idx))
