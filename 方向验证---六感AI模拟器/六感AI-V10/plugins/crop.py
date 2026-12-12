# -*- coding: utf-8 -*-
"""crop · 选种 —— 一块地不是想种什么就种什么

`植物` 表 32 行：稻、麦、粟、豆、麻、桑、茶、漆、竹……
列着生境、盛季、亩产斤、价文。

**32 行不是 32 个选项。** 一块地能种什么，是四个约束一起卡出来的：
  生境（地是什么地）· 盛季（什么时候收）· 亩产（能收多少）· 价（能卖多少）

这一节只回答一个问题：
**为什么农民不都去种最赚钱的那样？**
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402

# 一亩地一年能出多少个"熟"。稻一季，麦一季，稻麦轮作两季
SEASON_SLOT = {
    '农田': 2, '草甸': 1, '灌丛': 1, '林地': 0,
    '水域': 1, '沼泽': 1, '沙地': 0, '裸岩': 0,
}

GRAIN_PRICE = 1.2      # 一石粮 1.2 两
JIN_PER_DAN = 120.0    # 一石 120 斤

# 一亩要几个人的工（粮=1）。菜果要天天看着、要浇水、摘了当天就得卖
LABOR = {'粮': 1.0, '油': 1.3, '纤': 1.5, '菜': 2.5, '果': 2.5,
         '药': 2.0, '竹': 1.5, '染': 2.0, '材': 1.2}


class Crop(Plugin):
    NAME = 'crop'
    TITLE = '选种 · 为什么农民不都种最赚钱的那样'
    ORDER = 57
    NEEDS = ('植物',)

    def run(self, ctx):
        ld = ctx.defs
        tb = ld.t['植物']

        groups = {}
        for r in tb.rows:
            groups.setdefault(r.s('生境'), []).append(r)

        print()
        print('  【一】按生境分，每种地能种几样')
        print()
        for land in ('农田', '草甸', '灌丛', '林地', '水域', '沼泽'):
            rows = groups.get(land, [])
            if not rows:
                continue
            print('    %-4s %2d 种：%s' % (land, len(rows), '、'.join(r.s('植') for r in rows)))

        print()
        print('  【二】农田：一亩能挣多少')
        print()
        print('    %-4s %-3s %6s %7s %8s %5s %10s %s'
              % ('作', '类', '亩产斤', '价文', '毛值(两)', '工', '每工(两)', '盛季'))
        print('    ' + '-' * 60)

        best = []
        for r in groups.get('农田', []):
            jin = float(r.s('亩产斤'))
            price = float(r.s('价文'))
            gross = jin * price / 1000.0     # 文 → 两（1000 文 = 1 两）
            lb = LABOR.get(r.s('类'), 1.5)
            per = gross / lb
            best.append((per, r))
            print('    %-4s %-3s %6.0f %7.0f %8.2f %5.1f %10.2f %s'
                  % (r.s('植'), r.s('类'), jin, price, gross, lb, per, r.s('盛季')))

        best.sort(reverse=True, key=lambda x: x[0])
        acre = sorted(best, key=lambda x: x[1].f('亩产斤') * x[1].f('价文'), reverse=True)
        print()
        if acre[0][1].s('植') == best[0][1].s('植'):
            print('    两个排法撞在一处：都是「%s」，%.2f 两/工。' % (best[0][1].s('植'), best[0][0]))
        else:
            print('    按亩毛收入是「%s」，按每工是「%s」—— 两个排法不一样。'
                  % (acre[0][1].s('植'), best[0][1].s('植')))
        print('    可农民没全去种它。**因为价钱不是"每亩多少两"，是"能卖出去多少"。**')
        print()
        print('    蓝要沤、要下缸、要有人收。一亩蓝变成染料，中间要过三道：')
        print('    种、沤、染坊。三道里任何一道断了，蓝就是一堆草。')
        print('    所以种蓝的永远是**离染坊最近的那个村**，不是最缺钱的那个村。')
        print()
        print('    一户两个劳力，一年 720 个工。种一亩稻 10 个工，一亩菜 25 个工。')
        print('    他只能种两三分菜，剩下的全种粮 —— **地是有限的，工更有限，销路最有限。**')
        print()

        print('  【三】那为什么还有人种低的那几样')
        print()
        print('    四条理由，一条比一条硬：')
        print()
        print('    1. **同一块地只能种一样。** 两季轮作，稻收完的地只能接麦或豆，')
        print('       不能接另一茬稻。所以高亩值的作物没法复制自己。')
        print('       一亩地一年就那么多天，抢不出来。')
        print()
        print('    2. **豆不是粮食，是肥料。** 亩值最低的那几样里，豆总在里面。')
        print('       豆能固氮，种一年豆，下一年稻子能多收两成。')
        print('       农民种豆不是算不过账，是**把账算到了第二年**。')
        print()
        print('    3. **价是卖价，不是卖得出去。** 全村都种茶，茶就一文不值。')
        print('       能卖出去的量和"种多少"成反比 —— 所以每样都种一点，')
        print('       这是分散风险，不是不懂经营。')
        print()
        print('    4. **荒年只认粮。** 茶不能吃，漆不能吃，麻不能吃。')
        print('       一个农户家里必须存够一年粮，这跟赚多少无关，跟能不能活有关。')
        print('       所以最赚钱的地里，永远留着一块种稻 —— **那块地叫保命，不叫投资。**')
        print()

        print('  【四】林子：不种，但要用')
        print()
        rows = groups.get('林地', [])
        if rows:
            print('    林地 %d 种：%s' % (len(rows), '、'.join(r.s('植') for r in rows)))
        print()
        print('    **林地一亩粮都不产。** 但椽子、船、棺材、柴，全从这里出（V10 木作链）。')
        print('    所以"砍绝户林"这种事不用谁下令 —— 柴价一涨，最先动的就是近处的林子。')
        print('    这也解释了 V12 那条结论：**环境破坏在败德之前。**')
        print()
        print('  【五】一句话')
        print()
        print('    32 行植物，能进农田的只有 %d 种。'
              % len(groups.get('农田', [])))
        print('    剩下的长在草甸、灌丛、林子、水里 —— **不是没用，是不能当饭吃。**')
        print('    一个文明的粮食安全，不取决于它有多少种作物，')
        print('    取决于**它敢不敢把最好的地不拿去换钱。**')

    def _f(self, s, d=0.0):
        try:
            return float(s)
        except (TypeError, ValueError):
            return d