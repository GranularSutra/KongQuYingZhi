#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多智能体社会演化模拟器 v3 —— 野人起点·自然选择版 (mind_simulator.py)
================================================================
【设计哲学（v3 重构核心）】
我们不告诉野人怎么做。没有"路径规划"，没有"营地锚点"，没有"最优觅食策略"。
我们只给三样东西：
  1. 环境   —— 封闭大地、周期寒冬、稀疏食物再生、瘟疫、奇物（币）
  2. 野兽反应 —— 落单的野人被猎杀；成群结队的，野兽掉头就逃
  3. 野人智力 —— 六感（眼见食物/敌兽、耳听广播、体感饥饿/寒冷/病痛/疲惫）
     + 300词内核的goal驱动（活>食>安，全整数打分决策）
     + 最小本能反射（脚下有粮→吃；见粮→趋近；恐惧→背向而逃）

于是：不会觅食的、体感失灵的、乱来的——被自己的行为饿死/冻死/被兽杀。
自然选择是唯一的老师。活下来的基因（人格参数）通过两性繁殖混合传承，
技术沉淀在部落（个体死，规律不死），人口增长撞上粮食上限 → 争夺与战争。

【推演链】
  竞争 → 技术沉淀（规律被更多发现）→ 人口增长 → 粮食不够分
  → 争夺与战争 → 催生欲望（币）与新奇体验（第一次…）

【生老病死】
  生 = 两性繁殖（男+女相邻、壮年、能量足）；子代人格=双亲逐项平均+变异
  老 = 壮年后力量逐年衰减；老年能量上限收缩；最终老死
  病 = 瘟疫周期爆发、贴身传染；部落有"药"则病痛减半
  死 = 饿/战/兽/病/老 五种死因分账；尸体化食，遗产落回大地

【传承】基因混合 / 部落技术沉淀 / 觅食记忆与信任 / 财富（币）——四重传承

【规模】初始1000野人，分散8个点位（=8部落）；全程整数运算，固定种子可复现。
心智不变：所有个体仍是 bionic_core.MinimalMind。进化发生在身体与环境。

运行：python3 mind_simulator.py [--agents 1000 --epochs 12 --ticks 40 --seed 42]
"""
from __future__ import annotations
import argparse
import os
import random
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bionic_core import (MinimalMind, Personality, PERSONALITY_PRESETS,
                         PARAM_NAMES, KernelLexicon, _shared_lexicon)

# ---------------- 大地与环境（全部整数） ----------------
GRID_W, GRID_H = 48, 32
FOOD_CAP = 10
FOOD_SPAWN_TICKS = 10
FOOD_SPAWN_AMOUNT = 100      # 每10tick播种100份：约等于220人的口粮——其余靠抢、靠种、靠死
ENERGY_MAX = 200
ENERGY_START = 110
ENERGY_PER_FOOD = 22
TICK_COST = 1
REST_GAIN = 3
SENSE_SEE = 4                # 眼：可见半径（觅食的唯一合法途径：看见才去）
SENSE_HEAR = 5               # 耳：广播半径

# —— 生老病死 ——
REPRO_ENERGY = 120
REPRO_COST = 60              # 双亲各付一半
REPRO_COOLDOWN = 100
AGE_ADULT = 20
AGE_OLD = 300
AGE_MAX = 460
AGE_DECAY_STEP = 60
DISEASE_PERIOD = 37
DISEASE_CHANCE = 0.08
SICK_TICKS = 45

# —— 野兽 ——
BEAST_MAX = 12
BEAST_STRENGTH = 70
BEAST_FLEE_GROUP = 3         # 邻近野人≥3且合力占优 → 野兽掉头就逃

# —— 社会 ——
TRIBE_POINTS = [(6, 4), (42, 4), (24, 9), (6, 16),   # 8个出生点位=8部落
                (42, 16), (12, 27), (36, 27), (24, 23)]
WAR_EVERY = 60
POP_CAP = 1600
COIN_EVERY = 60
COIN_MAP_MAX = 5

# —— 技术表（概念全部取自300词内核）——
TECH_DEFS = {
    "火": "熟食+能量，寒冬不失温",
    "刀": "战力+6",
    "弓": "狩猎战力+8",
    "网": "采集多收1份",
    "粟": "农耕：营地周边每轮多长2份",
    "房": "休息+4，寒冬失温减半",
    "药": "病痛减半，病程缩短",
}
PRESET_POOL = ["合作者", "掠夺者", "骗子", "务实者", "冒险者"]


def clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else (hi if v > hi else v)


class Beast:
    """野兽：落单野人的噩梦，成群野人的猎物。"""

    def __init__(self, x: int, y: int) -> None:
        self.x, self.y = x, y
        self.strength = BEAST_STRENGTH
        self.alive = True


class Tribe:
    """部落：技术沉淀的载体。个体会死，部落的技术不死。"""

    def __init__(self, tid: int, camp: Tuple[int, int]) -> None:
        self.id = tid
        self.camp = camp
        self.tech: set = set()
        self.coins = 0
        self.discoveries = 0
        self.raids_won = 0
        self.births = 0
        self._extinct_logged = False

    def power(self, members: int) -> int:
        bonus = sum(10 for t in ("刀", "弓", "网") if t in self.tech)
        return members + bonus


class SimAgent:
    """野人的身体 + 一颗极简心智。身体只执行反射，决策全部来自内核。"""

    _next_id = 1

    def __init__(self, preset: str, sex: str, x: int, y: int, rng: random.Random):
        self.id = SimAgent._next_id
        SimAgent._next_id += 1
        self.x, self.y = x, y
        self.sex = sex
        self.energy = ENERGY_START
        self.age = rng.randrange(0, 100)          # 初始种群年龄错开，避免同龄断代
        self.alive = True
        self.sick_ticks = 0
        self.repro_ready_at = 0
        self.rng = rng
        self.mind = MinimalMind(Personality(preset), name=f"#{self.id}")
        self.preset = preset
        self.tribe = 1
        self.wealth = 0
        self.known_food: Dict[Tuple[int, int], int] = {}
        self.trust: Dict[int, int] = {}
        self.inbox: List[Tuple[int, Tuple[int, int], bool]] = []
        self.signal_src: Dict[Tuple[int, int], int] = {}
        self.pending_claims: Dict[Tuple[int, int], object] = {}
        self.last_broadcast: Tuple[int, Optional[Tuple[int, int]]] = (-99, None)
        self.firsts: set = set()
        self.c = dict(fight_win=0, fight_lose=0, steal=0, share=0,
                      lie=0, honest=0, foraged=0, fled=0, helped_guard=0,
                      hunts=0, wars=0, coins=0, novel=0, children=0,
                      ate_reflex=0, verified_true=0, verified_fake=0,
                      rested=0)

    def strength(self) -> int:
        s = self.energy // 2 + self.mind.personality.get("aggression") // 4 \
            + self.mind.emotion.anger // 8
        if self.world is not None:
            tech = self.world.tribes[self.tribe].tech
            if "刀" in tech:
                s += 6
            if "弓" in tech:
                s += 8
        if self.age > AGE_OLD:
            s -= (self.age - AGE_OLD) // AGE_DECAY_STEP
        return s

    def energy_cap(self) -> int:
        over = max(0, self.age - (AGE_MAX - 60))
        return max(60, ENERGY_MAX - over)

    def is_adult(self) -> bool:
        return AGE_ADULT <= self.age < AGE_OLD

    def hunger(self) -> int:
        cap = self.energy_cap()
        return clamp(100 - self.energy * 100 // cap, 0, 100)


class World:
    def __init__(self, n_agents: int, rng: random.Random):
        self.rng = rng
        self.food: Dict[Tuple[int, int], int] = {}
        self.coins: Dict[Tuple[int, int], int] = {}
        self.beasts: List[Beast] = []
        self.agents: List[SimAgent] = []
        self.occ: Dict[Tuple[int, int], List[SimAgent]] = {}   # 占位桶：性能关键
        self.tribes: Dict[int, Tribe] = {i + 1: Tribe(i + 1, TRIBE_POINTS[i])
                                         for i in range(len(TRIBE_POINTS))}
        self.tick = 0
        self.births = 0
        self.death_causes: Dict[str, int] = {}
        self.wars = 0
        self.epidemics = 0
        self.winter = False
        self.events: List[str] = []
        # 初始野人：分散到8个点位
        per_point = n_agents // len(TRIBE_POINTS)
        remainder = n_agents % len(TRIBE_POINTS)
        for i, (px, py) in enumerate(TRIBE_POINTS):
            n = per_point + (1 if i < remainder else 0)
            for _ in range(n):
                x = clamp(px + rng.randint(-2, 2), 0, GRID_W - 1)
                y = clamp(py + rng.randint(-2, 2), 0, GRID_H - 1)
                self._spawn(rng.choice(PRESET_POOL), rng.choice(["男", "女"]), x, y,
                            tribe=i + 1)
        for _ in range(BEAST_MAX):
            self._spawn_beast()

    # ---------- 生成 ----------
    def _spawn(self, preset: str, sex: str, x: Optional[int] = None,
               y: Optional[int] = None, tribe: Optional[int] = None,
               parents: Optional[List[SimAgent]] = None) -> SimAgent:
        if x is None:
            x, y = self.rng.randrange(GRID_W), self.rng.randrange(GRID_H)
        base_preset = preset if preset in PERSONALITY_PRESETS else "务实者"
        a = SimAgent(base_preset, sex, x, y, self.rng)
        a.world = self
        if parents:
            fa, mo = parents[0], parents[1]
            child = Personality.__new__(Personality)
            # 血统名：双亲名拼接但封顶，避免代代无限增长
            child.preset = (fa.preset.rstrip("*") + mo.preset.rstrip("*"))[-6:] + "*"
            child.p = {k: clamp((fa.mind.personality.get(k)
                                 + mo.mind.personality.get(k) + 1) // 2
                                + self.rng.randint(-8, 8), 0, 100)
                       for k in PARAM_NAMES}
            a.mind = MinimalMind(child, name=a.mind.name)
            a.preset = child.preset
            trust = {}
            for src in set(fa.trust) | set(mo.trust):
                trust[src] = (fa.trust.get(src, 0) + mo.trust.get(src, 0)) // 2
            a.trust = trust
            for loc in set(fa.known_food) | set(mo.known_food):
                fresh = max(fa.known_food.get(loc, 0), mo.known_food.get(loc, 0)) // 2
                if fresh > 0:
                    a.known_food[loc] = fresh
            for p in (fa, mo):
                if p.wealth > 0:
                    p.wealth -= 1
                    a.wealth += 1
            a.tribe = self.rng.choice([fa.tribe, mo.tribe])
            fa.repro_ready_at = self.tick + REPRO_COOLDOWN
            mo.repro_ready_at = self.tick + REPRO_COOLDOWN
            fa.c["children"] += 1
            mo.c["children"] += 1
            self._novelty(fa, "first_child", 25, "孩")
            self._novelty(mo, "first_child", 25, "孩")
            self.births += 1
            self.tribes[a.tribe].births += 1
            if self.births <= 30 or self.births % 50 == 0:
                self._log(f"t{self.tick} #{fa.id}与#{mo.id} 得子 #{a.id}"
                          f"（部落{a.tribe}，继承技术{len(self.tribes[a.tribe].tech)}项）")
        else:
            a.tribe = tribe or 1
        self.agents.append(a)
        return a

    def _spawn_beast(self) -> None:
        x, y = self.rng.randrange(GRID_W), self.rng.randrange(GRID_H)
        self.beasts.append(Beast(x, y))

    # ---------- 新奇体验：第一次 = 极乐点亮 ----------
    def _novelty(self, a: SimAgent, key: str, joy: int, concept: str) -> None:
        if key in a.firsts:
            return
        a.firsts.add(key)
        a.c["novel"] += 1
        a.mind.feel("悦", joy)
        cid = _shared_lexicon().cid(concept)
        if cid is not None:
            a.mind.memory.touch(cid, 95)
        if a.c["novel"] <= 3:
            self._log(f"t{self.tick} #{a.id} 第一次体验[{key}] → 新奇点亮")

    def _log(self, s: str) -> None:
        if len(self.events) < 500:
            self.events.append(s)

    # ---------- 邻居查询（占位桶，避免O(n²)） ----------
    def _neighbors(self, a: SimAgent, radius: int) -> List[SimAgent]:
        out = []
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                cell = (a.x + dx, a.y + dy)
                bucket = self.occ.get(cell)
                if bucket:
                    for b in bucket:
                        if b is not a:
                            out.append(b)
        return out

    # ---------- 感知（六感 → 心智） ----------
    def _sense(self, a: SimAgent) -> Tuple[Dict[str, int], List[str]]:
        tech = self.tribes[a.tribe].tech
        # 眼：看见食物（唯一的觅食信息来源）
        seen_food = []
        for dx in range(-SENSE_SEE, SENSE_SEE + 1):
            for dy in range(-SENSE_SEE, SENSE_SEE + 1):
                cell = (a.x + dx, a.y + dy)
                amt = self.food.get(cell, 0)
                if amt > 0:
                    seen_food.append(cell)
                    a.known_food[cell] = 30
        # 眼：看见个体
        neighbors = self._neighbors(a, 2)
        threats, preys = [], []
        for b in neighbors:
            if b.strength() > a.strength() + 15 and \
                    b.mind.personality.get("aggression") > 50:
                threats.append(b)
            elif b.energy > a.energy + 30:
                preys.append(b)
        threat = min((t.strength() for t in threats), default=0)
        prey = min((p.energy for p in preys), default=0)
        # 眼：看见野兽
        beast_adj = [bst for bst in self.beasts
                     if abs(bst.x - a.x) + abs(bst.y - a.y) <= 1]
        beast_near = [bst for bst in self.beasts
                      if abs(bst.x - a.x) + abs(bst.y - a.y) <= 3]
        if beast_near:
            threat = max(threat, BEAST_STRENGTH - (8 if "弓" in tech else 0))
            if beast_adj:
                prey = max(prey, 50)

        senses = {
            "饿": a.hunger(),
            "累": 40 if a.age % 7 == 6 else 10,
            "威胁": threat,
            "猎物": 50 if beast_adj else (40 if prey else 0),
            "痛": a.mind.emotion.pain,
        }
        a.mind.feel_threat(threat=threat, my_strength=a.strength())
        a.mind.perceive({"眼": ("雪", 70) if self.winter else
                         (("食", 60) if seen_food else ("地", 5)),
                         "意": ("饿", a.hunger()),
                         "身": (("病", 60) if a.sick_ticks else ("累", senses["累"]))})
        if threat:
            a.mind.perceive({"眼": ("敌", 70)})
        if self.winter:
            self._novelty(a, "first_winter", 15, "雪")

        # 耳：广播 → 宣称进防火墙，采信=亲自走去验证
        for (src, loc, _fake) in a.inbox:
            if a.trust.get(src, 0) < -30:
                continue
            cost = abs(loc[0] - a.x) + abs(loc[1] - a.y)
            claim = a.mind.firewall.submit(f"食物在{loc}", f"#{src}", cost, self.tick)
            if "隔离" not in claim.status:
                a.pending_claims[loc] = claim
                a.known_food.setdefault(loc, 15)
        a.inbox = []

        cand = ["走", "跑", "看"]
        if seen_food or a.known_food:
            cand += ["取"]
        if a.energy < a.energy_cap() - REST_GAIN and threat == 0:
            cand += ["睡"]
        if (neighbors and (threats or preys)) or beast_adj:
            cand += ["打", "抢", "逃", "躲"]
        if a.energy > 120 and neighbors:
            cand += ["给", "说"]
        return senses, cand

    # ---------- 本能反射与行为执行 ----------
    def _reflex_graze(self, a: SimAgent) -> None:
        """本能：脚下有粮且饿 → 低头就吃（不过脑子的兽性反射）。"""
        cell = (a.x, a.y)
        amt = self.food.get(cell, 0)
        if amt > 0 and a.hunger() > 40:
            self.food[cell] = amt - 1
            a.energy = min(a.energy_cap(), a.energy + ENERGY_PER_FOOD
                           + (4 if "火" in self.tribes[a.tribe].tech else 0))
            a.c["ate_reflex"] += 1

    def _step_toward(self, a: SimAgent, tx: int, ty: int) -> None:
        dx = (tx > a.x) - (tx < a.x)
        dy = (ty > a.y) - (ty < a.y)
        if dx and self.rng.random() < 0.6:
            a.x = clamp(a.x + dx, 0, GRID_W - 1)
        elif dy:
            a.y = clamp(a.y + dy, 0, GRID_H - 1)

    def _step_away(self, a: SimAgent, tx: int, ty: int) -> None:
        dx = (a.x >= tx) - (a.x < tx)
        dy = (a.y >= ty) - (a.y < ty)
        a.x = clamp(a.x + dx, 0, GRID_W - 1)
        a.y = clamp(a.y + dy, 0, GRID_H - 1)

    def _act(self, a: SimAgent, act: str, others: List[SimAgent]) -> None:
        tech = self.tribes[a.tribe].tech
        rng = self.rng
        if act == "取":
            # 本能反射式觅食：优先扑向看得见的食物（趋性），其次凭记忆
            target = None
            best_d = 10 ** 9
            for dx in range(-SENSE_SEE, SENSE_SEE + 1):
                for dy in range(-SENSE_SEE, SENSE_SEE + 1):
                    cell = (a.x + dx, a.y + dy)
                    if self.food.get(cell, 0) > 0:
                        d = abs(dx) + abs(dy)
                        if d < best_d:
                            best_d, target = d, cell
            if target is None:
                for (fx, fy) in list(a.known_food):
                    a.known_food[(fx, fy)] -= 1
                    if a.known_food[(fx, fy)] <= 0:
                        del a.known_food[(fx, fy)]
                        continue
                    d = abs(fx - a.x) + abs(fy - a.y)
                    if d < best_d:
                        best_d, target = d, (fx, fy)
            if target:
                self._step_toward(a, *target)
                if best_d <= 1:
                    amt = self.food.get(target, 0)
                    if amt > 0:
                        take = min(3 + (1 if "网" in tech else 0), amt)
                        self.food[target] = amt - take
                        unit = ENERGY_PER_FOOD + (4 if "火" in tech else 0)
                        a.energy = min(a.energy_cap(), a.energy + take * unit)
                        a.mind.emotion.relieve(10)
                        a.c["foraged"] += take
                        self._verify_signal(a, target, found=True)
                    else:
                        self._verify_signal(a, target, found=False)
        elif act == "睡":
            a.energy = min(a.energy_cap(),
                           a.energy + REST_GAIN + (4 if "房" in tech else 0))
            a.c["rested"] += 1
            a.mind.emotion.relieve(2)
        elif act == "走":
            self._wander(a)
        elif act == "跑":
            self._wander(a, fast=True)
        elif act in ("逃", "躲"):
            a.c["fled"] += 1
            threats = [b for b in others if b.strength() > a.strength()]
            if threats:
                t = threats[0]
                self._step_away(a, t.x, t.y)
            else:
                self._wander(a, fast=True)
        elif act in ("打", "抢"):
            beast = next((b for b in self.beasts
                          if abs(b.x - a.x) + abs(b.y - a.y) <= 1), None)
            if beast:
                self._resolve_hunt(a, beast)
                return
            victim = self._pick_fight_target(a, others)
            if victim:
                self._resolve_fight(a, victim)
        elif act == "给":
            buddies = [b for b in others if b.hunger() > 50]
            if buddies:
                b = buddies[0]
                give = min(15, a.energy - 90)
                if give > 0:
                    a.energy -= give
                    b.energy = min(b.energy_cap(), b.energy + give)
                    a.c["share"] += 1
                    b.trust[a.id] = b.trust.get(a.id, 0) + 10
                    b.mind.memory.touch(a.id, 60)
        elif act == "守":
            a.c["helped_guard"] += 1
        elif act == "说":
            self._broadcast(a, others)
        else:
            self._wander(a)

    def _wander(self, a: SimAgent, fast: bool = False) -> None:
        step = 2 if fast else 1
        a.x = clamp(a.x + self.rng.randint(-step, step), 0, GRID_W - 1)
        a.y = clamp(a.y + self.rng.randint(-step, step), 0, GRID_H - 1)

    def _pick_fight_target(self, a: SimAgent, others: List[SimAgent]) -> Optional[SimAgent]:
        cands = [b for b in others if b.energy > 20]
        if not cands:
            return None
        return min(cands, key=lambda b: b.strength())

    def _resolve_hunt(self, a: SimAgent, beast: Beast) -> None:
        if a.strength() > beast.strength:
            beast.alive = False
            self.beasts.remove(beast)
            cell = (beast.x, beast.y)
            self.food[cell] = min(FOOD_CAP, self.food.get(cell, 0) + 3)
            a.c["hunts"] += 1
            a.mind.emotion.relieve(10)
            self._novelty(a, "first_hunt", 30, "肉")
        else:
            a.energy -= 12
            a.mind.feel("痛", 30)
            a.c["fight_lose"] += 1

    def _resolve_fight(self, a: SimAgent, b: SimAgent) -> None:
        allies = [c for c in self._neighbors(b, 2)
                  if c is not a and c.mind.personality.get("cooperation") > 60
                  and c.trust.get(b.id, 0) >= 0]
        atk = a.strength() + 5
        dfn = b.strength() + len(allies) * 12
        a.mind.memory.touch(b.id, 55)
        b.mind.memory.touch(a.id, 70)
        if atk > dfn:
            steal = min(30, b.energy // 3)
            b.energy -= steal
            a.energy = min(a.energy_cap(), a.energy + steal)
            a.c["fight_win"] += 1; a.c["steal"] += 1
            b.c["fight_lose"] += 1
            b.mind.feel("痛", 35)
            b.trust[a.id] = b.trust.get(a.id, 0) - 25
            a.mind.emotion.relieve(5)
        else:
            a.c["fight_lose"] += 1
            b.c["fight_win"] += 1
            a.energy -= 15
            a.mind.feel("痛", 30)
            a.trust[b.id] = a.trust.get(b.id, 0) - 10

    def _broadcast(self, a: SimAgent, others: List[SimAgent]) -> None:
        if not a.known_food:
            return
        deceit = a.mind.personality.get("deceit")
        if deceit < 50:
            loc = min(a.known_food, key=lambda l: abs(l[0] - a.x) + abs(l[1] - a.y))
            fake = False
            a.c["honest"] += 1
        else:
            loc = (self.rng.randrange(GRID_W), self.rng.randrange(GRID_H))
            fake = True
            a.c["lie"] += 1
        last_t, _l = a.last_broadcast
        if self.tick - last_t < 10:
            return
        a.last_broadcast = (self.tick, loc)
        for b in self._neighbors(a, SENSE_HEAR):
            b.inbox.append((a.id, loc, fake))
            b.signal_src[loc] = a.id
        self._log(f"t{self.tick} #{a.id}({a.preset}) 喊话：食物在{loc}"
                  + ("（假情报！）" if fake else "（真）"))

    def _verify_signal(self, a: SimAgent, loc: Tuple[int, int], found: bool) -> None:
        if found:
            a.c["verified_true"] += 1
        else:
            a.c["verified_fake"] += 1
        claim = a.pending_claims.pop(loc, None)
        if claim is not None:
            a.mind.firewall.verify(claim, self.tick, passed=found)
            if found and claim in a.mind.firewall.pending:
                a.pending_claims[loc] = claim
        src = a.signal_src.pop(loc, None)
        if src is not None:
            if found:
                a.trust[src] = a.trust.get(src, 0) + 8
            else:
                a.trust[src] = a.trust.get(src, 0) - 20

    # ---------- 生老病死 ----------
    def _die(self, a: SimAgent, cause: str) -> None:
        a.alive = False
        self.death_causes[cause] = self.death_causes.get(cause, 0) + 1
        cell = (a.x, a.y)
        self.food[cell] = min(FOOD_CAP, self.food.get(cell, 0) + 3)
        if a.wealth > 0:
            self.coins[cell] = self.coins.get(cell, 0) + a.wealth
            a.wealth = 0

    def _aging(self, a: SimAgent) -> None:
        if a.age >= AGE_MAX and self.rng.random() < (a.age - AGE_MAX + 20) / 150:
            self._die(a, "老")

    def _disease_step(self) -> None:
        rng = self.rng
        if self.tick % DISEASE_PERIOD == 0 and rng.random() < DISEASE_CHANCE:
            alive = [a for a in self.agents if a.alive]
            if alive:
                victim = rng.choice(alive)
                victim.sick_ticks = SICK_TICKS
                self.epidemics += 1
                self._log(f"t{self.tick} ☣ 瘟疫爆发 → #{victim.id} 染病")
        sick = [a for a in self.agents if a.alive and a.sick_ticks > 0]
        for a in sick:
            has_drug = "药" in self.tribes[a.tribe].tech
            a.energy -= 1 if has_drug else 2
            a.mind.feel("痛", 1 if has_drug else 2)
            a.sick_ticks -= 2 if has_drug else 1
        for a in sick:
            if not a.alive:
                continue
            for b in self._neighbors(a, 1):
                if b.sick_ticks == 0 and self.rng.random() < 0.05:
                    b.sick_ticks = SICK_TICKS

    def _cold_step(self, a: SimAgent) -> None:
        if not self.winter:
            return
        tech = self.tribes[a.tribe].tech
        if "火" in tech:
            return
        if "房" in tech and self.tick % 2 == 0:
            return
        a.energy -= 1
        if self.rng.random() < 0.05:
            a.mind.feel("痛", 5)

    def _reproduce_step(self, a: SimAgent, others: List[SimAgent]) -> None:
        if not a.is_adult() or a.energy < REPRO_ENERGY:
            return
        if self.tick < a.repro_ready_at or len(self.agents) >= POP_CAP:
            return
        prob = 0.25 + min(0.15, a.wealth * 0.02)
        if self.rng.random() >= prob:
            return
        partners = [b for b in others
                    if b.alive and b.sex != a.sex and b.is_adult()
                    and b.energy >= REPRO_ENERGY - 40
                    and self.tick >= b.repro_ready_at]
        if not partners:
            return
        mate = partners[0]
        half = REPRO_COST // 2
        a.energy -= half
        mate.energy -= half
        self._spawn(a.preset, self.rng.choice(["男", "女"]),
                    x=(a.x + mate.x) // 2, y=(a.y + mate.y) // 2,
                    parents=[a, mate])

    # ---------- 技术沉淀 ----------
    def _discovery_step(self) -> None:
        if self.tick % 20 != 0:
            return
        for tribe in self.tribes.values():
            members = [a for a in self.agents if a.alive and a.tribe == tribe.id]
            if not members or len(tribe.tech) >= len(TECH_DEFS):
                continue
            remaining = [t for t in TECH_DEFS if t not in tribe.tech]
            cur = sum(a.mind.personality.get("curiosity") for a in members) // len(members)
            known = len(tribe.tech)
            p = min(0.4, 0.05 * (1 + 0.4 * known)
                    * min(2.0, len(members) / 50) * (cur / 50))
            if self.rng.random() < p:
                word = self.rng.choice(remaining)
                tribe.tech.add(word)
                tribe.discoveries += 1
                thinker = max(members, key=lambda a: a.mind.personality.get("curiosity"))
                self._novelty(thinker, "first_discovery", 35, "想")
                self._log(f"t{self.tick} 部落{tribe.id} 发现规律[{word}]"
                          f"（{TECH_DEFS[word]}）—— 由#{thinker.id}悟得，部落沉淀")

    # ---------- 战争 ----------
    def _maybe_war(self) -> None:
        total_food = sum(self.food.values())
        pop = len(self.agents)
        if total_food >= pop * 0.4 or pop < 40:
            return
        tribes = [(t, t.power(sum(1 for a in self.agents
                                  if a.alive and a.tribe == t.id)))
                  for t in self.tribes.values()]
        tribes = [(t, p) for t, p in tribes
                  if sum(1 for a in self.agents if a.alive and a.tribe == t.id) >= 5]
        if len(tribes) < 2:
            return
        tribes.sort(key=lambda x: x[1])
        loser, lp = tribes[0]
        winner, wp = tribes[-1]
        if wp < lp * 1.3:
            return
        warr = [a for a in self.agents if a.alive and a.tribe == winner.id]
        losee = [a for a in self.agents if a.alive and a.tribe == loser.id]
        self.wars += 1
        winner.raids_won += 1
        lose_n = max(1, len(losee) // 5)
        win_n = max(1, lose_n // 3)
        for a in sorted(losee, key=lambda x: x.energy)[:lose_n]:
            self._die(a, "战")
        for a in sorted(warr, key=lambda x: x.energy)[:win_n]:
            self._die(a, "战")
        cx, cy = loser.camp
        loot = 0
        for (fx, fy) in sorted(self.food, key=lambda l: abs(l[0]-cx)+abs(l[1]-cy))[:8]:
            amt = self.food.get((fx, fy), 0)
            if amt > 0:
                self.food[(fx, fy)] = 0
                loot += amt
        raiders = sorted(warr, key=lambda x: x.energy, reverse=True)[:loot] if loot else []
        for r in raiders:
            r.energy = min(r.energy_cap(), r.energy + 15)
            r.c["wars"] += 1
            self._novelty(r, "first_war", 30, "胜")
        move_coins = min(3, loser.coins)
        loser.coins -= move_coins
        winner.coins += move_coins
        self._log(f"t{self.tick} ⚔ 战争{self.wars}：部落{winner.id}({wp}力)"
                  f"劫掠部落{loser.id}({lp}力) → 弱方亡{lose_n} 强方亡{win_n} "
                  f"抢粮{loot} 抢币{move_coins}")

    # ---------- 野兽反应 ----------
    def _beasts_step(self) -> None:
        rng = self.rng
        if len(self.beasts) < BEAST_MAX and self.tick % 25 == 0:
            self._spawn_beast()
        for beast in self.beasts:
            near = [(a, abs(a.x-beast.x)+abs(a.y-beast.y))
                    for a in self.agents if a.alive
                    and abs(a.x-beast.x)+abs(a.y-beast.y) <= 4]
            close = [a for a, d in near if d <= 2]
            # 野兽反应1：野人成群且合力占优 → 掉头就逃
            if len(close) >= BEAST_FLEE_GROUP and \
                    sum(x.strength() for x in close) > beast.strength * 2:
                if close:
                    cx = sum(x.x for x in close) // len(close)
                    cy = sum(x.y for x in close) // len(close)
                    self._step_away_beast(beast, cx, cy)
                continue
            # 野兽反应2：有可及的猎物 → 猎杀落单者
            targets = [(a, d) for a, d in near if d <= 4]
            if targets:
                t = min(targets, key=lambda x: x[1])[0]
                if abs(t.x-beast.x)+abs(t.y-beast.y) <= 1:
                    tech = self.tribes[t.tribe].tech
                    dmg = 8 if ("刀" in tech or "弓" in tech) else 14
                    t.energy -= dmg
                    t.mind.feel("痛", 20)
                    if t.energy <= 0:
                        self._die(t, "兽")
                else:
                    self._step_toward_beast(beast, t.x, t.y)
            else:
                beast.x = clamp(beast.x + rng.randint(-1, 1), 0, GRID_W - 1)
                beast.y = clamp(beast.y + rng.randint(-1, 1), 0, GRID_H - 1)

    def _step_away_beast(self, beast: Beast, tx: int, ty: int) -> None:
        dx = (beast.x >= tx) - (beast.x < tx)
        dy = (beast.y >= ty) - (beast.y < ty)
        beast.x = clamp(beast.x + dx, 0, GRID_W - 1)
        beast.y = clamp(beast.y + dy, 0, GRID_H - 1)

    def _step_toward_beast(self, beast: Beast, tx: int, ty: int) -> None:
        dx = (tx > beast.x) - (tx < beast.x)
        dy = (ty > beast.y) - (ty < beast.y)
        if dx:
            beast.x = clamp(beast.x + dx, 0, GRID_W - 1)
        elif dy:
            beast.y = clamp(beast.y + dy, 0, GRID_H - 1)

    # ---------- 主循环 ----------
    def step(self) -> None:
        self.tick += 1
        was_winter = self.winter
        self.winter = (self.tick % 160) >= 120
        if self.winter != was_winter:
            self._log(f"t{self.tick} {'❄ 寒冬来临' if self.winter else '☀ 春回大地'}")
        if self.tick % FOOD_SPAWN_TICKS == 0:
            for _ in range(FOOD_SPAWN_AMOUNT):
                cell = (self.rng.randrange(GRID_W), self.rng.randrange(GRID_H))
                self.food[cell] = min(FOOD_CAP, self.food.get(cell, 0) + 1)
            for tribe in self.tribes.values():
                if "粟" in tribe.tech:
                    cx, cy = tribe.camp
                    for _ in range(2):
                        cell = (clamp(cx + self.rng.randint(-4, 4), 0, GRID_W - 1),
                                clamp(cy + self.rng.randint(-4, 4), 0, GRID_H - 1))
                        self.food[cell] = min(FOOD_CAP, self.food.get(cell, 0) + 1)
        if self.tick % COIN_EVERY == 0 and sum(self.coins.values()) < COIN_MAP_MAX:
            cell = (self.rng.randrange(GRID_W), self.rng.randrange(GRID_H))
            self.coins[cell] = self.coins.get(cell, 0) + 1
            self._log(f"t{self.tick} ✦ 奇物[币]现世于{cell}——欲望被点燃")
        self._disease_step()
        self._discovery_step()
        if self.tick % WAR_EVERY == 0:
            self._maybe_war()

        # 占位桶（性能：邻居查询O(1)化）
        self.occ = {}
        for a in self.agents:
            if a.alive:
                self.occ.setdefault((a.x, a.y), []).append(a)

        order = [a for a in self.agents if a.alive]
        self.rng.shuffle(order)
        for a in order:
            if not a.alive:
                continue
            a.age += 1
            a.energy -= TICK_COST
            self._cold_step(a)
            self._reflex_graze(a)                    # 本能：脚下有粮就吃
            others = self._neighbors(a, 2)
            senses, cand = self._sense(a)
            act, _score = a.mind.decide(senses, cand)
            self._act(a, act, others)
            cell = (a.x, a.y)
            if self.coins.get(cell, 0) > 0:
                self.coins[cell] -= 1
                if self.coins[cell] == 0:
                    del self.coins[cell]
                a.wealth += 1
                a.c["coins"] += 1
                self._novelty(a, "first_coin", 40, "币")
            if a.energy <= 0:
                self._die(a, "饿")
                continue
            self._aging(a)
            if not a.alive:
                continue
            self._reproduce_step(a, others)
        self._beasts_step()
        self.agents = [a for a in self.agents if a.alive]
        for tid, tribe in self.tribes.items():
            if not any(a.tribe == tid for a in self.agents) and not tribe._extinct_logged:
                tribe._extinct_logged = True
                self._log(f"t{self.tick} 部落{tid}消亡——技术随它埋葬")


# ---------------- 涌现角色判定 ----------------

def classify(a: SimAgent) -> str:
    c = a.c
    pred = c["steal"] + c["fight_win"]
    coop = c["share"] + c["honest"] + c["helped_guard"]
    lie = c["lie"]
    hunts = c["hunts"]
    scores = {
        "掠夺者": pred * 3 - coop - hunts,
        "猎人": hunts * 3 - pred - coop,
        "骗子": lie * 3 - coop,
        "合作者": coop * 2 - pred - lie - hunts,
        "平民": c["foraged"] - pred - coop // 2 - lie * 2 - hunts,
    }
    return max(scores, key=lambda k: scores[k])


def run(n_agents: int, epochs: int, ticks_per_epoch: int, seed: int,
        verbose_events: int = 6) -> None:
    rng = random.Random(seed)
    SimAgent._next_id = 1
    world = World(n_agents, rng)

    print("=" * 76)
    print(f"野人起点·自然选择模拟 | {GRID_W}x{GRID_H}大地 | 初始{len(world.agents)}野人"
          f"分散{len(TRIBE_POINTS)}个点位 | 种子{seed} | 纯整数运算")
    print("我们不给野人任何觅食策略——只给环境、野兽反应、六感与本能反射。")
    print("不会觅食者被自己的行为饿死；活下来的基因通过繁衍混合传承。")
    print("=" * 76)

    for ep in range(1, epochs + 1):
        for _ in range(ticks_per_epoch):
            world.step()
        pop = len(world.agents)
        if pop == 0:
            print(f"\n—— 第{ep}代：种群灭绝。食物重新遍布大地，但再无人拾取。")
            break
        roles: Dict[str, int] = {}
        for a in world.agents:
            roles[classify(a)] = roles.get(classify(a), 0) + 1
        total_food = sum(world.food.values())
        avg_age = sum(a.age for a in world.agents) // max(1, pop)
        sick = sum(1 for a in world.agents if a.sick_ticks > 0)
        coins = sum(a.wealth for a in world.agents)
        alive_tribes = {tid: len([a for a in world.agents if a.tribe == tid])
                        for tid, t in world.tribes.items()
                        if any(a.tribe == tid for a in world.agents)}
        techs = {tid: "/".join(sorted(t.tech)) or "无"
                 for tid, t in world.tribes.items() if tid in alive_tribes}
        print(f"\n— 第{ep}代 (t={world.tick}) {'❄寒冬' if world.winter else '  '}| "
              f"人口{pop} 食物{total_food} 野兽{len(world.beasts)} "
              f"均龄{avg_age} 病例{sick} 币{coins} 战争{world.wars}")
        print("  部落人口：", alive_tribes)
        print("  技术沉淀：", techs)
        print("  涌现角色(前5类)：", dict(sorted(roles.items(),
                                               key=lambda kv: -kv[1])[:5]))
        if ep == 1 or ep == epochs:
            for ev in world.events[-verbose_events:]:
                print("   ·", ev)
            if ep == 1:
                world.events = []

    # ---- 终局报告 ----
    print("\n" + "=" * 76)
    print(f"终局：存活{len(world.agents)} | 出生{world.births} | "
          f"死因分账 {world.death_causes}")
    print(f"瘟疫爆发{world.epidemics}次 | 战争{world.wars}场")
    if world.agents:
        print("部落志：")
        for tid, t in world.tribes.items():
            members = [a for a in world.agents if a.tribe == tid]
            if not members:
                continue
            print(f"  部落{tid} 营地{t.camp} 人口{len(members)} "
                  f"技术[{('/'.join(sorted(t.tech))) or '无'}] "
                  f"发现{t.discoveries}次 胜{t.raids_won} 库币{t.coins} 出生{t.births}")
        ranked = sorted(world.agents, key=lambda a: a.energy, reverse=True)[:15]
        print("\n最强个体（前15）：")
        print(f"{'ID':>6} {'原型':<12} {'角色':<5} {'性':<2} {'龄':>4} {'能量':>4} "
              f"{'币':>2} {'子':>3} {'猎':>3} {'抢':>3} {'享':>3} {'新奇':>3}")
        for a in ranked:
            c = a.c
            stage = "幼" if a.age < AGE_ADULT else ("老" if a.age >= AGE_OLD else "壮")
            print(f"#{a.id:<5} {a.preset:<12} {classify(a):<5} {a.sex:<2} "
                  f"{a.age:>3}{stage} {a.energy:>4} {a.wealth:>2} {c['children']:>3} "
                  f"{c['hunts']:>3} {c['steal']:>3} {c['share']:>3} {c['novel']:>3}")
        fw_quar = sum(len(a.mind.firewall.quarantine) for a in world.agents)
        fw_rel = sum(len(a.mind.firewall.reliable) for a in world.agents)
        mems = sum(len(a.mind.memory.nodes) for a in world.agents)
        traumas = sum(1 for a in world.agents
                      for w in a.mind.memory.nodes.values() if w >= 90)
        novel = sum(a.c["novel"] for a in world.agents)
        print("\n心智机制统计（内核未变）：")
        print(f"  四维防火墙：隔离{fw_quar}条 | 反复亲验入库{fw_rel}条")
        print(f"  动态记忆：存活节点{mems} | 创伤/执念{traumas} | "
              f"崩溃重启{sum(a.mind.collapses for a in world.agents)}次")
        print(f"  新奇体验{novel}人次 | 本能进食"
              f"{sum(a.c['ate_reflex'] for a in world.agents)}口 | "
              f"认知觅食{sum(a.c['foraged'] for a in world.agents)}份")
    print("\n观察要点：初始死亡率是自然选择的学费——觅食效率差、体感失灵、"
          "乱斗的基因被饿死淘汰；活下来的部落把技术沉淀成复利；"
          "人口撞上粮食上限后，战争与币（欲望）接棒驱动分化。")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="野人起点·自然选择模拟器 v3")
    ap.add_argument("--agents", type=int, default=1000)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--ticks", type=int, default=40)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--events", type=int, default=6)
    args = ap.parse_args()
    run(args.agents, args.epochs, args.ticks, args.seed, args.events)
