# -*- coding: utf-8 -*-
"""V13 · 灵力账

把灵力当成柴油来算。
不设「法术效果」，只问一句：这一下，折多少石粮？

跑三笔账：
  一、养修士贵不贵
  二、让修士干活划不划算
  三、打一仗烧掉多少人的口粮

    py -3.15 society\\qi.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..' + os.sep + 'core')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..' + os.sep + 'geo')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from template import load as load_defs          # noqa: E402
from world import load_world                    # noqa: E402

GRAIN_YEAR = 12.0     # 一人一年口粮，石
CART_UNITS = 5.0      # 一车装 5 单位，一单位 100 斤
CART_DAY = 0.6        # 一车一天 0.6 两
WALK_KM = 30.0        # 车一天走三十公里


def main():
    ld = load_defs(os.path.join(ROOT, 'defs'))
    w = load_world(os.path.join(ROOT, 'defs'))
    QI = {r.s('项'): r.f('值') for r in ld.rows('灵石')}
    TR = {r.s('项'): r.f('值') for r in ld.rows('传送')}

    unit = QI['一块折粮']
    pop = w.in_settlement
    print('=' * 78)
    print('  V13 · 灵力账：一块灵石值多少石粮')
    print('=' * 78)
    print()
    print('  一块下品灵石 = %.1f 石粮。一个凡人一年吃 %.0f 石。' % (unit, GRAIN_YEAR))

    # ── 一、养 ─────────────────────────────────────────────
    print()
    print('─' * 78)
    print('【一】养一个修士，等于养几个凡人')
    print()
    tiers = [('炼气', QI['日维持炼气']), ('筑基', QI['日维持筑基']), ('金丹', QI['日维持金丹'])]
    print('    境界    日耗灵石    年耗灵石    折粮石    等于几个凡人的口粮')
    for name, d in tiers:
        yr = d * 365
        print('    %-4s  %8.2f  %10.1f  %8.0f  %10.0f 个'
              % (name, d, yr, yr * unit, yr * unit / GRAIN_YEAR))
    print()
    jin = QI['日维持金丹'] * 365 * unit
    print('  一个金丹修士，一年吃 %.0f 石粮 —— 等于 %d 个凡人。' % (jin, jin / GRAIN_YEAR))
    print('  他一个人，就顶掉一个三四十户小村的口粮。')
    print()
    print('  这就是「灵气稀薄」的真实含义：不是修士很弱，')
    print('  是**养得起修士的人很少**。全图 21 万人，能养几个金丹？')

    # ── 二、干活 ────────────────────────────────────────────
    print()
    print('─' * 78)
    print('【二】让修士干活，划不划算')
    print()
    # 车：一天 5 单位 × 30 公里，成本 0.6 两
    per_km_cart = CART_DAY / (CART_UNITS * WALK_KM)
    print('  牛车：装 %.0f 单位走 %.0f 公里，一天烧 %.1f 两。' % (CART_UNITS, WALK_KM, CART_DAY))
    print('        单位·公里的成本 %.5f 两。' % per_km_cart)
    print()
    # 传送：一次启动 1000 块，运 5 单位 300 里 = 150 公里
    cost_tel = TR['启动'] * unit
    per_km_tel = cost_tel / (TR['单次载货'] / 100.0 * 150)
    print('  传送阵：一次启动 %.0f 块 = %.0f 石粮，运 %.0f 斤东西走 300 里。'
          % (TR['启动'], cost_tel, TR['单次载货']))
    print('        单位·公里的成本 %.3f 两。' % per_km_tel)
    print()
    print('  → 差 %d 倍。' % (per_km_tel / per_km_cart))
    print()
    print('  所以传送阵永远运不了粮。它一启动，运的那点东西就比烧掉的贵。')
    print('  它能运的只有一种东西：**人，而且是值一千石粮的人**。')
    print('  也就是筑基以上。凡人要坐传送阵，等于用金条买火车票。')
    print()
    print('  这不是设定，这是算术。现实里没有核动力卡车，同一个道理。')

    # ── 三、打仗 ────────────────────────────────────────────
    print()
    print('─' * 78)
    print('【三】打一仗，烧掉多少人的口粮')
    print()
    # 一场中等宗门战：3 金丹 30 筑基 300 炼气，打 30 天
    army = [(3, QI['日维持金丹']), (30, QI['日维持筑基']), (300, QI['日维持炼气'])]
    days = 30
    keep = sum(n * d for n, d in army) * days * unit
    fight = keep * QI['出手倍率']
    print('  一场中等规模的宗门战：3 金丹、30 筑基、300 炼气，打 30 天。')
    print()
    print('    不打也在烧（维持）：%.0f 石粮' % keep)
    print('    打起来（×%.0f）：%.0f 石粮' % (QI['出手倍率'], fight))
    print('    合计：%.0f 石粮' % (keep + fight))
    print()
    print('  折成凡人的口粮：%d 个人吃一年。' % ((keep + fight) / GRAIN_YEAR))
    print('  折成城里的粮：天澜城 %d 人一天吃 %.0f 石，这一仗烧掉它 %d 天的口粮。'
          % (w.POP['天澜城'], w.POP['天澜城'] * GRAIN_YEAR / 365,
             (keep + fight) / (w.POP['天澜城'] * GRAIN_YEAR / 365)))
    print()
    print('  而这一仗本身，两边的伤亡加起来可能不到五十人。')
    print()
    print('  所以修仙战争在经济上是纯亏的 —— 它不生产任何东西，只烧。')
    print('  那为什么还打？因为不打的亏更大：')
    print('    灵脉被别人占了，你的修士就断了粮，一年后自己死。')
    print()
    print('  这就是「抢存量」。一个不能创造增量的世界，')
    print('  所有聪明人的最优解都是去抢别人碗里的。')

    # ── 四、谁在养 ──────────────────────────────────────────
    print()
    print('─' * 78)
    print('【四】那这些灵石从哪来')
    print()
    print('  灵石不种地，不炼器，它就是矿里挖出来的。')
    print('  所以整个体系的地基是：**凡人挖矿，凡人种粮，凡人当兵，')
    print('  然后把这三样东西烧给那不干活的百分之几。**')
    print()
    surplus = 0
    print('  这就是「正邪」的分野，说到底只有一条：')
    print('    正道说：我护着你，你交租 —— 租是慢刀子。')
    print('    邪道说：我直接拿 —— 是快刀子。')
    print('  两边都要你的粮、你的矿、你的命，区别只在刀快刀慢。')
    print()
    rural = 12.2
    print('  这张图上的余粮，摊到每个人头上是 %.1f 石/年。' % rural)
    print('  养一个炼气要 18 石 —— 一个半凡人的余粮才供得起一个。')
    print('  养一个筑基要 182 石 —— 15 个凡人。')
    print('  养一个金丹要 1825 石 —— 152 个凡人。')
    print()
    print('  而余粮不能全给修士。还要养兵（5.1% 脱产）、养官、修路、存粮备荒。')
    print('  真能拿出来供修行的，往宽松里算一成：')
    pool = pop * rural * 0.10
    print('    %d 人 × %.1f 石 × 10%% = %.0f 石' % (pop, rural, pool))
    print('    → 养得起炼气 %.0f 人（占人口 %.1f%%）' % (pool / 18, 100 * pool / 18 / pop))
    print('    → 或者养得起筑基 %.0f 人（占人口 %.2f%%）' % (pool / 182, 100 * pool / 182 / pop))
    print('    → 或者养得起金丹 %.1f 个' % (pool / 1825))
    print()
    print('  这就是这个世界的人口结构：修士总数不是被灵根卡死的，')
    print('  是被凡人的余粮卡死的。灵根只是筛选，余粮才是天花板。')


if __name__ == '__main__':
    main()