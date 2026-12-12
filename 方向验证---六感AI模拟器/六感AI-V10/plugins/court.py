# -*- coding: utf-8 -*-
"""朝堂 · 朝廷请得起谁

上一位把官署写成占了四成灵脉。错在把朝廷想成了土皇帝。

修炼和统治抢的是同一样东西：时辰。
所以朝廷请修士，付的不是工钱，是赔人家的修炼时间。
境界越高，赔得越狠。算到底只有一个结论：
朝廷的兵是炼气 —— 不是因为炼气能打，是因为炼气掉得起。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..' + os.sep + 'core')

from plugin import Plugin                                   # noqa: E402

GRAIN_YEAR = 12.0
MAINT = {'炼气': 0.05, '筑基': 0.50, '金丹': 5.00}          # 块/天


class Court(Plugin):
    NAME = 'court'
    TITLE = '朝堂 · 修炼和统治抢的是同一样东西'
    ORDER = 30
    NEEDS = ('朝堂', '组织')

    def run(self, ctx):
        C = ctx.table('朝堂')
        tax, exch = C['税率'], C['粮换石']
        hours, occupy = C['日修时辰'], C['管事占']
        wage = C['官身俸']

        # 朝廷的税基：只有「俗务=能」的地方才交税
        bases = []
        for r in ctx.rows('组织'):
            if r.s('俗务', '不能') == '能':
                loc = r.s('驻地')
                if loc in ctx.world.POP and loc not in bases:
                    bases.append(loc)
        pop = sum(ctx.world.POP[b] for b in bases)

        print('  朝廷能收税的地方：%s' % '、'.join(bases))
        print('  共 %d 人。宗门的领地不交税 —— 交不了。' % pop)
        print()
        grain = pop * GRAIN_YEAR * tax
        stones = grain / exch
        print('  税率 %.0f%%，一年收粮 %.0f 石。按 %d 石换一块灵石：**%.0f 块**。'
              % (100 * tax, grain, exch, stones))
        print()
        print('  这是朝廷一年的全部可支配灵石。拿它去请人：')
        print()
        print('    境界    维持    赔修炼    俸禄    合计/年    请得起几个')
        print('    ' + '·' * 66)
        afford = {}
        for k in ('炼气', '筑基', '金丹'):
            keep = MAINT[k] * 365
            lost = MAINT[k] * occupy / hours * 365      # 少修的这部分，等于白烧
            total = keep + lost + wage * 365
            afford[k] = stones / total
            print('    %-4s  %6.0f  %8.0f  %6.0f  %8.0f  %10.1f 个'
                  % (k, keep, lost, wage * 365, total, afford[k]))
        print()
        print('  「赔修炼」这一列是这套表的关键。')
        print('  它不是工钱，是朝廷欠人家的 —— 境界掉了补不回来。')
        print()

        # 关键判断：请得到吗
        print('  问题不是请不请得起，是请不请得到。')
        print()
        for k, why in (
                ('炼气', '本来就在凡间讨生活，当差是往上爬的唯一路'),
                ('筑基', '来了境界就滑，滑下去一辈子补不回来。多数人不来'),
                ('金丹', '来了就是自杀。除非快死了，否则不来')):
            print('    %-4s 请得起 %.1f 个 —— %s' % (k, afford[k], why))
        print()
        print('  → 朝廷实际能掌握的，只有炼气。')
        print('  → 一年 %.0f 块，够养 %.0f 个炼气。' % (stones, afford['炼气']))
        print()

        # 对比：一个中等宗门
        print('  拿这个数去对一下白石宗：')
        print()
        bp = 0
        share = {}
        for r in ctx.rows('组织'):
            if r.s('名') == '白石宗':
                share['灵石'] = 0
        veins = {r.s('名'): r.f('年产块') for r in ctx.rows('灵脉')}
        for r in ctx.rows('组织'):
            if r.s('名') == '白石宗':
                bp = veins.get(r.s('灵脉'), 0) * r.f('占')
        print('    白石宗：一条二阶脉，年产 %.0f 块。' % bp)
        jin = bp / (MAINT['金丹'] * 365)
        print('    按金丹算，它能养 %.1f 个。' % jin)
        print()
        # 能耗当量：一个人打架烧多少
        fight = {'炼气': MAINT['炼气'] * 10, '筑基': MAINT['筑基'] * 10, '金丹': MAINT['金丹'] * 10}
        court_eq = afford['炼气'] * fight['炼气'] / fight['金丹']
        print('  光比钱不公平，要折成「打起来能烧多少」：')
        print('    一个金丹出手，一分钟烧的是一百个炼气的量级。')
        print('    朝廷那 %.0f 个炼气，折成功力当量 = %.2f 个金丹。' % (afford['炼气'], court_eq))
        print('    白石宗能拿 %.1f 个金丹。' % jin)
        print()
        print('  **差 %.0f 倍。这不叫劣势，这叫不存在。**' % (jin / court_eq if court_eq else 0))
        print()
        print('  所以朝廷面对宗门只有两种姿态：')
        print('    上贡（把税换来的灵石交出去，换一个「不进城」的承诺）')
        print('    或者装看不见（宗门在城里挖脉，官署写「查无此事」）')
        print()
        print('  这就是为什么官署那条脉上占 0 —— 不是不想占，是占不住。')

        ctx.shared['朝廷年入灵石'] = stones
        ctx.shared['朝廷可养炼气'] = afford['炼气']
        return {'stones': stones, 'afford': afford, 'base_pop': pop}