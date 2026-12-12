# -*- coding: utf-8 -*-
"""fate · 资质、机缘、命运 —— 上一版把中间层算没了

上一版的结论是「灵盛期十个神加一群蝼蚁，中间那层是空的」。
**这是错的，两处都错。**

错一：把「满额修炼消耗」当成了「生存消耗」。
    元婴到了顶就不往上走了，满额 18250 是"上升成本"，不是"活着成本"。
    他维持只要 6000。**到顶的人反而最省。**
错二：把「分配」当成了「平均」。
    石头不按境界均分，按权力、出身、运气分。而运气是重尾的。

于是重算：
  分配不是平均 → 中间层有 225 个筑基、4750 个炼气
  资质是乘法   → 同样 10 石，上品换 10 点进度，下品换 3 点
  两者相乘     → 穷人拿到六成配额，天赋又差，180 点要攒 57 年

**中间层因此不是空的。它满满当当，只是每个人都差一口气。**
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402

N_XIU = 5000           # 灵盛期一片大陆的修士数（10.7 万人的图上 1570，按 1/10 放大）


class Fate(Plugin):
    NAME = 'fate'
    TITLE = '资质与命运 · 中间层不是空的'
    ORDER = 7
    NEEDS = ('消耗', '资质', '分配', '机缘', '潮汐', '突破', '境界')

    def run(self, ctx):
        ld = ctx.defs
        use = {r.s('境界'): (float(r.s('维持块')), float(r.s('满额块'))) for r in ld.t['消耗'].rows}
        zz = [(r.s('品'), float(r.s('占比')), float(r.s('每石进度'))) for r in ld.t['资质'].rows]
        fp = [(r.s('层'), float(r.s('占比')), float(r.s('拿走比'))) for r in ld.t['分配'].rows]
        ji = {r.s('项'): float(r.s('值')) for r in ld.t['机缘'].rows}
        tide = ld.t['潮汐'].rows
        tupo = {r.s('从'): (r.s('到'), float(r.s('要石')), float(r.s('成率')))
                for r in ld.t['突破'].rows}
        span = {r.s('境界'): float(r.s('寿元')) for r in ld.t['境界'].rows}

        best = max(tide, key=lambda r: float(r.s('年产块')))
        P = float(best.s('年产块'))

        print()
        print('  【一】先改一个错：满额不是生存')
        print()
        print('    %-4s %9s %9s %6s' % ('境界', '维持块', '满额块', '倍数'))
        print('    ' + '-' * 32)
        for lv in ('炼气', '筑基', '金丹', '元婴'):
            keep, full = use[lv]
            print('    %-4s %9.0f %9.0f %6.1fx' % (lv, keep, full, full / keep))
        print()
        print('    **元婴到顶了，不需要再往上走。**')
        print('    所以 10 个元婴吃的是 6000×10 = 60000，不是 18250×10。')
        print('    上一版按满额算，一下就吃掉了 91% 的产出 —— 那是"十个正在冲顶的元婴"，')
        print('    不是"十个已经站在顶上的元婴"。**站上去的人反而最省。**')
        print()

        print('  【二】再改一个错：分配不是平均')
        print()
        print('    %-4s %7s %6s %10s %8s %s'
              % ('层', '人数', '拿走', '人均块', '倍数', '谁在里面'))
        print('    ' + '-' * 64)

        layers = []
        for name, share, take in fp:
            n = N_XIU * share
            got = P * take
            per = got / n if n else 0
            layers.append((name, n, take, per))
            print('    %-4s %7.0f %5.0f%% %10.0f %8.1f %s'
                  % (name, n, take * 100, per, per / 18.0,
                     {'顶': '掌门、长老、天才、世家子',
                      '中': '内门弟子、有背景的、会钻营的',
                      '底': '外门、散修、杂役出身的'}.get(name, '')))
        print()
        print('    「倍数」= 人均块 ÷ 炼气满额 18 石。**底层 0.6 倍，只有满额的 58%。**')
        print('    这就是"中间层"：225 个筑基、4750 个炼气，满满当当，')
        print('    **只是每一个人都拿不到那个"够一口气"的数。**')
        print()

        print('  【三】资质是乘法，不是加法')
        print()
        print('    %-4s %7s %10s %12s %s' % ('品', '占比', '每石进度', '底层年进度', '达到 180 石要'))
        print('    ' + '-' * 58)
        low_per = layers[-1][3]
        target = tupo['炼气'][1]
        rate = tupo['炼气'][2]
        span_lq = span['炼气']
        for name, share, mult in zz:
            per_year = low_per * mult
            years = target / per_year if per_year else 999
            print('    %-4s %6.0f%% %10.2f %12.2f 攒 %3.0f 年'
                  % (name, share * 100, mult, per_year, years))
        print()
        print('    底层 4750 人里：上品 5%（238 人）、中品 25%（1188 人）、下品 70%（3324 人）。')
        print('    炼气冲筑基要 %.0f 石、成率 %.0f%%，寿元 %.0f 年。' % (target, rate * 100, span_lq))
        print()
        print('    但"期望 20 次"是算术，不是人生。失败要付代价：')
        for tag, mult in (('上品', 1.00), ('中品', 0.60), ('下品', 0.30)):
            per = low_per * mult
            yrs = target / per
            tries = int(span_lq / (yrs + 10))
            if tries > 3:
                tries = 3
            p_hit = (1 - (1 - rate) ** tries) * 100
            print('    %s：攒 %.0f 年冲一次，失败减寿 10 年 → 寿元内只能试 %d 次，中签 %.1f%%'
                  % (tag, yrs, tries, p_hit))
        print()
        print('    **炼气一辈子只给两三次机会。**')
        print('    那个 1140 年的算法是把"失败"当成不花钱的重来，')
        print('    可突破表写着：经脉受损、寿减十年。**时间不是无限续的。**')
        print('    （成率本身还要再过七道条件，见 `gate`。）')
        print()

        print('  【四】中间层到底有多少人')
        print()
        top_n = layers[0][1]
        mid_n = layers[1][1]
        low_n = layers[2][1]
        print('    顶层 %.0f 人，人均 %.0f 石 → 够 %.1f 个炼气满额，够冲元婴'
              % (top_n, layers[0][3], layers[0][3] / 18.0))
        print('    中层 %.0f 人，人均 %.0f 石 → %.1f 倍炼气满额，冲筑基只要 %.1f 年攒一次'
              % (mid_n, layers[1][3], layers[1][3] / 18.0, target / layers[1][3]))
        print('    底层 %.0f 人，人均 %.1f 石 → 只有 %.0f%% 满额'
              % (low_n, layers[2][3], layers[2][3] / 18.0 * 100))
        print()
        print('    **中层冲筑基：攒 %.1f 年一次，试 %.0f 次，共 %.0f 年。寿元 %d —— 轻松。**'
              % (target / layers[1][3], 1 / rate, target / layers[1][3] / rate, span_lq))
        print('    所以这一层是实打实存在的，而且人数是顶层的九倍。')
        print()
        print('    上一版说"中间层是空的"，是因为我只算了"按满额平均分"。')
        print('    按满额平均：200000 ÷ 10 元婴 = 剩下 1.75 万，只够 96 个筑基。')
        print('    按真实：元婴不吃满额，底层不吃满额，**中间那一层就浮出来了。**')
        print()

        print('  【五】机缘：那千分之一的人')
        print()
        for k in ('遇传承', '传承量', '遇贵人', '贵人量', '掉秘境', '秘境量'):
            if k in ji:
                print('    %-4s %.4g' % (k, ji[k]))
        print()
        ch = ji['遇传承'] * low_n
        gift = ji['传承量']
        shots = gift / target
        odds = 1 - (1 - rate) ** shots
        print('    底层 %.0f 人 × 千分之一 = **%.1f 个人会遇到传承。**' % (low_n, ch))
        print('    一次 %.0f 块 = 够他冲 %.1f 次筑基（每次要 %.0f 石）。' % (gift, shots, target))
        print('    冲 %.0f 次的中签率合计 %.0f%%。**也就是说：撞上一次传承，他有一成机会。**'
              % (shots, odds * 100))
        print()
        print('    要稳上筑基，得撞上 %d 次传承 —— **一个人的一生里，这不可能。**'
              % round(1 / odds))
        print('    所以传承不是"改变命运"，是**"让他看见门"**。')
        print('    看见了门，然后死在门口 —— 这才是这个世界的常态。')
        print()
        print('    而掉进秘境的：%.0f 人 × 万分之一 = %.2f 个人。'
              % (low_n, ji['掉秘境'] * low_n))
        print('    **一片大陆上，可能一个人都没有。**')
        print('    所以"主角掉秘境"这件事，在世界尺度上是万分之一 ——')
        print('    **也就是说它每万年发生不到一次。**')
        print()
        print('    这才是"命运"在这个世界里的位置：')
        print('    **它不是平均分配的好运，是极少数人拿走全部意外。**')
        print('    剩下的人不是没运气，是**运气来的时候，他已经五十岁了。**')

    def _f(self, s, d=0.0):
        try:
            return float(s)
        except (TypeError, ValueError):
            return d