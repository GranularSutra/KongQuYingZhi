# -*- coding: utf-8 -*-
"""只用「备选」跑一遍：不调 alive 里那套词表，看它能不能自己过日子。

    py -3.15 run_options.py --ticks 24 --seed 7
    py -3.15 run_options.py --pop 10000      按一万口的镇派行当
    py -3.15 run_options.py --show 褚英      看某个人此刻眼前那几十条

这一步是验证「陈列 → 遍历」通不通，不是替换 alive。
人还是 alive 造的那批人（有心、有欲望缺口），只是"干什么"改由表决定。
"""
import argparse
import collections
import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("core", "geo", "society", "plugins"):
    sys.path.insert(0, os.path.join(HERE, sub))

from sim import load_all
from plugin import Ctx
from matterbook import load_book
from terrain import load_geo
from world import load_world
import options as OPT

spec = importlib.util.spec_from_file_location("alive_plugin", os.path.join(HERE, "plugins", "alive.py"))
alive_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alive_mod)
Alive = alive_mod.Alive


def base_work(e, rest):
    """剩下的天干什么。地里的事不是"选项"，是底 —— 不种就没得吃。"""
    if rest <= 0.5:
        return
    job = e.职 or "闲人"
    mouths = max(1, int(e.家口 or 1))
    labor = 1 if mouths <= 2 else 2
    if job in ("农夫", "佃户"):
        crop = labor * (50.0 / 15.0) * rest
        if job == "佃户":
            crop *= 0.5           # 五成租
        if job == "农夫":
            crop *= 1.0
        e.粮 = round(e.粮 + crop, 2)
    elif job == "樵夫":
        e.柴 = round(e.柴 + 26.0 * rest, 2)
    elif job == "流民":
        return
    else:
        e.钱 = round(e.钱 + 16.0 * rest * 0.85, 2)


def month_of(tick):
    return (tick - 1) // 2 % 12 + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=24)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--show", default="")
    ap.add_argument("--pop", type=int, default=0,
                    help="按这个人口给每个人派行当（0 = 用原来的职）")
    a = ap.parse_args()

    ld = load_all()
    book, _ = load_book(os.path.join(HERE, "defs"))
    geo, _ = load_geo(os.path.join(HERE, "defs"))
    w = load_world(os.path.join(HERE, "defs"))
    ctx = Ctx(ld, w, book, geo)

    pl = Alive()
    pl.seed, pl.ticks = a.seed, a.ticks
    pl.prepare(ctx)                       # 人、心、欲望缺口，都用世界自己那套
    ents = pl.ents
    opt = OPT.Options(ld, geo)

    if a.pop:
        trades = []
        for r in ld.t["行当"].rows:
            thr = float(r.s("要多少户") or 0)
            if thr <= 0 or thr > a.pop / 5.0:
                continue
            trades.append((r.s("行当"), thr))
        wts = [1.0 / t[1] for t in trades]
        rng0 = random.Random(a.seed * 31 + a.pop)
        for e in ents:
            if rng0.random() < 0.55:
                e.职 = "农夫" if rng0.random() < 0.6 else "佃户"
            else:
                e.职 = rng0.choices([t[0] for t in trades], weights=wts)[0]
        print("=== %d 口人：活得过门槛的行当 %d 个（门槛 ≤ %d 户）==="
              % (a.pop, len(trades), a.pop // 5))
        print("  " + "、".join(t[0] for t in trades))
        # 三级：大类再按街坊份数切开（24_细作）
        sub = []
        thr_of = dict(trades)
        for r in ld.t["细作"].rows:
            big = r.s("大类")
            if big not in thr_of:
                continue
            if thr_of[big] * float(r.s("占") or 0.15) <= a.pop / 5.0:
                sub.append(r.s("细作"))
        print("  再往下分名（细作）%d 个，合起来 %d 行" % (len(sub), len(trades) + len(sub)))
        print("  " + "、".join(sub[:40]) + ("……" if len(sub) > 40 else ""))
        print()

    print("=== 每个人的备选条数（第 1 拍，按身份）===")
    by_id = collections.defaultdict(list)
    for e in ents:
        ops, blocked = opt.feasible(e, month_of(1))
        by_id[opt.identity(e)].append(len(ops))
    for k, v in sorted(by_id.items(), key=lambda x: -len(x[1])):
        print("  %-4s %2d 人，眼前 %d~%d 条（中位 %d）"
              % (k, len(v), min(v), max(v), sorted(v)[len(v) // 2]))
    print()

    if a.show:
        for e in ents:
            if e.名 != a.show:
                continue
            ops, blocked = opt.feasible(e, month_of(1))
            gaps = opt.gaps(e, month_of(1))
            print("=== %s：%s，%d 口，钱 %.0f 粮 %.0f 债 %.0f 力 %.2f 技 %.2f 伤 %.2f ==="
                  % (e.名, opt.identity(e), int(e.家口 or 1), e.钱, e.粮, e.债 or 0,
                     e.力 or 0, e.技 or 0, e.伤 or 0))
            print("    缺口：%s" % "、".join("%s %.2f" % (k, v) for k, v in
                                          sorted(gaps.items(), key=lambda x: -x[1])[:5]))
            rows = sorted(ops, key=lambda o: -opt.score(e, o, gaps, month_of(1)))
            for o in rows:
                print("    %-10s %-3s %2d天  %-30s %s"
                      % (o["备选"], o["欲"], int(o["天数"]), o["效果"][:30], o["说明"][:22]))
            print("    拦下的 %d 条，例如：%s" % (
                len(blocked), "；".join("%s（%s）" % (o["备选"], w2) for o, w2 in blocked[:4])))
            print()

    acts = collections.Counter()
    broken = {}
    state = {"seed": a.seed, "done": set()}
    deaths = 0
    for tick in range(1, a.ticks + 1):
        m = month_of(tick)
        for e in ents:
            if not e.活着:
                continue
            need = max(1, int(e.家口 or 1)) * 21.0 / 2.0
            if e.粮 >= need:
                e.粮 = round(e.粮 - need, 2)
                broken.pop(e.id, None)
            else:
                e.粮 = 0.0
                e.伤 = min(1.0, (e.伤 or 0) + 0.05)
                broken[e.id] = broken.get(e.id, 0) + 1
                if broken[e.id] >= 4:
                    e.状态 = "死"
                    deaths += 1
                    continue
            ops, _ = opt.feasible(e, m)
            if not ops:
                acts["没动"] += 1
                continue
            gaps = opt.gaps(e, m)
            o = opt.pick(e, ops, gaps, random, m)
            if o is None:
                continue
            chg, hits, days = opt.apply(e, o, state, tick, m)
            acts[o["备选"]] += 1
            base_work(e, 15.0 - days)

    print("=== 跑完 %d 拍（%d 个月），死 %d ===" % (a.ticks, a.ticks // 2, deaths))
    print("  活着 %d / %d" % (sum(1 for e in ents if e.活着), len(ents)))
    print("  干得最多：%s" % "、".join("%s×%d" % (k, v) for k, v in acts.most_common(26)))
    alive = [e for e in ents if e.活着]
    if alive:
        print("  最有钱：%s（%.0f 元）｜ 最缺粮：%s（%.0f kg）"
              % (max(alive, key=lambda x: x.钱).名, max(x.钱 for x in alive),
                 min(alive, key=lambda x: x.粮).名, min(x.粮 for x in alive)))


if __name__ == "__main__":
    main()