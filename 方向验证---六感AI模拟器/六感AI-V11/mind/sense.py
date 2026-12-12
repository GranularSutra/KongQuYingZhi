# -*- coding: utf-8 -*-
"""六感 · 把世界翻译成"他这一刻收到了什么"

行为不是从缺口直接推出来的，是从**他看见、听见、闻见、尝见、身上感到、想起来**的东西推出来的。
同一个缺口，眼睛收到的东西不同，人就做不同的事。

这里只干两件事，不许干第三件：
    1. 从世界的状态里取六个字段（取不到就空着，不许编）
    2. 把"他站在什么地方"翻成环境项（这地方让不让这件事发生）

**不许在这里写"如果他在门口就……"。** 门口只说明那里有什么人、什么东西，
决定他做什么的是 70 条欲望表 × 六根闸门 × 缺口 × 能力，不是这段代码。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "core"))

from desire import Scene          # noqa: E402


# 场景里有什么。这不是行为规则，是**这地方摆着什么**。
#   看：眼睛能看见的     闻：鼻子能闻见的     尝：嘴里能尝到的
#   env：这个地方容不容得下哪一类事（0 关门，1 大开）
PLACE = {
    "门口": {
        "看": "门房里两个人，腰里别着棍；墙根塌了个豁口",
        "闻": "墙里飘出炖肉的味",
        "尝": "嘴里发苦，一天没喝水",
        "env": {"地位": 0.35, "归属": 0.20, "安全": 0.30, "财富": 0.10,
                "快感": 0.15, "真相": 0.10},
    },
    "市": {
        "看": "摊子一个挨一个，有人在称盐，有人在数钱",
        "闻": "油烟、牲口、湿麻袋",
        "尝": "有人递过来一口浊酒",
        "env": {"财富": 0.80, "快感": 0.70, "名望": 0.40, "真相": 0.50,
                "情爱": 0.50, "地位": 0.40},
    },
    "家": {
        "看": "仓底剩一层谷，屋顶漏了一块，孩子在地上爬",
        "闻": "灶灰、旧棉絮",
        "尝": "锅底刮出来的一口稀粥",
        "env": {"亲缘": 0.85, "安宁": 0.70, "健康": 0.55, "饱腹": 0.60,
                "安全": 0.50},
    },
    "山": {
        "看": "林子密，脚下是腐叶，远处有鸟被惊起来",
        "闻": "松脂和湿土",
        "尝": "山泉水，凉",
        "env": {"财富": 0.45, "超越": 0.50, "安全": 0.15, "饱腹": 0.30,
                "快感": 0.20},
    },
    "路上": {
        "看": "前后没人，路边有新踩的脚印",
        "闻": "尘土",
        "尝": "干得咽不下东西",
        "env": {"安全": 0.10, "财富": 0.30, "安宁": 0.20},
    },
}


def where(ent):
    """他此刻站在哪种地方。只按状态判，不按心情判。"""
    if ent.在途:
        return "路上"
    if ent.状态 == "门外":
        return "门口"
    if ent.场景_kind == "市":
        return "市"
    if ent.场景_kind == "山":
        return "山"
    return "家"


def _voice(n):
    """一句传闻在耳朵里是什么口气。信几成，就用几成的口气说。"""
    c = n.get("信", 1.0)
    if c >= 0.85:
        tag = "说的人亲眼见过"
    elif c >= 0.7:
        tag = "几个过路的都这么说"
    elif c >= 0.55:
        tag = "传了几手了"
    else:
        tag = "没人敢担保"
    return "听人说「%s」——%s" % (n.get("版本", ""), tag)


def senses(ent, kind, L=None, month=1, season="春", price=3.2, wprice=2.0, news=None):
    """六个字段。每一个都必须来自真实状态，不许写形容词凑数。

    没有"这个地方永远是这个样"。眼睛看见的数字每拍都在变：
    粮价、兜里的钱能买几斤、仓里还剩几天、门口站几个人。
    世界在动，六感才动；六感动，人才不重复。
    """
    p = PLACE[kind]
    s = {}

    # 眼：看见什么 —— 地方摆着的东西 + 这一拍真的数字
    mouths = max(1, int(ent.家口 or 1))
    if kind == "市":
        afford = int(ent.钱 / max(price, 0.01))
        s["眼"] = ("米价 %.1f 元一斤；兜里 %d 元，够买 %d 斤；摊上%s"
                   % (price, ent.钱, afford,
                      "有盐" if ent.钱 > 60 else "盐卖完了，只剩粗粮"))
    elif kind == "家":
        s["眼"] = ("仓里 %.0f 斤，够 %d 口人吃 %d 天；屋顶漏了一块"
                   % (ent.粮, mouths, int(ent.粮 / (mouths * 1.4))))
    elif kind == "门口":
        n = 4 if ent.场景_kind == "市" else 2
        s["眼"] = ("门里 %d 个人，腰里别着棍；墙根塌了个豁口；兜里 %d 元"
                   % (n, ent.钱))
    else:
        s["眼"] = p["看"]
    if ent.在途:
        s["眼"] = "前后都是人，谁也不说话" if ent.结伴 else "前后没人，路边有新踩的脚印"

    # 耳：听见什么 —— 两样东西
    #   一、传到他这儿的传闻（走了几天路、转了几手，数字早就不是原来的）
    #   二、这个场景里刚才真有人干的事
    # 两者不是一回事：前者隔着路和嘴，后者就在眼前。
    heard = []
    for n in (news or [])[:3]:
        heard.append(_voice(n))
    if L is not None:
        for f in L.scene(ent.场景)[-4:]:
            # 别人"没动"不是新闻，吃饭也不是。耳朵只收能传的事
            if f.主体id == ent.id or f.动作.startswith("·") or f.动作 == "没动":
                continue
            heard.append("%s%s" % (f.主体, f.动作))
    s["耳"] = "；".join(heard) if heard else "只有风声，没什么人说话"

    # 鼻：闻见什么
    s["鼻"] = p["闻"]
    if season == "冬":
        s["鼻"] = "炭烟味，" + s["鼻"]

    # 舌：尝见什么
    s["舌"] = p["尝"]
    if ent.粮 < mouths * 30:
        s["舌"] = "嘴里发苦，一天没吃上干的"

    # 身：身上感到什么 —— 伤、病、冷、累
    body = []
    if ent.伤 >= 0.05:
        body.append("肋上那道口子一扯就疼" if ent.伤 >= 0.4 else "旧伤阴天发酸")
    if ent.病:
        body.append("浑身发冷，骨头缝里疼")
    if season == "冬":
        body.append("手脚冻得没知觉")
    if ent.在途:
        body.append("腿沉，肩上磨破了")
    s["身"] = "；".join(body) if body else ""     # 身上没事，这根就是关的

    # 意：想起什么 —— 记忆里还亮着的那几条
    if getattr(ent, "mind", None) is not None:
        r = ent.mind.memory.recall(month, floor=0.15)
        s["意"] = ("想起%s" % r[0][1].what) if r else ""      # 没想起来，这根就是关的
    else:
        s["意"] = ""
    return s


def env_of(kind, ent):
    """环境项：这地方容不容得下这一类事。伤重、没钱、被通缉，都在这里扣。

    十四类缺口先给一个底（任何地方都容得下一点），再由地方抬高或压低。
    底不能是 0 —— 那是"这世上不存在这件事"，不是"这个地方难"。
    """
    from roots import GAPS
    e = {g: 0.40 for g in GAPS}
    e.update(PLACE[kind]["env"])
    if ent.伤 >= 0.4:
        for k in ("地位", "快感", "情爱", "超越", "财富"):
            e[k] = e.get(k, 0.5) * 0.5
    if ent.钱 < 50:
        e["财富"] = e.get("财富", 0.5) * 0.3
    if ent.状态 == "门外":
        e["归属"] = 0.05          # 门都没进，谈什么归属
    return e


def license_of(ent):
    """处境允许不允许。跟 env 不是一回事：env 是机会，license 是许可。"""
    lic = {}
    if ent.伤 >= 0.5:
        lic["复仇"] = 0.3
        lic["超越"] = 0.2
    if ent.在途:
        lic["亲缘"] = 0.2
    return lic


def env_label(kind, ent, season):
    """少数几条欲望，环境的含义跟它那一类缺口是反的。

    冷不会让人想那事；越危险，逃离越是"该走"而不是"走不了"。
    这几条不放进 PLACE，因为它们说的是**这一条欲望**，不是这一块地方。
    """
    L = {}
    cold = season == "冬"
    L["性"] = 0.05 if (cold or ent.伤 >= 0.3) else (0.55 if kind in ("市", "家") else 0.15)
    L["避寒暑"] = 0.90 if cold else 0.25
    L["避痛"] = 0.90 if ent.伤 >= 0.2 else 0.30
    L["逃离"] = 0.85 if (kind in ("路上", "门口") or ent.伤 >= 0.3) else 0.25
    L["护人"] = 0.30 if ent.家口 in (None, 0) else min(1.0, 0.35 + 0.1 * ent.家口)
    return L


def scene(ent, L=None, month=1, season="春", price=3.2, wprice=2.0, news=None):
    kind = where(ent)
    return Scene("%s·%s" % (ent.场景, kind),
                 senses(ent, kind, L=L, month=month, season=season,
                        price=price, wprice=wprice, news=news),
                 env_of(kind, ent),
                 env_label=env_label(kind, ent, season)), kind