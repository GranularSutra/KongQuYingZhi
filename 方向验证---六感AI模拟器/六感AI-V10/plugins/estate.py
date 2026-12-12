# -*- coding: utf-8 -*-
"""estate · 器物账 —— 一张名录，什么时候才算经济

`造物` 表 41 行，列着锄、犁、瓮、床、门、棉衣。
清单不是经济。**经济是"这一户人家，一年要拿多少钱去补这些东西"。**

所以这张表要回答三件事：
  1. 一户五口农家，从无到有置齐一套，要多少钱？折多少石粮？攒几年？
  2. 置齐之后，每年折旧吃掉多少？（这才是"门槛" —— 不是买不起，是补不起）
  3. 一个修士配齐一套法器，要多少石？等于几年修为？

第 2 条是这节的骨头。**一次性支出可以借，折旧是年年要还的。**
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402

# 一户五口农家，成家时要置办的东西（件数）
# 判断依据：下地几人、几口人吃饭、几口人穿衣、几间屋
KIT = {
    '锄': 2, '镰': 2, '犁': 1, '耙': 1, '杵臼': 1, '耧': 1,
    '甑': 1, '瓮': 1, '桶': 2, '缸': 1, '篮': 2, '绳': 4, '釜': 1,
    '席': 3, '床': 1, '桌': 1, '凳': 4, '柜': 1, '门': 1, '窗': 1, '灯': 1,
    '麻衣': 5, '棉衣': 2, '鞋': 5, '蓑衣': 1, '斗笠': 2,
    '刀': 1,
}

FARM_INCOME = 25.0      # 一户农家年入（含粮，折两）
GRAIN_PRICE = 1.2       # 一石粮折两


class Estate(Plugin):
    NAME = 'estate'
    TITLE = '器物账 · 名录什么时候才算经济'
    ORDER = 55
    NEEDS = ('造物', '法器', '境界')

    def run(self, ctx):
        ld = ctx.defs
        made = {r.s('造物'): r for r in ld.t['造物'].rows}
        fa = ld.t['法器']

        print()
        print('  【一】一户五口农家，从无到有要置办什么')
        print()
        print('    %-4s %4s %6s %8s %8s' % ('件', '数', '单价', '小计', '用几年'))
        print('    ' + '-' * 40)

        total = 0.0
        wear = 0.0
        for name, n in KIT.items():
            r = made.get(name)
            if r is None:
                continue
            v = float(r.s('值'))
            du = max(1.0, float(r.s('耐久')))
            sub = v * n
            total += sub
            wear += sub / du
            print('    %-4s %4d %6.1f %8.1f %8.0f' % (name, n, v, sub, du))

        print('    ' + '-' * 40)
        print('    合计 %.1f 两 = %.0f 石粮' % (total, total / GRAIN_PRICE))
        print('    年入 %.0f 两 → 不吃不喝攒 %.1f 年' % (FARM_INCOME, total / FARM_INCOME))
        print()

        print('  【二】置齐之后，每年要拿多少去补')
        print()
        print('    折旧合计 %.1f 两/年，占年入 %.0f%%' % (wear, wear / FARM_INCOME * 100))
        print()
        for name, n in KIT.items():
            r = made.get(name)
            if r is None:
                continue
            du = max(1.0, float(r.s('耐久')))
            if du <= 3:
                y = float(r.s('值')) * n / du
                print('    %-4s %d 件 · %2.0f 年一换 · 每年 %.2f 两' % (name, n, du, y))
        print()
        print('    **这一行才是「门槛」。** 农具不是一次买不起 —— 借得起、赊得起。')
        print('    是锄三年秃一把、鞋一年烂一双，年年要还。摊到四成收入上，')
        print('    一个农户只要病一场、遇一次荒年，这一套就补不回来了。')
        print('    缺口不是"缺钱"，是"缺一次喘息"。')
        print()

        print('  【三】修士的账：一套法器等于几年修为')
        print()
        span = {}
        for r in ld.t['境界'].rows:
            span[r.s('境界')] = float(r.s('年耗石'))

        by = {}
        for r in fa.rows:
            by.setdefault(r.s('阶'), []).append(r)

        for lv in ('凡人', '炼气', '筑基', '金丹'):
            rows = by.get(lv, [])
            if not rows:
                continue
            cost = sum(float(r.s('价石')) for r in rows)
            keep = sum(float(r.s('年养石')) for r in rows)
            yrs = cost / span.get(lv, 1.0) if span.get(lv) else 0
            print('    %-4s %2d 件 · %.0f 石 · 年养 %.0f 石 · 等于 %.1f 年修为'
                  % (lv, len(rows), cost, keep, yrs))

        print()
        print('    **跨阶买是买得起的，但买完就没路了。**')
        rows = by.get('筑基', [])
        if rows:
            cheap = min(rows, key=lambda r: float(r.s('价石')))
            v = float(cheap.s('价石'))
            print('    最便宜的一件 %s 要 %.0f 石 = 炼气 %d 年的全部修为。'
                  % (cheap.s('名'), v, round(v / 18.0)))
            print('    炼气寿元 120 年，筑基要 60 石修为、成率 5%。')
            print('    他花 %d 年买这一件，等于把自己从"也许能筑基"挪到"这辈子不用想了"。'
                  % round(v / 18.0))
        print()
        print('    所以那条路不是"买不起"，是**买完就回不去了**。')
        print('    法器从来不是"买了就强"，是"买了就再攒不下修为"。')
        print('    炼气的人宁可拿柴刀 —— 这不是节俭，是算过账。')
        print()
        print('    **世界保真的地方就在这里：** 每一件东西都有年成本，')
        print('    而人的收入是固定的。所有"为什么他们不……"的问题，')
        print('    答案都在这一列数上。')

    def _f(self, s, d=0.0):
        try:
            return float(s)
        except (TypeError, ValueError):
            return d