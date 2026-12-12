# -*- coding: utf-8 -*-
"""时空：在哪、什么时候、来不来得及。

时空不是背景板，是**成本**。

    距离 → 走一趟要几天。走不起，就等于那儿的东西不存在。
    季节 → 一年只有三个月出粮。剩下九个月吃的都是存下的。
    月槽 → 一个人一个月只有三十天。抢一趟占五天，就少种五天。
    寿元 → 每个人都有个截止日期。这个日期会让人做出不讲道理的事。

把时空关掉（距离归零、四季同产），世界不会立刻崩，但会失去两样最贵的东西：
"来不及"和"等不起"。而人间的恶，一大半是从这两样里长出来的。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402

CELL_LI = 2              # 一格二里 = 一公里（与 geo/terrain.KM 同一口径）
LI_PER_DAY = 60          # 一天走六十里 = 三十公里（与 terrain.WALK_KM_DAY 同一口径）（所以天数 = 格数）
DAYS_PER_MONTH = 30


class Clock:
    """月历。一年十二个月，一月三十天。"""

    def __init__(self, year=1, month=1):
        self.year = year
        self.month = month
        self.month_no = 0

    def tick(self):
        self.month_no += 1
        self.month += 1
        if self.month > 12:
            self.month = 1
            self.year += 1

    def label(self):
        return "%d年%d月" % (self.year, self.month)


class SpaceTime:
    def __init__(self, places, seasons, enabled=True):
        self.enabled = enabled
        self.xy = {r.name: (r.i("x"), r.i("y")) for r in places}
        self.season = {r.i("月"): r.f("产出系数", 1.0) for r in seasons}
        self.season_name = {r.i("月"): r.s("名") for r in seasons}

    def distance(self, a, b):
        """两地的路。关掉时空，就是零 —— 瞬移。"""
        if not self.enabled or a == b:
            return 0
        x1, y1 = self.xy[a]
        x2, y2 = self.xy[b]
        return abs(x1 - x2) + abs(y1 - y2)

    def days(self, a, b, round_trip=True):
        """走一趟要几天。一格一天，来回两天。"""
        d = self.distance(a, b) * CELL_LI / LI_PER_DAY
        return d * 2 if round_trip else d

    def season_factor(self, month):
        """这个月地力出几分利。关掉时空，全年均产 —— 也就没有青黄不接了。"""
        if not self.enabled:
            return 1.0
        return self.season.get(month, 0.1)

    def can_reach(self, a, b, days_budget=DAYS_PER_MONTH):
        """一个月之内，来不来得及走一趟。"""
        return self.days(a, b) <= days_budget

    def reachable(self, a, days_budget=DAYS_PER_MONTH):
        return [b for b in self.xy if b != a and self.can_reach(a, b, days_budget)]


def load_places(folder):
    return load_tables(folder)["地"].rows


def load_seasons(folder):
    return load_tables(folder)["节令"].rows


if __name__ == "__main__":
    folder = os.path.join(HERE, "..", "defs")
    st = SpaceTime(load_places(folder), load_seasons(folder))
    print("从青牛村出发，一个月内到得了：")
    for b in st.reachable("青牛村"):
        print("   %s：单程 %d 天，来回 %d 天"
              % (b, st.days("青牛村", b, False), st.days("青牛村", b)))
    print()
    print("一年十二个月的产出系数：", " ".join(
        "%.1f" % st.season_factor(m) for m in range(1, 13)))
    st.enabled = False
    print("关掉时空后：", " ".join("%.1f" % st.season_factor(m) for m in range(1, 13)),
          "｜到丹霞山来回", st.days("青牛村", "丹霞山"), "天")