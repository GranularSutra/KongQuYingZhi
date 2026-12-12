# -*- coding: utf-8 -*-
"""V5 主程序：一局一局地跑，个人视角在前台，世界在后台。

    py -3.15 sim.py --seed 7 --years 30              # 看一局（双视角）
    py -3.15 sim.py --seed 7 --years 30 --story out.md
    py -3.15 sim.py --play --seed 7                  # 自己玩（键盘选动作）
    py -3.15 sim.py --bench --seeds 64 --years 40    # 压力测试
    py -3.15 sim.py --idle --seed 7 --years 30       # 挂机对照：只让世界转
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables          # noqa: E402
import render                            # noqa: E402
from world import World, MONTH_NAME   # noqa: E402
from person import Person                # noqa: E402

DEFS = os.path.join(HERE, "defs")
_TABLES = None


def tables():
    global _TABLES
    if _TABLES is None:
        _TABLES = load_tables(DEFS)
        need = ["境界", "灵根", "事件", "区域", "势力"]
        miss = [n for n in need if n not in _TABLES]
        if miss:
            raise SystemExit("配表缺表：%s" % "、".join(miss))
    return _TABLES


def new_game(seed: int):
    t = tables()
    w = World(t, seed)
    p = Person(t, w, seed)
    return w, p


ACTIONS = ["修炼", "突破", "探索", "采药", "交易", "结交", "争斗", "闭关", "迁移", "养伤"]


def run(seed=1, years=30, auto=True, verbose_every=12, story=None,
        idle=False, quiet=False):
    w, p = new_game(seed)
    md = []
    md.append("# 一局：seed %d，%d 年" % (seed, years))
    md.append("")
    md.append("> 同一个回合有两份记录：世界编年史记它自己的事，你的年表记你看得见的事。")
    md.append("> 两份记录对不上，才是对的。")
    md.append("")
    last_report = -99
    cur_year = [None]

    def rec(line):
        if w.year != cur_year[0]:
            cur_year[0] = w.year
            md.append("")
            md.append("### 第%d年（%d岁）" % (w.year, p.age))
        md.append("- %s｜%s" % (MONTH_NAME[w.month - 1], line))

    while not p.dead and w.year <= years:
        if p.pending_choice:
            names = [k for k, _ in p.pending_choice["opts"]]
            pick = 0
            if "抢" in names and p.fame < 0:
                pick = names.index("抢")
            if "走" in names and p.fame > 40:
                pick = names.index("走")
            # 伤得重、或已经很有钱的人，会开始推差事
            if "推" in names and (p.hp_hurt > 35 or p.stones > 600):
                pick = names.index("推")
            # 欠人情的人会去顶
            if "顶" in names and p.fame < 0:
                pick = names.index("顶")
            for line in p.resolve_choice(pick):
                rec(line)
            continue

        if idle:
            w.advance_month()
            continue

        view = render.month_block(p)      # 里面就调了 sense()：先看，再动
        if verbose_every and (w.month_no - last_report) >= verbose_every:
            last_report = w.month_no
            if not quiet:
                print()
                print(view)
        before = w.month_no
        out = p.auto_step() if auto else []
        if w.month_no == before:          # 卡住不动就推一月，绝不空转
            w.advance_month()
            p._tick_month()
        for line in (out or []):
            rec(line)

    while not p.dead and w.year <= years:
        w.advance_month()

    header = render.world_report(w)
    rec = render.reconcile(p)
    if not quiet:
        print()
        print(header)
        print()
        print(rec)
        print()
        print("【你的结局】" + p.card())

    if story:
        head = md[:]
        # 你的年表在前，世界的编年史在后：先看你的日子，再看它根本不看你
        body = [l for l in head if l.startswith("###") or l.startswith("- ")]
        head = [l for l in head if not (l.startswith("###") or l.startswith("- "))]
        md = head + ["", "## 你这一生（你能看见的那部分）"] + body
        md.append("")
        md.append("## 世界编年史（它不关心你）")
        for line in w.chronicle:
            md.append("- " + line)
        md.append("")
        md.append("## 对账")
        for line in rec.split("\n"):
            md.append(line.replace("  ", ""))
        md.append("")
        md.append("## 最后的状态")
        md.append("")
        md.append("```")
        md.append(p.card())
        md.append("```")
        with open(story, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(md) + "\n")
        if not quiet:
            print("\n（成文：%s）" % story)

    return w, p


def play(seed=1):
    w, p = new_game(seed)
    print("你是 %s，%s，%s。开局在%s。"
          % (p.name, p.root.name, p.realm.name, p.region.name))
    while not p.dead:
        if p.pending_choice:
            opts = p.pending_choice["opts"]
            print("\n" + "  ".join("%d)%s" % (i + 1, k) for i, (k, _) in enumerate(opts)))
            try:
                k = int(input("> ")) - 1
            except (ValueError, EOFError):
                k = 0
            for line in p.resolve_choice(max(0, min(k, len(opts) - 1))):
                print("  " + line)
            continue
        print()
        print(render.month_block(p))
        print("  " + "  ".join("%d.%s" % (i + 1, a) for i, a in enumerate(ACTIONS)))
        try:
            raw = input("> ").strip()
        except EOFError:
            break
        if not raw:
            raw = "1"
        try:
            act = ACTIONS[int(raw) - 1]
        except (ValueError, IndexError):
            act = raw
        for line in p.act(act):
            print("  " + line)
    print(render.reconcile(p))


# ---------------- 压力测试 ----------------
def _one(args):
    seed, years = args
    t0 = time.time()
    w, p = new_game(seed)
    steps = 0
    while not p.dead and w.year <= years:
        if p.pending_choice:
            p.resolve_choice(0)
            continue
        m0 = w.month_no
        p.auto_step()
        steps += 1
        if w.month_no == m0:
            w.advance_month()
            p._tick_month()
    if not p.dead:
        while w.year <= years:
            w.advance_month()
    return {"seed": seed, "ms": (time.time() - t0) * 1000.0, "steps": steps,
            "snap": w.snapshot(), "person": {"age": p.age, "tier": p.tier,
                                             "fame": p.fame, "dead": p.dead,
                                             "reason": p.death_reason,
                                             "impacts": p.impacts}}


def bench(seeds=64, years=40, workers=0):
    import multiprocessing as mp
    jobs = [(s, years) for s in range(1, seeds + 1)]
    t0 = time.time()
    if workers <= 0:
        res = [_one(j) for j in jobs]
    else:
        with mp.Pool(workers) as pool:
            res = pool.map(_one, jobs, chunksize=2)
    dt = time.time() - t0
    n = len(res)
    print("跑完 %d 局 × %d 年：%.2f 秒" % (n, years, dt))
    print("单局平均 %.1f ms ｜ 吞吐 %.0f 局/秒（%.0f 年/秒）"
          % (dt * 1000 / n, n / dt, n * years / dt))
    alive = sum(1 for r in res if not r["person"]["dead"])
    tiers = {}
    for r in res:
        tiers[r["person"]["tier"]] = tiers.get(r["person"]["tier"], 0) + 1
    print("活到 %d 年：%d/%d ｜ 结局分布：%s" % (years, alive, n,
          "，".join("阶%s %d人" % (k, v) for k, v in sorted(tiers.items()))))
    pops = [r["snap"]["pop"] for r in res]
    print("天下人口：最少 %s ｜ 最多 %s ｜ 均值 %s"
          % ("{:,}".format(min(pops)), "{:,}".format(max(pops)),
             "{:,}".format(int(sum(pops) / n))))
    return res


def main():
    ap = argparse.ArgumentParser(description="V5 · 半写实修仙模拟器（个人视角）")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--years", type=int, default=30)
    ap.add_argument("--story", default="")
    ap.add_argument("--play", action="store_true")
    ap.add_argument("--idle", action="store_true", help="挂机：只让世界转")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--every", type=int, default=12, help="每多少个月打一次双视角")
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--seeds", type=int, default=64)
    ap.add_argument("--workers", type=int, default=0)
    a = ap.parse_args()

    if a.bench:
        bench(a.seeds, a.years, a.workers)
    elif a.play:
        play(a.seed)
    else:
        run(a.seed, a.years, auto=True, verbose_every=a.every,
            story=a.story or "", idle=a.idle, quiet=a.quiet)


if __name__ == "__main__":
    main()