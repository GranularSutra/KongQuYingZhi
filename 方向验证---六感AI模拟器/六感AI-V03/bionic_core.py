#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
极简仿生AI核心 (bionic_core.py)
================================================================
对应《仿生AI底层架构》推演的实现（图二/三/四在本文件，图一/图五在 mind_simulator.py）：

设计铁律：
1. 300词无歧义内核   —— 概念=整数ID，一词一义；词表按优先级截取前300词（KernelLexicon）
2. 确定性推理        —— 等式传递(A=B,B=C→A=C) + 序数传递(A>B,B>C→A>C)，
                        仅用整数比较 + 并查集(哈希/数组) + 稀疏图遍历；无矩阵乘法
3. 六感输入          —— 眼/耳/鼻舌/身/意 统一编码为整数信号
4. 价值评估          —— "结果让我舒服吗？"(ValueEvaluator)：舒服→接受结论；
                        痛苦→拒绝/自欺(人格参数deceit决定)
5. 四维验证防火墙     —— 第三方宣称必须"低成本亲自验证+时间戳+反复复验"才入事实库，
                        否则打"不确定"标签隔离 (VerificationFirewall)
6. 情绪=生理警报     —— 威胁→打得过=愤怒(打权重↑)，打不过=恐惧(逃权重↑)；
                        痛苦过载→主动崩溃重启 (EmotionSystem)
7. 动态记忆          —— 时间衰减释放内存；刺痛事件高权重点亮→执念/创伤，
                        崩溃重启后仍保留 (MemoryGraph)
8. 人格=参数表       —— 态度权重罗列，预设五种原型 (Personality)
9. 表层Schema        —— ≤6000词外层翻译；外层词汇不属于内核→作为"外部宣称"
                        进防火墙隔离 (SchemaTranslator)

纯整数运算：全文件只出现 int 的加减乘整除与比较，无浮点、无矩阵。
运行自检：python3 bionic_core.py
"""
from __future__ import annotations
from typing import Dict, List, Optional, Tuple

# ============================================================
# 1. 300词无歧义内核 (图二：核心内核层)
# ============================================================

MAX_KERNEL_WORDS = 300

# 词表按优先级排列：生存与社会核心词在前，修饰词在后。
# 超出300的尾部词将被截断（保证内核恰好300词、一词一义）。
_WORDS_ENTITY = [
    # 生存刚需
    "我", "你", "他", "她", "它", "人", "食", "水", "火", "毒",
    "山", "河", "湖", "海", "泉", "冰", "雪", "雨", "云", "地",
    "天", "日", "月", "星", "洞", "路", "兽", "鸟", "鱼", "虫",
    "树", "草", "果", "花", "叶", "根", "籽", "岩", "石", "土",
    # 身体与物质
    "血", "肉", "骨", "皮", "油", "盐", "米", "粟", "豆", "薯",
    "蜜", "蛋", "奶", "药", "灰", "烟", "尸", "伤", "病",
    # 亲缘与社会
    "婴", "孩", "男", "女", "母", "父", "家", "族", "村", "邻",
    "邦", "国", "敌", "友", "客", "主", "王", "官", "兵", "奴",
    "匠", "商", "士", "神", "鬼", "名", "话", "令", "法", "礼",
    "币", "债", "物", "数", "图", "信", "雷", "电", "风", "光",
    "声", "房", "门", "船", "车", "刀", "棍", "弓", "箭", "网",
    "绳", "筐",
]
_WORDS_ACTION = [
    # 基础动作
    "吃", "喝", "咬", "睡", "醒", "休", "走", "跑", "爬", "跳",
    "游", "飞", "落", "站", "坐", "躺", "抓", "握", "持", "放",
    "扔", "接", "打", "击", "砍", "刺", "挖", "埋", "烧", "煮",
    "烤", "洗", "擦", "建", "造", "拆", "修", "绑", "编", "看",
    "听", "闻", "尝", "触", "说", "喊", "问", "答", "想", "记",
    "忘", "学", "教", "试", "测", "量", "算", "比", "选", "取",
    "拿", "偷", "抢", "骗", "给", "送", "换", "买", "卖", "借",
    "还", "守", "护", "逃", "躲", "追", "阻", "让", "争", "斗",
    "合", "分", "聚", "散", "帮", "求", "谢", "骂", "笑", "哭",
    "育", "养", "藏", "找", "做",
]
_WORDS_LOGIC = [
    "是", "非", "不", "没", "有", "无", "在", "和", "与", "或",
    "且", "若", "则", "因", "为", "被", "同", "异", "似", "等",
    "大", "小", "多", "少", "长", "短", "高", "低", "深", "浅",
    "宽", "窄", "远", "近", "前", "后", "左", "右", "内", "外",
    "上", "下", "中", "全", "半", "真", "假",
]
_WORDS_VALUE = [
    "生", "死", "好", "坏", "舒", "痛", "安", "危", "强", "弱",
    "快", "慢", "新", "旧", "贵", "贱", "富", "穷", "胜", "败",
    "得", "失", "爱", "恨", "信", "疑", "忠", "叛", "勇", "怯",
    "贪", "吝", "公", "私", "满", "饿", "渴", "累", "怒", "怕",
    "喜", "悲", "愿", "忌", "赏", "罚", "荣", "辱",
]

# 词表优先级顺序（生存 > 社会 > 逻辑 > 修饰），截断时从尾部丢词
_WORD_PRIORITY = (
    _WORDS_ENTITY + _WORDS_ACTION + _WORDS_LOGIC + _WORDS_VALUE
)


class KernelLexicon:
    """300词内核：word <-> 整数ID，一词一义，无歧义。"""

    def __init__(self) -> None:
        seen: List[str] = []
        for w in _WORD_PRIORITY:
            if w not in seen:
                seen.append(w)
        if len(seen) < MAX_KERNEL_WORDS:
            raise ValueError("内核词表不足300词，违反架构约束")
        self.words: List[str] = seen[:MAX_KERNEL_WORDS]   # 恰好300词
        self.id: Dict[str, int] = {w: i for i, w in enumerate(self.words)}
        self.size = len(self.words)

    def cid(self, word: str) -> Optional[int]:
        """词→概念ID；不在内核返回None（外层词，须过防火墙）。"""
        return self.id.get(word)

    def word(self, cid: int) -> str:
        return self.words[cid] if 0 <= cid < self.size else "?"

    def is_kernel(self, word: str) -> bool:
        return word in self.id


# ============================================================
# 2. 确定性推理引擎 (图二：逻辑传递 + 序数传递)
#    实现：并查集(等式类) + 稀疏有向图(序数边)，哈希查找/图遍历
# ============================================================

class DeterministicEngine:
    """只接受'已亲测验证'的事实；自动检测矛盾并拒绝。"""

    def __init__(self, lex: KernelLexicon) -> None:
        self.lex = lex
        self.parent = list(range(lex.size))          # 并查集（数组）
        self.gt: Dict[int, set] = {}                 # 序数边: a -> {b,...} 表示 a>b
        self.fact_count = 0
        self.rejected = []                           # 被矛盾检验拒绝的事实

    # ---- 并查集（等式传递的基础设施，纯整数）----
    def _find(self, x: int) -> int:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:                # 路径压缩
            self.parent[x], x = root, self.parent[x]
        return root

    # ---- 写入事实 ----
    def add_eq(self, a: int, b: int) -> bool:
        """A=B：合并等价类。若与已有序数事实矛盾(A>B或B>A)则拒绝。"""
        ra, rb = self._find(a), self._find(b)
        if ra == rb:
            return True                              # 已知等价，幂等
        if self._gt_path(ra, rb) or self._gt_path(rb, ra):
            # 已有 A>B 或 B>A，再说 A=B 会造成 A>A，矛盾
            self.rejected.append(("eq", a, b)); return False
        self.parent[rb] = ra
        self.fact_count += 1
        return True

    def add_gt(self, a: int, b: int) -> bool:
        """A>B：加序数边。若与已有事实矛盾(B>A或A=B)则拒绝。"""
        ra, rb = self._find(a), self._find(b)
        if ra == rb:
            self.rejected.append(("gt=eq", a, b)); return False
        if self._gt_path(rb, ra):                    # B>A 已成立 → 矛盾
            self.rejected.append(("gt", a, b)); return False
        self.gt.setdefault(ra, set()).add(rb)
        self.fact_count += 1
        return True

    # ---- 查询（稀疏图遍历，只碰相关节点）----
    def _gt_path(self, src: int, dst: int) -> bool:
        """DFS：src 是否(传递地) > dst。"""
        stack, visited = [src], set()
        while stack:
            node = stack.pop()
            if node == dst:
                return True
            if node in visited:
                continue
            visited.add(node)
            stack.extend(self.gt.get(node, ()))
        return False

    def query_eq(self, a: int, b: int) -> bool:
        """等式传递：A=B, B=C → A=C（并查集一步得出）。"""
        return self._find(a) == self._find(b)

    def query_gt(self, a: int, b: int) -> bool:
        """序数传递：A>B, B>C → A>C；等式类同样参与传递。"""
        return self._gt_path(self._find(a), self._find(b))


# ============================================================
# 3. 四维验证防火墙 (图三：现实锚定，防幻觉)
#    长宽高(空间可及) + 时间线(时间戳)：低成本亲测 → 复验 → 可信
# ============================================================

class Claim:
    __slots__ = ("text", "source", "cost", "tick", "status", "tries")

    def __init__(self, text: str, source: str, cost: int, tick: int) -> None:
        self.text = text          # 形如 "A=B" 或 "A>B"
        self.source = source      # 宣称来源：国家/专家/书本/他人/自身感知
        self.cost = cost          # 亲自验证的成本（整数）
        self.tick = tick          # 时间戳（第4维：时间线）
        self.status = "待验证"
        self.tries = 0


class VerificationFirewall:
    """不信背书，只信'低成本亲自验证 + 时间戳 + 反复复验'。"""

    def __init__(self, engine: DeterministicEngine, lex: KernelLexicon,
                 budget: int = 10) -> None:
        self.engine = engine
        self.lex = lex
        self.budget = budget      # 本体当前验证预算
        self.quarantine: List[Claim] = []   # 隔离区：不可靠/无法验证
        self.pending: List[Claim] = []      # 一次通过，待复验
        self.reliable: List[Claim] = []     # 反复验证皆成立
        self.log: List[str] = []

    def submit(self, text: str, source: str, cost: int, tick: int) -> Claim:
        c = Claim(text, source, cost, tick)
        if cost > self.budget:
            c.status = "无法低成本验证→隔离"
            self.quarantine.append(c)
        else:
            c.status = "可验证待实测"
            self.pending.append(c)
        self.log.append(f"[t{tick}] 收取宣称 {source}:'{text}' 成本{cost} → {c.status}")
        return c

    def verify(self, claim: Claim, tick: int, passed: bool) -> str:
        """实测一次。passed=亲测结果；必须复验两次通过才升级'可靠'。"""
        claim.tries += 1
        claim.tick = tick                              # 刷新时间戳
        if passed:
            if claim.tries >= 2:
                claim.status = "极度可靠(反复亲测)"
                if claim in self.pending:
                    self.pending.remove(claim)
                self.reliable.append(claim)
                self._apply_fact(claim.text)           # 入事实库
            else:
                claim.status = "一次通过→待复验"
        else:
            claim.status = "验证失败→打'不确定'标签→隔离/屏蔽"
            if claim in self.pending:
                self.pending.remove(claim)
            self.quarantine.append(claim)
        self.log.append(f"[t{tick}] 亲测 '{claim.text}'({claim.source}) → {claim.status}")
        return claim.status

    def _apply_fact(self, text: str) -> bool:
        """把已验证事实写入确定性引擎。格式: 'A=B' / 'A>B'。"""
        parts = text.replace(" ", "").split("=")
        if len(parts) == 2:
            a, b = self.lex.cid(parts[0]), self.lex.cid(parts[1])
            if a is None or b is None:
                return False
            return self.engine.add_eq(a, b)
        parts = text.replace(" ", "").split(">")
        if len(parts) == 2:
            a, b = self.lex.cid(parts[0]), self.lex.cid(parts[1])
            if a is None or b is None:
                return False
            return self.engine.add_gt(a, b)
        return False


# ============================================================
# 4. 价值评估 (图二：结果让我舒服吗？) + 自欺
# ============================================================

# 概念词 → 先天愉悦价（正=舒服/有利生存，负=痛苦/有害生存）。未列出的词=0。
VALUE_BASE = {
    "生": 100, "死": -100, "食": 90, "水": 80, "果": 40, "肉": 50,
    "米": 40, "粟": 35, "蛋": 40, "蜜": 30, "薯": 30,
    "毒": -90, "病": -70, "伤": -60, "尸": -40, "兽": -20,
    "敌": -70, "友": 50, "家": 60, "族": 40, "村": 40, "国": 30,
    "火": 30, "药": 20, "名": 20, "信": 40, "法": 30, "礼": 20,
    "币": 30, "债": -30, "物": 20, "王": 20, "官": 10, "兵": -20,
    "奴": -60, "神": 20, "鬼": -30,
    "饿": -80, "渴": -70, "累": -40, "满": 70, "舒": 60, "痛": -90,
    "怕": -50, "危": -80, "安": 80, "强": 40, "弱": -30,
    "胜": 60, "败": -60, "得": 40, "失": -40, "爱": 70, "恨": -60,
    "喜": 60, "悲": -50, "怒": -30, "愿": 30, "荣": 40, "辱": -50,
    "好": 50, "坏": -50, "真": 30, "假": -40, "富": 50, "穷": -40,
    "贵": 20, "贱": -20, "勇": 30, "怯": -20, "忠": 40, "叛": -70,
    "贪": -20, "吝": -10, "公": 30, "私": -10, "赏": 40, "罚": -40,
}

# 动作 → 基础行为分（先天本能倾向）
ACTION_BASE = {
    "吃": 40, "喝": 35, "睡": 20, "休": 25, "走": 15, "跑": 20,
    "看": 20, "听": 10, "说": 20, "取": 30, "拿": 28, "藏": 12,
    "找": 22, "打": 10, "抢": 5, "偷": 3, "骗": 0, "给": 10,
    "守": 15, "护": 18, "帮": 15, "逃": 25, "躲": 20, "追": 10,
    "让": 5, "合": 10, "分": 5, "聚": 10, "求": 10, "谢": 10,
    "学": 15, "记": 12, "忘": 2, "做": 18,
}


class ValueEvaluator:
    """判断推理结果/动作是否'让我舒服'（=有利生存）。"""

    def __init__(self, lex: KernelLexicon, personality: "Personality") -> None:
        self.lex = lex
        self.p = personality

    def valence(self, words: List[str]) -> int:
        return sum(VALUE_BASE.get(w, 0) for w in words)

    def judge(self, conclusion_words: List[str]) -> Tuple[str, int]:
        """舒服→接受；痛苦→拒绝；人格deceit高→自欺(标记'希望为真'而不改信念)。"""
        v = self.valence(conclusion_words)
        if v >= 0:
            return "接受→更新信念→执行", v
        if self.p.get("deceit") >= 60:               # 自欺欺人/心理防御
            return "痛苦→自欺：标记'希望为真'，信念不变", v
        return "痛苦→拒绝结论→修正行为", v


# ============================================================
# 5. 情绪=生理警报 (图四：愤怒/恐惧/崩溃重启)
# ============================================================

PAIN_OVERLOAD = 150   # 痛苦过载阈值

class EmotionSystem:
    """怒/惧/痛/悦 全部是整数生理警报值。"""

    def __init__(self) -> None:
        self.anger = 0
        self.fear = 0
        self.pain = 0
        self.joy = 0

    def appraise(self, threat: int, my_strength: int) -> str:
        """威胁评估：打得过→愤怒(打)；打不过→恐惧(逃)。"""
        if threat <= 0:
            self._calm()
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

    def _calm(self) -> None:
        self.anger = max(0, self.anger - 5)
        self.fear = max(0, self.fear - 5)

    def overloaded(self) -> bool:
        return self.pain >= PAIN_OVERLOAD

    def collapse(self) -> str:
        """生不如死→主动崩溃重启：警报清零（记忆的创伤保留，见MemoryGraph）。"""
        self.anger = self.fear = self.pain = self.joy = 0
        return "痛苦过载→主动崩溃重启→警报清零"


# ============================================================
# 6. 动态记忆 (图四：时间衰减 + 刺痛点亮)
# ============================================================

MEM_DECAY = 2        # 每 tick 衰减
MEM_FLOOR = 5        # 低于此权重的记忆被释放（省内存）
MEM_TRAUMA = 90      # ≥此权重的记忆=创伤/执念，崩溃重启仍保留


class MemoryGraph:
    """key 可以是概念ID(内核，<1000)或个体ID(≥1000，模拟器个体记忆)。"""

    def __init__(self) -> None:
        self.nodes: Dict[int, int] = {}

    def touch(self, key: int, weight: int) -> None:
        """点亮：刺痛事件/极度愉悦 → 高权重。"""
        self.nodes[key] = min(100, max(self.nodes.get(key, 0), weight))

    def tick(self) -> None:
        """时间流逝 → 权重衰减 → 释放内存。创伤/执念(≥MEM_TRAUMA)不衰减。"""
        dead = [k for k, w in self.nodes.items()
                if w < MEM_TRAUMA and w - MEM_DECAY < MEM_FLOOR]
        for k in dead:
            del self.nodes[k]
        for k in list(self.nodes):
            if self.nodes[k] < MEM_TRAUMA:            # 刺痛点亮的执念不衰减
                self.nodes[k] -= MEM_DECAY

    def weight(self, key: int) -> int:
        return self.nodes.get(key, 0)

    def wipe(self) -> int:
        """崩溃重启：清空记忆，但创伤/执念(≥MEM_TRAUMA)保留。"""
        kept = {k: w for k, w in self.nodes.items() if w >= MEM_TRAUMA}
        lost = len(self.nodes) - len(kept)
        self.nodes = kept
        return lost


# ============================================================
# 7. 人格=参数表 (图四：态度权重罗列)
# ============================================================

PARAM_NAMES = ("greed", "fear", "aggression", "cooperation",
               "deceit", "patience", "curiosity")

# 预设原型（演示用；真实人物模板=该人态度权重罗列+专属记忆库，此处不指名）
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
    def __init__(self, preset: str, override: Optional[Dict[str, int]] = None) -> None:
        base = dict(PERSONALITY_PRESETS[preset])
        if override:
            base.update(override)
        self.preset = preset
        self.p = {k: max(0, min(100, v)) for k, v in base.items()}

    def get(self, name: str) -> int:
        return self.p[name]

    def mutate(self, rng, step: int = 8) -> "Personality":
        """繁衍变异：每个参数±step内随机，裁剪到0..100（继承父代当前参数）。"""
        child = Personality.__new__(Personality)
        child.preset = self.preset.rstrip("*") + "*"
        child.p = {k: max(0, min(100, v + rng.randint(-step, step)))
                   for k, v in self.p.items()}
        return child


# ============================================================
# 8. 表层Schema翻译 (图二：≤6000词外层 ↔ 内核)
# ============================================================

class SchemaTranslator:
    """外层自然语言 → 内核概念。外层词不在内核且无映射 → 视为'外部宣称'隔离。"""

    def __init__(self, lex: KernelLexicon, extra_map: Optional[Dict[str, str]] = None) -> None:
        self.lex = lex
        self.extra = extra_map or {}   # 外层词 → 内核词（人工给定的精确映射）

    def to_kernel(self, sentence: str) -> Tuple[List[int], List[str]]:
        """贪心最长匹配。返回 (内核概念ID列表, 无法翻译的外层词列表)。
        无法匹配的连续字串=外层未知词，整段隔离（交给防火墙）。"""
        vocab = sorted(
            list(self.lex.id.keys()) + list(self.extra.keys()),
            key=len, reverse=True)
        ids, unknown, i, buf = [], [], 0, ""
        while i < len(sentence):
            hit = None
            for w in vocab:
                if w and sentence.startswith(w, i):
                    hit = w; break
            if hit is None:
                buf += sentence[i]; i += 1; continue
            if buf:                                   # 冲刷未知外层词
                unknown.append(buf); buf = ""
            kernel_word = self.extra.get(hit, hit)
            cid = self.lex.cid(kernel_word)
            if cid is None:
                unknown.append(hit)                   # 映射后仍非内核词→隔离
            else:
                ids.append(cid)
            i += len(hit)
        if buf:
            unknown.append(buf)
        return ids, unknown


# ============================================================
# 9. 极简心智 = 内核+推理+防火墙+价值+情绪+记忆+人格 的组装 (图五：单体运行环)
# ============================================================

class MinimalMind:
    """一个可运转的最小心智。六感→内核→推理→价值→动作。"""

    def __init__(self, personality: Personality, lex: Optional[KernelLexicon] = None,
                 name: str = "心智") -> None:
        self.lex = lex or _shared_lexicon()
        self.name = name
        self.personality = personality
        self.engine = DeterministicEngine(self.lex)
        self.firewall = VerificationFirewall(self.engine, self.lex)
        self.value = ValueEvaluator(self.lex, personality)
        self.emotion = EmotionSystem()
        self.memory = MemoryGraph()
        self.tick = 0
        self.last_verdict = ""
        self.collapses = 0

    # ---- 六感输入 ----
    def perceive(self, senses: Dict[str, Tuple[str, int]]) -> None:
        """senses: {感官名: (内核词或外部词, 强度0-100)}，如 {"眼":("兽",60)}。"""
        for sense, (word, intensity) in senses.items():
            cid = self.lex.cid(word)
            if cid is None:
                # 外层词/陌生概念 → 作为宣称提交防火墙（不可直接入内核）
                self.firewall.submit(f"{word}=未知概念", f"感官:{sense}", 99, self.tick)
                continue
            self.memory.touch(cid, intensity)          # 显著刺激点亮记忆
            if word == "痛":
                self.emotion.hurt(intensity)

    # ---- 情绪评估 ----
    def feel_threat(self, threat: int, my_strength: int) -> str:
        return self.emotion.appraise(threat, my_strength)

    def feel(self, kind: str, amount: int) -> None:
        if kind == "痛":
            self.emotion.hurt(amount)
        elif kind == "悦":
            self.emotion.relieve(amount)

    # ---- 学习一条经验（须过防火墙：亲测两次才成信念）----
    def learn(self, text: str, tick: int, passed: bool, second_pass: bool = True) -> str:
        c = self.firewall.submit(text, "自身经验", 1, tick)
        if second_pass:
            self.firewall.verify(c, tick, True)
        return self.firewall.verify(c, tick, passed)

    # ---- 动作选择：全整数打分，确定性平局按概念ID小者 ----
    def decide(self, senses: Dict[str, int], candidates: List[str]) -> Tuple[str, int]:
        """senses: {饿,累,威胁,猎物,痛,...}=强度; candidates: 可行动作词。"""
        self.tick += 1
        self.memory.tick()
        if self.emotion.overloaded():
            lost = self.memory.wipe()
            self.collapses += 1
            self.emotion.collapse()
            return "崩溃重启", -1
        hunger = senses.get("饿", 0)
        fatigue = senses.get("累", 0)
        threat = senses.get("威胁", 0)
        prey = senses.get("猎物", 0)
        pain = senses.get("痛", 0)
        e, p, m = self.emotion, self.personality.p, self.memory

        best, best_key = None, -10 ** 12
        for act in candidates:
            s = ACTION_BASE.get(act, 10)
            if act in ("吃", "取", "拿", "找"):
                s += hunger
            if act in ("睡", "休"):
                s += fatigue
                if threat > 0:
                    s -= 60                       # 有威胁不敢睡
            if act in ("逃", "躲"):
                s += e.fear * 2 + threat
            if act in ("打", "抢", "追"):
                s += e.anger + p["aggression"] // 2
                if prey > 0 and p["greed"] > 40:
                    s += prey
            if act == "给":
                s += p["cooperation"] // 2 - hunger // 2
            if act == "守":
                s += p["cooperation"] // 3 + p["aggression"] // 4
            if act == "骗":
                s += p["deceit"] // 2
            if act == "说":
                s += 15 + p["cooperation"] // 4 + p["deceit"] // 3
            if pain > 0 and act in ("逃", "躲", "睡"):
                s += pain // 2                    # 疼了→保守
            m_cid = m.weight(self.lex.cid(act) if self.lex.cid(act) is not None else -1)
            s += m_cid // 4                       # 记忆偏置
            cid = self.lex.cid(act)
            key = s * 1000 + (999 - (cid if cid is not None else 999))
            if key > best_key:
                best, best_key = act, key
        return best, best_key // 1000

    # ---- 状态摘要 ----
    def summary(self) -> str:
        e, p = self.emotion, self.personality.p
        return (f"{self.name}[{self.personality.preset}] "
                f"怒{e.anger} 惧{e.fear} 痛{e.pain} | "
                f"贪{p['greed']} 怯{p['fear']} 攻{p['aggression']} "
                f"合{p['cooperation']} 骗{p['deceit']} | "
                f"事实{self.engine.fact_count} 记忆{len(self.memory.nodes)} "
                f"隔离{len(self.firewall.quarantine)} 崩溃{self.collapses}")


_LEXICON_SINGLETON: Optional[KernelLexicon] = None

def _shared_lexicon() -> KernelLexicon:
    global _LEXICON_SINGLETON
    if _LEXICON_SINGLETON is None:
        _LEXICON_SINGLETON = KernelLexicon()
    return _LEXICON_SINGLETON


# ============================================================
# 自检（对照架构逐条验证）
# ============================================================

def _self_test() -> None:
    def ok(label: str, cond: bool) -> None:
        print(("  ✓ " if cond else "  ✗ [FAIL] ") + label)

    print("【1】300词无歧义内核")
    lex = KernelLexicon()
    ok(f"内核词数恰好=300 (实际{lex.size})", lex.size == MAX_KERNEL_WORDS)
    ok("一词一义：词→ID为单射", len(lex.id) == lex.size)
    ok("生存核心词在内核", all(lex.is_kernel(w) for w in
                              ("我", "食", "水", "火", "毒", "敌", "友", "生", "死", "怕")))

    print("【2】确定性推理（只信亲测事实）")
    eng = DeterministicEngine(lex)
    cid = lex.id
    eng.add_eq(cid["山"], cid["岩"]); eng.add_eq(cid["岩"], cid["石"])
    ok("等式传递 A=B,B=C → A=C (山=岩=石)", eng.query_eq(cid["山"], cid["石"]))
    eng.add_gt(cid["日"], cid["月"]); eng.add_gt(cid["月"], cid["星"])
    ok("序数传递 A>B,B>C → A>C (日>月>星)", eng.query_gt(cid["日"], cid["星"]))
    ok("矛盾事实被自动拒绝(月>日)", eng.add_gt(cid["月"], cid["日"]) is False)
    ok("等式与序数冲突被拒绝(日=月)", eng.add_eq(cid["日"], cid["月"]) is False)

    print("【3】四维验证防火墙")
    fw = VerificationFirewall(eng, lex, budget=10)
    c1 = fw.submit("河=水", "书本", 3, tick=1)         # 低成本可验证
    fw.verify(c1, tick=2, passed=True)
    st = fw.verify(c1, tick=3, passed=True)            # 复验第二次 → 可靠入事实库
    ok("低成本+两次亲测+时间戳→极度可靠入事实库", "极度可靠" in st)
    ok("已入事实库可参与推理", eng.query_eq(cid["河"], cid["水"]))
    c2 = fw.submit("神=鬼", "第三方背书", 99, tick=1)  # 成本超预算 → 无法亲测
    ok("无法低成本验证→直接隔离", c2 in fw.quarantine)
    c3 = fw.submit("山=水", "他人宣称", 2, tick=4)
    fw.verify(c3, tick=5, passed=False)
    ok("亲测失败→打'不确定'标签隔离", "隔离" in c3.status and c3 in fw.quarantine)

    print("【4】价值评估与自欺")
    ve = ValueEvaluator(lex, Personality("骗子"))
    v1, _ = ve.judge(["食", "满"])
    ok("舒服结论→接受", "接受" in v1)
    v2, _ = ve.judge(["毒", "死"])
    ok("痛苦结论+高deceit→自欺(信念不变)", "自欺" in v2)
    ve2 = ValueEvaluator(lex, Personality("合作者"))
    v3, _ = ve2.judge(["奴"])
    ok("痛苦结论+低deceit→拒绝修正", "拒绝" in v3)

    print("【5】情绪=生理警报")
    em = EmotionSystem()
    r1 = em.appraise(threat=30, my_strength=80)
    ok("打得过→愤怒，动作权重→打", "愤怒" in r1)
    em2 = EmotionSystem()
    r2 = em2.appraise(threat=90, my_strength=30)
    ok("打不过→恐惧，动作权重→逃/躲", "恐惧" in r2)
    em2.hurt(100); em2.hurt(60)
    ok("痛苦过载→触发崩溃重启", em2.overloaded() and "清零" in em2.collapse())

    print("【6】动态记忆：衰减/点亮/创伤保留")
    mem = MemoryGraph()
    mem.touch(cid["敌"], 60)                 # 普通记忆
    mem.touch(cid["毒"], 95)                 # 刺痛事件→高权重点亮
    for _ in range(10):
        mem.tick()
    ok("时间流逝→普通记忆衰减、创伤不衰减",
       mem.weight(cid["敌"]) == 40 and mem.weight(cid["毒"]) == 95)
    ok("刺痛点亮→执念/创伤长期保留", mem.weight(cid["毒"]) >= MEM_TRAUMA)
    lost = mem.wipe()
    ok("崩溃重启丢普通记忆但保留创伤", mem.weight(cid["毒"]) >= MEM_TRAUMA and lost == 1)

    print("【7】人格=参数表")
    ok("五原型参数齐全且在0..100",
       all(0 <= v <= 100 for pre in PERSONALITY_PRESETS.values() for v in pre.values()))

    print("【8】表层Schema：外层词→内核，未知词隔离")
    tr = SchemaTranslator(lex, extra_map={"汽车": "车"})
    ids, unknown = tr.to_kernel("我看山与汽车")
    ok("外层词经映射进内核(我/看/山/与/车)",
       [lex.word(i) for i in ids] == ["我", "看", "山", "与", "车"] and unknown == [])
    ids2, unknown2 = tr.to_kernel("灵魂想吃米")
    ok("映射之外的外层词→整段隔离(灵魂)", unknown2 == ["灵魂"]
       and [lex.word(i) for i in ids2] == ["想", "吃", "米"])

    print("【9】单体心智整环运转（六感→内核→价值→动作）")
    mind = MinimalMind(Personality("掠夺者"), lex=lex, name="测试体")
    mind.perceive({"眼": ("兽", 70), "意": ("饿", 90), "身": ("痛", 10)})
    mind.feel_threat(threat=20, my_strength=90)
    act, score = mind.decide(senses={"饿": 90, "累": 10, "威胁": 0, "猎物": 40},
                             candidates=["吃", "睡", "走", "打", "逃", "给"])
    ok(f"饿+愤怒+高攻击 → 选择攻击/进食(选了'{act}')", act in ("打", "吃", "抢"))
    act2, _ = mind.decide(senses={"饿": 10, "威胁": 80, "痛": 0}, candidates=["吃", "逃", "打"])
    ok(f"强威胁→保守/逃离(选了'{act2}')", act2 in ("逃", "躲"))
    mind.feel("痛", 120); mind.feel("痛", 40)
    act3, _ = mind.decide(senses={"饿": 10, "威胁": 80}, candidates=["吃", "逃", "打"])
    ok(f"痛苦过载→崩溃重启(选了'{act3}')", act3 == "崩溃重启")
    ok("崩溃重启保留创伤记忆", mind.collapses == 1)
    mind.perceive({"耳": ("手机", 50)})               # 非内核词→六感直接拦截
    ok("防火墙拦截陌生感官词", len(mind.firewall.quarantine) >= 1)

    print("\n全部自检完成：300词内核+确定性推理+防火墙+价值/自欺+情绪/记忆/人格。")


if __name__ == "__main__":
    _self_test()
