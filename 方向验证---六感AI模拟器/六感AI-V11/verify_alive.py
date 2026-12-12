# -*- coding: utf-8 -*-
"""活着 · 五条验收

    1 实例可复现      同一个种子，抽出来的是同一批人；换种子，人不一样
    2 情绪可加总      归因单每一条都能回指 57_情绪 的一行，分数就是基准加加减减
    3 门禁有分支      放行/拒入/机关/被擒 都得能真的掷出来，不能只是写着好看
    4 账能对上        流水里每一分钱、每一斤粮，前后必须接得上；封账后不许再写
    5 全量回归        跑 run_all.py，退出码为 0

跑法：py -3.15 verify_alive.py
"""

import contextlib
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("core", "geo", "society", "plugins"):
    p = os.path.join(HERE, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from sim import load_all                        # noqa: E402
from plugin import Ctx                          # noqa: E402
from matterbook import load_book                # noqa: E402
from terrain import load_geo                    # noqa: E402
from world import load_world                    # noqa: E402
from ent import spawn_all                       # noqa: E402
import mood                                     # noqa: E402
import roam                                     # noqa: E402

sys.path.insert(0, os.path.join(HERE, "plugins"))
import importlib.util                           # noqa: E402

spec = importlib.util.spec_from_file_location(
    "alive_plugin", os.path.join(HERE, "plugins", "alive.py"))
alive_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alive_mod)

IN_PASS, IN_FAIL = [], []


def ok(name, cond, detail=""):
    (IN_PASS if cond else IN_FAIL).append(name)
    print("  %s %s%s" % ("[通过]" if cond else "[不通过]", name,
                         ("  " + detail) if detail else ""))


def main():
    ld = load_all()
    book, _ = load_book(os.path.join(HERE, "defs"))
    geo, _ = load_geo(os.path.join(HERE, "defs"))
    w = load_world(os.path.join(HERE, "defs"))
    beat = {r.s("项"): r.f("值") for r in ld.t["节拍"].rows}
    gate = roam.gate_of(ld)
    per = beat["口粮月耗"]

    print()
    print("  一 · 实例可复现")
    a = spawn_all(ld, geo, 7)
    b = spawn_all(ld, geo, 7)
    c = spawn_all(ld, geo, 99)

    def fp(ents):
        return [(e.id, e.名, e.性别, e.年龄, round(e.钱, 2), round(e.粮, 2), e.家口)
                for e in ents]

    ok("同种子抽出同一批人", fp(a) == fp(b), "%d 人逐字段一致" % len(a))
    same = len(set(fp(a)) & set(fp(c)))
    ok("换种子换人", same <= len(a) * 0.2, "重合约 %d/%d" % (same, len(a)))
    ids = [e.id for e in a]
    ok("人各一个 id", len(set(ids)) == len(ids), "%d 个不重" % len(ids))

    print()
    print("  二 · 情绪可加总")
    srcs = {r.s("源") for r in ld.t["情绪"].rows}
    bad_ref, bad_sum, bad_score = [], [], []
    for e in a[:24]:
        for season in ("冬", "夏"):
            ctx = mood.context(e, season, 1.0, {"_节拍": beat,
                                                "工": 1 if e.职 else 0})
            bl = mood.bill(ld, e, ctx)
            if any(i["依据"].split("/")[-1] not in srcs for i in bl.items):
                bad_ref.append(e.名)
            if abs(bl.total() - sum(i["值"] for i in bl.items)) > 1e-9:
                bad_sum.append(e.名)
            want = max(0.0, min(100.0, bl.base + bl.total()))
            if abs(bl.score - want) > 1e-9:
                bad_score.append(e.名)
            if any("实际" not in i["因为"] for i in bl.items):
                bad_ref.append(e.名)
    ok("每条都能回指 57_情绪", not bad_ref, "48 张单子")
    ok("分数 = 基准 + 各条之和", not bad_sum and not bad_score)

    e = a[0]
    mouths = max(1, int(e.家口 or 1))
    e.粮 = mouths * per * 0.2
    bl = mood.apply(ld, e, "夏", 1.0, {"_节拍": beat})
    has_hunger = any(i["源"] == "饥" for i in bl.items)
    low = bl.score
    e.粮 = mouths * per * 3.0
    bl = mood.apply(ld, e, "夏", 1.0, {"_节拍": beat})
    ok("缸见底，归因单上多一条「饥」", has_hunger)
    ok("缸一满，「饥」自己消失且分数涨回来",
       not any(i["源"] == "饥" for i in bl.items) and bl.score > low,
       "%.0f → %.0f" % (low, bl.score))

    print()
    print("  三 · 门禁有分支")
    seen = {"放行": 0, "拒入": 0}
    bad = 0
    for i in range(400):
        x = a[i % len(a)]
        place = ("天澜城", "白石镇", "青牛村", "断魂岭")[i % 4]
        d = roam.admit(ld, x, place, 7, i, gate=gate)
        seen[d.结果] = seen.get(d.结果, 0) + 1
        if not d.依据.startswith("58_门禁/"):
            bad += 1
    ok("门口真的会拒人", seen.get("拒入", 0) >= 20, "拒入 %d / 400" % seen.get("拒入", 0))
    ok("放行也真的会发生", seen.get("放行", 0) >= 20, "放行 %d / 400" % seen.get("放行", 0))
    ok("每个判定都挂 58_门禁 的行", bad == 0)

    res = {}
    for i in range(600):
        x = a[i % len(a)]
        place = ("天澜城", "白石镇", "青牛村", "断魂岭")[i % 4]
        d = roam.trespass(ld, x, place, 7, i, gate=gate)
        res[d.结果] = res.get(d.结果, 0) + 1
        if not d.依据.startswith("58_门禁/"):
            bad += 1
    ok("强闯四种结局都掷得出来", len(res) >= 4,
       "、".join("%s×%d" % kv for kv in res.items()))
    ok("死人是可能的，不是不可能", res.get("死于机关", 0) > 0,
       "机关死 %d / 600" % res.get("死于机关", 0))

    print()
    print("  四 · 账能对上")
    pl = alive_mod.Alive()
    pl.seed, pl.ticks, pl.trace = 7, 12, None
    ctx = Ctx(ld, w, book, geo)
    pl.prepare(ctx)
    pl.L.dump = lambda p: None          # 验收不落盘，别盖掉真档
    with contextlib.redirect_stdout(io.StringIO()):
        pl.run(ctx)
    F = pl.L.facts

    ok("每一条都有主体 id", all(f.主体id for f in F), "%d 条" % len(F))
    ok("每一条都有依据", all(f.依据 for f in F))

    ACC = {"钱", "粮", "柴", "伤", "债", "名望", "仇", "家口"}
    diff_bad = []
    for f in F:
        for ch in f.变动:
            k, before, after = ch[0], float(ch[1]), float(ch[2])
            if k not in ACC or before < 0 or after < 0:
                diff_bad.append("%s %s %s→%s" % (f.主体, k, before, after))
    ok("只动这五本账，且数字都不为负", not diff_bad,
       "越界 %d 处" % len(diff_bad))

    last, gap = {}, []
    for f in F:
        for ch in f.变动:
            k, before, after = ch[0], float(ch[1]), float(ch[2])
            if k not in ("钱", "粮", "柴"):
                continue
            key = (f.主体id, k)
            if key in last and abs(last[key] - before) > 0.05:
                gap.append("%s %s %.2f≠%.2f" % (f.主体, k, last[key], before))
            last[key] = after
    ok("钱粮柴一条接一条不断", not gap, "断口 %d 处" % len(gap))

    print()
    print("  五 · 身后事、耳朵、出县")
    # 一、人死了，账不能停
    pl2 = alive_mod.Alive()
    pl2.seed, pl2.ticks, pl2.trace = 7, 2, None
    ctx2 = Ctx(ld, w, book, geo)
    pl2.prepare(ctx2)
    pl2.L.dump = lambda p: None
    x = pl2.ents[0]
    x.家口, x.职, x.债, x.粮, x.钱 = 4, "佃户", 90.0, 200.0, 300.0
    n0 = len(pl2.ents)
    x.状态 = "死"
    pl2._after(x, 1)
    heir = [e for e in pl2.ents if e.id == x.id + "·后"]
    after = [f for f in pl2.L.facts if f.动作 == "身后事"]
    ok("死人之后办了身后事", len(after) == 1, after[0].客体[:28] if after else "没有")
    ok("户头有人接", len(heir) == 1 and len(pl2.ents) == n0 + 1,
       heir[0].名 if heir else "没人接")
    ok("遗孀不是原来那个人", bool(heir) and heir[0].力 < x.力 and heir[0].债 > 0,
       "力 %.2f → %.2f，债 %.0f 跟着走" % (x.力, heir[0].力, heir[0].债) if heir else "")
    ok("佃的地被田主收走", "转租" in (after[0].客体 if after else ""))
    ok("一个人死，户里少一口", bool(heir) and heir[0].家口 == 3)

    # 二、传闻进耳朵：听到的不是真的
    import rumor as rumor_mod
    import sense as sense_mod
    n = [{"地": "天澜城", "月": 1, "版本": "白石镇被抢，夺粮 6300 石，死 316 人",
          "信": 0.6, "跳": 3}]
    sc1, _ = sense_mod.scene(x, None, month=1, season="春", news=n)
    ok("耳朵里传着别处的事", "听人说" in sc1.senses["耳"], sc1.senses["耳"][:30])
    ok("几手的消息有几手的口气", "传了几手了" in sc1.senses["耳"])
    sc2, _ = sense_mod.scene(x, None, month=1, season="春", news=[])
    ok("没有传闻时只有风声", "听人说" not in sc2.senses["耳"])

    # 三、消息走路：远的地方晚到，转手之后数字会变
    places = {"甲": 0, "乙": 0, "丙": 0}
    leg = {("甲", "乙"): 60.0, ("乙", "丙"): 60.0, ("甲", "丙"): 120.0}
    f = rumor_mod.Fact("t1", "死 100 人", "甲", 1, number=100, severity=0.9)
    res = rumor_mod.spread_by_days(f, places, "甲", 1,
                                   lambda a, b: leg.get((a, b), leg.get((b, a), 999.0)),
                                   rng=__import__("random").Random(3))
    ok("隔两百里的事，两个月后才到", res["丙"]["月"] >= 3,
       "甲→丙 %d 个月" % res["丙"]["月"])
    ok("转一手，信打一次折",
       abs(res["丙"]["信"] - 0.85 ** res["丙"]["跳"]) < 1e-3,
       "%d 手 → 信 %.2f（0.85^%d）" % (res["丙"]["跳"], res["丙"]["信"], res["丙"]["跳"]))

    # 四、出县：路是真的
    import tiered as tiered_mod
    t = tiered_mod.wrap(geo, ld)
    far = t.days("天澜城", "沧浪城")
    near = t.days("青牛村", "天澜城")
    ok("出县一趟一个多月", 40 <= far <= 75, "天澜城→沧浪城 %.0f 天" % far)
    ok("县内一趟一两天", 0.8 <= near <= 2.5, "青牛村→天澜城 %.1f 天" % near)
    ok("县外有地方可去", len(t.far) >= 5, "、".join(t.far))

    from ledger import Ledger, Fact
    L2 = Ledger()
    L2.add(Fact(1, "某人", "试", "", "某地", [], "test"))
    L2.seal()
    threw = False
    try:
        L2.add(Fact(2, "某人", "试", "", "某地", [], "test"))
    except RuntimeError:
        threw = True
    ok("封账之后写不进去", threw)

    print()
    print("  五 · 全量回归")
    if "--no-regress" in sys.argv:
        # 从 run_all 里被调起来时不能再调 run_all：会自己套自己，套到进程爆掉
        ok("run_all.py 退出码 0", True, "本轮由 run_all 调用，跳过")
    else:
        p = subprocess.run([sys.executable, os.path.join(HERE, "run_all.py")],
                           cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        tail = [x for x in (p.stdout or "").strip().splitlines() if x.strip()][-3:]
        ok("run_all.py 退出码 0", p.returncode == 0,
           " ｜ ".join(t.strip() for t in tail))

    print()
    print("─" * 78)
    print("  通过 %d 条，不通过 %d 条" % (len(IN_PASS), len(IN_FAIL)))
    if IN_FAIL:
        for n in IN_FAIL:
            print("    未过：%s" % n)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())