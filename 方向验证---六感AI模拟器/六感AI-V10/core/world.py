# -*- coding: utf-8 -*-
"""世界的人口从哪来。

以前人口写死在 livelihood.py、freight.py、flux.py 三处，
改一个村要改三遍 —— 而三遍早晚会不一样。

现在只有一个来源：defs/90_聚落.def.txt。
代码要人，来这里拿；不要自己写。

散居那一层是补的：
这张图 60×60，九个点只标了「人聚成团的地方」。
点与点之间还有大量散居农户 —— 他们没有名字，但他们吃饭。
漏了他们，城市化率会算成 61%，那是现代国家的数。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from template import load   # noqa: E402


class World:
    def __init__(self, defs_dir):
        self.ld = load(defs_dir)
        self.rows = {r.name: r for r in self.ld.rows('聚落')}
        self.POP = {n: r.i('人口') for n, r in self.rows.items()}
        self.CITY = {n for n, r in self.rows.items() if r.s('性质') == '城'}
        self.TOWN = {n for n, r in self.rows.items() if r.s('性质') == '镇'}
        self.settle = {n: r.s('城墙格') for n, r in self.rows.items()}
        self.scatter = {r.s('项'): r.s('值') for r in self.ld.rows('散居')}

    # ---------- 城里的、镇上的、地里的人 ----------
    @property
    def urban(self):
        return sum(self.POP[n] for n in self.CITY | self.TOWN)

    @property
    def in_settlement(self):
        return sum(self.POP.values())

    def wall_area(self, name):
        """城墙里几平方公里。没墙返回 0。"""
        v = self.settle.get(name, '-')
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    def city_density(self, name):
        a = self.wall_area(name)
        return self.POP[name] / a if a > 0 else 0.0

    # ---------- 散居 ----------
    def scattered(self, area_km2, settled_km2):
        """图上没标名字的人。"""
        if self.scatter.get('算不算', '算') != '算':
            return 0
        d = float(self.scatter.get('密度', '60'))
        return max(0, int((area_km2 - settled_km2) * d))

    def total_pop(self, area_km2):
        settled = sum(self.wall_area(n) for n in self.CITY | self.TOWN)
        return self.in_settlement + self.scattered(area_km2, settled)

    def urban_ratio(self, area_km2):
        t = self.total_pop(area_km2)
        return self.urban / t if t else 0.0


def load_world(defs_dir):
    return World(defs_dir)