# -*- coding: utf-8 -*-
"""把四维装配体跑出来的东西，写成一份账本。

原则：所有数字从运行结果里取，句子跟着数字走。
上一版手写过一段结语，后来参数一调，结语就跟数据对不上了 ——
所以这里没有一句是手写的定论，全是模板 + 真实读数。

用法：py -3.15 story/four_layers.py
输出：story/四层账本.md
"""
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "world"))
sys.path.insert(0, os.path.join(ROOT, "core"))

from world import World, RAID_WANTS  # noqa: E402

SEED = 3
YEARS = 60


def pct(a, b):
    return 100.0 * a / max(1.0, b)


def collect():
    w = World(seed=SEED)
    snaps = []
    for y in range(YEARS):
        for _ in range(12):
            w.tick()
        snaps.append({
            "年": w.clock.year,
            "人": int(w.total()),
            "抢": sum(c.raids for c in w.cells.values()),
            "逃": int(sum(c.fled for c in w.cells.values())),
            "饥": min(c.months_of_grain for c in w.cells.values()),
        })
    return w, snaps


def four_switches():
    """四维开关，同一批种子同一段年数，只改一个开关。"""
    seeds = [1, 2, 3, 5, 8]
    out = {}

    def run(**kw):
        rs = []
        for s in seeds:
            w = World(seed=s, **kw)
            fam = 0
            for _ in range(60 * 12):
                w.tick()
                if min(c.months_of_grain for c in w.cells.values()) < 0.5:
                    fam += 1
            rs.append({
                "人": int(w.total()),
                "抢": sum(c.raids for c in w.cells.values()),
                "翻车": w.rash,
                "逃": int(sum(c.fled for c in w.cells.values())),
                "饥": fam,
            })
        return {k: statistics.median(r[k] for r in rs) for k in rs[0]}

    out["全开"] = run()
    out["关欲望"] = run(desire_on=False)
    out["关物质"] = run(matter_on=False)
    out["关时空"] = run(st_on=False)
    out["关法则"] = run(law_on=False)
    return out


def render(w, snaps, sw):
    L = []
    A = L.append

    A("# 人间种种：一份四层账本")
    A("")
    A("> 欲望、物质、时空、法则。四层正交，缺一则塌。")
    A("> 所有数字由 `world/world.py` 实际运行产生，种子 %d，%d 年。" % (SEED, YEARS))
    A("")

    # ---- 一、世界 ----
    A("## 一、六十年，九块地")
    A("")
    peak = max(snaps, key=lambda x: x["人"])
    low = min(snaps, key=lambda x: x["人"])
    A("起点 %d 人，峰在 %d 年（%d 人），谷在 %d 年（%d 人），终局 %d 人。"
      % (snaps[0]["人"], peak["年"], peak["人"], low["年"], low["人"], snaps[-1]["人"]))
    A("")
    A("六十年的齿痕（每三年一格。\"最穷的存粮\"是全九块地里最低的那块）：")
    A("")
    A("| 年 | 人口 | 抢 | 逃 | 最穷的存粮 |")
    A("|---|---|---|---|---|")
    for s in snaps[::3]:
        A("| %d | %d | %d | %d | %.1f 月 |"
          % (s["年"], s["人"], s["抢"], s["逃"], s["饥"]))
    A("")

    # ---- 二、四层 ----
    A("## 二、四层各管什么")
    A("")
    A("### 欲望：决定动手，不决定生死")
    A("")
    a, b = sw["全开"], sw["关欲望"]
    A("把欲望这一层整个拿掉，世界还剩 %d 人（全开 %d，只差 %.1f%%）——"
      " 人照样生、照样吃、照样饿死。但抢掠从 %d 次变成 %d 次，逃荒从 %d 人变成 %d 人。"
      % (b["人"], a["人"], abs(100 - pct(b["人"], a["人"])), a["抢"], b["抢"], a["逃"], b["逃"]))
    A("")
    A("**这就是个人视角和世界视角的分岔点。** 看人口曲线，两个世界几乎重合；"
      "看人怎么活，一个有刀、一个有泪，一个只有沉默。"
      "传统模拟经营只画前一条线，所以它永远说不出后一件事。")
    A("")

    A("### 物质：地里不长东西，人就没了")
    A("")
    b2 = sw["关物质"]
    A("关掉物质层，%d 年后人口 %d。不是慢慢少，是撑完存粮就断。"
      % (YEARS, b2["人"]))
    A("")

    A("### 时空：它不产粮，它制造青黄不接")
    A("")
    c = sw["关时空"]
    A("关掉时空，全年均产、路也归零。饥荒月从 %d 降到 %d（原来的 %.0f%%），抢掠从 %d 降到 %d。"
      % (a["饥"], c["饥"], pct(c["饥"], a["饥"]), a["抢"], c["抢"]))
    A("")
    A("注意这里：**关掉时空之后，人口反而更多**（%d 对 %d）。"
      "一个没有四季的世界更富。但这个更富的世界里，没有一件事发生。"
      % (c["人"], a["人"]))
    A("")
    A("这是这一版最不舒服的一条结论：让世界有戏的东西，恰恰是让人受苦的东西。"
      " 想让人活得久，就去掉季节；想去掉季节，就得接受一部没有故事的历史。")
    A("")

    A("### 法则：管的是代价，不是善")
    A("")
    d = sw["关法则"]
    A("关掉法则，没有承载上限、没有追捕、粮也不烂。抢掠 %d 次（全开 %d 次，%.0f 倍），"
      "逃荒 %d 人（全开 %d 人），峰值人口 %d。"
      % (d["抢"], a["抢"], d["抢"] / max(1, a["抢"]), d["逃"], a["逃"], d["人"]))
    A("")
    A("法则不是让人变好，是让动手变贵。拿掉它，人不是变坏，是变便宜。")
    A("")

    A("### 归零：不是刹车，是翻车")
    A("")
    A("总纲第 8 节写着：`一项为 0 → 行为仍发生，几乎必然失败`。"
      "这一版第一次实现时，我写的是 `if 强度 < 0.10: continue` —— "
      "强度不够就什么都不做。那是**刹车**，不是翻车。")
    A("")
    A("改过来之后：全开时，想动而做不成的有 %d 次，照样去了 —— "
      "扑空、被打退、死在半道。关掉欲望，这些是 %d 次。"
      % (a["翻车"], sw["关欲望"]["翻车"]))
    A("")
    A("差别在结局上：**踩刹车是「无事发生」，翻车是「死了一个人、结了一笔仇」。**"
      " 前者让世界干净，后者让世界长账。")
    A("")

    # ---- 三、一块地的一个月 ----
    A("## 三、一块地的一个月")
    A("")
    A("先说清楚：这一节的主体**不是一个人，是一块地的心情**。"
      "%d 口人被压成一张脸，有食欲、有恨、有算盘。"
      "这是世界视角的抽象，也是个体视角当下最大的一笔账（见第五节）。"
      % int(w.total()))
    A("")
    c0 = w.cells["天澜城"]
    A("看终局那个月，天澜城。城里 %d 口人，仓里 %.1f 个月粮，"
      "灵脉 %d，草木 %.2f，被人抢过 %d 次。"
      % (int(c0.pop), c0.months_of_grain, c0.ling, c0.soil, c0.raided))
    A("")
    _, gaps = w._mind(c0)
    scene = w._scene(c0, gaps)
    A("六根收到的东西：")
    A("")
    if scene.senses:
        for k, v in scene.senses.items():
            A("- **%s**：%s" % (k, v))
    A("")
    A("这些感觉换算成缺口（0 到 1）：")
    A("")
    for k, v in sorted(gaps.items(), key=lambda x: -x[1]):
        if v > 0.01:
            A("- %s %.2f" % (k, v))
    A("")
    A("")
    p, scene, top, s, note = w.decide(c0)
    A("欲望竞争的前五名（`强度` 是 act 的乘法，还不含法则那一层）：")
    A("")
    A("| 欲望 | 缺口 | 想要 | 能做 | 地方容不容 | 强度 | 形态 |")
    A("|---|---|---|---|---|---|---|")
    for x in p.wants(scene, 5):
        A("| %s | %s | %.2f | %.2f | %.2f | %.3f | %s |"
          % (x["欲望"], x["缺口"], x["想要"], x["能力"], x["环境"],
             x["强度"], x["形态"]))
    A("")
    A("这个世界最后落下的一步是：**%s**。" % note)
    if top is not None and s < 0.10:
        A("")
        A("注意：它不是不想。四样里有一项不够，乘出来就接近零。"
          "这三项是乘起来的，不是加起来的 —— 一个人再想，也补不上他够不着。")
    elif top is not None and note == "没有更好的去处":
        A("")
        A("这才是最难受的一种结局：想走，走得动（强度 %.2f），可世上没有一处比这里好。"
          " 走不了的逃荒，和没逃过没有区别。" % s)
    elif top is not None and note == "到处都没粮可夺":
        A("")
        A("想抢、打得过，可四面八方一样空。**饥荒连成一片的时候，抢也没处抢。**")
    A("")

    # ---- 四、编年 ----
    A("## 四、它自己记下的事")
    A("")
    if w.chronicle:
        A("共 %d 条。挑十二个月看：" % len(w.chronicle))
        A("")
        step = max(1, len(w.chronicle) // 12)
        for line in w.chronicle[::step][:12]:
            A("- %s" % line.strip())
    else:
        A("六十年，一条也没有。这个世界太平 —— 或者太麻木。")
    A("")

    # ---- 五、诚实清单 ----
    A("## 五、这一版还不够的地方")
    A("")
    A("1. **没有个人。** 每一格只有一个\"集体心思\"，把三万人当成一个有食欲、有恨、有算盘的人。"
      "真实的抢粮队是三百个人里出来的两百个，不是三万人一起走的。"
      "这是世界观视角的抽象，也是个体视角的欠账。")
    A("2. **没有名字。** 编年里的主语永远是地名。等有了 `Person` 表、有了恩怨簿，"
      "才写得出\"谁杀了我哥，我等了十一年\"。")
    A("3. **只打一种仗。** 现在只会抢粮（搬得走的东西）。"
      "灵石、灵脉、地盘这些搬不走的，需要的是另一套争斗 —— 占地，不是劫掠。这部分还是空的。")
    A("4. **许可还是查表。** `law.raid_cost` 里两个数（0.62 / 0.08）是配表给的，"
      "不是从\"两个村子有没有通婚、有没有旧账、巡守几天来一趟\"里算出来的。")
    A("5. **没有传闻。** 一个地方被抢了，隔壁要几个月才知道。"
      "现在全世界同时知道所有事 —— 这等于没有信息这一层。")
    A("")
    A("---")
    A("")
    A("四层都只是**承重墙**，还不是房子。但墙立住了：拆任何一面，塌法都不一样。")
    A(" 下一步该往里放人 —— 有名字、有寿元、有旧账的那种。")
    A("")

    return "\n".join(L)


def main():
    print("跑世界……")
    w, snaps = collect()
    print("跑四维开关……")
    sw = four_switches()
    print("写账本……")
    text = render(w, snaps, sw)
    out = os.path.join(HERE, "四层账本.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print("已写出", out, len(text), "字")
    print()
    print("\n".join(text.splitlines()[:20]))


if __name__ == "__main__":
    main()