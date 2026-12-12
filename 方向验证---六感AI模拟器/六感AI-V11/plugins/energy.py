# -*- coding: utf-8 -*-
"""灵力折算 · 一块灵石折多少石粮

这个插件只做换算，不下判断。后面的插件要算「养得起谁」，
就来 ctx.out['energy'] 里拿单价，不用自己再推一遍。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..' + os.sep + 'core')

from plugin import Plugin                                   # noqa: E402

GRAIN_YEAR = 12.0


class Energy(Plugin):
    NAME = 'energy'
    TITLE = '灵力 · 换算，不做判断'
    ORDER = 10
    NEEDS = ('灵石',)

    def run(self, ctx):
        Q = ctx.table('灵石')
        unit = Q['一块折粮']
        print('  一块下品灵石 = %.1f 石粮。一个凡人一年吃 %.0f 石。' % (unit, GRAIN_YEAR))
        print()
        tiers = [('炼气', Q['日维持炼气']), ('筑基', Q['日维持筑基']), ('金丹', Q['日维持金丹'])]
        print('    境界    年耗灵石    折粮      等于几个凡人')
        for name, d in tiers:
            yr = d * 365
            print('    %-4s  %9.1f  %7.0f 石  %10.0f 个'
                  % (name, yr, yr * unit, yr * unit / GRAIN_YEAR))
        print()
        print('  → 这三行不是判断，是尺子。谁想算账，拿这把去量。')

        # 把结果放进黑板，别的插件可以取
        ctx.shared['灵石折粮'] = unit
        ctx.shared['境界年耗'] = {n: d * 365 * unit for n, d in tiers}
        return {'unit': unit, 'tiers': {n: d * 365 for n, d in tiers}}