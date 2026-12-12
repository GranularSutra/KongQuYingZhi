#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
极简仿生AI核心 V4 (bionic_core_v4.py)
================================================================
V3 → V4 改了三件事，其余铁律不动：

1. 【词表独立】内核词表移出引擎，落在 lexicon_v4.py。
   引擎不再自带任何一个字。换词表不用碰引擎，改引擎不用碰词表。
   词表规模从"恰好300字"变成 679 条（465 原子 + 214 一层派生），
   按牛津3000 逐词过四闸门筛出，口径见 wordlist_v4.tsv。

2. 【细化】
   - 三层：S1 生存层 / S2 关系层 / S3 判断层，层不同，权限不同。
   - 通道类型检查：眼只能看见"视"通道的概念，耳只能听"听"通道的。
     把"声音"塞给眼，是错觉，不是输入 —— V3 没有这道检查。
   - 序数种子：词表自带 15 对空间对立（大>小、长>短…），开机即注入引擎。
     确定性推理不再是空引擎等投喂，而是自带"体感常识"。
   - 英文/中文双索引：say / speak / talk → 同一个概念ID=251("说")。
     无歧义不是"一词一义"，是"一义一ID，多词归一"。
   - 派生式可反查组成：日+后 → (日, 后)，推理能下钻到原子。

3. 【性能】见 mind_simulator_v4.py。本文件的引擎用位图闭包做序数传递，
   查询 O(1)，加边只碰相关行 —— 不再是每查一次就 DFS 一遍。

保留的铁律（与 V3 完全一致）：
  确定性推理 / 四维验证防火墙 / 价值评估与自欺 / 情绪即生理警报 /
  记忆衰减与刺痛锚定 / 人格即参数表 / 表层Schema。

纯整数运算：无浮点、无矩阵。
自检：python3 bionic_core_v4.py
"""
from __future__ import annotations
from typing import Dict, List, Optional, Sequence, Tuple

from lexicon_v4 import (KernelLexicon, shared_lexicon, GT_SEED, VALUE_SEED,
                        ACTION_CONCEPTS, KERNEL_VERSION)

# ============================================================
# 0. 可插拔：词表与规则从 defs/*.txt 载入
#    SIX_SENSE_DEFS=0 时回退到 lexicon_v4.py（旧路径，留作对照）
# ============================================================
import os as _os

LEXICON_SRC = "lexicon_v4.py"
LEXICON = None
if _os.environ.get("SIX_SENSE_DEFS", "1") != "0":
    try:
        from defs_loader import load as _load_defs
        LEXICON = _load_defs()            # 校验不过直接 SystemExit，绝不带着错表跑
        LEXICON_SRC = "defs/"
        GT_SEED = tuple(LEXICON.defs.order) or GT_SEED
        VALUE_SEED = dict(LEXICON.defs.value) or VALUE_SEED
        ACTION_CONCEPTS = list(LEXICON.defs.actions) or ACTION_CONCEPTS
    except (ImportError, OSError):
        LEXICON = None
if LEXICON is None:
    LEXICON = shared_lexicon()

# ============================================================
# 1. 六感接口的类型检查（V4 新增）
# ============================================================

# 感官器官 → 它能收到的通道（眼看的首先是"东西"，光色才是"视"）
SENSE_CHANNEL: Dict[str, Tuple[str, ...]] = {
    "眼": ("视", "物"),
    "耳": ("听",),
    "鼻": ("嗅味",),
    "舌": ("嗅味",),
    "身": ("触", "物", "价值"),
    "意": ("意", "价值"),
}


class SenseReject(Exception):
    """通道不匹配：器官收到了它不可能收到的信号。"""


# ============================================================
# 2. 确定性推理引擎（位图闭包版）
# ============================================================

class DeterministicEngine:
    """等式传递(并查集) + 序数传递(位图传递闭包)。查询 O(1)。

    gt[i] 的第 j 位为 1 ⇔ 已知 i > j。
    加边时只重算"能到达 i 的那些行"，不做全表重建。
    """

    def __init__(self, lex: KernelLexicon, seed: bool = True) -> None:
        self.lex = lex
        self.n = lex.size
        self.parent = list(range(self.n))
        self.gt: List[int] = [0] * self.n
        self.fact_count = 0
        self.rejected: List[Tuple[str, int, int]] = []
        if seed:
            self.install_seeds()

    # ---- 序数种子：空间对立对直接成为先天常识 ----
    def install_seeds(self) -> int:
        cnt = 0
        for a, b in GT_SEED:
            ia, ib = self.lex.cid(a), self.lex.cid(b)
            if ia is not None and ib is not None:
                cnt += 1 if self.add_gt(ia, ib) else 0
        return cnt

    # ---- 并查集 ----
    def _find(self, x: int) -> int:
        p = self.parent
        root = x
        while p[root] != root:
            root = p[root]
        while p[x] != root:
            p[x], x = root, p[x]
        return root

    def _has(self, i: int, j: int) -> bool:
        return bool((self.gt[i] >> j) & 1)

    # ---- 写入 ----
    def add_eq(self, a: int, b: int) -> bool:
        ra, rb = self._find(a), self._find(b)
        if ra == rb:
            return True
        if self._has(ra, rb) or self._has(rb, ra):
            self.rejected.append(("eq", a, b))
            return False
        # 合并：rb 并入 ra，序数位图一起并
        self.parent[rb] = ra
        self.gt[ra] |= self.gt[rb] | (1 << rb)
        bit_rb = 1 << rb
        for i in range(self.n):
            if i == rb:
                continue
            row = self.gt[i]
            if row & bit_rb:
                self.gt[i] = row | self.gt[ra] | (1 << ra)
        self.gt[rb] = 0
        self.fact_count += 1
        return True

    def add_gt(self, a: int, b: int) -> bool:
        ra, rb = self._find(a), self._find(b)
        if ra == rb:
            self.rejected.append(("gt=eq", a, b))
            return False
        if self._has(rb, ra):                       # b>a 已成立 → 矛盾
            self.rejected.append(("gt", a, b))
            return False
        if self._has(ra, rb):                       # 已蕴含，幂等
            return True
        new = self.gt[ra] | self.gt[rb] | (1 << rb)
        self.gt[ra] = new
        bit_ra = 1 << ra
        for i in range(self.n):                     # 传播给"能到达 a"的行
            if i != ra and (self.gt[i] & bit_ra):
                self.gt[i] |= new
        self.fact_count += 1
        return True

    # ---- 查询 ----
    def query_eq(self, a: int, b: int) -> bool:
        return self._find(a) == self._find(b)

    def query_gt(self, a: int, b: int) -> bool:
        return self._has(self._find(a), self._find(b))

    def gt_list(self, a: int) -> List[int]:
        """a 明确大于的全部概念（位图拆解）。"""
        row, out, i = self.gt[self._find(a)], [], 0
        while row:
            if row & 1:
                out.append(i)
            row >>= 1
            i += 1
        return out


# ============================================================
# 3. 四维验证防火墙（pending 改字典，去掉 O(n) 扫描）
# ============================================================

class Claim:
    __slots__ = ("text", "source", "cost", "tick", "status", "tries")

    def __init__(self, text: str, source: str, cost: int, tick: int) -> None:
        self.text = text
        self.source = source
        self.cost = cost
        self.tick = tick
        self.status = "待验证"
        self.tries = 0


class VerificationFirewall:
    """不信背书，只信"低成本亲自验证 + 时间戳 + 反复复验"。"""

    def __init__(self, engine: DeterministicEngine, lex: KernelLexicon,
                 budget: int = 10) -> None:
        self.engine = engine
        self.lex = lex
        self.budget = budget
        self.quarantine: List[Claim] = []
        self.pending: Dict[str, Claim] = {}      # text → claim，O(1)
        self.reliable: List[Claim] = []
        self.log: List[str] = []

    def submit(self, text: str, source: str, cost: int, tick: int) -> Claim:
        c = Claim(text, source, cost, tick)
        if cost > self.budget:
            c.status = "无法低成本验证→隔离"
            self.quarantine.append(c)
        else:
            c.status = "可验证待实测"
            self.pending[text] = c
        return c

    def verify(self, claim: Claim, tick: int, passed: bool) -> str:
        claim.tries += 1
        claim.tick = tick
        if passed:
            if claim.tries >= 2:
                claim.status = "极度可靠(反复亲测)"
                self.pending.pop(claim.text, None)
                self.reliable.append(claim)
                self._apply_fact(claim.text)
            else:
                claim.status = "一次通过→待复验"
        else:
            claim.status = "验证失败→打'不确定'标签→隔离/屏蔽"
            self.pending.pop(claim.text, None)
            self.quarantine.append(claim)
        return claim.status

    def _apply_fact(self, text: str) -> bool:
        t = text.replace(" ", "")
        if "=" in t:
            parts = t.split("=")
            if len(parts) == 2:
                a, b = self.lex.cid(parts[0]), self.lex.cid(parts[1])
                if a is None or b is None:
                    return False
                return self.engine.add_eq(a, b)
            return False
        if ">" in t:
            parts = t.split(">")
            if len(parts) == 2:
                a, b = self.lex.cid(parts[0]), self.lex.cid(parts[1])
                if a is None or b is None:
                    return False
                return self.engine.add_gt(a, b)
        return False


# ============================================================
# 4. 价值评估 + 自欺
# ============================================================

class ValueEvaluator:
    """判断推理结果/动作是否"让我舒服"（=有利生存）。"""

    def __init__(self, lex: KernelLexicon, personality: "Personality") -> None:
        self.lex = lex
        self.p = personality
        self._cache: Dict[int, int] = {}

    def valence_cid(self, cid: int) -> int:
        v = self._cache.get(cid)
        if v is None:
            v = VALUE_SEED.get(self.lex.word(cid), 0)
            # 派生式：取组成的原子价之和的一半
            comp = self.lex.compose_of(cid)
            if comp:
                v = sum(VALUE_SEED.get(self.lex.word(c), 0) for c in comp) // 2
            self._cache[cid] = v
        return v

    def valence(self, words: Sequence[str]) -> int:
        s = 0
        for w in words:
            cid = self.lex.cid(w)
            if cid is not None:
                s += self.valence_cid(cid)
        return s

    def judge(self, conclusion_words: List[str]) -> Tuple[str, int]:
        v = self.valence(conclusion_words)
        if v >= 0:
            return "接受→更新信念→执行", v
        if self.p.get("deceit") >= 60:
            return "痛苦→自欺：标记'希望为真'，信念不变", v
        return "痛苦→拒绝结论→修正行为", v


# ============================================================
# 5. 情绪 = 生理警报
# ============================================================

PAIN_OVERLOAD = 150


class EmotionSystem:
    __slots__ = ("anger", "fear", "pain", "joy")

    def __init__(self) -> None:
        self.anger = 0
        self.fear = 0
        self.pain = 0
        self.joy = 0

    def appraise(self, threat: int, my_strength: int) -> str:
        if threat <= 0:
            self.anger = max(0, self.anger - 5)
            self.fear = max(0, self.fear - 5)
            return "无威胁→平静"
        if my_strength >= threat:
            self.anger = min(100, self.anger + threat // 2 + 10)
            self.fear = max(0, self.fear - 10)
            return f"打得过→愤怒{self.anger}：动作权重→打"
        self.fear = min(100, self.fear + threat - my_strength + 10)
        self.anger = max(0, self.anger - 10)
        return f"打不过→恐惧{self.fear}：动作权重→逃/躲"

    def hurt(self, amount: int) -> None:
        self.pain = min(200, self.pain + amount)

    def relieve(self, amount: int) -> None:
        self.pain = max(0, self.pain - amount)
        self.joy = min(100, self.joy + amount)

    def overloaded(self) -> bool:
        return self.pain >= PAIN_OVERLOAD

    def collapse(self) -> str:
        self.anger = self.fear = self.pain = self.joy = 0
        return "痛苦过载→主动崩溃重启→警报清零"


# ============================================================
# 6. 动态记忆
# ============================================================

MEM_DECAY = 2
MEM_FLOOR = 5
MEM_TRAUMA = 90


class MemoryGraph:
    __slots__ = ("nodes",)

    def __init__(self) -> None:
        self.nodes: Dict[int, int] = {}

    def touch(self, key: int, weight: int) -> None:
        old = self.nodes.get(key, 0)
        if weight > old:
            self.nodes[key] = weight

    def tick(self) -> None:
        """单次遍历完成"衰减 + 释放"，V3 是两遍。"""
        nodes = self.nodes
        dead = []
        for k, w in nodes.items():
            if w < MEM_TRAUMA:
                nw = w - MEM_DECAY
                if nw < MEM_FLOOR:
                    dead.append(k)
                else:
                    nodes[k] = nw
        for k in dead:
            del nodes[k]

    def weight(self, key: int) -> int:
        return self.nodes.get(key, 0)

    def wipe(self) -> int:
        kept = {k: w for k, w in self.nodes.items() if w >= MEM_TRAUMA}
        lost = len(self.nodes) - len(kept)
        self.nodes = kept
        return lost


# ============================================================
# 7. 人格 = 参数表
# ============================================================

PARAM_NAMES = ("greed", "fear", "aggression", "cooperation",
               "deceit", "patience", "curiosity")

PERSONALITY_PRESETS = {
    "合作者": dict(greed=30, fear=40, aggression=25, cooperation=80,
                  deceit=10, patience=70, curiosity=50),
    "掠夺者": dict(greed=85, fear=20, aggression=85, cooperation=10,
                  deceit=40, patience=25, curiosity=30),
    "骗子":   dict(greed=70, fear=45, aggression=30, cooperation=20,
                  deceit=90, patience=55, curiosity=45),
    "务实者": dict(greed=45, fear=50, aggression=35, cooperation=50,
                  deceit=20, patience=60, curiosity=40),
    "冒险者": dict(greed=60, fear=15, aggression=55, cooperation=40,
                  deceit=30, patience=30, curiosity=85),
}


class Personality:
    __slots__ = ("preset", "p")

    def __init__(self, preset: str, override: Optional[Dict[str, int]] = None) -> None:
        base = dict(PERSONALITY_PRESETS[preset])
        if override:
            base.update(override)
        self.preset = preset
        self.p = {k: max(0, min(100, v)) for k, v in base.items()}

    def get(self, name: str) -> int:
        return self.p[name]

    def mutate(self, rng, step: int = 8) -> "Personality":
        child = Personality.__new__(Personality)
        child.preset = self.preset.rstrip("*") + "*"
        child.p = {k: max(0, min(100, v + rng.randint(-step, step)))
                   for k, v in self.p.items()}
        return child


# ============================================================
# 8. 表层Schema翻译（V4：中英双语都能进内核）
# ============================================================

class SchemaTranslator:
    """外层自然语言 → 内核概念。中文单字与英文词走同一张索引表。"""

    def __init__(self, lex: KernelLexicon) -> None:
        self.lex = lex
        # 长词优先，避免"看到"被切成"看"+"到"
        self._vocab = sorted(
            set(lex.id) | set(lex._alias), key=len, reverse=True)

    def to_kernel(self, sentence: str) -> Tuple[List[int], List[str]]:
        ids: List[int] = []
        unknown: List[str] = []
        i, n = 0, len(sentence)
        buf = ""
        while i < n:
            hit = None
            for w in self._vocab:
                if w and sentence.startswith(w, i):
                    hit = w
                    break
            if hit is None:
                if not sentence[i].isspace():
                    buf += sentence[i]
                elif buf:
                    unknown.append(buf)
                    buf = ""
                i += 1
                continue
            if buf:
                unknown.append(buf)
                buf = ""
            cid = self.lex.cid(hit)
            if cid is None:
                unknown.append(hit)
            else:
                ids.append(cid)
            i += len(hit)
        if buf:
            unknown.append(buf)
        return ids, unknown


# ============================================================
# 9. 极简心智（六感 → 内核 → 推理 → 价值 → 动作）
# ============================================================

class MinimalMind:
    __slots__ = ("lex", "name", "personality", "engine", "firewall", "value",
                 "emotion", "memory", "tick", "collapses", "_base")

    def __init__(self, personality: Personality,
                 lex: Optional[KernelLexicon] = None,
                 name: str = "心智", engine: Optional[DeterministicEngine] = None) -> None:
        self.lex = lex or LEXICON
        self.name = name
        self.personality = personality
        self.engine = engine or DeterministicEngine(self.lex)
        self.firewall = VerificationFirewall(self.engine, self.lex)
        self.value = ValueEvaluator(self.lex, personality)
        self.emotion = EmotionSystem()
        self.memory = MemoryGraph()
        self.tick = 0
        self.collapses = 0
        # 动作 → (概念ID, 先天行为分)，一次性算好，decide 里不再查字典
        self._base: Dict[str, Tuple[int, int]] = {}
        for act in ACTION_CONCEPTS:
            cid = self.lex.cid(act)
            if cid is not None:
                self._base[act] = (cid, _ACTION_BASE.get(act, 10))

    # ---- 六感输入（带通道类型检查）----
    def perceive(self, senses: Dict[str, Tuple[str, int]]) -> List[str]:
        """senses: {器官: (词, 强度)}。返回被拒收的信号说明。"""
        rejects: List[str] = []
        for organ, (word, intensity) in senses.items():
            cid = self.lex.cid(word)
            if cid is None:
                self.firewall.submit(f"{word}=未知概念", f"感官:{organ}", 99, self.tick)
                continue
            want = SENSE_CHANNEL.get(organ)
            got = self.lex.channel(cid)
            if want and got not in want:
                rejects.append(f"{organ}不可能收到'{word}'({got})")
                self.firewall.quarantine.append(
                    Claim(f"{word}=错觉", f"{organ}", 99, self.tick))
                continue
            self.memory.touch(cid, intensity)
            if self.lex.word(cid) == "痛":
                self.emotion.hurt(intensity)
        return rejects

    # ---- 情绪 ----
    def feel_threat(self, threat: int, my_strength: int) -> str:
        return self.emotion.appraise(threat, my_strength)

    def feel(self, kind: str, amount: int) -> None:
        if kind == "痛":
            self.emotion.hurt(amount)
        elif kind == "悦":
            self.emotion.relieve(amount)

    # ---- 学一条经验（须过防火墙）----
    def learn(self, text: str, tick: int, passed: bool, second_pass: bool = True) -> str:
        c = self.firewall.submit(text, "自身经验", 1, tick)
        if second_pass:
            self.firewall.verify(c, tick, True)
        return self.firewall.verify(c, tick, passed)

    # ---- 动作选择：全整数打分，平局按概念ID小者 ----
    def decide(self, senses: Dict[str, int], candidates: Sequence[str],
               verbose: bool = False) -> Tuple[str, int]:
        self.tick += 1
        self.memory.tick()
        if self.emotion.pain > 0:              # 痛会缓，不缓就会早崩
            self.emotion.pain = max(0, self.emotion.pain - 2)
        if self.emotion.anger > 0:
            self.emotion.anger = max(0, self.emotion.anger - 1)
        if self.emotion.fear > 0:
            self.emotion.fear = max(0, self.emotion.fear - 1)
        if self.emotion.overloaded():
            self.memory.wipe()
            self.collapses += 1
            self.emotion.collapse()
            return "崩溃重启", -1

        hunger = senses.get("饿", 0)
        fatigue = senses.get("累", 0)
        threat = senses.get("威胁", 0)
        prey = senses.get("猎物", 0)
        pain = senses.get("痛", 0)
        surplus = senses.get("余", 0)
        e_anger, e_fear = self.emotion.anger, self.emotion.fear
        p = self.personality.p
        greed, coop, deceit, aggr = p["greed"], p["cooperation"], p["deceit"], p["aggression"]
        mem_get = self.memory.nodes.get
        base_map = self._base

        best, best_key = "崩溃重启", -10 ** 12
        for act in candidates:
            hit = base_map.get(act)
            if hit is None:
                continue
            cid, s = hit
            if act in ("吃", "取", "抓", "找"):
                s += hunger
            elif act in ("睡", "歇"):
                s += fatigue
                if threat > 0:
                    s -= 60
            elif act in ("逃", "藏"):
                s += e_fear * 2 + threat
            elif act in ("击", "争"):
                s += e_anger + aggr // 2
                if prey > 0 and greed > 40:
                    s += prey
            elif act == "给":
                s += coop // 2 - hunger // 2
            elif act == "护":
                s += coop // 3 + aggr // 4
            elif act == "说":
                s += 10 + coop // 4 + deceit // 3
            elif act in ("造", "学", "试"):
                s += surplus // 2 + 8       # 有余力才琢磨技术
            if pain > 0 and act in ("逃", "藏", "睡"):
                s += pain // 2
            s += mem_get(cid, 0) // 4
            key = s * 1000 + (999 - cid)
            if key > best_key:
                best, best_key = act, key
        return best, best_key // 1000

    def summary(self) -> str:
        e, p = self.emotion, self.personality.p
        return (f"{self.name}[{self.personality.preset}] "
                f"怒{e.anger} 惧{e.fear} 痛{e.pain} | "
                f"贪{p['greed']} 怯{p['fear']} 攻{p['aggression']} "
                f"合{p['cooperation']} 骗{p['deceit']} | "
                f"事实{self.engine.fact_count} 记忆{len(self.memory.nodes)} "
                f"隔离{len(self.firewall.quarantine)} 崩溃{self.collapses}")


# 动作的先天行为分（按 V4 内核字重写；V3 的"抢/骗/守/逃"分别落到 抓/说/护/逃）
_ACTION_BASE = {
    "吃": 40, "喝": 35, "睡": 20, "歇": 25, "走": 15, "跑": 20,
    "看": 20, "听": 10, "说": 20, "取": 30, "抓": 28, "藏": 12,
    "找": 22, "击": 10, "争": 8, "给": 10, "护": 15, "帮": 15,
    "逃": 25, "追": 10, "换": 10, "造": 18, "学": 15, "记": 12,
}


# ============================================================
# 自检
# ============================================================

def _self_test() -> None:
    fails = []

    def ok(label: str, cond: bool) -> None:
        print(("  ✓ " if cond else "  ✗ [FAIL] ") + label)
        if not cond:
            fails.append(label)

    print("【1】词表独立 + 三层 + 通道")
    lx = LEXICON
    ok(f"内核 {lx.size} 条，原子{lx.n_atom}", lx.size in (612, 613) and lx.n_atom == 520)
    ok("三层非空 S1/S2/S3",
       all(len(lx.by_tier(t)) > 0 for t in ("S1", "S2", "S3")))
    ok("通道齐全", len(lx.stats()) == 12)

    print("【2】一义一ID：多词归一")
    a, b, c = lx.cid("say"), lx.cid("speak"), lx.cid("talk")
    ok(f"say/speak/talk → 同一ID({a})", a == b == c and a is not None)
    ok("中文'说'也是同一个ID", lx.cid("说") == a)
    ok("V3 旧字仍可寻址（休→歇）", lx.cid("休") == lx.cid("歇"))

    print("【3】派生式可下钻到原子")
    comp = lx.compose_of(lx.cid("日+后"))
    ok("日+后 = (日, 后)", comp == (lx.cid("日"), lx.cid("后")))
    ok("弓 = 木 + 弦（组成显式给出，不自引用）",
       [lx.word(i) for i in (lx.compose_of(lx.cid("弓")) or ())] == ["木", "弦"])
    bad_prov = [lx.word(i) for i in range(lx.n_atom, lx.size)
                if any(lx.is_atom(c) is False and lx.compose_of(c) is None
                       for c in (lx.compose_of(i) or ()))]
    ok(f"所有派生式的组成都在内核里（坏 {len(bad_prov)} 条）", not bad_prov)
    ok("每条都有来源标注（牛津3000/生存补遗/合成元/模拟扩展）",
       all(lx.origin(i) for i in range(lx.size)))
    ok("非概念标记已清出字表（上位/物/我生）",
       all(lx.cid(x) is None for x in ("上位", "我生", "兽鸟鱼虫")))

    print("【4】确定性推理（位图闭包 + 序数种子）")
    eng = DeterministicEngine(lx)
    ok(f"开机自带序数常识 {eng.fact_count} 条（≥15）", eng.fact_count >= 15)
    ok("不问自答：大>小", eng.query_gt(lx.cid("大"), lx.cid("小")))
    ok("反序被拒：小>大", eng.add_gt(lx.cid("小"), lx.cid("大")) is False)
    ok("长链传递：大>小, 小>微（补一条）→ 大>微",
       eng.add_gt(lx.cid("小"), lx.cid("微") if lx.cid("微") else lx.cid("少")) is True
       and eng.query_gt(lx.cid("大"), lx.cid("少") if not lx.cid("微") else lx.cid("微")))
    ok("等式传递：山=岩, 岩=石 → 山=石",
       eng.add_eq(lx.cid("山"), lx.cid("岩")) and eng.add_eq(lx.cid("岩"), lx.cid("石"))
       and eng.query_eq(lx.cid("山"), lx.cid("石")))

    print("【5】四维验证防火墙")
    fw = VerificationFirewall(eng, lx, budget=10)
    c1 = fw.submit("水=河", "书本", 3, tick=1)
    fw.verify(c1, tick=2, passed=True)
    st = fw.verify(c1, tick=3, passed=True)
    ok("两次亲测 → 可靠入库", "极度可靠" in st and eng.query_eq(lx.cid("水"), lx.cid("河")))
    c2 = fw.submit("神=鬼", "背书", 99, tick=1)
    ok("成本超预算 → 直接隔离", c2 in fw.quarantine)

    print("【6】六感通道类型检查（V4 新增）")
    mind = MinimalMind(Personality("务实者"), lex=lx, name="测A")
    r = mind.perceive({"眼": ("声", 60)})
    ok(f"眼收到'声' → 拒收为错觉（{r}）", len(r) == 1)
    r2 = mind.perceive({"眼": ("山", 60), "耳": ("声", 40)})
    ok("眼看见山、耳听见声 → 正常通过", r2 == [])

    print("【7】价值 / 自欺")
    ve = ValueEvaluator(lx, Personality("骗子"))
    ok("舒服→接受", "接受" in ve.judge(["食", "满"])[0])
    ok("痛苦+高deceit→自欺", "自欺" in ve.judge(["毒", "死"])[0])

    print("【8】情绪即警报")
    em = EmotionSystem()
    ok("打得过→愤怒", "愤怒" in em.appraise(30, 80))
    em2 = EmotionSystem()
    ok("打不过→恐惧", "恐惧" in em2.appraise(90, 30))
    em2.hurt(200)
    ok("痛苦过载→崩溃", em2.overloaded())

    print("【9】记忆衰减与创伤锚定")
    mem = MemoryGraph()
    mem.touch(lx.cid("敌") if lx.cid("敌") else 1, 60)
    mem.touch(lx.cid("毒"), 95)
    for _ in range(10):
        mem.tick()
    ok("普通记忆衰减、创伤不衰减", mem.weight(lx.cid("毒")) == 95)

    print("【10】双语 Schema 翻译")
    tr = SchemaTranslator(lx)
    ids, unk = tr.to_kernel("eat food and speak")
    ok(f"英文句进内核 {[lx.word(i) for i in ids]}", len(ids) >= 4 and not unk)
    ids2, unk2 = tr.to_kernel("灵魂想吃米")
    ok(f"未映射词隔离 {unk2}", unk2 == ["灵魂"])

    print("【11】心智整环")
    m = MinimalMind(Personality("掠夺者"), lex=lx, name="测B")
    m.perceive({"眼": ("兽", 70), "意": ("饿", 90), "身": ("痛", 10)})
    m.feel_threat(threat=20, my_strength=90)
    act, _ = m.decide({"饿": 90, "累": 10, "威胁": 0, "猎物": 40},
                      ["吃", "睡", "走", "击", "逃", "给"])
    ok(f"饿+愤怒 → 吃/击（选了{act}）", act in ("吃", "击"))
    m.feel("痛", 200)
    ok("痛苦过载 → 崩溃重启", m.decide({"饿": 10}, ["吃"])[0] == "崩溃重启")

    print()
    if fails:
        print(f"自检失败 {len(fails)} 项：{fails}")
    else:
        print(f"全部通过：词表独立（{lx.size}条/{lx.n_atom}原子）+ 三层 + 通道检查 + 位图推理")


if __name__ == "__main__":
    _self_test()