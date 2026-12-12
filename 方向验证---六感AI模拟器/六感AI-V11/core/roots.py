# -*- coding: utf-8 -*-
"""六根：欲望从哪儿进来。

这不是分类学，是**通道**。同一个"想要"，从眼进来是"我看见她有说有笑"，
从耳进来是"我听人说她夸过我"，从身进来是"我碰过她的手"。文本完全不同。

    眼 —— 看见    耳 —— 听见    鼻 —— 闻见
    舌 —— 尝见    身 —— 疼、冷、碰、软    意 —— 想起来

六根本身不产生行为。它们只做一件事：**把环境翻译成欲望的触发**。
所以六根决定的是"你怎么知道有这个机会"，不是"你会不会动手"。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402

ROOTS = ["眼", "耳", "鼻", "舌", "身", "意"]

# 每根"能感知到什么"，决定哪些欲望能被它点着
SENSE = {
    "眼": "看见",
    "耳": "听见",
    "鼻": "闻见",
    "舌": "尝见",
    "身": "身上感到",
    "意": "想起来",
}

# 缺口 = 这个欲望在缺什么。缺口为 0，欲望再强也不产生行为。
GAPS = ["安全", "饱腹", "财富", "地位", "情爱", "名望",
        "亲缘", "归属", "真相", "复仇", "超越", "安宁", "快感", "健康"]


class Desire:
    """一条欲望。主根是它通常从哪进来，辅根是它还能从哪被点着。"""

    __slots__ = ("标签", "主根", "辅根", "缺口", "投影")

    def __init__(self, r):
        self.标签 = r.s("标签")
        self.主根 = r.s("主根")
        self.辅根 = r.s("辅根")
        self.缺口 = r.s("缺口")
        self.投影 = r.s("投影")

    def __repr__(self):
        return "<%s %s/%s 缺%s>" % (self.标签, self.主根, self.辅根, self.缺口)


def load(folder=None):
    folder = folder or os.path.join(HERE, "..", "defs")
    t = load_tables(folder)
    if "欲望" not in t:
        raise SystemExit("配表里没有「欲望」表")
    book = {r.s("标签"): Desire(r) for r in t["欲望"].rows}
    # 自检：根必须合法，缺口必须合法
    for k, d in book.items():
        if d.主根 not in ROOTS or d.辅根 not in ROOTS:
            raise SystemExit("欲望「%s」的根写错了：%s/%s" % (k, d.主根, d.辅根))
        if d.缺口 not in GAPS:
            raise SystemExit("欲望「%s」的缺口不在枚举里：%s" % (k, d.缺口))
    return book


def by_root(book, root):
    """这根能点着哪些欲望 —— 主根优先，辅根也算，但进来得浅一点。"""
    main = [d for d in book.values() if d.主根 == root]
    side = [d for d in book.values() if d.辅根 == root and d.主根 != root]
    return main, side


if __name__ == "__main__":
    book = load()
    print("欲望 %d 条，六根分布：" % len(book))
    for r in ROOTS:
        m, s = by_root(book, r)
        print("  %s（%s）主根 %2d 条，辅根 %2d 条" % (r, SENSE[r], len(m), len(s)))
        print("    ", "、".join(d.标签 for d in m[:8]), "……")
    print()
    print("缺口分布：")
    for g in GAPS:
        xs = [d.标签 for d in book.values() if d.缺口 == g]
        print("  %-4s %2d 条：%s" % (g, len(xs), "、".join(xs[:6])))