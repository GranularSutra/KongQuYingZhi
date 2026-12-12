# -*- coding: utf-8 -*-
"""把推理链跑成一份账本。

不是写故事。是让三个人在三个时点各跑一遍链，然后把链和话原样印出来。
每一句话后面都能查到它是从哪个数长出来的。

用法：py -3.15 story\demo_chain.py
输出：story\推理链账本.md
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "core"))

from core.desire import Scene          # noqa: E402
from mind.decide import Chain          # noqa: E402
from mind.persona import Mind          # noqa: E402
from social.rumor import Fact, spread  # noqa: E402
import voice.say as say                # noqa: E402

PLACES = {"青牛村": (2, 2), "落雁坡": (5, 1), "黑水泽": (1, 5), "白石镇": (6, 4),
          "云梦泽": (3, 7), "断魂岭": (7, 7), "丹霞山": (8, 5), "枯骨原": (4, 9),
          "天澜城": (9, 2)}


def make_chen(tone="闷"):
    m = Mind("陈九", "枯骨原",
             traits={"复仇": 1.5, "食欲": 1.0, "求生": 1.2, "护人": 1.1},
             ability={"力": 0.44, "财": 0.16, "名": 0.12, "情": 0.30, "智": 0.35},
             base_gaps={"饱腹": 0.34, "复仇": 0.0, "安全": 0.30, "亲缘": 0.5},
             half=26, tone=tone)
    m.memory.put("白石镇来抢，我哥死在那天", 0.55, -0.95, 0.92, month=1)
    m.memory.put("那年冬天吃了三个月的树皮", 0.30, -0.70, 0.55, month=14)
    m.hear("f1", "白石镇抢了枯骨原，夺粮六千多石，死 316 人", 1.0, 1, "亲眼", 316)
    return m


def make_li(tone="怯"):
    """李二：同一村，但那年他在外乡做工，没亲眼见。
    他对这件事的认知，全部来自传闻。"""
    m = Mind("李二", "枯骨原",
             traits={"复仇": 0.7, "食欲": 1.2, "求生": 1.3},
             ability={"力": 0.22, "财": 0.10, "名": 0.08, "情": 0.25, "智": 0.30},
             base_gaps={"饱腹": 0.34, "复仇": 0.0, "安全": 0.42},
             half=8, tone=tone)
    m.memory.put("回村时看见烧了的屋子", 0.50, -0.60, 0.45, month=9)
    m.hear("f1", "听货郎说，西边死了好几百人", 0.55, 16, "听货郎说", 500)
    return m


def scene_of(months_of_grain, extra=None):
    s = {"眼": "仓底只剩一层谷" if months_of_grain < 2 else "仓里还有些",
         "身": "饿" if months_of_grain < 2 else "还行"}
    if extra:
        s.update(extra)
    return Scene("枯骨原", s,
                 {"饱腹": 0.62 if months_of_grain < 2 else 0.45,
                  "复仇": 0.85, "安全": 0.45, "亲缘": 0.4},
                 env_label={"逃离": 0.72})


def render():
    L = []
    A = L.append
    A("# 推理链账本")
    A("")
    A("> 一个人为什么在这个月做了这件事。八步，一步都不能少。")
    A("> 所有数字由 `mind/decide.py` 实际运行产生。")
    A("")

    # ---------- 一、同一个月，两个人的链 ----------
    A("## 一、同一个村，同一个月，两个人")
    A("")
    chen = make_chen("闷")
    li = make_li("怯")
    sc = scene_of(1.2)
    c1 = Chain(chen, sc, month=25).run()
    c2 = Chain(li, sc, month=25).run()

    A("第 25 月，枯骨原，仓里只剩一个多月的粮。")
    A("")
    A("```")
    A(c1.text())
    A("```")
    A("")
    A("```")
    A(c2.text())
    A("```")
    A("")
    A("两条链的差别不在能力上（0.44 对 0.22），在**第③步**：")
    A("陈九的记忆里有\"我哥死在那天\"，亮度还够；李二只有\"烧了的屋子\"，而且他半衰期短。")
    A("所以同样缺粮，陈九的复仇缺口被抬起来了，李二没有 —— **他没资格恨**。")
    A("")

    # ---------- 二、记忆的十年 ----------
    A("## 二、十一年，一条记忆怎么活下来")
    A("")
    A("陈九那条\"我哥死在那天\"，半衰期 26 个月。")
    A("")
    A("| 第几月 | 亮度 | 复仇缺口 | 头号欲望 |")
    A("|---|---|---|---|")
    for t in (1, 12, 24, 36, 60, 96, 132):
        b = chen.memory.items[0].bright(t, chen.memory.half)
        g = chen.gaps_at(t)["复仇"]
        p = Chain(chen, sc, month=t).run()
        A("| %d | %.2f | %.2f | %s |" % (t, b, g, p.top["欲望"] if p.top else "—"))
    A("")
    A("第 132 月，按衰减它已经进了灰区。但只要有人当着他说一句：")
    A("")
    bright_before = chen.memory.items[0].bright(132, chen.memory.half)
    gap_before = chen.gaps_at(132)["复仇"]
    chen.memory.light("我哥死在那天", 132)
    bright_after = chen.memory.items[0].bright(132, chen.memory.half)
    gap_after = chen.gaps_at(132)["复仇"]
    A("- 提之前：亮度 %.2f，复仇缺口 %.2f" % (bright_before, gap_before))
    A("- 提之后：亮度 %.2f，复仇缺口 **%.2f**" % (bright_after, gap_after))
    A("")
    A("**这就是\"为什么是今天\"。** 不是今天出的事，是今天有人提了一句。")
    A(" 情绪回来了，细节没回来 —— 他记得自己为什么恨，说不清那天是几月。")
    A("")

    # ---------- 三、认知隔断 ----------
    A("## 三、认知隔断：同一件事，两个版本")
    A("")
    A("问同一句话：\"白石镇那回，到底死了多少人？\"")
    A("")
    A("| 人 | 他听到的 | 来源 | 他有多信 |")
    A("|---|---|---|---|")
    for m in (chen, li):
        b = m.knows("f1")
        A("| %s | %s | %s | %.2f |" % (m.name, b.text, b.source, b.cred))
    A("")
    A("陈九说的是 **316**，李二说的是 **好几百**。两人都没撒谎 ——")
    A("陈九亲眼在，李二不在，他只能从货郎那儿听。**认知不同不是记性差，是位置差。**")
    A("")
    A("再问一件陈九不知道的事：")
    A("")
    A("> 问：\"你知道白石镇今年谁当家吗？\"")
    A("> 陈九：%s" % say.about(chen, "f9"))
    A("> 李二：%s" % say.about(li, "f9"))
    A("")
    A("两个人的回答都是\"不知道\"，但腔调不同 —— 这是同一份无知，两种活法。")
    A("")

    # ---------- 四、传播 ----------
    f = Fact("f1", "白石镇来抢，夺粮 6300 石，死 316 人",
             "枯骨原", month=1, number=316, severity=0.9)
    r = spread(f, PLACES, "枯骨原", 1, rng=random.Random(7), exclude=("白石镇",))
    A("## 四、消息怎么走：八个月，%d 变成 %d"
      % (f.number, r["天澜城"]["数字"]))
    A("")
    A("| 地方 | 听到的月份 | 几手 | 信多少 | 他听到的版本 |")
    A("|---|---|---|---|---|")
    for name, v in sorted(r.items(), key=lambda kv: kv[1]["月"]):
        A("| %s | 第 %d 月 | %d | %.2f | %s |" % (name, v["月"], v["跳"], v["信"], v["版本"]))
    A("")
    A("**凶手（白石镇）不在表里。** 他自己干的事，不用听别人说。")
    A("")
    tl = r["天澜城"]
    A("到天澜城，死者从 316 变成 %d，可信度只剩 %.2f。"
      % (tl["数字"], tl["信"]))
    A("如果天澜城要据此决定\"要不要出兵管一管\"，它依据的那 %d 人，从来不存在。"
      % tl["数字"])
    A("")

    # ---------- 五、表达 ----------
    A("## 五、同一条链，四种人的嘴")
    A("")
    A("把陈九第 25 月的链，交给四个人格说出来：")
    A("")
    for tone in ("闷", "怯", "躁", "文"):
        m = make_chen(tone)
        c = Chain(m, sc, month=25).run()
        A("- **%s**：%s" % (tone, say.intent(c, tone)))
    A("")
    A("问\"为什么\"，给的是分段：")
    A("")
    body = say.why(c1, "闷")
    for line in body.split("\n"):
        A("> " + line)
    A("")
    tail = body.split("\n\n")[-1] if "\n\n" in body else ""
    if tail:
        A("最后那句「%s」不是我写的 —— 是从强度 %.3f 和想要 %.2f 里判出来的。"
          % (tail.strip(), c1.strength, c1.top["想要"]))
    else:
        A("这一条**没有**\"可我还是去了\"那种话 —— 因为他做得到，不需要解释。"
          " 强度 %.3f 已经过了 %.2f 的线。" % (c1.strength, 0.10))
    A("")

    # ---------- 六、还没做的 ----------
    A("## 六、这版还没有的")
    A("")
    A("1. **没有物理/地理/无头渲染。** 你说允许用无头渲染器当后台，这版没用上 ——"
      " 现在地表只有九个点，千米网格、水文、气候都还是空的。推理链不需要它们也成立，"
      " 但\"他为什么要去那座山\"目前答不出来。")
    A("2. **过程隔离只做了认知这一层。** `Mind` 之间不共享 beliefs，但记忆图还是同一个进程里的对象。"
      " 真要硬隔断，得每个 NPC 一个独立 store。")
    A("3. **表达引擎只有五种意图**（打算/为何/知不知道/不知道/一句复述）。"
      " 威胁、讨价、说谎、求饶还没有 —— 说谎其实是这套东西最好玩的地方（他信的和真相不同）。")
    A("4. **没有\"他被骗了\"。** 传播会失真，但失真对 NPC 来说就是真相。"
      " 现在还没有一个 NPC 能故意往传播链里塞假话。")
    A("")
    A("---")
    A("")
    A("四维决定**会发生什么**，这条链决定**他凭什么这么想、凭什么这么说**。")
    A(" 两样都齐了，一个 NPC 才不会被玩家一句话问穿。")
    A("")

    return "\n".join(L)


def main():
    print("跑链……")
    text = render()
    out = os.path.join(HERE, "推理链账本.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print("已写出", out, len(text), "字")


if __name__ == "__main__":
    main()