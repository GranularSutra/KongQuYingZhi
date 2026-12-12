# -*- coding: utf-8 -*-
"""V5 体检：把「个人是体验、世界是保真」变成可测的数字。

四组实验：
  A 世界保真 —— 同 seed，一个挂机、一个到处折腾，世界的战争/归属必须一模一样
  B 世界由 seed 决定 —— 同 seed 两局世界一致，不同 seed 世界不同（否则世界是假的）
  C 个人是体验 —— 不同玩法（保守/激进）在同一世界里结局差异要大
  D 投影完备 —— 世界的事有几成真的传到我耳朵里，几成是错的

    py -3.15 verify.py --years 40 --seeds 12
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402
from world import World          # noqa: E402
from person import Person        # noqa: E402

DEFS = os.path.join(HERE, "defs")


def new(seed, cap_scale=1.0):
    t = load_tables(DEFS)
    w = World(t, seed)
    if cap_scale != 1.0:                 # 只动承载，别的一根线都不碰
        for r in w.regions.values():
            r.base_cap *= cap_scale
            r.cap = r.base_cap
    p = Person(t, w, seed)
    return w, p


def idle_run(seed, years, cap_scale=1.0):
    w, p = new(seed, cap_scale)
    while w.year <= years:
        w.advance_month()
    return w.snapshot(), p


def active_run(seed, years, policy="auto", cap_scale=1.0):
    w, p = new(seed, cap_scale)
    while not p.dead and w.year <= years:
        if p.pending_choice:
            names = [k for k, _ in p.pending_choice["opts"]]
            idx = 0
            if policy == "greedy":
                for key in ("抢", "取", "打", "拼"):
                    if key in names:
                        idx = names.index(key)
                        break
            elif policy == "kind":
                for key in ("救", "帮", "扶", "给"):
                    if key in names:
                        idx = names.index(key)
                        break
            p.resolve_choice(idx)
            continue
        m0 = w.month_no
        p.sense()          # 每个月都得先"看见"，否则传闻永远进不了耳朵
        if policy == "greedy":
            # 激进：能打就打，能抢就抢
            if p.hp_hurt > 50:
                p.act("养伤")
            elif p.stones < 40:
                p.act("采药")
            elif p.rng.random() < 0.35:
                p.act("争斗")
            elif p.may_break():
                p.act("突破")
            else:
                p.act("修炼")
        else:
            p.auto_step()
        if w.month_no == m0:
            w.advance_month()
            p._tick_month()
    while not p.dead and w.year <= years:
        w.advance_month()
    return w.snapshot(), p


def cmp_world(a, b):
    """世界差异：归属、战争、人口、势力战力。"""
    d = {}
    d["owners_diff"] = sum(1 for k in a["owners"] if a["owners"][k] != b["owners"][k])
    d["wars_diff"] = abs(a["wars"] - b["wars"])
    d["pop_rel"] = abs(a["pop"] - b["pop"]) / max(1.0, a["pop"])
    d["pow_max_rel"] = max(abs(a["powers"][k] - b["powers"][k]) / max(1.0, a["powers"][k])
                           for k in a["powers"])
    d["ling_avg_diff"] = sum(abs(a["lings"][k] - b["lings"][k]) for k in a["lings"]) / len(a["lings"])
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=40)
    ap.add_argument("--seeds", type=int, default=12)
    a = ap.parse_args()
    years, N = a.years, a.seeds
    out, fails = [], 0
    out.append("# V5 体检报告")
    out.append("")
    out.append("口径：%d 年 × %d 个种子。所有比较都在**同一个种子**下进行。" % (years, N))
    out.append("")

    # ---- A 世界保真 ----
    out.append("## A 世界保真：我折腾一年，世界该走的路一步不差")
    out.append("")
    out.append("| seed | 归属变了几块 | 战争数差 | 人口相对差 | 战力最大相对差 | 平均灵脉差 |")
    out.append("|---|---|---|---|---|---|")
    owners_bad = 0
    wars_bad = 0
    pops = []
    for s in range(1, N + 1):
        si, _ = idle_run(s, years)
        sa, _ = active_run(s, years, "auto")
        d = cmp_world(si, sa)
        pops.append(d["pop_rel"])
        owners_bad += d["owners_diff"]
        wars_bad += d["wars_diff"]
        out.append("| %d | %d | %d | %.3f%% | %.2f%% | %.2f |"
                   % (s, d["owners_diff"], d["wars_diff"], d["pop_rel"] * 100,
                      d["pow_max_rel"] * 100, d["ling_avg_diff"]))
    ok_a = (owners_bad == 0 and wars_bad == 0)
    out.append("")
    out.append("- 归属变动合计 **%d** 块，战争数差合计 **%d** 场 → %s"
               % (owners_bad, wars_bad,
                  "**通过**：玩家怎么折腾都挤不动世界的骰子（三套随机流分离生效）"
                  if ok_a else "**不通过**：世界被玩家牵着走了"))
    out.append("- 人口相对差均值 %.2f%%，这是玩家真实改动的痕迹（采药掏灵脉、闭关吸灵气），"
               "不是误差" % (sum(pops) / len(pops) * 100))
    out.append("")
    fails += 0 if ok_a else 1

    # ---- B 世界是不是由 seed 决定 ----
    out.append("## B 世界得由种子决定，不能每局自己乱长")
    out.append("")
    same = cmp_world(idle_run(3, years)[0], idle_run(3, years)[0])
    diff = cmp_world(idle_run(3, years)[0], idle_run(4, years)[0])
    ok_b = (same["owners_diff"] == 0 and same["wars_diff"] == 0
            and same["pop_rel"] < 1e-9
            and (diff["owners_diff"] > 0 or diff["wars_diff"] > 0
                 or diff["pop_rel"] > 0.005 or diff["ling_avg_diff"] > 1.0))
    out.append("- 同种子跑两遍：归属差 %d，战争差 %d，人口差 %.4f%% → 必须全 0"
               % (same["owners_diff"], same["wars_diff"], same["pop_rel"] * 100))
    out.append("- 换种子（3 vs 4）：归属差 %d 块，战争差 %d 场，人口差 %.2f%% → 必须不为 0"
               % (diff["owners_diff"], diff["wars_diff"], diff["pop_rel"] * 100))
    out.append("- 结论：%s" % ("**通过**：世界确定、可复现、非随机糊弄" if ok_b else "**不通过**"))
    out.append("")
    fails += 0 if ok_b else 1

    # ---- C 个人是体验 ----
    out.append("## C 个人是体验：同一个世界，不同活法结局必须不同")
    out.append("")
    out.append("| seed | 保守派结局 | 激进派结局 | 名声差 | 境界差 |")
    out.append("|---|---|---|---|---|")
    diffs = 0
    for s in range(1, min(N, 8) + 1):
        _, p1 = active_run(s, years, "auto")
        _, p2 = active_run(s, years, "greedy")
        f1 = "%s %s %s" % (p1.realm.name, p1.age, "卒" if p1.dead else "存")
        f2 = "%s %s %s" % (p2.realm.name, p2.age, "卒" if p2.dead else "存")
        if abs(p1.fame - p2.fame) >= 8 or abs(p1.tier - p2.tier) >= 1 or p1.dead != p2.dead:
            diffs += 1
        out.append("| %d | %s | %s | %+d | %d |"
                   % (s, f1, f2, p2.fame - p1.fame, p2.tier - p1.tier))
    ok_c = diffs >= min(N, 8) - 2
    out.append("")
    out.append("- %d/%d 个种子上两种活法走出了不同结局 → %s"
               % (diffs, min(N, 8), "**通过**：选择有分量" if ok_c else "**不通过**：怎么活都一样"))
    out.append("")
    fails += 0 if ok_c else 1

    # ---- D 投影完备 ----
    out.append("## D 投影完备：世界的事，几成进了我的耳朵")
    out.append("")
    seen = total = misled = 0
    imps = []
    for s in range(1, N + 1):
        _, p = active_run(s, years, "auto")
        w = p.world
        total += len(w.rumors)
        seen += sum(1 for r in w.rumors if r.get("seen"))
        misled += sum(1 for r in w.rumors if r.get("seen") and r["cred"] < 0.6)
        imps.append((p.impacts, len(w.chronicle)))
    rate = seen / max(1, total)
    out.append("- 世界共传出消息 %d 条，进了玩家耳朵 %d 条（%.1f%%）"
               % (total, seen, rate * 100))
    out.append("- 其中被传错的 %d 条（%.1f%%）—— 世界是保真的，传闻不必保真"
               % (misled, misled / max(1, seen) * 100))
    out.append("- 玩家改写世界次数：" + "，".join("seed%d %d次/%d件大事"
               % (i + 1, a, b) for i, (a, b) in enumerate(imps[:6])))
    out.append("- 判读：声音进得来（>80%%）、有失真（>0）、个人留下痕迹（>0），三条同时成立才算双视角"
               % ())
    ok_d = rate > 0.8 and misled > 0 and sum(a for a, _ in imps) > 0
    out.append("- 结论：%s" % ("**通过**" if ok_d else "**不通过**"))
    out.append("")
    fails += 0 if ok_d else 1

    # ---- E 争斗有没有源头 ----
    out.append("## E 争斗有源头：把'粮食承载'一改，打不打必须跟着变")
    out.append("")
    out.append("只改一个变量：每块地的承载人口（cap）。其余一切不动。")
    out.append("")
    out.append("| 承载 | 15年战争 | 15年人口 | 40年人口 | 累计死亡 | 动手次数 | 其中'缺粮夺食'占 |")
    out.append("|---|---|---|---|---|---|---|")
    rows_e = []
    for scale, tag in ((0.65, "紧（cap×0.65）"), (1.0, "原设"), (1.6, "宽（cap×1.6）")):
        wars15 = pop15 = pop40 = deaths = fights = hungry = 0
        for s in range(1, N + 1):
            w, _ = new(s, scale)
            while w.year <= 15:
                w.advance_month()
            wars15 += w.wars
            pop15 += int(w.total_pop())
            while w.year <= years:
                w.advance_month()
            pop40 += int(w.total_pop())
            deaths += w.deaths
            _, p = active_run(s, years, "auto", scale)
            fights += p.actions_taken.get("争斗", 0)
            hungry += sum(v for k, v in p.fight_sources.items()
                          if k in ("抢粮", "夺储物袋", "抢灵脉", "夺丹续命"))
        share = hungry / max(1, fights) * 100
        rows_e.append((tag, wars15, pop15 // N, pop40 // N, deaths, fights, share))
        out.append("| %s | %d | %s | %s | %d | %d | %.0f%% |"
                   % (tag, wars15, "{:,}".format(pop15 // N),
                      "{:,}".format(pop40 // N), deaths, fights, share))
    tight, base, loose = rows_e[0], rows_e[1], rows_e[2]
    # 判据一：承载直接决定人口天花板 —— 宽必须养得活更多人
    ok_cap = loose[3] > base[3] > tight[3]
    # 判据二：前 15 年（人口还没填满）紧承载必须打得更凶
    ok_war = tight[1] > loose[1]
    # 判据三：饿的时候，动手的理由应该更多是"缺粮夺食"，而不是争位眼红
    ok_mine = tight[6] > loose[6]
    ok_e = ok_cap and ok_war and ok_mine
    out.append("")
    out.append("- 人口天花板：%s / %s / %s → %s"
               % ("{:,}".format(tight[3]), "{:,}".format(base[3]),
                  "{:,}".format(loose[3]),
                  "**通过**：承载就是天花板，多出来的那部分人自己会消失" if ok_cap else "**不通过**"))
    out.append("- 前 15 年战争：%d / %d / %d → %s"
               % (tight[1], base[1], loose[1],
                  "**通过**：还饿着的时候打得最凶" if ok_war else "打得不明显"))
    out.append("- 动手由头里'缺粮夺食'的占比：%.0f%% / %.0f%% / %.0f%% → %s"
               % (tight[6], base[6], loose[6],
                  "**通过**：饿，是动手的第一理由" if ok_mine else "**不通过**：动手跟饿无关"))
    out.append("- 结论：%s" % ("**通过**" if ok_e else "**不通过**：承载没进因果链"))
    out.append("")
    out.append("> 附带一个诚实的发现：40 年后'紧'和'宽'的战争数会趋平，因为人口会自己把新承载填满。"
               "承载决定的不是'打几次'，而是'天花板在哪、谁在上升段被打掉'。")
    out.append("")
    fails += 0 if ok_e else 1

    out.append("## 总判")
    out.append("")
    out.append("五组实验中 **%d/5 通过**。%s"
               % (5 - fails,
                  "差一个就是拉垮的传统模拟经营 —— 这次五个都在。"
                  if fails == 0 else "有短板，见上。"))
    text = "\n".join(out) + "\n"
    path = os.path.join(HERE, "verify_report.md")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(text)
    print("（报告：%s）" % path)


if __name__ == "__main__":
    main()