#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
六感世界模拟器 V4 (mind_simulator_v4.py)
================================================================
V3 卡在哪，V4 就在哪动刀。四处硬改：

【一】81 格扫描 → 积分图 O(1)
    V3：每个体每 tick 用眼扫 9×9=81 格查食物，3000 个体 × 480 tick ≈ 1.16 亿次查表。
    V4：每 tick 用 1536 次加法重建一次二维前缀和；之后"我这块有多少粮""哪个方向粮多"
        都是 4 次取值相减。个体数再涨，这部分也不涨。
    行为不变：仍然是"看得见就朝粮多的一侧走，走到脚下就吃"——梯度寻食，
    比"精确找出最近那粒粮"更原始，也更便宜。

【二】strength() 从每 tick 50 次 → 1 次
    全表算一遍存数组，邻居比较直接取。

【三】防火墙 pending 从 list 改 dict
    V3 用 `claim in self.pending` 判重，个体一多就是 O(n²)。V4 用字典，O(1)。

【四】多线程 —— 但先把话说清楚
    本机 CPython 3.15 是 GIL 构建（Py_GIL_DISABLED=0），纯 Python 计算
    多线程不会变快，这是事实，不是实现问题。所以并行分两层：
      · 线程层（--threads N）：感知/决策阶段按个体分片。只有 free-threaded 构建
        才真并行；GIL 构建下它是"结构正确、速度不变"，程序会自己检测并如实告知。
      · 进程层（--workers N）：按世界/种子切分，每个核跑一个完整世界。
        24 核这里能真吃到 24 份 —— 探索场景要的就是"多跑几个种子"，
        这是本机唯一能线性扩展的并行。
    另附 --bench：同一配置 serial vs threads 实测对比，数字由你自己机器给出。

用法：
    py -3.15 mind_simulator_v4.py                        # 单世界 480 tick
    py -3.15 mind_simulator_v4.py --workers 24            # 24 个种子并行跑满 24 核
    py -3.15 mind_simulator_v4.py --threads 8             # 线程分片（看 GIL 真相）
    py -3.15 mind_simulator_v4.py --bench                 # 三者实测对比
    py -3.15 mind_simulator_v4.py --check-parallel        # 校验并行与串行结果一致
"""
from __future__ import annotations
import argparse
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from typing import Dict, List, Optional, Sequence, Tuple

from lexicon_v4 import shared_lexicon, ACTION_CONCEPTS
from bionic_core_v4 import (Personality, PERSONALITY_PRESETS, DeterministicEngine,
                            MemoryGraph, EmotionSystem, MinimalMind)

# ============================================================
# 世界参数
# ============================================================
W, H = 48, 32
NCELL = W * H
FOOD_CAP = 10
FOOD_SEED = 130
FOOD_EVERY = 10
ENERGY_MAX = 200
ENERGY_START = 150
ENERGY_TICK = 1
EAT_GAIN = 42
SLEEP_GAIN = 12
MOVE_COST = 1
RUN_COST = 2
SENSE_SEE = 4          # 眼：半径 4 → 9×9
SENSE_HEAR = 5         # 耳：半径 5
SENSE_SMELL = 6        # 鼻：半径 6
BEAST_MAX = 12
BEAST_STRENGTH = 70
BEAST_FLEE_GROUP = 3
BEAST_GAIN = 45
BEAST_HURT = 25
WAR_EVERY = 60
POP_CAP = 1600
REPRO_ENERGY = 180
REPRO_AGE = 60
DISEASE_P = 40         # 千分比
COLD_P = 30
EPOCH = 40             # 剧情快照的间隔（期）
TRIBE_POINTS = [(6, 6), (41, 6), (6, 25), (41, 25), (24, 4), (24, 27), (12, 16), (36, 16)]


def _dist2(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2

# 技术：名字 → 组成（必须全部落在 V4 内核里，否则启动时被剔除并报出）
TECH_DEFS = {
    "火": (("烧", "木"), 0.35),
    "刀": (("石", "击"), 0.30),
    "弓": (("木", "弦"), 0.25),
    "网": (("绑", "木"), 0.25),
    "粟": (("种", "食"), 0.30),
    "房": (("造", "屋"), 0.20),
    "药": (("草", "痛"), 0.15),
}

# 行为 → 内核概念（模拟器的算子在词表划定的范围内取，不越界）
BEHAVIOR_OF = {
    "吃": "吃", "喝": "喝", "睡": "睡", "歇": "歇", "走": "走", "跑": "跑",
    "取": "取", "抓": "抓", "击": "击", "争": "争", "逃": "逃", "藏": "藏",
    "给": "给", "护": "护", "说": "说", "找": "找", "造": "造", "学": "学",
}


def _prefix(food: List[int]) -> List[int]:
    """二维前缀和，宽 W+1 高 H+1。一次 O(N)，之后任意矩形 O(1)。"""
    pw = W + 1
    pre = [0] * ((W + 1) * (H + 1))
    for y in range(H):
        row = y * W
        prow = y * pw
        nrow = prow + pw
        acc = 0
        for x in range(W):
            acc += food[row + x]
            pre[nrow + x + 1] = pre[prow + x + 1] + acc
    return pre


def _rect(pre: List[int], x0: int, y0: int, x1: int, y1: int) -> int:
    """矩形 [x0,x1) × [y0,y1) 的食物总量。"""
    pw = W + 1
    if x0 < 0: x0 = 0
    if y0 < 0: y0 = 0
    if x1 > W: x1 = W
    if y1 > H: y1 = H
    if x0 >= x1 or y0 >= y1:
        return 0
    return (pre[y1 * pw + x1] - pre[y0 * pw + x1]
            - pre[y1 * pw + x0] + pre[y0 * pw + x0])


# ============================================================
# 世界
# ============================================================
class World:
    """世界 + 编年史。

    剧情不靠"事件字符串"攒，而是每条都带：谁 / 对谁 / 为什么 / 结果 / 代价。
    没有这五项的不算事件，不写进编年史。
    """
    __slots__ = ("rng", "food", "occ", "pre", "beasts", "tick", "tech",
                 "events", "deaths", "births", "fights", "claims_sent",
                 "chronicle", "grudge", "feud", "epochs", "marks", "story",
                 "epoch_deaths", "epoch_births", "epoch_fights", "epoch_food_sum")

    def __init__(self, seed: int, story: bool = True) -> None:
        self.rng = random.Random(seed)
        self.food = [0] * NCELL
        self.occ: List[int] = [-1] * NCELL          # cell → agent index
        self.beasts: List[List[int]] = []            # [cell, strength]
        self.tick = 0
        self.tech: Dict[str, int] = {}
        self.events: List[str] = []
        self.deaths = 0
        self.births = 0
        self.fights = 0
        self.claims_sent = 0
        # —— 编年史 ——
        self.story = story
        self.chronicle: List[dict] = []      # 结构化事件
        self.grudge: Dict[Tuple[int, int], int] = {}   # (族A,族B) → 累计伤害
        self.feud: Dict[int, int] = {}                 # 个体 → 记恨的人
        self.epochs: List[dict] = []                   # 每期快照
        self.marks: Dict[str, int] = {}                # 首次记录
        self.epoch_deaths = 0
        self.epoch_births = 0
        self.epoch_fights = 0
        r = self.rng
        for _ in range(FOOD_SEED * 6):
            self.food[r.randrange(NCELL)] = min(
                FOOD_CAP, self.food[r.randrange(NCELL)] + r.randint(1, 4))
        for _ in range(BEAST_MAX // 2):
            self.beasts.append([r.randrange(NCELL), BEAST_STRENGTH])
        self.pre = _prefix(self.food)

    def refresh(self) -> None:
        self.pre = _prefix(self.food)

    def grow(self) -> None:
        r = self.rng
        for _ in range(FOOD_SEED):
            c = r.randrange(NCELL)
            if self.food[c] < FOOD_CAP:
                self.food[c] += 1
        self.refresh()

    def stamp(self, txt: str) -> None:
        if len(self.events) < 400:
            self.events.append(f"[t{self.tick:4d}] {txt}")

    # ---------------- 编年史 ----------------
    def log(self, kind: str, text: str, who=None, whom=None,
            cause: str = "", effect: str = "", cost: int = 0) -> None:
        if not self.story or len(self.chronicle) >= 20000:
            return
        self.chronicle.append(dict(t=self.tick, kind=kind, text=text,
                                   who=getattr(who, "name", who),
                                   whom=getattr(whom, "name", whom),
                                   cause=cause, effect=effect, cost=cost))

    def mark(self, key: str, text: str) -> bool:
        """首次记录：返回 True 表示这是第一次。"""
        if key in self.marks:
            return False
        self.marks[key] = self.tick
        self.log("首次", text)
        return True

    def hit_grudge(self, ta: int, tb: int, n: int = 1) -> None:
        if ta == tb:
            return
        new = (ta, tb) not in self.grudge
        k = (ta, tb)
        self.grudge[k] = self.grudge.get(k, 0) + n
        k2 = (tb, ta)
        self.grudge[k2] = self.grudge.get(k2, 0) + n
        if new:
            self.mark(f"仇:{min(ta,tb)}-{max(ta,tb)}",
                      f"部落{ta} 与 部落{tb} 第一次见血 —— 仇从这里开始记")

    def snapshot(self, agents: List["Agent"]) -> dict:
        """一期快照：人口、粮、能量、部落、仇恨、技术、角色、人物。"""
        alive = [a for a in agents if a.alive]
        tribe_n: Dict[int, int] = {}
        tribe_e: Dict[int, int] = {}
        tribe_pos: Dict[int, List[float]] = {}
        for a in alive:
            tribe_n[a.tribe] = tribe_n.get(a.tribe, 0) + 1
            tribe_e[a.tribe] = tribe_e.get(a.tribe, 0) + a.energy
            p = tribe_pos.setdefault(a.tribe, [0.0, 0.0])
            p[0] += a.cell % W
            p[1] += a.cell // W
        centroids = {t: (round(v[0] / tribe_n[t], 1), round(v[1] / tribe_n[t], 1))
                     for t, v in tribe_pos.items() if tribe_n.get(t)}
        roles: Dict[str, int] = {}
        for a in alive:
            k = a.classify(self)
            roles[k] = roles.get(k, 0) + 1
        top = sorted(alive, key=lambda a: (-a.kills, -a.steals, -a.helps))[:3]
        snap = dict(
            t=self.tick, pop=len(alive), total=len(agents),
            food=sum(self.food), energy=sum(a.energy for a in alive),
            avg_energy=(sum(a.energy for a in alive) // max(1, len(alive))),
            tribe_n=tribe_n, tribe_e=tribe_e, centroids=centroids,
            roles=roles, tech=sorted(self.tech), deaths=self.epoch_deaths,
            births=self.epoch_births, fights=self.epoch_fights,
            grudge=dict(self.grudge),
            top=[(a.name, a.classify(self), a.kills, a.steals, a.helps) for a in top],
            beasts=len(self.beasts),
        )
        self.epoch_deaths = self.epoch_births = self.epoch_fights = 0
        self.epochs.append(snap)
        return snap


# ============================================================
# 个体
# ============================================================
class Agent:
    __slots__ = ("i", "cell", "energy", "age", "tribe", "alive", "kid",
                 "personality", "mind", "strength", "hunger", "pain",
                 "said", "firsts", "kills", "steals", "helps", "words",
                 "dx", "dy", "food_here", "nb", "beast_d", "c", "name",
                 "wound", "last_cause")

    def __init__(self, i: int, cell: int, tribe: int, personality: Personality,
                 mind: MinimalMind, kid: bool = False, name: str = "") -> None:
        self.i = i
        self.name = name or f"部落{tribe}·{i}"
        self.wound = 0
        self.last_cause = ""
        self.cell = cell
        self.tribe = tribe
        self.personality = personality
        self.mind = mind
        self.alive = True
        self.kid = kid
        self.age = 0
        self.energy = ENERGY_START // 2 if kid else ENERGY_START
        self.strength = 50 + personality.get("aggression") // 4
        self.hunger = 0
        self.pain = 0
        self.said = ""
        self.firsts: List[str] = []
        self.kills = self.steals = self.helps = 0
        self.words = 0
        self.dx = self.dy = 0
        self.food_here = 0
        self.nb: List[int] = []
        self.beast_d = 99
        self.c = {}

    # ---- 眼：积分图 O(1) ----
    def look(self, world: World) -> None:
        x, y = self.cell % W, self.cell // W
        pre = world.pre
        x0, x1 = x - SENSE_SEE, x + SENSE_SEE + 1
        y0, y1 = y - SENSE_SEE, y + SENSE_SEE + 1
        self.food_here = world.food[self.cell]
        # 八象限粮量：比 81 格逐个查快得多
        mx = _rect(pre, x0, y0, x1, y1)
        if mx <= 0:
            self.dx = self.dy = 0
            return
        xm, ym = x, y
        best = -1
        bx = by = 0
        for oy, (ya, yb) in enumerate(((y0, ym), (ym + 1, y1))):
            for ox, (xa, xb) in enumerate(((x0, xm), (xm + 1, x1))):
                v = _rect(pre, xa, ya, xb, yb)
                if v > best:
                    best, bx, by = v, ox, oy
        self.dx = 0 if bx == 0 else 1
        self.dy = 0 if by == 0 else 1
        if mx and best <= 0:                      # 粮就在脚下这一格附近
            self.dx = self.dy = 0

    def perceive(self, world: World, agents: List["Agent"]) -> None:
        self.look(world)
        x, y = self.cell % W, self.cell // W
        # 邻居（1 格内）—— occ 直查，不做半径扫描
        nb = []
        for ddy in (-1, 0, 1):
            yy = y + ddy
            if 0 <= yy < H:
                base = yy * W
                for ddx in (-1, 0, 1):
                    if ddx == 0 and ddy == 0:
                        continue
                    xx = x + ddx
                    if 0 <= xx < W:
                        j = world.occ[base + xx]
                        if j >= 0:
                            nb.append(j)
        self.nb = nb
        # 嗅：最近的兽（只查自身上下左右 6 格的一列，配合兽表）
        bd = 99
        for bc, _ in world.beasts:
            d = abs(bc % W - x) + abs(bc // W - y)
            if d < bd:
                bd = d
        self.beast_d = bd
        # 内在：饿/累/痛
        self.hunger = max(0, 100 - self.energy * 100 // ENERGY_MAX)
        self.pain = self.mind.emotion.pain

    # ---- 决策 ----
    def choose(self, world: World, agents: List["Agent"]) -> str:
        threats = 0
        prey = 0
        for j in self.nb:
            o = agents[j]
            if not o.alive:
                continue
            if o.strength > self.strength + 5:
                threats = max(threats, o.strength)
            elif o.strength < self.strength - 5:
                prey += 1
        if self.beast_d <= 2:
            threats = max(threats, BEAST_STRENGTH)
        mine = self.strength + len(self.nb) * 4
        self.mind.feel_threat(threats, mine)
        senses = {"饿": self.hunger, "累": 100 - self.energy * 100 // ENERGY_MAX,
                  "威胁": threats * (1 if threats else 0), "猎物": prey * 12,
                  "痛": self.pain, "余": max(0, self.energy - 110)}
        if self.food_here > 0:
            cand = ("吃", "吃", "吃", "取", "走", "睡", "说", "看")
        elif self.beast_d <= 3 or threats:
            cand = ("逃", "藏", "击", "跑", "走", "说")
        elif prey and self.personality.get("greed") > 55:
            cand = ("抓", "击", "争", "走", "吃", "说")
        else:
            cand = ("走", "找", "取", "吃", "睡", "歇", "说", "造", "学", "给", "护")
        act, _ = self.mind.decide(senses, cand)
        return act

    # ---- 行动 ----
    def act(self, act: str, world: World, agents: List["Agent"]) -> None:
        r = world.rng
        c = self.cell
        if act == "吃":
            if world.food[c] > 0:
                world.food[c] -= 1
                self.energy = min(ENERGY_MAX, self.energy + EAT_GAIN)
                self.mind.feel("悦", 5)
                self.mind.memory.touch(self.mind.lex.cid("食"), 30)
                self.c["吃"] = self.c.get("吃", 0) + 1
                return
            act = "走"
        if act in ("睡", "歇"):
            self.energy = min(ENERGY_MAX, self.energy + (SLEEP_GAIN if act == "睡" else SLEEP_GAIN // 2))
            self.c[act] = self.c.get(act, 0) + 1
            return
        if act in ("走", "跑", "找", "逃", "藏", "取"):
            cost = RUN_COST if act in ("跑", "逃") else MOVE_COST
            if self.energy <= cost:
                return
            self.energy -= cost
            if act in ("逃", "藏") and self.beast_d < 90:
                bx, by = self._nearest_beast(world)
                dx, dy = (c % W) - bx, (c // W) - by
                step = (0 if dx == 0 else (1 if dx > 0 else -1),
                        0 if dy == 0 else (1 if dy > 0 else -1))
            elif self.dx or self.dy:
                step = (1 if self.dx else (-1 if r.random() < 0.5 else 0),
                        1 if self.dy else (-1 if r.random() < 0.5 else 0))
            else:
                step = (r.randint(-1, 1), r.randint(-1, 1))
            nx = min(W - 1, max(0, c % W + step[0]))
            ny = min(H - 1, max(0, c // W + step[1]))
            nc = ny * W + nx
            if world.occ[nc] < 0:
                world.occ[c] = -1
                world.occ[nc] = self.i
                self.cell = nc
            self.c[act] = self.c.get(act, 0) + 1
            return
        if act in ("击", "抓", "争"):
            # 选目标：优先记恨的人 → 其次最弱的邻居
            tgt = None
            foe = world.feud.get(self.i)
            for j in self.nb:
                o = agents[j]
                if o.alive and o.energy > 0 and j == foe:
                    tgt = o
                    break
            if tgt is None:
                best = None
                for j in self.nb:
                    o = agents[j]
                    if o.alive and o.energy > 0:
                        if best is None or o.energy < best.energy:
                            best = o
                tgt = best
            if tgt is None:
                self.c[act] = self.c.get(act, 0) + 1
                return

            # 起因：为什么打起来
            same_tribe = tgt.tribe == self.tribe
            if same_tribe:
                cause = "内斗"
            elif world.feud.get(self.i) == tgt.i:
                cause = "复仇"
            elif self.energy < 55:
                cause = "饥饿"
            elif world.grudge.get((self.tribe, tgt.tribe), 0) >= 4:
                cause = "族仇"
            elif tgt.energy > self.energy + 40:
                cause = "夺食"
            elif self.personality.get("greed") > 70:
                cause = "贪"
            else:
                cause = "争位"

            world.fights += 1
            world.epoch_fights += 1
            self.last_cause = cause
            me, him = self.name, tgt.name

            if act == "抓":                       # 抢粮：不动刀，只夺食
                take = min(tgt.energy // 3, 25)
                before = tgt.energy
                tgt.energy -= take
                self.energy = min(ENERGY_MAX, self.energy + take)
                self.steals += 1
                tgt.mind.feel("痛", take)
                self.mind.memory.touch(self.mind.lex.cid("得"), 25)
                world.hit_grudge(self.tribe, tgt.tribe, 1)
                # 被抢的人记住抢他的人 —— 下一次相遇会复仇
                tgt.mind.memory.touch(tgt.mind.lex.cid("失"), 40)
                if cause == "复仇":
                    world.feud.pop(self.i, None)
                else:
                    tgt_feud = world.feud.get(tgt.i)
                    if tgt_feud is None and tgt.personality.get("aggression", 0) > 55:
                        world.feud[tgt.i] = self.i
                world.log("抢", f"{me}（{self.classify(world)}）{cause}，抢了{him}的口粮 {take}",
                          self, tgt, cause, f"-{take}能量", take)
                world.mark("首次抢夺",
                           f"{me} 第一次动手抢食 —— 起因{cause}，被抢的是 {him}")
            else:
                hit = self.strength + r.randint(0, 20)
                guard = tgt.strength + r.randint(0, 20)
                if hit > guard:
                    # 同族动手只伤不死：这一族还要一起活。族外才下死手。
                    # 但同族之间大多数时候只是推搡，不真的下力（否则会死循环骚扰同一个人）
                    if same_tribe and world.feud.get(self.i) != tgt.i \
                            and r.random() < 0.75:
                        self.c[act] = self.c.get(act, 0) + 1
                        return
                    if same_tribe:
                        before = tgt.energy
                        tgt.energy = max(6, tgt.energy - 26)
                        dmg = before - tgt.energy
                    else:
                        dmg = 26
                        tgt.energy -= dmg
                    tgt.mind.feel("痛", dmg)
                    tgt.wound += 1
                    world.hit_grudge(self.tribe, tgt.tribe, 2)
                    if tgt.energy <= 0:
                        tgt.alive = False
                        world.occ[tgt.cell] = -1
                        world.deaths += 1
                        world.epoch_deaths += 1
                        self.kills += 1
                        if self.kills == 1:
                            self.firsts.append("首次击杀")
                        world.mark("首次击杀",
                                   f"{me} 打死 {him} —— 起因{cause}。这是这个世界第一次同类相杀")
                        world.log("杀", f"{me}（{self.classify(world)}）{cause}，击杀{him}",
                                  self, tgt, cause, "死亡", dmg)
                    else:
                        world.log("伤", f"{me}（{self.classify(world)}）{cause}，击伤{him}（剩 {tgt.energy}）",
                                  self, tgt, cause, f"-{dmg}能量", dmg)
                        # 挨打的人记仇
                        if world.feud.get(tgt.i) is None and tgt.alive:
                            world.feud[tgt.i] = self.i
                else:
                    self.energy -= 10
                    self.mind.feel("痛", 10)
                    self.wound += 1
                    world.log("挡", f"{me}（{cause}）袭击{him}，被挡下（自己 -10）",
                              self, tgt, cause, "袭击失败", 10)
            self.c[act] = self.c.get(act, 0) + 1
            return
        if act == "给":
            for j in self.nb:
                o = agents[j]
                if o.alive and o.energy < self.energy - 30:
                    o.energy += 15
                    self.energy -= 15
                    self.helps += 1
                    o.mind.memory.touch(o.mind.lex.cid("给"), 35)
                    break
            self.c[act] = self.c.get(act, 0) + 1
            return
        if act == "说":
            claims = ["水=河", "火>水", "兽>人"]
            txt = claims[hash((self.i, world.tick)) % len(claims)]
            world.claims_sent += 1
            self.words += 1
            for j in self.nb:
                o = agents[j]
                if o.alive:
                    o.mind.firewall.submit(txt, f"听说:{self.i}", 2, world.tick)
            self.c[act] = self.c.get(act, 0) + 1
            return
        if act in ("造", "学", "护"):
            self.c[act] = self.c.get(act, 0) + 1
            self.energy -= 1
            return
        self.c[act] = self.c.get(act, 0) + 1

    def _nearest_beast(self, world: World) -> Tuple[int, int]:
        x, y = self.cell % W, self.cell // W
        bd, bc = 999, None
        for b in world.beasts:
            d = abs(b[0] % W - x) + abs(b[0] // W - y)
            if d < bd:
                bd, bc = d, b[0]
        if bc is None:
            return x, y
        return bc % W, bc // W

    def classify(self, world: World) -> str:
        c = self.c
        if not self.alive:
            return "已死"
        if self.kills >= 3:
            return "屠夫"
        if self.steals >= 5:
            return "掠夺者"
        if self.personality.get("deceit") >= 75 and self.words >= 10:
            return "骗子"
        if self.helps >= 5:
            return "合作者"
        if c.get("造", 0) >= 5:
            return "匠人"
        if c.get("吃", 0) + c.get("取", 0) >= 20:
            return "觅食者"
        if self.words >= 5:
            return "多话者"
        return "游荡者"


# ============================================================
# 并行：模块级引用（线程共享；进程各自一份）
# ============================================================
world_agents: List[Agent] = []


def _shard_perceive(args):
    lo, hi, world, agents = args
    for k in range(lo, hi):
        a = agents[k]
        if a.alive:
            a.perceive(world, agents)
    return 0


def _shard_choose(args):
    lo, hi, world, agents = args
    out = []
    for k in range(lo, hi):
        a = agents[k]
        if a.alive:
            out.append((k, a.choose(world, agents)))
    return out


# ============================================================
# 主循环
# ============================================================
def run_world(seed: int, ticks: int = 480, threads: int = 1,
              verbose: bool = True, per_tribe: int = 6) -> dict:
    global world_agents
    lx = shared_lexicon()
    world = World(seed, story=verbose)
    r = world.rng
    agents: List[Agent] = []
    world_agents = agents

    # 技术表自检：组成必须在核心里
    tech_ok = {}
    for name, ((a, b), p) in TECH_DEFS.items():
        ok = lx.cid(a) is not None and lx.cid(b) is not None
        tech_ok[name] = (ok, p, (a, b))

    presets = list(PERSONALITY_PRESETS)
    for t, (tx, ty) in enumerate(TRIBE_POINTS):
        for k in range(per_tribe):
            cell = (ty + k % 3) * W + ((tx + k // 3) % W)
            if world.occ[cell] >= 0:
                continue
            p = Personality(presets[(t + k) % len(presets)])
            ag = Agent(len(agents), cell, t, p,
                       MinimalMind(p, lex=lx, name=f"T{t}-{k}"),
                       name=f"部落{t}·{k}")
            world.occ[cell] = ag.i
            agents.append(ag)

    world.log("始", f"种子 {seed}：{len(agents)} 人落在 {len(TRIBE_POINTS)} 处，"
                   f"每人 {ENERGY_START} 能量，地里 {sum(world.food)} 份粮，{len(world.beasts)} 头兽",
              None, None, "开局", "世界成立", 0)
    world.snapshot(agents)

    pool = ThreadPoolExecutor(max_workers=threads) if threads > 1 else None
    t0 = time.perf_counter()
    chunk = max(1, len(agents) // (threads * 4)) if threads > 1 else len(agents)

    alive_sum = 0
    for tick in range(1, ticks + 1):
        world.tick = tick
        n = len(agents)
        alive_sum += sum(1 for a in agents if a.alive)

        # --- 1. 感知（可并行：只读世界，只写各自）---
        if pool and n > 200:
            jobs = [(lo, min(lo + chunk, n), world, agents)
                    for lo in range(0, n, chunk)]
            list(pool.map(_shard_perceive, jobs))
        else:
            for a in agents:
                if a.alive:
                    a.perceive(world, agents)

        # --- 2. 决策（可并行：纯读）---
        if pool and n > 200:
            acts: Dict[int, str] = {}
            jobs = [(lo, min(lo + chunk, n), world, agents)
                    for lo in range(0, n, chunk)]
            for res in pool.map(_shard_choose, jobs):
                acts.update(res)
        else:
            acts = {a.i: a.choose(world, agents) for a in agents if a.alive}

        # --- 3. 行动（串行：要改世界）---
        for a in agents:
            if a.alive and a.i in acts:
                a.act(acts[a.i], world, agents)

        # --- 3.5 复验：传闻不可信，亲测两次才算数 ---
        for a in agents:
            if a.alive:
                pend = a.mind.firewall.pending
                if pend:
                    txt = next(iter(pend))
                    a.mind.firewall.verify(pend[txt], tick, r.random() < 0.55)

        # --- 4. 世界演化 ---
        world.refresh()
        if tick % FOOD_EVERY == 0:
            world.grow()
        # 兽
        for b in world.beasts:
            bc = b[0]
            near = 0
            for ddy in (-1, 0, 1):
                yy = bc // W + ddy
                if 0 <= yy < H:
                    for ddx in (-1, 0, 1):
                        xx = bc % W + ddx
                        if 0 <= xx < W and world.occ[yy * W + xx] >= 0:
                            near += 1
            if near >= BEAST_FLEE_GROUP:
                continue
            if near:
                for ddy in (-1, 0, 1):
                    yy = bc // W + ddy
                    if 0 <= yy < H:
                        for ddx in (-1, 0, 1):
                            xx = bc % W + ddx
                            if 0 <= xx < W:
                                j = world.occ[yy * W + xx]
                                if j >= 0:
                                    o = agents[j]
                                    o.energy -= BEAST_HURT
                                    o.mind.feel("痛", BEAST_HURT)
                                    o.wound += 1
                                    if o.energy <= 0 and o.alive:
                                        o.alive = False
                                        world.occ[o.cell] = -1
                                        world.deaths += 1
                                        world.epoch_deaths += 1
                                        world.log("兽", f"{o.name} 被兽咬死（能量 {o.energy}）",
                                                  o, None, "遇兽", "死亡", BEAST_HURT)
                                    else:
                                        world.log("兽", f"{o.name} 被兽咬伤（剩 {o.energy}）",
                                                  o, None, "遇兽", f"-{BEAST_HURT}能量", BEAST_HURT)
                                    break
                    else:
                        continue
                    break
            else:
                nc = b[0] + r.choice([-1, 1, -W, W])
                if 0 <= nc < NCELL and world.occ[nc] < 0:
                    b[0] = nc
        if tick % 120 == 0 and len(world.beasts) < BEAST_MAX and r.random() < 0.5:
            c = r.randrange(NCELL)
            if world.occ[c] < 0:
                world.beasts.append([c, BEAST_STRENGTH])

        # 能量与死亡
        for a in agents:
            if not a.alive:
                continue
            a.age += 1
            a.energy -= ENERGY_TICK + (a.age // 400)
            if a.energy <= 0:
                role = a.classify(world)
                a.alive = False
                world.occ[a.cell] = -1
                world.deaths += 1
                world.epoch_deaths += 1
                world.log("饥", f"{a.name}（{role}，{a.age}岁，杀{a.kills}抢{a.steals}）饿死",
                          a, None, "断粮", "死亡", 0)
        # 病与寒
        if tick % 5 == 0:
            for a in agents:
                if a.alive and r.randrange(1000) < DISEASE_P:
                    a.energy -= 20
                    a.mind.feel("痛", 20)
                if a.alive and a.energy < 40 and r.randrange(1000) < COLD_P:
                    a.energy -= 10

        # 繁殖
        if tick % 10 == 0 and len(agents) < POP_CAP:
            babies = []
            for a in agents:
                if (a.alive and a.age > REPRO_AGE and a.energy > REPRO_ENERGY
                        and r.random() < 0.25):
                    c = a.cell
                    for d in (-1, 1, -W, W):
                        nc = c + d
                        if 0 <= nc < NCELL and world.occ[nc] < 0:
                            p = a.personality.mutate(r)
                            baby = Agent(len(agents) + len(babies), nc, a.tribe, p,
                                         MinimalMind(p, lex=lx,
                                                     name=f"T{a.tribe}-n{len(agents)+len(babies)}"),
                                         kid=True,
                                         name=f"部落{a.tribe}·n{len(agents)+len(babies)}")
                            world.occ[nc] = baby.i
                            babies.append(baby)
                            a.energy -= 40
                            world.births += 1
                            world.epoch_births += 1
                            world.log("生", f"{a.name} 生下 {baby.name}（母体 -40 能量）",
                                      a, baby, "繁衍", "新增一口", 40)
                            break
            agents.extend(babies)
            world_agents = agents

        # 技术涌现
        if tick % 20 == 0:
            makers = [a for a in agents if a.alive and a.c.get("造", 0) >= 3]
            if makers:
                name = r.choice(list(tech_ok))
                ok, p, comp = tech_ok[name]
                if ok and name not in world.tech and r.random() < 0.10:
                    who = max(makers, key=lambda a: a.c.get("造", 0))
                    world.tech[name] = tick
                    world.log("技", f"{who.name} 做出「{name}」= {' + '.join(comp)}"
                                    f"（累计动手 {who.c.get('造', 0)} 次，概率 {p:.2f}）",
                              who, None, "反复动手", "技术出现", 0)

        # 战争：不再是随机抽一格扣 50，而是按仇恨榜打一场
        if tick % WAR_EVERY == 0:
            alive = [a for a in agents if a.alive]
            if len(alive) > 40:
                tribes: Dict[int, int] = {}
                for a in alive:
                    tribes[a.tribe] = tribes.get(a.tribe, 0) + 1
                if len(tribes) > 1:
                    # 选仇最深的一对；没仇就选人最多的族去挑最弱的邻族
                    pair = None
                    if world.grudge:
                        pair = max(world.grudge.items(),
                                   key=lambda kv: kv[1] if kv[0][0] < kv[0][1] else -1)[0]
                        if pair[0] == pair[1]:
                            pair = None
                    if pair is None:
                        order = sorted(tribes, key=lambda k: -tribes[k])
                        if order and order[0] != order[-1]:
                            # 两族地理上要挨着才打得起来
                            ca = world.epochs[-1]["centroids"] if world.epochs else {}
                            da = min(order, key=lambda t: min(
                                (_dist2(ca.get(t, (0, 0)), ca.get(o, (0, 0)))
                                 for o in order if o != t), default=99))
                            db = min((o for o in order if o != da),
                                     key=lambda o: _dist2(ca.get(da, (0, 0)), ca.get(o, (0, 0))))
                            pair = (da, db)
                    if pair:
                        ta, tb = pair
                        a_side = [a for a in alive if a.tribe == ta]
                        b_side = [a for a in alive if a.tribe == tb]
                        # 只打边界上的：两族最近个体各取几个
                        a_side.sort(key=lambda a: min(
                            (_dist2((a.cell % W, a.cell // W),
                                    (b.cell % W, b.cell // W)) for b in b_side), default=999))
                        b_side.sort(key=lambda b: min(
                            (_dist2((b.cell % W, b.cell // W),
                                    (a.cell % W, a.cell // W)) for a in a_side), default=999))
                        n_sk = min(6, len(a_side), len(b_side))
                        kills = robs = rob_total = 0
                        for k in range(n_sk):
                            x, y = a_side[k], b_side[k]
                            if not x.alive or not y.alive:
                                continue
                            if r.random() < 0.5:
                                dmg = 45
                                y.energy -= dmg
                                y.mind.feel("痛", dmg)
                                y.wound += 1
                                if y.energy <= 0:
                                    y.alive = False
                                    world.occ[y.cell] = -1
                                    world.deaths += 1
                                    world.epoch_deaths += 1
                                    x.kills += 1
                                    kills += 1
                                world.log("战", f"{x.name} 冲阵，砍倒 {y.name}"
                                                f"（{'死' if not y.alive else f'剩 {y.energy}'}）",
                                          x, y, "族仇", "击杀" if not y.alive else f"-{dmg}", dmg)
                            else:
                                take = min(y.energy // 4, 20)
                                y.energy -= take
                                x.energy = min(ENERGY_MAX, x.energy + take)
                                robs += 1
                                rob_total += take
                                world.log("战", f"{x.name} 冲进 {y.name} 的营地，夺粮 {take}",
                                          x, y, "族仇", f"-{take}能量", take)
                            world.fights += 1
                            world.epoch_fights += 1
                        world.hit_grudge(ta, tb, n_sk)
                        world.log("战报", f"部落{ta} 与 部落{tb} 交兵：{n_sk} 组对冲，"
                                       f"死 {kills} 夺粮 {rob_total} 能量（{robs} 次得手，累计仇恨 "
                                       f"{world.grudge.get((ta, tb), 0)}）",
                                  None, None, "族仇累积", f"死{kills}", kills)
                        world.mark(f"战:{ta}-{tb}",
                                   f"部落{ta} 与 部落{tb} 第一次开战")

        # 剧情快照：定期定格，供"变化"对比
        if tick % EPOCH == 0:
            world.snapshot(agents)

    if pool:
        pool.shutdown()

    elapsed = time.perf_counter() - t0
    alive = [a for a in agents if a.alive]
    roles: Dict[str, int] = {}
    for a in alive:
        k = a.classify(world)
        roles[k] = roles.get(k, 0) + 1
    reliables = sum(len(a.mind.firewall.reliable) for a in alive)
    quaran = sum(len(a.mind.firewall.quarantine) for a in alive)
    facts = sum(a.mind.engine.fact_count for a in alive)
    collapses = sum(a.mind.collapses for a in alive)

    return dict(seed=seed, ticks=ticks, total=len(agents), alive=len(alive),
                deaths=world.deaths, births=world.births, fights=world.fights,
                tech=dict(world.tech), roles=roles, events=world.events[:40],
                claims=world.claims_sent, reliable=reliables, quarantine=quaran,
                facts=facts, collapses=collapses, elapsed=elapsed,
                agent_ticks=alive_sum, threads=threads,
                chronicle=world.chronicle, epochs=world.epochs,
                grudge=world.grudge, marks=world.marks)


def show(res: dict) -> None:
    print(f"\n=== seed {res['seed']} | {res['ticks']} tick | "
          f"{res['elapsed']:.2f}s | {res['agent_ticks']/max(res['elapsed'],1e-9):,.0f} 个体·tick/s ===")
    print(f"种群 {res['total']} → 存活 {res['alive']}（生{res['births']} 死{res['deaths']}）"
          f" | 冲突{res['fights']} | 广播{res['claims']}")
    print(f"技术：{res['tech'] or '无'}")
    print(f"角色：{res['roles']}")
    print(f"引擎事实{res['facts']} 可靠条目{res['reliable']} 隔离{res['quarantine']} 崩溃{res['collapses']}")
    for e in res["events"][:8]:
        print("  " + e)
    for line in epoch_report(res, limit=6)[:80]:
        print(line)


# ------------------------------------------------------------
# 剧情：按窗口取事、按变化讲人
# ------------------------------------------------------------
PRIORITY = {"首次": 0, "技": 1, "战报": 2, "杀": 3, "战": 4, "兽": 5, "生": 6,
            "抢": 7, "饥": 8, "伤": 9, "挡": 10, "始": 11}


def _pick(events: List[dict], limit: int) -> List[dict]:
    """一个窗口里，按重要性取几条；同类过多就按时间均匀取样，不假装全是大事。
    首次记录若和同 tick 的击杀描述同一件事，视为重复，只留一条。"""
    if not events:
        return []
    events = [e for e in events
              if not (e["kind"] == "首次" and "打死" in e["text"]
                      and any(x["kind"] == "杀" and x["t"] == e["t"]
                              and (x["whom"] or "\0") in e["text"] for x in events))]
    events = sorted(events, key=lambda e: (PRIORITY.get(e["kind"], 99), e["t"]))
    out, seen = [], {}
    for e in events:
        k = e["kind"]
        cap = 1 if k in ("战报", "技", "首次", "杀", "兽", "生") else 2
        if seen.get(k, 0) >= cap:
            continue
        seen[k] = seen.get(k, 0) + 1
        out.append(e)
        if len(out) >= limit:
            break
    return sorted(out, key=lambda e: e["t"])


def _fmt_tribe_row(cur: dict, prev: Optional[dict]) -> str:
    parts = []
    for t in sorted(cur["tribe_n"], key=lambda k: -cur["tribe_n"][k]):
        n = cur["tribe_n"][t]
        d = n - prev["tribe_n"].get(t, 0) if prev else 0
        arrow = "" if not prev else (f"（{d:+d}）" if d else "（持平）")
        parts.append(f"{t}号{n}人{arrow}")
    return "｜".join(parts)


def _grudge_top(g: Dict[Tuple[int, int], int], k: int = 2) -> str:
    seen = set()
    rows = []
    for (a, b), v in sorted(g.items(), key=lambda kv: -kv[1]):
        key = (min(a, b), max(a, b))
        if key in seen:
            continue
        seen.add(key)
        rows.append(f"部落{key[0]}↔{key[1]} 累计 {v}")
        if len(rows) >= k:
            break
    return "；".join(rows) or "无"


def epoch_report(res: dict, limit: int = 4) -> List[str]:
    """每一期：变了什么 + 谁干了什么。"""
    eps = res.get("epochs") or []
    ch = res.get("chronicle") or []
    if not eps:
        return []
    out = []
    for i, s in enumerate(eps):
        prev = eps[i - 1] if i else None
        if prev is None:
            out.append(f"\n── 第0期 t={s['t']} ── 开局：{s['pop']} 人，粮 {s['food']}，"
                       f"平均能量 {s['avg_energy']}")
            continue
        lo, hi = prev["t"], s["t"]
        win = [e for e in ch if lo < e["t"] <= hi]
        dp = s["pop"] - prev["pop"]
        df = s["food"] - prev["food"]
        de = s["avg_energy"] - prev["avg_energy"]
        trend = []
        trend.append(f"人口 {prev['pop']}→{s['pop']}（{dp:+d}）")
        trend.append(f"粮 {prev['food']}→{s['food']}（{df:+d}）")
        trend.append(f"平均能量 {prev['avg_energy']}→{s['avg_energy']}（{de:+d}）")
        if s["beasts"] != prev["beasts"]:
            trend.append(f"兽 {prev['beasts']}→{s['beasts']}")
        out.append(f"\n── 第{i}期 t={lo}~{hi} ── " + "｜".join(trend))
        out.append("  部落：" + _fmt_tribe_row(s, prev))
        # 死因结构：把"人口 -318"这种干数字讲成人话
        starve = sum(1 for e in win if e["kind"] == "饥")
        slain = sum(1 for e in win if e["kind"] == "杀" or
                    (e["kind"] == "战" and e["effect"] == "击杀"))
        beast = sum(1 for e in win if e["kind"] == "兽" and e["effect"] == "死亡")
        if starve + slain + beast:
            out.append(f"  死因：饿死{starve}／被杀{slain}／兽咬{beast}"
                       + ("　← 本期是饥荒" if starve > max(slain, beast) * 2 and starve > 20 else ""))
        out.append("  角色：" + "、".join(f"{k}{v}" for k, v in
                                        sorted(s["roles"].items(), key=lambda kv: -kv[1])))
        out.append("  仇恨：" + _grudge_top(s["grudge"]))
        if s["tech"] != prev["tech"]:
            added = [x for x in s["tech"] if x not in prev["tech"]]
            if added:
                out.append("  新技术：" + "、".join(added))
        # 迁了没
        moved = []
        for t, c in s["centroids"].items():
            pc = prev["centroids"].get(t)
            if pc and _dist2(c, pc) > 4:
                moved.append(f"{t}号 {pc}→{c}")
        if moved:
            out.append("  迁徙：" + "；".join(moved[:3]))
        # 谁在这一期最狠
        killers = {}
        for e in win:
            if e["kind"] == "杀" and e["who"]:
                killers[e["who"]] = killers.get(e["who"], 0) + 1
        if killers:
            top = sorted(killers.items(), key=lambda kv: -kv[1])[:2]
            out.append("  下手最重：" + "、".join(f"{k} 杀 {v}" for k, v in top))
        for e in _pick(win, limit):
            extra = ""
            if e["cause"] or e["effect"]:
                extra = f"  〔因:{e['cause'] or '—'}／果:{e['effect'] or '—'}〕"
            out.append(f"  · t{e['t']} {e['text']}{extra}")
        out.append(f"  本窗口事件 {len(win)} 条")
    return out


def write_story(res: dict, path: str) -> None:
    """落一份可读的编年史：期快照 + 事件流 + 人物小传。"""
    ch = res.get("chronicle") or []
    L = []
    L.append(f"# 剧情编年史 · seed {res['seed']} · {res['ticks']} tick")
    L.append("")
    L.append(f"- 种群 {res['total']} → 存活 {res['alive']}（生 {res['births']} 死 {res['deaths']}）")
    L.append(f"- 冲突 {res['fights']} 次｜技术 {res['tech'] or '无'}")
    L.append(f"- 角色 {res['roles']}")
    L.append("")
    L.append("## 一、分期变化")
    L.extend(epoch_report(res, limit=6))
    L.append("")
    L.append("## 二、首次记录（这个世界第一次发生的事）")
    for e in ch:
        if e["kind"] == "首次" and "见血" not in e["text"]:
            L.append(f"- t{e['t']} {e['text']}")
    feud_starts = [(e["t"], e["text"]) for e in ch
                   if e["kind"] == "首次" and "见血" in e["text"]]
    if feud_starts:
        L.append("")
        L.append(f"**仇恨起点（{len(feud_starts)} 对部落先后见血）**："
                 + "；".join(f"t{t} {x.split(' 第一次见血')[0]}" for t, x in feud_starts))
    L.append("")
    L.append("## 三、冲突流水（谁、为什么、结果）")
    L.append("")
    kinds = {}
    for e in ch:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    L.append("全量事件：" + "、".join(f"{k} {v}" for k, v in
                                    sorted(kinds.items(), key=lambda kv: -kv[1])))
    L.append("")
    L.append("> 同族「内斗」只伤不死（这一族还要一起活），不逐条列；下表只收见血的。")
    L.append("")
    L.append("| tick | 类型 | 出手方 | 对象 | 起因 | 结果 | 代价 |")
    L.append("|---|---|---|---|---|---|---|")
    rows = [e for e in ch if e["kind"] in ("杀", "战报", "抢")
            or (e["kind"] == "战" and e["effect"] == "击杀")]
    # 每期最多留 8 条，免得变成流水账；先按发生顺序，满额后丢掉同类
    per_win: Dict[int, int] = {}
    kept = []
    for e in rows:
        w = e["t"] // max(1, EPOCH)
        if per_win.get(w, 0) >= 8:
            continue
        per_win[w] = per_win.get(w, 0) + 1
        kept.append(e)
    for e in kept[:240]:
        L.append(f"| {e['t']} | {e['kind']} | {e['who'] or '—'} | {e['whom'] or '—'} "
                 f"| {e['cause'] or '—'} | {e['effect'] or '—'} | {e['cost'] or '—'} |")
    if len(kept) > 240:
        L.append(f"| … | | 另有 {len(kept)-240} 条见血记录未列出 | | | | |")
    L.append("")
    L.append("### 死因")
    L.append("")
    L.append("| 死因 | 人次 | 举例 |")
    L.append("|---|---|---|")
    for k, label in (("饥", "饿死"), ("杀", "被同类杀"), ("兽", "被兽咬死")):
        ex = next((e["text"] for e in ch if e["kind"] == k and e["effect"] == "死亡"), "—")
        n = sum(1 for e in ch if e["kind"] == k and e["effect"] == "死亡")
        L.append(f"| {label} | {n} | {ex} |")
    L.append("## 四、人物小传（顶端几个，带时间线）")
    L.append("")
    L.append("| 人物 | 最终角色 | 杀 | 抢 | 助 |")
    L.append("|---|---|---|---|---|")
    eps = res.get("epochs") or []
    tops = eps[-1]["top"] if eps else []
    for name, role, k, s, h in tops:
        L.append(f"| {name} | {role} | {k} | {s} | {h} |")
    L.append("")
    for name, role, k, s, h in tops:
        mine = [e for e in ch if e["who"] == name or e["whom"] == name]
        if not mine:
            continue
        L.append(f"**{name}**（{role}，杀{k} 抢{s} 助{h}）")
        for e in mine[:8]:
            L.append(f"- t{e['t']} {e['text']}")
        L.append("")
    L.append("")
    L.append("## 五、技术涌现")
    L.append("")
    for e in ch:
        if e["kind"] == "技":
            L.append(f"- t{e['t']} {e['text']}")
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"剧情编年史 -> {path}（{len(ch)} 条事件）")


def gil_report(threads: int) -> None:
    free = not getattr(sys, "_is_gil_enabled", lambda: True)()
    print(f"Python {sys.version.split()[0]} | 核 {os.cpu_count()} | "
          f"free-threaded={'是' if free else '否（GIL 开着）'} | threads={threads}")
    if threads > 1 and not free:
        print("  提示：GIL 构建下线程不会加速纯 Python 计算。要吃满多核请用 --workers。")
        print("  本程序仍按分片结构跑（结果与串行一致），并在 --bench 里给你实测数字。")


def tech_report() -> None:
    lx = shared_lexicon()
    ok, bad = [], []
    for name, ((a, b), _p) in TECH_DEFS.items():
        if lx.cid(a) is not None and lx.cid(b) is not None:
            ok.append(f"{name}={a}+{b}")
        else:
            miss = [c for c in (a, b) if lx.cid(c) is None]
            bad.append(f"{name}(缺{'/'.join(miss)})")
    print(f"  技术可涌现：{'、'.join(ok)}")
    if bad:
        print(f"  被词表剔除：{'、'.join(bad)}  ← 组成不在内核，不许凭空造技术")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--ticks", type=int, default=480)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--agents", type=int, default=48, help="初始个体总数")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seeds", type=int, default=0, help="从1到这个数作为种子列表")
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--check-parallel", action="store_true")
    ap.add_argument("--story", default="", help="把剧情编年史写到这个 md 路径")
    ap.add_argument("--epoch", type=int, default=EPOCH, help="快照期长")
    a = ap.parse_args()
    globals()["EPOCH"] = a.epoch

    gil_report(a.threads)
    tech_report()

    if a.bench:
        print("\n--- 单世界：serial / threads=8 ---")
        r1 = run_world(a.seed, a.ticks, 1)
        r2 = run_world(a.seed, a.ticks, 8)
        print(f"serial  {r1['elapsed']:.2f}s  {r1['agent_ticks']/r1['elapsed']:,.0f}/s")
        print(f"threads {r2['elapsed']:.2f}s  {r2['agent_ticks']/r2['elapsed']:,.0f}/s")
        same = (r1["alive"] == r2["alive"] and r1["deaths"] == r2["deaths"]
                and r1["fights"] == r2["fights"] and r1["roles"] == r2["roles"])
        print(f"结果一致：{'是' if same else '否'}（并行只改速度，不改结论）")
        print("\n--- 多世界：workers=1 / workers=min(核,16) ---")
        w = min(os.cpu_count() or 4, 16)
        t0 = time.perf_counter()
        for s in range(1, w + 1):
            run_world(s, a.ticks, 1)
        t_serial = time.perf_counter() - t0
        t0 = time.perf_counter()
        with ProcessPoolExecutor(max_workers=w) as ex:
            list(ex.map(_one, [(s, a.ticks, 6) for s in range(1, w + 1)]))
        t_par = time.perf_counter() - t0
        print(f"{w} 个世界串行 {t_serial:.2f}s | 进程并行 {t_par:.2f}s | 加速 {t_serial/t_par:.2f}×")
        return

    if a.check_parallel:
        r1 = run_world(a.seed, a.ticks, 1)
        r2 = run_world(a.seed, a.ticks, 8)
        keys = ("alive", "deaths", "births", "fights", "roles", "tech", "claims")
        bad = [k for k in keys if r1[k] != r2[k]]
        print("串行 vs 8线程：", "完全一致 ✓" if not bad else f"不一致 ✗ {bad}")
        return

    if a.workers > 1 or a.seeds:
        n = a.seeds or a.workers
        jobs = [(s, a.ticks, max(1, a.agents // 8)) for s in range(1, n + 1)]
        t0 = time.perf_counter()
        with ProcessPoolExecutor(max_workers=a.workers or n) as ex:
            results = list(ex.map(_one, jobs))
        wall = time.perf_counter() - t0
        agg: Dict[str, int] = {}
        for r in results:
            for k, v in r["roles"].items():
                agg[k] = agg.get(k, 0) + v
        print(f"\n{n} 个世界（{a.ticks} tick）并行完成，墙钟 {wall:.2f}s，"
              f"总个体·tick {sum(r['agent_ticks'] for r in results):,}")
        for r in results[:4]:
            show(r)
        print(f"\n汇总角色分布：{agg}")
        print(f"平均存活 {sum(r['alive'] for r in results)/n:.0f} | "
              f"技术出现 {sum(len(r['tech']) for r in results)/n:.1f} 项/世界 | "
              f"平均崩溃 {sum(r['collapses'] for r in results)/n:.0f}")
        return

    res = run_world(a.seed, a.ticks, a.threads, per_tribe=max(1, a.agents // 8))
    show(res)
    if a.story:
        write_story(res, a.story)


def _one(job) -> dict:
    seed, ticks, pt = job
    return run_world(seed, ticks, 1, verbose=False, per_tribe=pt)


if __name__ == "__main__":
    main()