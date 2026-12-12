# -*- coding: utf-8 -*-
"""ascend · 晋身账 —— 元婴不是修出来的，是买出来的，买不起就抢

gate 算的是「概率」：七道条件乘起来，人是被筛掉的。
但概率不是全部。**功法、地点、丹药、法宝、护法都能买。**
能买的那部分有价，有价就有买不起的人，买不起就得抢。

这一节算三笔：
  一、每一关要往桌上摆什么，多少钱
  二、他攒不攒得出，攒不出会去干什么
  三、上面那个位子腾不腾得出来

数据全在 10_晋身成本.def.txt，价格从灵力账的「1 石 = 1 石粮」换算。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402

# 参照收入（石/年）
INCOME = {'凡人': 21.0, '炼气': 36.0, '筑基': 120.0, '金丹': 900.0}
# 自己一年要吃掉多少（境界表的「维持」，不是满额）
KEEP = {'凡人': 0.0, '炼气': 18.0 * 0.33, '筑基': 60.0, '金丹': 600.0}
ORDER = ['凡人', '炼气', '筑基', '金丹', '元婴']


class Ascend(Plugin):
    NAME = 'ascend'
    TITLE = '晋身账 · 元婴不是修出来的，是买出来的'
    ORDER = 9
    NEEDS = ('晋身', '座位', '抢夺', '境界')

    def run(self, ctx):
        ld = ctx.defs
        up = ld.t['晋身']

        # ---------- 【一】 ----------
        print()
        print('  【一】每一关要往桌上摆什么')
        print()
        print('    %-12s %-10s %7s %10s  %s' % ('关', '项', '石', '折年收入', '说明'))
        print('    ' + '-' * 78)
        total = {}
        cur = None
        for r in up.rows:
            g = r.s('关')
            if g != cur:
                cur = g
                print()
            it = r.s('项')
            v = float(r.s('要石'))
            if it == '合计':
                total[g] = v
                print('    %-12s %-10s %7.0f %10s  %s'
                      % ('', '合计', v, r.s('换算'), r.s('说明')))
            else:
                print('    %-12s %-10s %7.0f %10s  %s'
                      % (g, it, v, r.s('换算'), r.s('说明')))
        print()

        # ---------- 【二】 ----------
        print('  【二】他攒不攒得出')
        print()
        print('    结余 = 年入 − 自己一年的维持。攒钱的速度是结余，不是年入。')
        print()
        print('    %-12s %7s %7s %8s %9s %6s  %s'
              % ('档次', '年入', '维持', '结余', '攒够要', '寿元', '够不够'))
        print('    ' + '-' * 72)
        span = {}
        for r in ld.t['境界'].rows:
            span[r.s('境界')] = float(r.s('寿元'))
        gs = {r.s('关'): float(r.s('要石'))
              for r in up.rows if r.s('项') == '合计' and '→' in r.s('关')}
        rows = [
            ('宗门炼气', 36.0, 6.0, '炼气', '炼气→筑基'),
            ('散修炼气', 11.0, 6.0, '炼气', '炼气→筑基'),
            ('宗门筑基', 120.0, 60.0, '筑基', '筑基→金丹'),
            ('宗门金丹', 900.0, 600.0, '金丹', '金丹→元婴'),
        ]
        for tag, inc, keep, lv, key in rows:
            cost = gs.get(key)
            if cost is None:
                continue
            net = inc - keep
            life = span.get(lv, 60)
            if net <= 0:
                print('    %-12s %7.1f %7.1f %8.1f %9s %6.0f  **一辈子攒不出**'
                      % (tag, inc, keep, net, '—', life))
                continue
            yrs = cost / net
            verdict = '够' if yrs < life * 0.5 else '**攒到一半就死了**'
            print('    %-12s %7.1f %7.1f %8.1f %9.1f %6.0f  %s'
                  % (tag, inc, keep, net, yrs, life, verdict))
        print()
        print('    这张表里最要紧的是第二行：**散修炼气，结余 5 石一年。**')
        print('    筑基要 105 石，他得攒 21 年，而这 21 年里不能失败 ——')
        print('    失败一次减寿十年，两次就把攒钱的时间窗口砍掉一半。')
        print()
        print('    宗门弟子反过来：丹、府、护法宗门垫，他的问题不是钱，是**名额**。')
        print('    藏经阁的功法一次只借一本，脉上的洞府按辈分排，护法要长老点头。')
        print('    **钱能解决的都不是最难的，最难的是钱解决不了的那部分。**')
        print()
        print('    真正卡死的地方在最后一行：金丹→元婴，4600 石只是明面账。')
        print('    暗面是「灵眼洞府，全图一处」——这一项不是标价，是排队。')
        print('    谁在上面，谁就决定谁能上来。')

        # ---------- 【三】 ----------
        print()
        print('  【三】他攒不出，会去干什么')
        print()
        print('    %-10s %-12s %-10s %s' % ('情形', '做法', '代价', '说明'))
        print('    ' + '-' * 74)
        for r in ld.t['抢夺'].rows:
            print('    %-10s %-12s %-10s %s'
                  % (r.s('情形'), r.s('做法'), r.s('代价'), r.s('说明')))

        # ---------- 【四】 ----------
        print()
        print('  【四】上面那个位子，腾不腾得出来')
        print()
        seat = {r.s('项'): r for r in ld.t['座位'].rows}
        for k in ('元婴席位', '元婴寿元', '腾位速度', '排队的人', '中签率'):
            if k in seat:
                print('    %-10s %-14s %s'
                      % (k, seat[k].s('值') + seat[k].s('换算'),
                         seat[k].s('说明')))
        print()
        print('    **所以「卷」这个词在这里是字面意思：**')
        print('    二十一个金丹，三个位子，四百年空出一个。')
        print('    每个人都知道自己排第几，每个人都知道自己大概率等不到 ——')
        print('    于是有两种人：一种认了，把修为传给徒弟；一种不认，去抢。')
        print()
        print('    抢的人多了，宗门就要立规矩；规矩立不住，就打仗；')
        print('    打完仗，死一批金丹，位子还是那三个 ——')
        print('    **盘子从来没变大，只是换了一批人端。**')