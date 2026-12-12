# -*- coding: utf-8 -*-
"""物资模块：粮从哪里来，到哪里去。

生态模块算出"地力"，这一层把地力变成粮，再算人吃掉多少。
物资来去只有五个动作，一个都不能少：

    产   pop × 亩产 × 地力 × 灵脉
    耗   pop × 口粮
    腐   存量 × 霉变率
    运   有余的地方往不足的地方流（要路，要人，要时间）
    抢   不够吃，就打隔壁 —— 这是"争斗"的第四种来源，也是最硬的一种

没有这一层，"争斗"就只能靠"关系不好"来解释。
"""


class Granary:
    __slots__ = ("stock", "yield_per", "eat_per", "rot", "traffic")

    def __init__(self, yield_per=1.0, eat_per=1.0, rot=0.006, traffic=0.12):
        self.stock = 0.0
        self.yield_per = yield_per     # 每人每年产多少（1.0 = 刚够自己吃）
        self.eat_per = eat_per         # 每人每年吃多少
        self.rot = rot                 # 每月霉变
        self.traffic = traffic         # 每月最多能运走存量的几成

    # 一年只收一季：八月开镰，九月入仓，十月收尾。
    # 其余月份靠存粮过活 —— "青黄不接"不是比喻，是算术。
    SEASON = {1: 0.10, 2: 0.08, 3: 0.08, 4: 0.10, 5: 0.14, 6: 0.20,
              7: 0.45, 8: 2.60, 9: 2.80, 10: 1.60, 11: 0.35, 12: 0.15}

    def produce(self, pop: float, soil: float, ling: float,
                land: float = 1e9, month: int = 1) -> float:
        """地是固定的：超过承载的那部分劳动力，种不出粮。
        —— 这是整台机器里最要紧的一条，也是"多生的人必须死"的算术来源。"""
        labor = min(pop, land)
        per = self.yield_per * (0.35 + 0.65 * soil) * (0.9 + min(1.0, ling / 100.0) * 0.25)
        got = labor * per / 12.0 * self.SEASON.get(month, 0.1) * 1.08
        self.stock += got
        return got

    def consume(self, pop: float, ration: float = 1.0) -> float:
        """吃。ration < 1 就是省着吃（有规则的人会这么做）。"""
        need = pop * self.eat_per * ration / 12.0
        self.stock -= need
        return need

    def spoil(self):
        self.stock *= (1.0 - self.rot)

    @property
    def deficit(self) -> float:
        """负数就是缺口。缺口多少，这个月就饿死多少人（按人头折算）。"""
        return min(0.0, self.stock)

    def settle(self, pop: float) -> float:
        """结算一个月：先腐，再吃，缺口折算成死亡人头。返回死亡人口。"""
        self.spoil()
        self.consume(pop)
        if self.stock >= 0:
            return 0.0
        short = -self.stock
        self.stock = 0.0
        # 一单位粮 ≈ 一个人一个月的口粮，缺口全变成死人
        dead = short * 12.0 / max(0.1, self.eat_per)
        return min(pop * 0.25, dead)

    def export(self, amount: float) -> float:
        take = min(self.stock * self.traffic, max(0.0, amount))
        self.stock -= take
        return take

    def take_in(self, amount: float):
        self.stock += amount

    def months_left(self, pop: float) -> float:
        burn = max(1e-6, pop * self.eat_per / 12.0)
        return self.stock / burn