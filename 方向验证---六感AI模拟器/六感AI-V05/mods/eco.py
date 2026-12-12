# -*- coding: utf-8 -*-
"""自然法则模块：草木 → 兔 → 狼，人插在中间。

这个模块只回答一件事：**不吃人，地会变成什么样；人多了，地会变成什么样。**
它不知道"战争"，也不知道"欲望"。它只算能量怎么流。

离散化的洛特卡-沃尔泰拉（ predator-prey ）：
    草木 g:  长得比兔吃得快就涨，被啃光了就塌
    兔  R:  吃草木繁殖，被狼吃
    狼  W:  吃兔繁殖，自己会死

人通过两条路插进来：
    捕兔（hunt）  —— 人吃兔，兔少了，狼跟着饿
    开垦（pop）   —— 人多了，草木被占，兔没地方活

灵脉 ling 决定草木的上限：灵脉越厚，同样的地长得出更多草。
"""


class Eco:
    __slots__ = ("g", "R", "W", "p", "ling")

    def __init__(self, params, ling: float, g=0.85, R=1.0, W=0.35):
        self.p = params          # dict：草木长/兔繁/兔被食/狼繁/狼死/人捕兔/狼伤率
        self.ling = ling
        self.g = g               # 草木 0..1
        self.R = R               # 兔（归一化，1 = 这片地能养的标准量）
        self.W = W               # 狼/妖兽

    # ---------低层：谁吃谁---------
    def step(self, pop: float, hunt_pressure: float = 1.0):
        p = self.p
        # 灵脉给草木一个上限：ling 100 时 1.0，ling 20 时 0.45
        gmax = 0.45 + 0.55 * min(1.0, self.ling / 100.0)
        # 人多了要开垦，草木被挤
        crowding = min(0.85, pop / 60000.0)
        dg = p["草木长"] * self.g * (1 - self.g / gmax) - 0.05 * self.R * self.g
        self.g = max(0.01, min(1.0, self.g + dg - crowding * 0.004))

        dR = (p["兔繁"] * self.R * self.g
              - p["兔被食"] * self.R * self.W
              - p["人捕兔"] * self.R * (pop / 10000.0) * hunt_pressure)
        self.R = max(0.02, self.R + dR)

        dW = p["狼繁"] * self.W * self.R - p["狼死"] * self.W
        self.W = max(0.02, self.W + dW)

    # ---------上层：给人看的口径---------
    @property
    def rabbit_ok(self) -> bool:
        """兔够不够人吃。低于 0.5 就是荒年。"""
        return self.R >= 0.5

    @property
    def wolf_pressure(self) -> float:
        """狼/妖兽密度 → 危险度。狼多，人上山就是送死。"""
        return min(100.0, self.W * 15.0)

    @property
    def soil(self) -> float:
        """地力：草木密度就是粮产的底。"""
        return self.g

    def snapshot(self) -> dict:
        return {"g": round(self.g, 3), "R": round(self.R, 3),
                "W": round(self.W, 3), "wolf": round(self.wolf_pressure, 1)}