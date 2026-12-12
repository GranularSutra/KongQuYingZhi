# -*- coding: utf-8 -*-
"""物质：能被欲望指着的东西。

物质只回答三个问题：
    有多少（存量）
    怎么变多、怎么变少（产出 / 消耗 / 腐坏）
    拿不拿得走（可搬运 —— 这决定它是"抢一把"还是"占一块地"）

搬得走的，抢一次就没了；搬不走的，抢不走，只能打下来占着。
这两种物质对应两种完全不同的争斗：劫掠，和战争。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402


class Goods:
    """一张物品清单。物 → 数量。单位统一，不做多单位换算。"""

    def __init__(self, book):
        self.book = book          # 物名 -> {"价","腐","搬运","类"}
        self.qty = {}

    def add(self, k, v):
        self.qty[k] = self.qty.get(k, 0.0) + v
        return self.qty[k]

    def get(self, k):
        return self.qty.get(k, 0.0)

    def take(self, k, v):
        """取走，取不满就取光。返回实际取到的量 —— 抢的时候这个数是硬账。"""
        have = self.qty.get(k, 0.0)
        got = min(have, max(0.0, v))
        self.qty[k] = have - got
        return got

    def price(self, k):
        return self.book.get(k, {}).get("价", 1.0)

    def spoil(self, months=1, enabled=True):
        """烂掉。粮会霉，丹药会失效，灵石不会。"""
        if not enabled:
            return 0.0
        lost = 0.0
        for k in list(self.qty):
            rate = self.book.get(k, {}).get("腐", 0.0) * months
            if rate <= 0:
                continue
            d = self.qty[k] * min(1.0, rate)
            self.qty[k] -= d
            lost += d * self.price(k)
        return lost

    def worth(self):
        return sum(v * self.price(k) for k, v in self.qty.items())

    def portable(self, k):
        return self.book.get(k, {}).get("搬运", 1) == 1

    def copy_into(self, other, frac):
        """按比例搬走一部分 —— 运、抢、逃都是这个动作。"""
        moved = {}
        for k, v in list(self.qty.items()):
            if not self.portable(k):
                continue
            d = v * frac
            self.qty[k] -= d
            other.add(k, d)
            if d > 0:
                moved[k] = d
        return moved


def load_goods(folder):
    t = load_tables(folder)
    book = {}
    for r in t["物质"].rows:
        book[r.s("物")] = {"类": r.s("类"), "单位": r.s("单位"),
                           "价": r.f("基准价", 1.0),
                           "腐": r.f("腐坏月", 0.0),
                           "搬运": r.i("可搬运", 1)}
    return book


if __name__ == "__main__":
    folder = os.path.join(HERE, "..", "defs")
    book = load_goods(folder)
    g = Goods(book)
    g.add("粮", 1000)
    g.add("灵石", 300)
    print("初始：粮 %d 石，灵石 %d 枚，折价 %.0f" % (g.get("粮"), g.get("灵石"), g.worth()))
    lost = g.spoil(months=12)
    print("放一年，烂掉折价 %.1f；剩粮 %d 石" % (lost, g.get("粮")))
    print("搬得走的：", [k for k in book if book[k]["搬运"] == 1])