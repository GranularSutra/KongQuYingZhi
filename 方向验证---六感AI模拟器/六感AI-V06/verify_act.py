# -*- coding: utf-8 -*-
"""验收：乘法模型到底比加法强在哪，用数字说。

四条判据，写在前面，跑完不许改：
    A 归零律    三项里任一项为 0，强度必须是 0     （加法做不到）
    B 单调律    固定两项，第三项变大，强度必须变大  （这条乘法天然成立，用来防退化）
    C 形态可辨  四种人（没心 / 没本事 / 没地方 / 全都有）必须落进四种形态
    D 闸门有效  同一个场景，堵掉一根，挂在那根上的欲望必须消失

还要跑一个"人"的实例：同一个场景，四个人，四种反应。

    py -3.15 verify_act.py
"""
import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "core"))

import act                                    # noqa: E402
import desire                                 # noqa: E402

GRID = [0.0, 0.2, 0.5, 0.8, 1.0]
ok = True


def judge(tag, cond, detail):
    global ok
    ok = ok and cond
    print("[%s] %-8s %s" % ("通过" if cond else "不通过", tag, detail))


# ---------- A 归零律 ----------
bad = 0
total = 0
add_bad = 0
for w, a, e in itertools.product(GRID, repeat=3):
    total += 1
    if min(w, a, e) == 0:
        if act.behavior(w, a, e)["强度"] != 0:
            bad += 1
        # 加法模型在同一格会不会误判成"有行为"
        if act.behavior_add(w, a, e) > 0.20:
            add_bad += 1
judge("A 归零律", bad == 0,
      "%d 组中越界 %d 组；同一批格子里，加法模型给出 >0.2 的有 %d 组（会误判成动手）"
      % (total, bad, add_bad))

# ---------- B 单调律 ----------
mono_bad = 0
for base in GRID:
    for hi in GRID:
        if hi <= base:
            continue
        for other in (0.5, 0.8):
            if act.behavior(hi, other, other)["强度"] <= act.behavior(base, other, other)["强度"]:
                mono_bad += 1
            if act.behavior(other, hi, other)["强度"] <= act.behavior(other, base, other)["强度"]:
                mono_bad += 1
            if act.behavior(other, other, hi)["强度"] <= act.behavior(other, other, base)["强度"]:
                mono_bad += 1
judge("B 单调律", mono_bad == 0, "违反 %d 处" % mono_bad)

# ---------- C 形态可辨 ----------
CASES = [
    ("没这个心", (0.05, 0.80, 0.90), "不动"),
    ("没这个本事", (0.95, 0.05, 0.30), "空想"),
    ("没这个地方", (0.90, 0.75, 0.05), "憋着"),
    ("都齐了", (0.80, 0.90, 0.90), "动手"),
]
hits = []
for name, (w, a, e), want in CASES:
    got = act.behavior(w, a, e)["形态"]
    hits.append(got == want)
    print("      %-8s 乘 %.3f 形态 %-4s（应为 %s）｜ 加法 %.3f ｜ 最大 %.2f"
          % (name, act.behavior(w, a, e)["强度"], got, want,
             act.behavior_add(w, a, e), act.behavior_max(w, a, e)))
judge("C 形态可辨", all(hits), "%d/%d 落对" % (sum(hits), len(hits)))

# ---------- D 闸门有效 ----------
book = desire.roots.load()


def scene(with_ear=True):
    s = {"眼": "溪边有个女子在洗手，腕子很白", "身": "你站在那里，手心出汗"}
    if with_ear:
        s["耳"] = "身后有人笑：他也配"
    return desire.Scene("溪边", s, {"情爱": 0.8, "地位": 0.7, "名望": 0.5})


p = desire.Person(
    "某甲",
    traits={"性": 1.1, "看美色": 1.0, "嫉妒": 1.2, "争胜": 1.0},
    ability={"力": 0.30, "财": 0.20, "名": 0.10, "情": 0.35, "智": 0.50},
    gaps={"情爱": 0.9, "地位": 0.7, "名望": 0.4})

open_ = {x["欲望"] for x in p.wants(scene(True), 99)}
shut = {x["欲望"] for x in p.wants(scene(False), 99)}
lost = open_ - shut
ear_only = {k for k, d in book.items() if d.主根 == "耳" or d.辅根 == "耳"}
expect_lost = lost & ear_only
judge("D 闸门有效", len(lost) > 0 and lost == expect_lost,
      "堵掉耳根，少了 %d 条欲望，且全部挂在耳根上：%s"
      % (len(lost), "、".join(sorted(lost)) or "—"))

# ---------- 实例：一个场景，四个人 ----------
print()
print("=" * 76)
print("同一个场景：溪边。有个女子在洗手，身后有人笑「他也配」。")
print("=" * 76)
SC = scene(True)

PEOPLE = [
    desire.Person("清心隐士",
                  traits={}, default_trait=0.12,
                  ability={"力": 0.80, "财": 0.60, "名": 0.70, "情": 0.20, "智": 0.90},
                  gaps={"情爱": 0.2, "地位": 0.1, "名望": 0.1}),
    desire.Person("凡人饿汉",
                  traits={"性": 1.2, "看美色": 1.1, "嫉妒": 1.0, "争胜": 1.0},
                  ability={"力": 0.10, "财": 0.05, "名": 0.02, "情": 0.10, "智": 0.20},
                  gaps={"情爱": 0.95, "地位": 0.60, "名望": 0.30}),
    desire.Person("宗门少主",
                  traits={"性": 1.0, "看美色": 1.0, "嫉妒": 0.6, "争胜": 1.3},
                  ability={"力": 0.90, "财": 0.85, "名": 0.80, "情": 0.75, "智": 0.60},
                  gaps={"情爱": 0.70, "地位": 0.50, "名望": 0.40},
                  license={"情爱": 1.0, "地位": 1.0, "名望": 1.0}),
    desire.Person("被压制的天才",
                  traits={"性": 0.9, "看美色": 1.0, "嫉妒": 1.4, "争胜": 1.2},
                  ability={"力": 0.55, "财": 0.10, "名": 0.05, "情": 0.30, "智": 0.85},
                  gaps={"情爱": 0.80, "地位": 0.90, "名望": 0.70},
                  # 长老盯着他，动一下就废了：许可极低
                  license={"情爱": 0.12, "地位": 0.10, "名望": 0.08}),
]
for p in PEOPLE:
    print()
    print("▸", p.report(SC))
    for x in p.wants(SC, 3):
        print("    %-6s %s根 想要%.2f 能力%.2f 环境%.2f → %-6s %.3f ｜ %s"
              % (x["欲望"], x["根"], x["想要"], x["能力"], x["环境"],
                 x["形态"], x["强度"], x["一句"]))

print()
print("=" * 76)
print("总判：%s" % ("四条全过。乘法不是修辞，它改了结论 —— 隐士真的不动，"
                    "饿汉真的只能想，天才真的憋着。" if ok else "有判据没过。"))
print("=" * 76)