# -*- coding: utf-8 -*-
"""表达：把一条推理链，说成一个人的话。

不是"把数据填进句子里"。是三件事：
    换句法   —— 同一件事，闷的人说三个字，文的人说一句半
    挑细节   —— 他会说什么、不会说什么（怯的人不提自己要杀人）
    留破绽   —— 他不知道的，就说不知道；他信的版本是错的，就照错的说

所以表达引擎的输入必须是**那条链**，不能是数据库。
拿到链，它才知道这个人此刻的三项各是多少 —— 才知道该说"我去"还是"我去不了"。

长回复 = 分段多级大纲：
    一句结论 → 为什么（欲望/能力/环境）→ 卡在哪 → 要不要换个法子
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


# ---------- 句法构造：同一句话的四张脸 ----------
def _shell(core, tone):
    if tone == "闷":
        return core
    if tone == "怯":
        return "大概……%s吧。" % core
    if tone == "躁":
        return "%s！不然呢？" % core
    if tone == "文":
        return "如今之计，%s。" % core
    return "%s。" % core


def _refuse(tone, what="这"):
    if tone == "闷":
        return "不知道。"
    if tone == "怯":
        return "这……我不清楚，真不清楚。"
    if tone == "躁":
        return "我哪知道！别问我。"
    if tone == "文":
        return "此事在下未曾与闻。"
    return "不知道。"


# ---------- 主动作 ----------
def intent(chain, tone="平"):
    """问"你要干什么"。"""
    t = chain.top
    if t is None:
        return _shell("没什么想干的", tone)
    s = chain.strength

    if s >= 0.10:
        core = t["动作"]
        if tone == "闷":
            return core + "。"
        if tone == "怯":
            return "我……我想%s，可不知道行不行。" % core
        if tone == "躁":
            return "%s，还等什么！" % core
        if tone == "文":
            return "欲%s，此事宜早。" % core
        return "我打算%s。" % core

    if t["想要"] >= 0.55:
        # 翻车线：想得狠、做不成，嘴上还是要硬
        if tone == "怯":
            return "我……我大概会去%s，哪怕不成。" % t["动作"]
        if tone == "躁":
            return "不成也得去%s！" % t["动作"]
        return "我要%s。做不做得成是另一回事。" % t["动作"]

    # 没动：要把"卡在哪"说出来，否则玩家永远不知道为什么被拒
    if t["能力"] <= min(t["想要"], t["环境"]):
        why = "没那个本事"
    elif t["环境"] <= t["想要"]:
        why = "这儿不让我做"
    else:
        why = "没那么想"
    return _shell("我想过%s，可%s" % (t["动作"], why), tone)


def why(chain, tone="平"):
    """问"为什么"。长回复：结论 + 三段。"""
    t = chain.top
    if t is None:
        return _refuse(tone)
    head = {"闷": "%s。" % t["动作"],
            "怯": "我……我其实是想%s的。" % t["动作"],
            "躁": "%s，这不明摆着？" % t["动作"],
            "文": "所以欲%s。" % t["动作"]}.get(tone, "我要%s。" % t["动作"])

    body = []
    body.append("- 想：%s这一项缺 %.2f，压得慌。" % (t["缺口"], t["想要"]))
    body.append("- 能：我这点本事大概 %.2f 分。" % t["能力"])
    body.append("- 容不容：这地方给的机会 %.2f。" % t["环境"])

    tail = ""
    if chain.strength < 0.10 and t["想要"] >= 0.55:
        tail = "\n\n明知道不成。可不去，这口气咽不下去。"
    elif chain.strength < 0.10:
        tail = "\n\n算了。想了也没用。"
    return head + "\n" + "\n".join(body) + tail


def about(mind, fid, tone=None):
    """问"你知道某某事吗"。答的是他自己的版本，可能和真相不一样。"""
    tone = tone or mind.tone
    b = mind.knows(fid)
    if b is None:
        return _refuse(tone)
    line = "%s。" % b.text
    if b.cred < 0.55:
        line += "（听人说的，不敢保准。）" if tone != "文" else "（道听途说，未可尽信。）"
    if b.source.startswith("听") and tone == "闷":
        line = b.text + "。听说的。"
    return line


def brief(chain, tone="平"):
    """一句最省的复述，给编年/日志用。"""
    t = chain.top
    if t is None:
        return "%s没动。" % chain.mind.name
    if chain.strength >= 0.10:
        return "%s%s（%.2f）" % (chain.mind.name, t["动作"], chain.strength)
    if t["想要"] >= 0.55:
        return "%s想%s，做不成也去了（%.2f）" % (chain.mind.name, t["动作"], chain.strength)
    return "%s没动（%.2f）" % (chain.mind.name, chain.strength)


if __name__ == "__main__":
    from mind.persona import Mind
    from mind.decide import Chain
    from core.desire import Scene

    def build(tone, half=24, hungry=0.62):
        m = Mind("陈九", "枯骨原",
                 traits={"复仇": 1.4, "食欲": 1.1},
                 ability={"力": 0.42, "财": 0.18, "名": 0.1, "情": 0.3, "智": 0.35},
                 base_gaps={"饱腹": hungry, "复仇": 0.0, "安全": 0.35},
                 half=half, tone=tone)
        m.memory.put("白石镇来抢，我哥死在那天", 0.55, -0.95, 0.9, month=1)
        m.hear("f1", "白石镇抢了枯骨原，死 316 人", 1.0, 1, "亲眼", 316)
        sc = Scene("枯骨原", {"眼": "仓底只剩一层谷", "身": "饿"},
                   {"饱腹": 0.55, "复仇": 0.85, "安全": 0.4})
        return m, Chain(m, sc, month=60).run()

    for tone in ("闷", "怯", "躁", "文"):
        m, c = build(tone)
        print("%s：%s" % (tone, intent(c, tone)))
    print()
    m, c = build("闷")
    print("问他为什么（闷）：")
    print(why(c, "闷"))
    print()
    print("问他知不知道一件事：")
    print("  知道的：", about(m, "f1"))
    print("  不知道的：", about(m, "f9"))