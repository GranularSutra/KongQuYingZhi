# -*- coding: utf-8 -*-
"""背景层：世界自己转，不问玩家。

设计上最要紧的一条：**三套随机流彻底分开**
    W 世界流    —— 天灾、战争、秘境、灵脉漂移
    P 个人流    —— 遭遇、突破、伤势
    T 传闻流    —— 延迟与失真

如果共用一条流，玩家多走一步就会把世界的骰子挤位，世界立刻围着玩家转 ——
这就是"保真"最隐蔽的死法。分开之后，玩家挂机一年和闭关一年，
世界走的仍然是同一条线；玩家的手只通过明确通道（杀人、劫货、救人）改世界。
"""
import math
import random
from typing import Dict, List, Optional

MONTH_NAME = ["正月", "二月", "三月", "四月", "五月", "六月",
              "七月", "八月", "九月", "十月", "冬月", "腊月"]


class Region:
    __slots__ = ("name", "ling", "danger", "pop", "owner", "base_ling", "chaos",
                 "cap", "base_cap")

    def __init__(self, name, ling, danger, pop, owner, cap=0):
        self.name = name
        self.ling = ling
        self.base_ling = ling
        self.danger = danger
        self.pop = pop
        self.owner = owner
        self.chaos = 0.0     # 0..1，战乱/灾荒留下的余波，影响物价与危险
        # 承载：这块地能养多少人。人口/承载 > 1 就是过载
        self.base_cap = float(cap if cap > 0 else pop)
        self.cap = float(cap if cap > 0 else pop)

    @property
    def press(self) -> float:
        """过载系数。1.0 是刚好够吃，1.5 是三个人分两个人的饭。"""
        return self.pop / max(1.0, self.cap)

    def __repr__(self):
        return "Region(%s)" % self.name


class World:
    """一个会自己变的世界。玩家只是里面一个人。"""

    def __init__(self, tables, seed: int = 1):
        self.tables = tables
        self.seed = seed
        self.rng_w = random.Random(seed * 7919 + 13)     # 世界流
        self.rng_t = random.Random(seed * 104729 + 7)    # 传闻流
        self.year = 1
        self.month = 1
        self.month_no = 1

        self.regions: Dict[str, Region] = {}
        for r in tables["区域"].rows:
            self.regions[r.name] = Region(r.name, r.i("灵脉"), r.i("危险"),
                                          r.i("人口"), r.s("归属"), r.i("承载"))

        self.factions: Dict[str, dict] = {}
        for r in tables["势力"].rows:
            self.factions[r.name] = {
                "道": r.s("道"), "战力基准": r.i("战力"), "灵石": r.i("灵石"),
                "野心": r.i("野心"), "战力": float(r.i("战力")),
                "陨落": 0, "扩张": 0,
            }
        self.relations: Dict[tuple, int] = {}
        names = list(self.factions)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                v = {"正": 10, "邪": -20, "中": 0, "散": -5}
                self.relations[(a, b)] = v[self.factions[a]["道"]] + v[self.factions[b]["道"]]
                self.relations[(b, a)] = self.relations[(a, b)]

        self.rumors: List[dict] = []      # 全部传闻（带到达时间）
        self.chronicle: List[str] = []    # 世界编年史（只记大事）
        self.tide_phase = self.rng_w.random()
        self.wars = 0
        self.deaths = 0                   # 凡人死（灾荒/战乱）
        self.last_tide = 1.0
        self.lunar = 1.0                  # 灵气潮汐系数

    # ---------------- 时间 ----------------
    def advance_month(self):
        self.month += 1
        self.month_no += 1
        if self.month > 12:
            self.month = 1
            self.year += 1
        self._settle_month()
        if self.month == 1:
            self._settle_year()

    def date_text(self) -> str:
        return "第%d年 %s" % (self.year, MONTH_NAME[self.month - 1])

    # ---------------- 月度 ----------------
    def _tide(self) -> float:
        # 12 年一个周期的灵气潮汐：0.75 ~ 1.25
        p = (self.month_no % 144) / 144.0
        return 0.75 + 0.5 * (0.5 + 0.5 * math.sin(2 * math.pi * (p + self.tide_phase)))
        # 0.75..1.25

    def _settle_month(self):
        self.lunar = self._tide()
        for r in self.regions.values():
            # 灵脉缓慢漂移，回归基准
            drift = (r.base_ling - r.ling) * 0.02 + self.rng_w.uniform(-0.4, 0.4)
            r.ling = max(5.0, min(100.0, r.ling + drift))
            # 地力随灵脉走：灵脉枯了，同样的地养不起同样的人
            r.cap = r.base_cap * (0.85 + r.ling / 100.0 * 0.30)
            press = r.press
            # 人口：灵脉养人，危险与人祸杀人，**承载是硬天花板**
            rate = 0.0016 + r.ling / 120000.0 - r.danger / 260000.0 - r.chaos * 0.004
            if press > 1.0:
                # 过载：多出来的人没有饭吃。不是天灾，是算术
                rate -= (press - 1.0) * 0.010
                r.chaos = min(1.0, r.chaos + (press - 1.0) * 0.010)
                r.danger = min(100.0, r.danger + (press - 1.0) * 0.25)
            before = r.pop
            r.pop = r.pop * (1 + rate)
            if r.pop < 200:
                r.pop = 200
            self.deaths += max(0, int(before - r.pop))
            r.chaos = max(0.0, r.chaos * 0.94)
            # 危险度被围猎/清理缓慢压低
            r.danger = max(3.0, r.danger - 0.02 + self.rng_w.uniform(-0.25, 0.25))

        for f in self.factions.values():
            inc = self.faction_income(f) * 0.9
            f["灵石"] += inc

    def faction_regions(self, name: str) -> List[Region]:
        return [r for r in self.regions.values() if r.owner == name]

    def faction_income(self, f: dict) -> int:
        name = None
        for k, v in self.factions.items():
            if v is f:
                name = k
                break
        if name is None:
            return 0
        return int(sum(r.pop * (0.5 + r.ling / 100.0) for r in self.faction_regions(name)) / 9000.0)

    def power(self, name: str) -> float:
        f = self.factions[name]
        land = self.faction_regions(name)
        ling = sum(r.ling for r in land) * 0.22
        return f["战力基准"] * (0.55 + 0.06 * len(land)) + ling + f["灵石"] / 400.0

    # ---------------- 年度 ----------------
    def _settle_year(self):
        for name, f in self.factions.items():
            f["战力"] = self.power(name)

        # 势力关系随道不同缓慢回归
        for (a, b), v in list(self.relations.items()):
            base = -20 if (self.factions[a]["道"] == "邪") != (self.factions[b]["道"] == "邪") else 0
            self.relations[(a, b)] = int(v + (base - v) * 0.15)

        # 战争：关系差 + 实力差 + 野心
        names = list(self.factions)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                self._maybe_war(a, b)

        self._world_event()

        # 凡人死了要有人把话传出去
        self._push_rumor("%s，天下人口 %s 万。" % (self.date_text(),
                         "{:,}".format(int(self.total_pop() / 10000))), "见闻", 3, 0.9)

    def faction_press(self, name: str) -> float:
        """一个势力最紧张的那块地有多紧张。
        不用平均值 —— 平均值会把'青牛村已经饿死人'摊平掉。"""
        land = self.faction_regions(name)
        if not land:
            return 0.0
        return max(r.press for r in land)

    def _maybe_war(self, a: str, b: str):
        """战争不是因为"关系不好"，关系不好只是它浮上来的形状。
        底因是承载：人多、地少、粮不够分，就必须有人死。
        —— 汉武帝外征，杨广修河，都不是因为恨谁。"""
        rel = self.relations[(a, b)]
        pa, pb = self.power(a), self.power(b)
        amb = (self.factions[a]["野心"] + self.factions[b]["野心"]) / 200.0
        press_a, press_b = self.faction_press(a), self.faction_press(b)
        hunger = max(press_a, press_b)
        # 谁更饿，谁更想打
        attacker = a if press_a >= press_b else b
        defender = b if attacker == a else a
        # 不饿、关系也还过得去 —— 不打。这是底线，先于一切利益计算。
        if hunger < 1.02 and rel > -18:
            return
        ratio = max(pa, pb) / max(1.0, min(pa, pb))
        chance = ((hunger - 1.0) * 2.2          # 饿：主因
                  + amb * 0.15                   # 野心：放大器
                  + max(0.0, -rel - 10) / 260.0  # 旧怨：点火
                  + max(0.0, ratio - 1.2) * 0.8) # 能打赢：动手的底气
        if chance <= 0 or self.rng_w.random() > chance:
            return
        win, lose = (a, b) if pa >= pb else (b, a)
        lands = self.faction_regions(lose)
        if not lands:
            return
        target = max(lands, key=lambda r: r.ling)
        target.owner = win
        self.factions[win]["扩张"] += 1
        self.factions[lose]["灵石"] = int(self.factions[lose]["灵石"] * 0.6)
        self.factions[win]["灵石"] += int(self.factions[lose]["灵石"] * 0.3)
        target.chaos = 0.8
        target.pop *= 0.86
        target.danger = min(100.0, target.danger + 12)
        # 打仗要死人，两边都死。这一条才是"释放压力"的机制本身。
        loss_kill = 0
        for name in (win, lose):
            for r in self.faction_regions(name):
                dead = int(r.pop * 0.03)
                r.pop -= dead
                loss_kill += dead
        self.deaths += loss_kill
        self.wars += 1
        line = "%s，%s 与 %s 交兵（%s 方人多地薄，%s），%s 败，%s 归 %s，死 %d。"
        line = line % (self.date_text(), win, lose,
                       attacker, "%.2f 人/份粮" % hunger,
                       lose, target.name, win, loss_kill)
        self.chronicle.append(line)
        self._push_rumor(line, "战报", self.rng_t.randint(1, 4),
                         0.75 if self.factions[lose]["道"] == "邪" else 0.85)
        for key in list(self.relations):
            if lose in key:
                self.relations[key] = min(40, self.relations[key] + 6)

    def _world_event(self):
        roll = self.rng_w.random()
        if roll < 0.16:
            r = self.rng_w.choice(list(self.regions.values()))
            loss = int(r.pop * self.rng_w.uniform(0.03, 0.12))
            r.pop -= loss
            r.chaos = min(1.0, r.chaos + 0.5)
            line = "%s，%s 大旱，死 %d 人，流民四散。" % (self.date_text(), r.name, loss)
            self.chronicle.append(line)
            self._push_rumor(line, "天灾", self.rng_t.randint(1, 5), 0.7)
            self.deaths += loss
        elif roll < 0.26:
            r = self.rng_w.choice(list(self.regions.values()))
            r.danger = min(100.0, r.danger + self.rng_w.uniform(6, 18))
            line = "%s，%s 妖兽成群，行商绝迹。" % (self.date_text(), r.name)
            self.chronicle.append(line)
            self._push_rumor(line, "凶险", self.rng_t.randint(1, 3), 0.8)
        elif roll < 0.33:
            line = "%s，有元婴修士坐化，天现异色，其宗门闭山。" % self.date_text()
            self.chronicle.append(line)
            self._push_rumor(line, "大事", 2, 0.5)
        elif roll < 0.40:
            r = self.rng_w.choice(list(self.regions.values()))
            r.ling = min(100.0, r.ling + self.rng_w.uniform(5, 15))
            line = "%s，%s 地脉忽振，灵气大涨。" % (self.date_text(), r.name)
            self.chronicle.append(line)
            self._push_rumor(line, "机缘", 1, 0.85)

    # ---------------- 传闻 ----------------
    def _push_rumor(self, text: str, kind: str, delay: int, cred: float):
        self.rumors.append({
            "text": text, "kind": kind,
            "at": self.month_no + max(0, delay),
            "cred": cred,
            "origin": self.month_no,
        })

    def rumors_due(self, since: int) -> List[dict]:
        return [r for r in self.rumors if since < r["at"] <= self.month_no]

    # ---------------- 对玩家开放的口径 ----------------
    def price_index(self, region: Region) -> float:
        """物价：人少、战乱、危险都推高。玩家能直接感到世界在变。"""
        scarcity = 1.6 - min(1.2, region.pop / 40000.0)
        return max(0.6, 0.8 + scarcity + region.chaos + region.danger / 300.0)

    def total_pop(self) -> float:
        return sum(r.pop for r in self.regions.values())

    def snapshot(self) -> dict:
        return {
            "year": self.year,
            "pop": int(self.total_pop()),
            "wars": self.wars,
            "deaths": self.deaths,
            "lings": {k: round(v.ling, 1) for k, v in self.regions.items()},
            "press": {k: round(v.press, 3) for k, v in self.regions.items()},
            "owners": {k: v.owner for k, v in self.regions.items()},
            "powers": {k: round(self.power(k), 1) for k in self.factions},
            "wealth": {k: int(v["灵石"]) for k, v in self.factions.items()},
        }

    # ---------------- 个人行为落到世界 ----------------
    def personal_impact(self, region: Region, pop: int = 0, danger: float = 0.0,
                        chaos: float = 0.0, faction: Optional[str] = None,
                        wealth: int = 0, power: float = 0.0,
                        ling: float = 0.0) -> bool:
        """玩家做的事必须真的改世界数字，否则就是两张皮。返回是否改动。"""
        touched = False
        if ling:
            region.ling = max(5.0, min(100.0, region.ling + ling))
            touched = True
        if pop:
            region.pop = max(50.0, region.pop + pop)
            touched = touched or pop != 0
        if danger:
            region.danger = max(3.0, min(100.0, region.danger + danger))
            touched = touched or danger != 0
        if chaos:
            region.chaos = max(0.0, min(1.0, region.chaos + chaos))
            touched = touched or chaos != 0
        if faction and wealth:
            self.factions[faction]["灵石"] = max(0, self.factions[faction]["灵石"] + wealth)
            touched = True
        if faction and power:
            self.factions[faction]["战力基准"] = max(5.0, self.factions[faction]["战力基准"] + power)
            touched = True
        return touched