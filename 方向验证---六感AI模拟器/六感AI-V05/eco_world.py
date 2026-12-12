# -*- coding: utf-8 -*-
"""把四个模块装配成一个会自己转的世界。

    defs/30_区域  →  每个区域的灵脉、人口、归属
    mods/eco      →  草木、兔、狼
    mods/goods    →  粮的产、耗、腐、运、抢
    mods/desire   →  凡人修士共用的欲望向量（缺口 → 意图）
    mods/rules    →  部分智者的规律总结（会学，也会学错）

这个文件里**没有一条"关系不好就开战"的逻辑**。
战争的唯一入口：这里粮不够，隔壁有余，于是去抢。

单位约定：粮的计量是"人月"——1 单位 = 1 个人吃 1 个月。
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables            # noqa: E402
from mods.eco import Eco                  # noqa: E402
from mods.goods import Granary            # noqa: E402
from mods.rules import Knowledge          # noqa: E402
from mods import desire                   # noqa: E402

MONTH = ["正月", "二月", "三月", "四月", "五月", "六月",
         "七月", "八月", "九月", "十月", "冬月", "腊月"]


class Cell:
    """一个区域：地、粮、人、想法，四件东西各归各的模块。"""

    def __init__(self, row, eco_p):
        self.name = row.name
        self.ling = float(row.i("灵脉"))
        self.pop = float(row.i("人口"))
        self.cap = float(row.i("承载") or row.i("人口"))
        self.owner = row.s("归属")
        self.eco = Eco(eco_p, self.ling,
                       g=0.55 + self.ling / 200.0,
                       R=1.0, W=0.25 + row.i("危险") / 200.0)
        self.gran = Granary(yield_per=2.30, eat_per=1.0)
        self.gran.stock = self.pop * 6.0          # 开年半年的存粮
        self.know = Knowledge(0.0)
        self.short = 0.0          # 上月缺多少粮（人月）
        self.soil_ema = self.eco.g   # 地力的慢账：一年青黄不接骗不了它
        self.deaths = 0.0
        self.raids_out = 0
        self.raided = 0
        self.starved = 0
        self.fled = 0             # 逃荒走了多少人

    @property
    def danger(self) -> float:
        return self.eco.wolf_pressure

    @property
    def months_of_grain(self) -> float:
        return self.gran.months_left(self.pop)


class EcoWorld:
    def __init__(self, seed=1, wise=0.0, falsifiable=True):
        t = load_tables(os.path.join(HERE, "defs"))
        row = t["生态"].rows[0]
        self.eco_p = {k: float(row.s(k) or 0) for k in row._d}
        self.cells = {}
        for r in t["区域"].rows:
            c = Cell(r, self.eco_p)
            c.know = Knowledge(wise, falsifiable)
            self.cells[r.name] = c
        self.month_no = 0
        self.year = 1
        self.month = 1
        self.chronicle = []
        self.wars = 0
        self.famine_months = 0
        self.history = []
        self.wise = wise
        self.rng = random.Random(seed * 977 + 3)
        self.weather = 1.0        # 今年的天时：丰年 1.2，荒年 0.7

    # ---------------- 一个月的账 ----------------
    def advance_month(self):
        self.month_no += 1
        self.month = (self.month % 12) + 1
        if self.month == 1:
            self.year += 1
            self.history.append(int(self.total_pop()))
            # 天时：每年抽一次。丰年多打粮，荒年少打粮 —— 这才是震荡的源头
            self.weather = max(0.55, min(1.35, 1.0 + self.rng.gauss(0, 0.17)))

        # 1) 生态先走一步（人捕多少兔，取决于饿不饿）
        for c in self.cells.values():
            c.know.wise_ratio = self._wise(c)
            c.soil_ema = c.soil_ema * 0.97 + c.eco.g * 0.03   # 地力记个慢账，别被一季的涨落骗了
            hunt = 1.0
            if c.know.adopted_conf("轮猎") > 0:
                hunt = 0.55                        # 有规矩的人不竭泽而渔
            elif c.months_of_grain < 1.5:
                hunt = 1.8                         # 快饿死的人会拼命捕
            c.eco.step(c.pop, hunt)
            if c.know.adopted_conf("灭狼") > 0:
                c.eco.W *= 0.90                    # 这条看着对，其实在拆地基

        # 2) 产粮
        for c in self.cells.values():
            # 地力随草木走：草被啃光，同样的地打不出同样的粮
            got = c.gran.produce(c.pop, c.eco.soil, c.ling,
                                 land=c.cap * (0.45 + 0.55 * c.eco.soil),
                                 month=self.month)
            c.gran.stock -= got * (1.0 - self.weather)     # 荒年，这一季就是白干
            c.gran.spoil()
            # 仓也有个上限，存不下就烂在场上
            if c.gran.stock > c.pop * 8.0:
                c.gran.stock = c.pop * 8.0

        # 3) 吃：先按规矩吃，吃不下就是缺口（单位都是"人月"）
        for c in self.cells.values():
            ration = 0.88 if c.know.adopted_conf("存粮") > 0 else 1.0
            need = c.pop * c.gran.eat_per * ration / 12.0
            if c.gran.stock >= need:
                c.gran.stock -= need
                c.short = 0.0
            else:
                c.short = need - c.gran.stock
                c.gran.stock = 0.0

        # 4) 运：有余的往不足的流（要路，要时间，一次运不了太多）
        for c in self.cells.values():
            if c.short <= 0:
                continue
            need = c.short
            donors = sorted((x for x in self.cells.values() if x is not c),
                            key=lambda x: -x.months_of_grain)
            for d in donors:
                if need <= 0:
                    break
                if d.months_of_grain < 5:
                    continue
                got = d.gran.export(min(need, d.pop * 3.0))
                c.gran.take_in(got)
                need -= got
            c.short = max(0.0, need)

        # 5) 还不够：这时候才轮到欲望说话。
        #    缺口一样大，欲望权重不同，走的路就不同 —— 有人结队上山，有人连夜逃荒。
        for c in self.cells.values():
            if c.short <= 0:
                continue
            need_month = max(1e-9, c.pop * c.gran.eat_per / 12.0)
            g = desire.gaps(
                food=min(1.0, c.short / need_month),
                safety=min(1.0, c.eco.W / 4.0),
                wealth=1.0 - min(1.0, c.months_of_grain / 6.0),
                rank=max(0.0, min(1.0, c.pop / max(1.0, c.cap) - 0.60)),
                kin=0.15, grudge=0.0, keep=0.0, life=0.0)
            act = desire.top(desire.profile("凡人"), g)["动作"]
            if act == "抢粮":
                target = self._pick_target(c)
                if target is not None:
                    self._raid(c, target)
            elif act == "逃":
                self._flee(c)

        # 6) 人都去哪儿了
        for c in self.cells.values():
            need_month = max(1e-9, c.pop * c.gran.eat_per / 12.0)
            gap = min(1.0, c.short / need_month)          # 0..1，缺口的相对大小
            famine = gap > 0.15                            # 缺口过一成半，才叫饥荒
            dead = 0.0
            if c.short > 0:
                # 缺口一半变成死人（饿不死全部），剩下的人继续熬。short 是人月，也约等于人数
                dead = c.short * 0.45
                c.short = 0.0
                c.starved += dead
                if famine:
                    self.famine_months += 1
            # 狼吃人
            wolf_dead = 0.0
            if c.know.adopted_conf("灭狼") <= 0:
                wolf_dead = c.eco.W * 0.00012 * c.pop
            # 出生：吃不饱就少生，但不是不生 —— 生了才有力气熬过去
            birth_rate = 0.0019
            if c.know.adopted_conf("节育") > 0 and c.months_of_grain < 3:
                birth_rate *= 0.5
            births = c.pop * birth_rate * (1.0 - 0.75 * gap)

            c.pop = max(60.0, c.pop + births - dead - wolf_dead)
            c.deaths += dead + wolf_dead

            # 7) 智者看见了什么
            c.know.observe(
                famine=famine,
                rabbit_crash=c.eco.R < 0.30,
                wolf_kill=(wolf_dead > c.pop * 0.00008),
                press_high=c.months_of_grain < 1.8,
                month=self.month_no,
            )
            # 8) 证伪：采纳之后更糟，就推翻
            if c.know.falsifiable and self.month_no % 6 == 0:
                for rule in list(c.know.adopted):
                    c.know.falsify(rule, worse=self._rule_hurts(c, rule),
                                   month=self.month_no)

    def _wise(self, c: Cell) -> float:
        """人多才有闲人想事。小村子里没有智者。"""
        if self.wise <= 0:
            return 0.0
        return self.wise * min(1.0, c.pop / 8000.0)

    def _rule_hurts(self, c: Cell, rule: str) -> bool:
        if rule == "灭狼":
            # 狼没了兔就炸，兔炸了草就光 —— 地力掉下去，就是这条规矩在拆地基
            return c.soil_ema < 0.50
        if rule == "轮猎":
            return c.eco.R < 0.25
        return False

    def _pick_target(self, c: Cell):
        best, bs = None, 0.0
        for o in self.cells.values():
            if o is c:
                continue
            if o.months_of_grain < 4:
                continue
            s = o.months_of_grain
            if s > bs:
                best, bs = o, s
        return best

    def _flee(self, c: Cell):
        """逃荒：不走就饿死，走还有一条命。走的人不会替你打仗，也不会替你交粮。"""
        if c.short <= 0:
            return
        go = min(c.pop * 0.02, c.short * 0.6)
        if go < 1:
            return
        c.pop -= go
        c.short = max(0.0, c.short - go * 0.5)
        c.fled += int(go)
        self.chronicle.append(
            "%d年%s，%s 粮尽，逃荒 %d 户（约 %d 人）北去，不知下落。"
            % (self.year, MONTH[self.month - 1], c.name, max(1, int(go / 5)), int(go)))

    def _raid(self, a: Cell, b: Cell):
        """抢粮：物资驱动，跟"关系"没关系。
        抢的是粮，不是命 —— 死人是抢粮的代价，不该是目的。"""
        take = min(max(a.short, a.pop / 12.0 * 2.0), b.gran.stock * 0.5)
        # 缺口不到一成半，忍一忍；真到了要饿死人的地步，才肯结队上山。
        if take <= 0 or a.short < a.pop / 12.0 * 0.15:
            return
        b.gran.stock -= take
        a.gran.take_in(take)
        a.short = max(0.0, a.short - take)
        # 死多少，看抢了多少：一个壮丁一趟背二十来斤，死人也按这个量级算
        killed = max(2.0, take * 0.05)
        killed_a = killed * 0.6
        killed_b = killed * 0.4
        b.pop -= killed_b
        a.pop -= killed_a
        a.deaths += killed_a
        b.deaths += killed_b
        a.raids_out += 1
        b.raided += 1
        self.wars += 1
        self.chronicle.append(
            "%d年%s，%s 粮尽，出抢 %s，夺粮 %d 石（够 %d 人吃一月），死 %d 人。"
            % (self.year, MONTH[self.month - 1], a.name, b.name,
               int(take), int(take), int(killed_a + killed_b)))

    def total_pop(self) -> float:
        return sum(c.pop for c in self.cells.values())

    def snapshot(self) -> dict:
        return {"pop": int(self.total_pop()), "wars": self.wars,
                "famine_months": self.famine_months,
                "cells": {n: {"pop": int(c.pop), "g": round(c.eco.g, 2),
                              "R": round(c.eco.R, 2), "W": round(c.eco.W, 2),
                              "grain": round(c.gran.stock, 1),
                              "rules": sorted(c.know.adopted)}
                          for n, c in self.cells.items()}}


def run(seed=1, years=120, wise=0.0, falsifiable=True):
    w = EcoWorld(seed, wise=wise, falsifiable=falsifiable)
    while w.year <= years:
        w.advance_month()
    return w