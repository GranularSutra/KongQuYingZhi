# -*- coding: utf-8 -*-
"""行为 = 能力 × 环境 × 欲望。

乘法不是修辞，是这台机器最要紧的一条。它意味着：
    任何一项趋近 0，行为就趋近 0。

加法（或取最大值）做不到这件事。加法的世界里，"欲望很强但完全没本事"的人
照样会动手 —— 因为欲望那一项把平均分拉上去了。于是清心隐士会去抢，
凡人会想飞升，弱者会去灭门。那不是"人性"，那是算术错了。

乘法的四种变形，正好是四种人：
    三项都强        → 动手（抢夺、灭门、叛宗）
    能力低、欲望高  → 借力，或者送死
    环境不允许      → 憋着，等，换路
    欲望低          → 不动（清心隐士真的不动）

用法：
    from act import behavior, shape, explain
    r = behavior(want=0.8, ability=0.6, env=0.5)
    print(r["强度"], r["形态"], r["一句"])
"""

# 阈值只用来判"形态"，不参与强度计算。强度永远是三相乘。
DEAD = 0.08          # 低于这个，等于没有（这一项为 0，整件事就不发生）
STRONG = 0.35        # 高于这个，算"够用"


def behavior(want: float, ability: float, env: float) -> dict:
    """算一次行为的强度与形态。

    want    欲望项 0~1：缺口 × 这个人对这条欲望的先天权重
    ability 能力项 0~1：境界、法宝、灵石、人手、知道路
    env     环境项 0~1：资源在不在、地方让不让、时机对不对
    """
    w = max(0.0, min(1.0, want))
    a = max(0.0, min(1.0, ability))
    e = max(0.0, min(1.0, env))
    s = w * a * e
    return {"强度": round(s, 4),
            "形态": shape(w, a, e),
            "三项": (round(w, 2), round(a, 2), round(e, 2)),
            "一句": explain(w, a, e)}


def shape(w: float, a: float, e: float) -> str:
    """形态由「短板」决定，不由平均值决定。

    短板是欲望 → 没这个心（清心隐士）
    短板是能力 → 想也白想（凡人想飞升）
    短板是环境 → 憋着（天才被宗门压着）
    没有短板   → 动手
    """
    lo = min(w, a, e)
    if lo < DEAD:
        if w == lo:
            return "不动"
        if a == lo:
            return "空想"
        return "憋着"
    if lo >= STRONG:
        return "动手"
    # 三项都在中间：看最短的那块板
    if a == lo:
        return "借力或送死" if (w >= 0.60 and e >= 0.50) else "空想"
    if e == lo:
        return "憋着"
    return "试探"


def explain(w: float, a: float, e: float) -> str:
    s = shape(w, a, e)
    if s == "不动":
        return "没这个心。看见了，也听见了，心里没动。"
    if s == "空想":
        return "想。想得很清楚，但一点办法都没有，只能想。"
    if s == "憋着":
        return "想，也能做，可这地方不让你做。憋着。"
    if s == "借力或送死":
        return "自己不够，可太想要了。要么去找个能替你动手的人，要么自己撞上去。"
    if s == "动手":
        return "都齐了：想要、能做、地方也容得下。"
    return "试试看。不深，也不浅。"


# 加法模型：只用来做对照，证明乘法不是随便选的
def behavior_add(w: float, a: float, e: float) -> float:
    return max(0.0, min(1.0, (w + a + e) / 3.0))


# 取最大项模型：很多模拟器用的是这个（"最想要的那个驱动行为"）
def behavior_max(w: float, a: float, e: float) -> float:
    return max(w, a, e)


if __name__ == "__main__":
    for name, (w, a, e) in [
        ("清心隐士", (0.05, 0.80, 0.90)),
        ("凡人饿汉", (0.95, 0.05, 0.30)),
        ("宗门少主", (0.80, 0.90, 0.90)),
        ("被压制的天才", (0.90, 0.35, 0.10)),
    ]:
        r = behavior(w, a, e)
        print("%-8s 乘 %-6.3f  %-6s ｜ 加 %.3f ｜ 最大 %.2f ｜ %s"
              % (name, r["强度"], r["形态"], behavior_add(w, a, e),
                 behavior_max(w, a, e), r["一句"]))