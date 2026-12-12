# -*- coding: utf-8 -*-
"""传播：一件事怎么走、走多慢、走成什么样。

真相只有一个，版本有无数个。

三件事同时发生，才有真实的"信息环境"：
    延迟   —— 消息要走路。走到隔壁村要一个月，走到天澜城要三个月。
    失真   —— 每转一手，数字变一次。三百人变成五百人，再变成"半个村子都杀绝了"。
    衰减   —— 转手越多，越没人敢担保。到最后是"听人说"。

所以 A 知道的和 B 知道的，从源头就不同 —— 不是记性问题，是**路的问题**。
"""
import math
import random


class Fact:
    """世界上的真事。只有它自己是准的。"""

    def __init__(self, fid, text, place, month, number=None, severity=0.5):
        self.id = fid
        self.text = text
        self.place = place
        self.month = month
        self.number = number        # 这件事里的关键数字（死多少人、抢多少石）
        self.severity = severity    # 0~1，值不值得传


def _distort(text, number, rng):
    """转一手。数字最容易被改，且总是往更吓人的方向改。"""
    if number is None:
        return text, None
    factor = rng.choice([0.6, 0.8, 1.0, 1.3, 1.7, 2.2])
    n2 = max(1, int(round(number * factor)))
    if n2 == number:
        return text, number
    return text.replace(str(int(number)), str(n2)), n2


def spread(fact, places, origin, start_month, rng=None,
           max_hops=6, reach=8, exclude=()):
    """从 origin 往外传，一跳一跳地传。

    reach: 一跳最远几格。传不到就断在那儿 —— 所以边地听不到远事。
    exclude: 当事方不传给自己。白石镇干了这事，不该从枯骨原那儿听说。

    上一版是"源点直达全图"，跳数恒为 1，失真只发生一次。
    那样的话"传了五手，死 316 变成死 695"就不会出现，
    信息环境其实是平的。
    """
    rng = rng or random.Random(0)
    out = {origin: {"月": start_month, "版本": fact.text,
                    "信": 1.0, "跳": 0, "数字": fact.number}}
    frontier = [(origin, start_month, fact.text, 1.0, 0, fact.number)]

    while frontier:
        here, month, text, cred, hops, num = frontier.pop(0)
        if hops >= max_hops:
            continue
        hx, hy = places[here]
        for name, (x, y) in places.items():
            if name in out or name in exclude:
                continue
            d = abs(x - hx) + abs(y - hy)
            if d > reach or d == 0:
                continue
            arrives = month + max(1, d // 2 + 1)
            txt2, num2 = _distort(text, num, rng)
            cred2 = cred * 0.85
            out[name] = {"月": arrives, "版本": txt2, "信": round(cred2, 3),
                         "跳": hops + 1, "数字": num2}
            frontier.append((name, arrives, txt2, cred2, hops + 1, num2))
    return out


def spread_by_days(fact, places, origin, start_month, days_of, rng=None,
                   max_hops=4, exclude=(), speed=1.0):
    """按**路程**传：消息跟着人走，走几天就几天，不是按格数拍脑袋。

    days_of(a, b) 给两地的路程天数。传一手要几天，到了才是一个月后的版本。
    转一手失真一次，信一次。跳到第四手就不再往下传 —— 再传也没人信。

    这是上一版 spread() 的替换：那一版用曼哈顿格数当距离，一跳恒为"两格一天"，
    跟地形无关；现在延迟直接读地形层的路。
    """
    rng = rng or random.Random(0)
    out = {origin: {"月": start_month, "版本": fact.text, "信": 1.0,
                    "跳": 0, "数字": fact.number}}
    frontier = [(origin, start_month, fact.text, 1.0, 0, fact.number)]

    while frontier:
        here, month, text, cred, hops, num = frontier.pop(0)
        if hops >= max_hops:
            continue
        for name in places:
            if name in out or name in exclude or name == here:
                continue
            d = days_of(here, name)
            if d == float("inf") or d <= 0:
                continue
            months = max(1, int(round(d / 30.0 / max(speed, 0.1))))
            arrives = month + months
            txt2, num2 = _distort(text, num, rng)
            cred2 = cred * 0.85
            out[name] = {"月": arrives, "版本": txt2, "信": round(cred2, 3),
                         "跳": hops + 1, "数字": num2, "从": here,
                         "路": int(round(d))}
            frontier.append((name, arrives, txt2, cred2, hops + 1, num2))
    return out


if __name__ == "__main__":
    places = {"枯骨原": (4, 9), "青牛村": (2, 2), "白石镇": (6, 4),
              "云梦泽": (3, 7), "天澜城": (9, 2), "断魂岭": (7, 7)}
    f = Fact("f1", "白石镇来抢，夺粮 6300 石，死 316 人",
             "枯骨原", month=1, number=316, severity=0.9)
    r = spread(f, places, "枯骨原", 1, rng=random.Random(7), exclude=("白石镇",))
    print("真相：%s\n" % f.text)
    print("（凶手不在传播链里 —— 他自己干的事，不用听别人说）\n")
    for name, v in sorted(r.items(), key=lambda kv: kv[1]["月"]):
        print("%-5s 第 %2d 月（%d 手，信 %.2f）：%s"
              % (name, v["月"], v["跳"], v["信"], v["版本"]))
