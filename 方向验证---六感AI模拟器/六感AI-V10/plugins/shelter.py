# -*- coding: utf-8 -*-
"""shelter · 屋账 —— 谁住哪，塌了谁修

`建筑` 表 15 行：茅屋 8 年一重盖、土坯 25 年、瓦房 60 年、城墙 200 年。
表上只写了"耐久年"。**真正的问题是：塌的那一年，谁去修，谁出钱。**

答案只有两条，且分得很干净：

  穷人自己修 —— 茅屋 8 工、土坯 20 工，一个人咬咬牙干得完，不出钱。
  富人请匠人 —— 瓦房 120 工，一个人干不完，只能雇，一年工钱 9.6 两。

所以"住什么房"不是审美，**是能不能自己把活干完。**
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402

WAGE = 0.08          # 一工日 0.08 两
HEAD_PER_HOUSE = 5.0 # 一户五口
IDLE_DAYS = 90.0     # 一户两个劳力，一年农闲各 90 天
LABOR_PER_HOUSE = 2.0

# 房型配比（拟合：越大的聚落，瓦房越多）
MIX = {
    'city':  [('瓦房', 0.18), ('木屋', 0.42), ('土坯房', 0.35), ('茅屋', 0.05)],
    'town':  [('木屋', 0.25), ('土坯房', 0.50), ('茅屋', 0.25)],
    'village': [('土坯房', 0.35), ('茅屋', 0.65)],
}


class Shelter(Plugin):
    NAME = 'shelter'
    TITLE = '屋账 · 塌了那一年谁去修'
    ORDER = 56
    NEEDS = ('建筑', '聚落')

    def run(self, ctx):
        ld = ctx.defs
        bld = {r.s('名'): r for r in ld.t['建筑'].rows}
        pop_tb = ld.t['聚落']

        print()
        print('  【一】九处聚落，一年塌几间')
        print()
        print('    %-6s %8s %6s %-22s %6s %6s'
              % ('聚落', '人口', '户数', '房型配比', '年塌', '年用工'))
        print('    ' + '-' * 62)

        tot_work = 0.0
        tot_idle = 0.0
        first_col = pop_tb.cols[0]
        for p in pop_tb.rows:
            name = p.s(first_col)
            try:
                pop = float(p.s('人口'))
            except (KeyError, ValueError):
                continue
            if pop <= 0:
                continue
            houses = pop / HEAD_PER_HOUSE
            tier = 'city' if pop >= 20000 else ('town' if pop >= 5000 else 'village')
            idle = houses * LABOR_PER_HOUSE * IDLE_DAYS

            collapse = 0.0
            work = 0.0
            mix = []
            for kind, share in MIX[tier]:
                r = bld.get(kind)
                if r is None:
                    continue
                n = houses * share
                du = max(1.0, float(r.s('耐久年')))
                collapse += n / du
                work += n / du * float(r.s('造价工'))
                mix.append('%s%.0f' % (kind[0], share * 100))

            tot_work += work
            tot_idle += idle
            print('    %-6s %8.0f %6.0f %-22s %6.1f %6.0f'
                  % (name, pop, houses, '/'.join(mix), collapse, work))

        print('    ' + '-' * 62)
        print('    全图一年修屋用工 %.0f 个，一户一年农闲 180 个工' % tot_work)
        print('    全图农闲工总量 %.0f 个 → 修屋占 %.1f%%' % (tot_idle, tot_work / tot_idle * 100))
        print()

        print('  【二】谁修得起，谁修不起')
        print()
        print('    %-4s %6s %8s %10s %10s %s' % ('房型', '耐久', '造价工', '雇工价', '占农闲', '谁干'))
        print('    ' + '-' * 58)
        idle = LABOR_PER_HOUSE * IDLE_DAYS
        for kind in ('茅屋', '土坯房', '木屋', '瓦房', '祠堂'):
            r = bld.get(kind)
            if r is None:
                continue
            g = float(r.s('造价工'))
            cost = g * WAGE
            if g <= 20:
                verdict = '自己扛，两三天的事'
            elif g <= 60:
                verdict = '自己干 + 请一个木匠掌墨'
            else:
                verdict = '干不完，只能雇瓦匠'
            print('    %-4s %6.0f %8.0f %10.1f %9.0f%% %s'
                  % (kind, float(r.s('耐久年')), g, cost, g / idle * 100, verdict))
        print()
        print('  【三】这条线画在哪')
        print()
        print('    **门槛在 60 工，不在钱。** 一户两个劳力、一年农闲 180 个工 ——')
        print('    茅屋 8 工、土坯 20 工，全家两天就搭起来了，不花钱。')
        print('    木屋 45 工，自己能干大头，但榫卯、上梁要请木匠掌墨，3.6 两。')
        print('    瓦房 120 工，等于 67% 的全年农闲，还得会烧瓦、会排瓦 ——')
        print('    **一个人不可能既种地又把瓦房盖起来，只能雇。**')
        print()
        print('    所以"瓦房才算殷实人家"不是面子话：')
        print('    **瓦房的意思不是房子好，是这家人养得起一个不种地的人。**')
        print()
        print('  【四】真正难受的不是总量，是那一年')
        print()
        per_house = tot_work / (107400 / HEAD_PER_HOUSE)
        print('    全图一年修屋 %.0f 工，摊到每户 %.1f 工 —— 只占农闲 %.0f%%。'
              % (tot_work, per_house, per_house / 180 * 100))
        print('    平均到看不见。可没有人活在平均里 —— **塌的那一年，那一户要一口气出 8 工。**')
        print('    一间茅屋塌了要 8 工 + 一把草；一间土坯房塌了要 20 工 + 三车土。')
        print('    这些都不花钱 —— 花的是"那半个月不下地"。')
        print('    赶在插秧前塌就完了，赶在冬天塌就是冻死人。')
        print()
        print('    城墙 2200 工，全城 10400 户摊，一户 0.2 个工，谁都说不出话。')
        print('    所以那不是"官府修的"，是**摊派修的**，账挂在官府名下。')
        print('    这也是为什么城墙一倒常常没人补 —— 摊派要靠一个还镇得住的组织，')
        print('    **而组织比砖先坏。**')

    def _f(self, s, d=0.0):
        try:
            return float(s)
        except (TypeError, ValueError):
            return d