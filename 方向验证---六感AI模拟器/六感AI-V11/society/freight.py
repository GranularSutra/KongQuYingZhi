# -*- coding: utf-8 -*-
"""V11 · 货运与能源：一条路，三种货，三种世界。

用户的主张是：经济货运就是整个模式，其他都是配表；
即使是仙朝，也无非是能源突破，加速物质流通。

这一版不辩，只算。算完自然知道对不对。

  A 基线      牛车，日行三十公里，一车五百斤
  B 仙舟      速度十倍（虚构的"仙朝"运力），车马规格不变
  C 石炭      不提速，换燃料：一斤石炭顶三斤柴

关键不在运费，在**柴到底是不是商品**。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "geo"))
sys.path.insert(0, os.path.join(ROOT, "society"))

from matterbook import load_book     # noqa: E402
from terrain import load_geo         # noqa: E402
from woodchain import Wood, BURN_PER_HEAD   # noqa: E402

# ---------------- 运输参数（全部是假设，写在这里供你反驳）----------------
CART_UNITS = 5.0       # 一车拉五百斤 = 5 单位
CART_DAY_COST = 0.6    # 一车一天的人吃牛嚼，六钱银
LOAD_DAYS = 0.5        # 装卸、喂料、过卡，算半天
YEAR = 365

# ---------------- 人力参数 ----------------
CUT_UNITS_DAY = 2.0    # 一个壮劳力一天砍两单位柴（含往返）
WORK_DAYS = 300        # 一个劳力一年干三百个工日

# 石炭热值：一斤顶三斤柴。这是"能源突破"的全部内容。
COAL_HEAT = 3.0

# 一个五口之家的年入，两。明代中等农户约 20~30 两，取 25。
FARM_INCOME = 25.0


def cart_round_trip(geo, a, b, speed=1.0):
    one = geo.days(a, b) / speed
    return 2 * one + LOAD_DAYS, one


def cost_per_unit(geo, a, b, speed=1.0):
    rt, _ = cart_round_trip(geo, a, b, speed)
    return rt * CART_DAY_COST / CART_UNITS, rt


def carts_needed(vol, rt):
    per = CART_UNITS * (YEAR / rt)
    return vol / per, per


def main():
    book, _ = load_book(os.path.join(ROOT, "defs"))
    geo, _ = load_geo(os.path.join(ROOT, "defs"))
    wd = Wood(os.path.join(ROOT, "defs"))

    from world import load_world
    POP = load_world(os.path.join(ROOT, "defs")).POP

    room = {}
    for p, n in POP.items():
        tot = sum(wd.supply(p, geo).values())
        room[p] = tot - n * BURN_PER_HEAD

    burn_price = book.get("柳木").props["斤价"] * 100
    nan_price = book.get("楠木").props["斤价"] * 100
    tan_price = book.get("檀木").props["斤价"] * 100

    print("=" * 68)
    print("  V11 · 一条路上三种货")
    print("=" * 68)
    print()
    print("  柴      %6.2f 两/单位（100 斤）" % burn_price)
    print("  楠木    %6.2f 两/单位 —— 是柴的 %.0f 倍" % (nan_price, nan_price / burn_price))
    print("  檀木    %6.2f 两/单位 —— 是柴的 %.0f 倍" % (tan_price, tan_price / burn_price))
    print()
    print("  天澜城缺柴 %.0f 单位；青牛村余 %.0f；白石镇余 %.0f"
          % (-room["天澜城"], room["青牛村"], room["白石镇"]))

    # ---------- 一、同一条路，两种货 ----------
    print()
    print("─" * 68)
    print("\n【一】从天澜城出发，一条路运两种货\n")
    print("  %-8s %6s %12s %8s %12s" % ("起点", "天数", "运柴/单位", "占柴价", "运楠木/单位"))
    for src in ("白石镇", "青牛村", "断魂岭"):
        c, _ = cost_per_unit(geo, src, "天澜城")
        d = geo.days(src, "天澜城")
        print("  %-8s %6.1f %12.2f %8.0f%% %12.2f"
              % (src, d, c, 100 * c / burn_price, c))
    c0 = cost_per_unit(geo, "青牛村", "天澜城")[0]
    print("\n  运一单位柴要 %.2f 两，柴本身值 %.2f 两 —— 运费占 %.0f%%。"
          % (c0, burn_price, 100 * c0 / burn_price))
    print("  运一单位楠木也是这个价，可它值 %.0f 两，运费只占 %.0f%%。"
          % (nan_price, 100 * c0 / nan_price))
    print("\n  同一条路，同一种车，同一个脚夫。一句话不同：货不行。")

    # ---------- 二、柴到底是不是商品 ----------
    print()
    print("─" * 68)
    print("\n【二】先别算运费。先算一个家一年烧掉多少银子\n")
    per_head_y = BURN_PER_HEAD * burn_price
    print("  一人一年烧 %.0f 单位（%d 斤），值 %.2f 两。"
          % (BURN_PER_HEAD, BURN_PER_HEAD * 100, per_head_y))
    print("  五口之家：%.1f 两／年。" % (5 * per_head_y))
    print("  一个中等农户一年挣 %.0f 两。" % FARM_INCOME)
    print("  → 柴钱是年收入的 %.1f 倍。" % (5 * per_head_y / FARM_INCOME))
    print()
    print("  所以这家人不可能买柴。他们只能自己去砍。")
    print("  **柴在这个世界里不是商品，是劳动。**")
    print()
    fam_units = 5 * BURN_PER_HEAD
    cut_days = fam_units / CUT_UNITS_DAY
    print("  一天砍 %.0f 单位，一家一年要砍 %.0f 天。" % (CUT_UNITS_DAY, cut_days))
    print("  家里两个劳力，一人一年干 %d 天 —— 柴占掉 %.0f%% 的全部劳动。"
          % (WORK_DAYS, 100 * cut_days / (2 * WORK_DAYS)))
    print()
    print("  %.0f 天，整整两个月。这才是真正的成本：不是钱，是命。" % cut_days)

    # ---------- 三、三个情景 ----------
    print()
    print("─" * 68)
    print("\n【三】天澜城的柴荒，三种解法\n")

    gap = -room["天澜城"]
    nearest = sorted(((geo.days(p, "天澜城"), p) for p in POP
                      if p != "天澜城" and room[p] > 0))
    src, sd = nearest[0][1], nearest[0][0]
    print("  最近的余量村：%s（%.1f 天）" % (src, sd))

    # A 基线
    print("\n  ── A 基线（牛车，日行三十公里）──")
    cost, rt = cost_per_unit(geo, src, "天澜城", 1.0)
    n_cart, per_cart = carts_needed(gap, rt)
    print("     要补 %.0f 单位（%.0f 斤）；单趟来回 %.2f 天" % (gap, gap * 100, rt))
    print("     一辆车一年拉 %.0f 单位｜要 %.0f 辆车｜运费 %.0f 两／年"
          % (per_cart, n_cart, cost * gap))
    print("     到岸价 %.2f 两／单位（本地 %.2f）—— 贵 %.0f%%"
          % (burn_price + cost, burn_price, 100 * cost / burn_price))
    print("     五口之家年支 %.1f 两，是年收入的 %.1f 倍。"
          % (5 * BURN_PER_HEAD * (burn_price + cost),
             5 * BURN_PER_HEAD * (burn_price + cost) / FARM_INCOME))
    print("     → 运得动，买不起。运来的柴只有城里富户烧得起，")
    print("       其余人继续砍城郊最后几棵树。京师薪贵，就是这么来的。")

    # B 仙舟
    print("\n  ── B 仙舟（同样的车，跑十倍快）──")
    costb, rtb = cost_per_unit(geo, src, "天澜城", 10.0)
    n_cartb, per_cartb = carts_needed(gap, rtb)
    print("     单趟来回 %.2f 天｜一辆车一年拉 %.0f 单位｜要 %.0f 辆车"
          % (rtb, per_cartb, n_cartb))
    print("     运费 %.0f 两／年｜到岸价 %.2f 两／单位（贵 %.0f%%）"
          % (costb * gap, burn_price + costb, 100 * costb / burn_price))
    print("     五口之家年支 %.1f 两，是年收入的 %.1f 倍。"
          % (5 * BURN_PER_HEAD * (burn_price + costb),
             5 * BURN_PER_HEAD * (burn_price + costb) / FARM_INCOME))
    print("     → 还是买不起。快十倍只把运费从 %.0f%% 压到 %.0f%%，"
          % (100 * cost / burn_price, 100 * costb / burn_price))
    print("       但柴的问题从来不是路上的时间，是它本来就不值钱。")

    # C 石炭
    print("\n  ── C 石炭（一斤顶三斤柴）──")
    need_c = gap / COAL_HEAT
    local = sum(wd.supply("天澜城", geo).values())
    print("     需求降到 %.0f 单位；本地一年生长 %.0f 单位。" % (need_c, local))
    print("     %.0f ＞ %.0f → 本地就够了，一辆车也不用跑。" % (local, need_c))
    print("     一家一年烧 %.0f 单位，要砍 %.0f 天 —— 从 %.0f 天降到 %.0f 天。"
          % (fam_units / COAL_HEAT, fam_units / COAL_HEAT / CUT_UNITS_DAY,
             cut_days, fam_units / COAL_HEAT / CUT_UNITS_DAY))
    saved = cut_days - fam_units / COAL_HEAT / CUT_UNITS_DAY
    print("     → 省下 %.0f 天，一个半月的劳力。" % saved)

    # ---------- 四、三种解法的本质 ----------
    print()
    print("─" * 68)
    print("\n【四】B 和 C 差在哪儿\n")
    print("  B 让货运更能干。于是每年都要运，永远要运，运力一停柴就断。")
    print("    它降低的是路上的成本，不改变必须有人去砍这件事。")
    print()
    print("  C 让货运不必要。需求从 108 万降到 36 万，本地生长 77 万就够了。")
    print("    缺口从需求端消失 —— 路可以不修，车可以不养，人可以不进山。")
    print()
    print("  **能源突破的实质，是把持续的劳动换成一次性的设施，")
    print("    不是把货运变得更便宜。**")
    print()
    print("  换个说法：仙朝之所以是仙朝，不是因为它的车跑得快，")
    print("  是因为一个人能支配的能量变多了 —— 一天砍的柴够烧三天。")

    # ---------- 五、那货运到底是什么 ----------
    print()
    print("─" * 68)
    print("\n【五】所以货运在整个体系里，是什么位置\n")
    tot_wood = sum(max(0, v) for v in room.values())
    print("  九村木料余量合计 %.0f 单位，按柴价折算 %.0f 两。" % (tot_wood, tot_wood * burn_price))
    print("  听起来是笔巨款。但它运不动 —— 一车柴值 %.0f 两，脚钱就要 %.0f 两。"
          % (burn_price * CART_UNITS, c0 * CART_UNITS))
    print()
    print("  所以货运不是主干，是筛子：")
    print("    筛掉所有运不起的链（柴、粮、土石、粗陶），这些只能就地解决；")
    print("    留下所有运得起的链（盐、铁、铜、楠木、檀木、纸、瓷、丝），这些才成贸易。")
    print()
    print("  **货运决定哪条链能跨区，链的形状决定有什么可运。互为条件，没有主次。**")
    print()
    print("  你那张交汇表其实已经说对了：真正跑货的路只有几条，")
    print("  因为能被运的东西本来就不多。")
    print("=" * 68)


if __name__ == "__main__":
    main()