# -*- coding: utf-8 -*-
"""规律总结模块：部分智者，能从观察里归纳出规则，并用规则改行为。

这是整个系统里唯一"会学习"的一层，也是唯一**会学错**的一层。

一条规则 = 一个条件 + 一个动作 + 一个置信度。
    条件成立 → 动作执行（改掉某个参数）
    置信度 = 观察支持次数 / (支持 + 反对)

关键在于：规则可以被**证伪**。
采纳"灭狼"之后如果饥荒反而更多，置信度会掉下去，最后被弃用。
没有证伪机制的学习，会把世界推向更糟 —— 这不是设计，这是现实。

规则（名字 / 触发条件 / 效果）：
    存粮   见过两次饥荒        青黄不接时留三成不吃
    轮猎   见过兔群崩过一次    捕兔不超过地力所能承受
    节育   连续两年过载        出生率减半
    迁出   见过三次饥荒        多余人口迁往宽裕处
    灭狼   见过狼咬死人        **错的**：狼没了兔会炸，草木会被啃光
"""

RULES = {
    "存粮": {"when": "famine×2", "why": "青黄不接时留三成不吃，比事后逃荒强"},
    "轮猎": {"when": "rabbit_crash×1", "why": "捕太狠，兔就断了根"},
    "节育": {"when": "press_high×24", "why": "多生的人口没有地，只会去抢"},
    "迁出": {"when": "famine×3", "why": "人挪活，树挪死"},
    "灭狼": {"when": "wolf_kill×1", "why": "狼吃人，杀光它"},   # 会吃大亏的那条
}


class Knowledge:
    """一个区域的"想法"。智者数量决定它有没有人想，置信度决定它敢不敢用。"""

    def __init__(self, wise_ratio: float = 0.0, falsifiable: bool = True):
        self.wise_ratio = wise_ratio      # 人口里有多少是"会总结的人"
        self.falsifiable = falsifiable    # 会不会推翻自己
        self.conf = {k: 0.0 for k in RULES}
        self.seen = {"famine": 0, "rabbit_crash": 0, "wolf_kill": 0,
                     "press_high": 0}
        self.adopted = set()
        self.rejected = set()             # 被证伪推翻过的，不再捡回来
        self.cool = {}                    # 规则 -> 冷静到哪个月：挨过一次打，就不敢再吹它
        self.history = []                 # [(月, 规则, 采纳/弃用, 原因)]

    # ---------观察---------
    def observe(self, *, famine: bool = False, rabbit_crash: bool = False,
                wolf_kill: bool = False, press_high: bool = False, month: int = 0):
        if famine:
            self.seen["famine"] += 1
        if rabbit_crash:
            self.seen["rabbit_crash"] += 1
        if wolf_kill:
            self.seen["wolf_kill"] += 1
        if press_high:
            self.seen["press_high"] += 1
        else:
            self.seen["press_high"] = 0
        self._think(month)

    def _think(self, month: int):
        """智者把观察变成规则。人少的时候想不明白，人多才有人想。"""
        if self.wise_ratio <= 0:
            return
        gain = min(1.0, self.wise_ratio * 900.0)   # 智者占比越高，归纳越快
        triggers = {
            "存粮": self.seen["famine"] >= 2,
            "轮猎": self.seen["rabbit_crash"] >= 1,
            "节育": self.seen["press_high"] >= 24,
            "迁出": self.seen["famine"] >= 3,
            "灭狼": self.seen["wolf_kill"] >= 1,
        }
        for name, hit in triggers.items():
            if not hit or name in self.rejected:
                continue
            if month < self.cool.get(name, 0):
                continue          # 刚挨过打，观察不再算"支持"
            before = self.conf[name]
            self.conf[name] = min(1.0, self.conf[name] + 0.35 * gain)
            if before < 0.5 <= self.conf[name]:
                self.adopted.add(name)
                self.history.append((month, name, "采纳", RULES[name]["why"]))

    # ---------证伪---------
    def falsify(self, name: str, worse: bool, month: int = 0):
        """用了之后更糟，就把置信度扣回去。没有这一条，学习就是灾难。"""
        if not self.falsifiable or name not in self.adopted:
            return
        if not worse:
            return
        self.conf[name] = max(0.0, self.conf[name] - 0.30)
        self.cool[name] = month + 18     # 一年半之内，谁再提这条都得先掂量
        if self.conf[name] < 0.3 and name in self.adopted:
            self.adopted.discard(name)
            self.rejected.add(name)
            self.history.append((month, name, "弃用", "用了更糟，推翻"))

    def adopted_conf(self, name: str) -> float:
        return self.conf[name] if name in self.adopted else 0.0

    def snapshot(self) -> dict:
        return {"已采纳": sorted(self.adopted),
                "置信": {k: round(v, 2) for k, v in self.conf.items() if v > 0},
                "智者占比": round(self.wise_ratio, 4)}