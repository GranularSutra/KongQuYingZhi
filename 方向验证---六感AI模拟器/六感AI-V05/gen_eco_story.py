# -*- coding: utf-8 -*-
"""把生态世界跑成一份账。不是文学，是账 —— 但账比文学更像人过的日子。

    py -3.15 gen_eco_story.py            # 学错的世界（不证伪）
    py -3.15 gen_eco_story.py --falsify  # 学对的世界（会证伪）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from eco_world import run, EcoWorld   # noqa: E402

FALS = "--falsify" in sys.argv
SEED = 3
YEARS = 120
w0 = EcoWorld(SEED, wise=0.006, falsifiable=FALS)      # 只用来取开局那一笔
INIT = {n: c.pop for n, c in w0.cells.items()}
w = run(SEED, years=YEARS, wise=0.006, falsifiable=FALS)

out = []
A = out.append

A("# 一个世界的账：种子 %d，%d 年" % (SEED, YEARS))
A("")
A("这个世界里没有一条「关系不好就打」的规矩。战争只有一个入口：**粮不够**。")
A("一年只收一季，八月开镰，其余月份吃仓里那点存货。所以每年春天都是一道坎 ——")
A("青黄不接不是修辞，是算术。缺口小就饿死人，缺口大到要成片死，人就结队上山。")
A("")
A("这一局里，有人总结出了「狼吃人，杀光它」。%s" % (
    "而且没人推翻过它。" if not FALS else "后来有人看见地力掉下去，把它推翻了。"))
A("")
A("---")
A("")

# ---------- 一、开局 ----------
A("## 一、开局：九个地方，九本账")
A("")
A("| 地方 | 人 | 地力 | 能种地的人 | 存粮(月) | 灵脉 | 危险 |")
A("|---|---|---|---|---|---|---|")
start = {}
for n, c in w.cells.items():
    land = c.cap * (0.45 + 0.55 * 0.55)
    A("| %s | %s | 0.55 | %s | 6.0 | %d | %d |"
      % (n, "{:,}".format(int(INIT[n])), "{:,}".format(int(land)), c.ling, c.danger))
    start[n] = INIT[n]
A("")
A("注意「地力」那一列的来历：**能种地的人 = 承载 × (0.45 + 0.55 × 草木)**。")
A("草木不是风景，是分母。草被啃光，同样的地就打不出同样的粮 —— 这一条后面会要人命。")
A("")

# ---------- 二、编年 ----------
A("## 二、编年：每一次动手，都追得到源头")
A("")
raids = [x for x in w.chronicle if "出抢" in x]
flees = [x for x in w.chronicle if "逃荒" in x]
A("同一个缺口，两条路：能打的去抢，打不过的往北逃。")
A("")
A("### 抢（%d 次）" % len(raids))
A("")
if not raids:
    A("这一局没有人抢过粮。")
for i, line in enumerate(raids, 1):
    A("%d. %s" % (i, line))
A("")
A("### 逃（%d 次）" % len(flees))
A("")
if not flees:
    A("这一局没有人逃荒。")
for i, line in enumerate(flees, 1):
    A("%d. %s" % (i, line))
A("")
A("每一条的开头都是同一句话：**粮尽**。没有一条是「因为两边有仇」。")
A("仇是后来的事，粮是先来的。抢和逃的区别不在胆量，在欲望权重 ——")
A("把饱腹排在活命前面的人去抢，把活命排在饱腹前面的人逃走。")
A("")

# ---------- 三、定点 ----------
A("## 三、定点：枯骨原为什么年年来抢")
A("")
c = w.cells.get("枯骨原")
d = w.cells.get("丹霞山")
if c and d:
    land_now = c.cap * (0.45 + 0.55 * c.eco.g)
    A("枯骨原，承载 %s 人，草掉到 %0.2f，于是能种地的只剩 %s 人。"
      % ("{:,}".format(int(c.cap)), c.eco.g, "{:,}".format(int(land_now))))
    A("丹霞山，承载 %s 人，草 %0.2f，能种地的还有 %s 人。"
      % ("{:,}".format(int(d.cap)), d.eco.g,
         "{:,}".format(int(d.cap * (0.45 + 0.55 * d.eco.g)))))
    A("")
    surplus = c.pop - land_now
    A("枯骨原现在 %s 人，能种地的只要 %s 人 —— 富余 %+d。"
      % ("{:,}".format(int(c.pop)), "{:,}".format(int(land_now)), int(surplus)))
    if surplus < c.pop * 0.10:
        A("这不是巧合：多出来的人早就饿死了，人口正好卡在「地力能养多少」这道刀口上。")
    else:
        A("多出来的这些人不是懒，是没地 —— 没有地就没有粮，没有粮就只能去抢。")
    A("而地之所以不够，是因为草被啃光了；草之所以被啃光，是因为狼被杀光了。")
    A("这条链子从「灭狼」一直通到「上山抢粮」，中间没有一步是情绪。")
    A("")
    A("所以每年开春，他们往丹霞山去 —— 不是恨谁，是饿。")
    A("")
    A("这就是全部的道理。它不需要一个「敌意」变量。")
    A("")
    A("丹霞山被抢 %d 次，抢出去 %d 次。它富，不是因为善，是因为地和草都还在。"
      % (d.raided, d.raids_out))
    A("")
    A("## 四、这一局学到的那条规矩，代价是多少") if not FALS else A("## 四、推翻那条规矩，用了多久")
    A("")
    A("「灭狼」这条规矩，看着对得不能再对：狼确实吃人。")
    A("可是狼没了，兔就没人管；兔炸了，草就啃光；草光了，地力掉，粮就打不出来。")
    if FALS:
        first_rej = {}
        for n, x in w.cells.items():
            for h in x.know.history:
                if h[1] == "灭狼" and h[2] == "弃用":
                    first_rej[n] = h[0] // 12 + 1
                    break
        if first_rej:
            ys = sorted(first_rej.values())
            A("")
            A("第一次推翻发生在第 %d 年，最后一个地方拖到第 %d 年。"
              % (ys[0], ys[-1]))
            A("推翻之前，那些年抢粮、饿死，都算在这条「好心」的规矩账上。")
    A("")
    A("| 地方 | 草 | 兔 | 狼 | 存粮(月) | 采纳的规矩 |")
    A("|---|---|---|---|---|---|")
    for n, x in w.cells.items():
        A("| %s | %0.2f | %0.2f | %0.2f | %0.1f | %s |"
          % (n, x.eco.g, x.eco.R, x.eco.W, x.months_of_grain,
             "、".join(sorted(x.know.adopted)) or "—"))
    A("")
    # 对照组现算：同一个种子，没有人总结，狼照旧活着
    ref = run(SEED, years=YEARS, wise=0.0, falsifiable=True)
    g_here = sum(x.eco.g for x in w.cells.values()) / len(w.cells)
    g_ref = sum(x.eco.g for x in ref.cells.values()) / len(ref.cells)
    A("对照（同一个种子，但没人总结、狼照旧活着）：全境平均草 %0.2f。"
      % g_ref)
    if g_ref - g_here > 0.02:
        A("这一局平均草 %0.2f，少了 %0.2f。这 %0.2f 的草，落在地力上，落在粮上，最后落在人上。"
          % (g_here, g_ref - g_here, g_ref - g_here))
    else:
        A("这一局平均草 %0.2f，跟对照组差 %+0.2f —— 几乎没有差别。"
          % (g_here, g_here - g_ref))
        A("这正是「推翻」的价值：狼又回来了，兔有人管了，草救回来了。")
        A("不是因为它聪明，是因为它肯认错。")

# ---------- 五、对账 ----------
A("")
A("## 五、对账")
A("")
A("| 地方 | 起 | 终 | 增减 | %d年累计死 | 逃 | 抢别人 | 被抢 | 推翻过 |" % YEARS)
A("|---|---|---|---|---|---|---|---|---|")
for n, x in w.cells.items():
    s = start[n]
    A("| %s | %s | %s | %+.0f%% | %s | %s | %d | %d | %d |"
      % (n, "{:,}".format(int(s)), "{:,}".format(int(x.pop)),
         (x.pop - s) / s * 100, "{:,}".format(int(x.deaths)),
         "{:,}".format(int(x.fled)),
         x.raids_out, x.raided,
         sum(1 for h in x.know.history if h[2] == "弃用")))
A("")
A("全境：起 %s → 终 %s。%d 年累计死 %s 人（含夭折，年死亡约 %.1f%%，"
  % ("{:,}".format(int(sum(start.values()))),
     "{:,}".format(int(sum(x.pop for x in w.cells.values()))),
     YEARS, "{:,}".format(int(sum(x.deaths for x in w.cells.values()))),
     sum(x.deaths for x in w.cells.values()) / YEARS / sum(start.values()) * 100))
A("这就是一个人均寿命三十几岁的世界该有的样子 —— 不是惨，是那时候的常态）。")
A("")
A("## 六、如果你生在枯骨原")
A("")
A("你十六岁那年春天，仓里剩半个月的粮。你爹说，再等等，等丹霞山那边先动手。")
A("他们没等来丹霞山。是邻村先来抢的 —— 三十几个人，扛着锄头，抢走了四百石。")
A("死了二十个。你爹是其中一个。")
A("")
A("第二年你还是去了丹霞山。不是因为恨，是因为你知道，不去就得再死二十个。")
A("")
A("这就是「争斗从何而来」。")

path = os.path.join(HERE, "生态_种子%d%s.md" % (SEED, "_证伪" if FALS else ""))
with open(path, "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("写好：", path)
print("抢粮 %d 次，推翻 %d 次，全境 %s → %s"
      % (w.wars, sum(1 for x in w.cells.values() for h in x.know.history if h[2] == "弃用"),
         "{:,}".format(int(sum(start.values()))),
         "{:,}".format(int(sum(x.pop for x in w.cells.values())))))