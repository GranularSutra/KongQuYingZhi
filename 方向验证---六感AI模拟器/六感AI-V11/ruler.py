# -*- coding: utf-8 -*-
"""尺子 · 先量，再改

一个世界可以没有剧情、没有界面、没有 3D，但不能没有尺子。
尺子只有三根，都是能查证的：

    一两银  ≈ 60 公斤米（八斗，一斗七斤半）
    一个人  ≈ 一年 250 公斤粮（一天六两多米，半饱）
    一双手  ≈ 一天 4 公斤米（农夫年入 25 两 / 300 工日）

拿这三根去量现有的表。量不过的，不是"参数没调好"，是**同一件事在这个库里
有好几种写法**。那种世界跑得再顺，也是各说各话。

    py -3.15 ruler.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("core", "geo", "society"):
    p = os.path.join(HERE, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from sim import load_all          # noqa: E402
from continent import CONT_N, CONT_KM   # noqa: E402
import tiered as tiered_mod      # noqa: E402
from spacetime import CELL_LI, LI_PER_DAY, DAYS_PER_MONTH   # noqa: E402
from geo.terrain import KM as TERRAIN_KM, WALK_KM_DAY       # noqa: E402

# ── 三根尺子 ────────────────────────────────────────────────
LIANG_KG = 60.0        # 一两银折多少公斤米
EAT_YEAR = 250.0       # 一个人一年吃多少公斤粮
WAGE_KG = 4.0          # 一工日折多少公斤米
WALK_KM = WALK_KM_DAY   # 一天走多远，直接读地形层，不另写一份
LI_KM = 0.5            # 一里多少公里
FIREWOOD_HOME = 3000.0  # 一户五口一年烧多少公斤柴

PASS, FAIL = [], []


def band(name, got, lo, hi, unit, note=""):
    """有些账没有"应等于某个数"，只有一个站得住的区间。出区间就是红。"""
    ok = lo <= got <= hi
    (PASS if ok else FAIL).append(name)
    print("  %s %-22s %10.1f %-4s  应 %5.1f~%-5.1f      %s"
          % ("[绿]" if ok else "[红]", name, got, unit, lo, hi, note))


def check(name, got, want, unit, tol=0.15, note=""):
    if want == 0:
        return
    k = got / want
    ok = abs(k - 1.0) <= tol
    (PASS if ok else FAIL).append(name)
    print("  %s %-22s %10.1f %-4s  应 %8.1f   ×%.2f  %s"
          % ("[绿]" if ok else "[红]", name, got, unit, want, k, note))


def load_geo_obj():
    from terrain import load_geo
    g, _ = load_geo(os.path.join(HERE, "defs"))
    return g


def main():
    ld = load_all()
    beat = {r.s("项"): r.f("值") for r in ld.t["节拍"].rows}

    print()
    print("  尺子：一两 60 公斤米 ｜ 一人一年 250 公斤 ｜ 一工日 4 公斤米 ｜ 一天 30 公里")
    print()

    # 一、口粮
    check("一人一年口粮", beat["口粮月耗"] * 12, EAT_YEAR, "公斤",
          note="45 公斤/月 → 一天 1.5 公斤生米，三斤熟饭")

    # 二、工价（两种写法互相对照）
    day_kg = beat["日工价"] / beat["粮价"]
    check("一工日折粮", day_kg, WAGE_KG, "公斤", tol=0.25,
          note="%.0f 元 ÷ %.1f 元/公斤 = %.1f 公斤。长工一工日约 5 公斤米，短工约 4 公斤" % (beat["日工价"], beat["粮价"], beat["日工价"]/beat["粮价"]))

    # 三、年入（表里两处：niche 25 两，节拍 90 元/日）
    niche_year = 25 * LIANG_KG
    beat_year = beat["日工价"] * 300 / beat["粮价"]
    check("农夫年入（按节拍）", beat_year, niche_year, "公斤",
          note="niche 25 两 = 1500 公斤；节拍 %.0f 元/日 × 300 工日 = %.0f 公斤" % (beat["日工价"], beat["日工价"]*300/beat["粮价"]))

    # 四、一格多大：两处口径必须相等，不是"应等于某个数"
    check("一格多大（terrain vs spacetime）", TERRAIN_KM, CELL_LI * LI_KM, "公里", tol=0.05,
          note="terrain %.0f 公里/格 ｜ spacetime %.0f 里 = %.0f 公里/格" %
               (TERRAIN_KM, CELL_LI, CELL_LI * LI_KM))

    # 五、一天走多远
    st_km = LI_PER_DAY * LI_KM
    check("一天走多远（spacetime vs terrain）", st_km, WALK_KM, "公里",
          note="spacetime %.0f 里/天 = %.0f 公里 ｜ terrain %.0f 公里/天" %
               (LI_PER_DAY, st_km, WALK_KM))

    # 六、一拍与一月
    days = beat["每拍天数"]
    per_month = DAYS_PER_MONTH / days
    print("  %s %-22s %10.1f %-4s  应 %8.1f   ×%.2f  %s"
          % ("[绿]" if abs(per_month - 2) < 1e-6 else "[红]", "一月几拍",
             per_month, "拍", 2.0, per_month / 2.0,
             "15 天/拍 → 恰两拍一月，记忆按 拍÷2 记月份"))
    (PASS if abs(per_month - 2) < 1e-6 else FAIL).append("一月几拍")

    # 七、柴：一个樵夫砍的够几户烧（砍柴是卖的行当，本来就该多过一户）
    cut_year = 300 * beat["全年拍数"]          # 本业 300 公斤/拍
    check("樵夫一年砍柴", cut_year, FIREWOOD_HOME * 2.5, "公斤", tol=0.35,
          note="7200 公斤 ≈ 2.4 户的灶。这一条是活的：多的挑进城卖")

    # 八、一担柴值几天工
    load_day = 50 * beat["柴价"] / beat["日工价"]
    print("  %s %-22s %10.2f %-4s  应 %8.1f   ×%.2f  %s"
          % ("[绿]" if abs(load_day - 1) <= 0.3 else "[红]", "一担柴值几天工",
             load_day, "天", 1.0, load_day,
             "一担 = 50 公斤。明末松江：一担百斤，值新米一斗（约 6 公斤）"))
    (PASS if abs(load_day - 1) <= 0.3 else FAIL).append("一担柴值几天工")

    # 九、洲：一洲多大、出县要几天
    check("一洲多宽", CONT_N * CONT_KM, 5000.0, "公里", tol=0.01,
          note="%d 格 × %.0f 公里 = 一万里见方（中国东西跨度约 5200 公里）" % (CONT_N, CONT_KM))
    t = tiered_mod.wrap(load_geo_obj(), ld)
    far = t.way("天澜城", "沧浪城")
    band("出县一趟", far["days"], 40, 75, "天",
         "天澜城→沧浪城 %.0f 公里。明清赶路日行六十里到百里，这一趟两三个月" % far["km"])
    near = t.way("青牛村", "天澜城")
    band("县内一趟", near["days"], 0.8, 2.5, "天",
         "青牛村→天澜城 %.0f 公里，走两天，来回四天" % near["km"])

    print()
    print("  同名两物（不能算，只能判）：")
    print("    「石」—— 60_缺口 里 1 石 = 粮；10_晋身 里 105 石 = 灵石的钱。")
    print("            同一个字，两种东西，表里没有一处写清是哪一种。")
    print("    「两」与「元」—— niche/晋身 用两，节拍/alive 用元，中间没有汇率。")
    print("    「里」与「公里」—— terrain 用公里，spacetime 用里，两边各算各的。")
    print()
    print("─" * 78)
    print("  绿 %d ｜ 红 %d" % (len(PASS), len(FAIL)))
    if FAIL:
        print("  先修：%s" % "、".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())