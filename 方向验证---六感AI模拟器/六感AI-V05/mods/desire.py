# -*- coding: utf-8 -*-
"""欲望模块：凡人、修士，共用同一套向量。

一个很要紧的约定：**欲望本身不产生行为，缺口才产生行为。**
一个吃饱了的人，占有欲再高也不会去抢；一个快饿死的人，地位欲再低也会动手。

    意图强度 = 欲望权重 × 缺口（0~1）

于是"争斗"不是一个选项，而是几条意图撞出来的结果：
    饱腹缺口 + 占有权重  → 抢粮
    地位缺口 + 傲慢权重  → 争位
    活命缺口 + 避险权重  → 先下手 / 逃
    报复债（记在账上）    → 打

凡人与修士的差别只在两处：
    修士多一条"长生"（怕死被放大），凡人"繁衍"更重。
"""

# 权重是先天倾向，不随处境变。缺口才是变的那一半。
MORTAL = {
    "活命": 1.00, "饱腹": 1.20, "占有": 0.70, "地位": 0.55,
    "繁衍": 0.60, "报复": 0.80, "守护": 0.65, "长生": 0.00,
}
CULTIVATOR = {
    "活命": 0.95, "饱腹": 0.50, "占有": 0.85, "地位": 0.90,
    "繁衍": 0.25, "报复": 0.85, "守护": 0.55, "长生": 1.10,
}


def profile(kind: str = "凡人") -> dict:
    return dict(CULTIVATOR if kind == "修士" else MORTAL)


def gaps(food: float, safety: float, wealth: float, rank: float,
         kin: float, grudge: float, keep: float, life: float) -> dict:
    """八个缺口，都是 0~1。1 = 完全没被满足。"""
    return {"饱腹": food, "活命": safety, "占有": wealth, "地位": rank,
            "繁衍": kin, "报复": grudge, "守护": keep, "长生": life}


# 每条意图最终落到一个动作上。这是"欲望"和"行动"唯一的接口。
INTENT_ACTION = {
    "饱腹": "抢粮", "占有": "抢粮", "活命": "逃",
    "地位": "争位", "繁衍": "争亲", "报复": "打",
    "守护": "护人", "长生": "修炼",
}


def intents(p: dict, g: dict) -> list:
    """算出"现在最想干什么"，按强度排序。"""
    out = []
    for k, w in p.items():
        if w <= 0:
            continue
        strength = w * g.get(k, 0.0)
        if strength <= 0.02:
            continue
        out.append({"欲望": k, "强度": round(strength, 3),
                    "动作": INTENT_ACTION.get(k, "忍")})
    out.sort(key=lambda x: -x["强度"])
    return out


def top(p: dict, g: dict) -> dict:
    xs = intents(p, g)
    return xs[0] if xs else {"欲望": "忍", "强度": 0.0, "动作": "忍"}