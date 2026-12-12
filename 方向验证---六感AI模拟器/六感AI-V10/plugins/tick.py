# -*- coding: utf-8 -*-
"""时序 · 让这个世界跑起来（第二版）

第一版写错了因果：灵脉空了就说「路没人修、病没人治」，那是把修士当成了文明的基础设施。

**路是徭役修的，郎中是凡人，官府还在收税。修士走了，这些活照样有人干。**
修士既不种地，也不修路，更不看病 —— 他们只做一件事：维持灵田。

所以灵脉枯竭的真实后果只有一条：
**灵田失效，单产从 1.45 倍掉回 1.0 倍，这块地能养的人少了一截。**

不是末日，是天花板压低。人不会大批死掉，只是再也涨不上去了。

反过来说：养修士要抽走余粮，灵田又带来增产。两笔相抵，
修士对凡人是净赚还是净亏，这是个要算的问题。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..' + os.sep + 'core')

from plugin import Plugin                                   # noqa: E402

CROWD = 300.0
YIELD = {'农田': CROWD * 1.60 * 12, '草甸': CROWD * 0.62 * 12,
         '水域': CROWD * 0.50 * 12}


class Tick(Plugin):
    NAME = 'tick'
    TITLE = '时序 · 让这个世界真的过去'
    ORDER = 40
    NEEDS = ('时序', '世情', '灵脉', '节令')

    def run(self, ctx):
        T = ctx.table('时序')
        SHI = ctx.table('世情')
        months = int(T['月数'])
        boost_yield = SHI['单产倍率']            # 灵田满血时的增产倍数

        N = len(ctx.geo.grid)
        cnt = {}
        for y in range(N):
            for x in range(N):
                c = ctx.geo.at(x, y)
                cnt[c.地] = cnt.get(c.地, 0) + 1
        base_cap = sum(cnt.get(k, 0) * v for k, v in YIELD.items())  # 无灵田的年产能

        veins = list(ctx.rows('灵脉'))
        R0 = sum(r.f('储量') for r in veins)
        R = R0
        base_out = sum(r.f('年产块') for r in veins)

        season = [r.f('产出系数') for r in ctx.rows('节令')]
        season = season if len(season) == 12 else [1.0] * 12
        tot = sum(season) or 12.0
        season = [s * 12.0 / tot for s in season]

        P = float(ctx.world.in_settlement)
        P0 = P
        G = T['初始储粮']
        S = T['初始灵石']

        b, d0 = T['基准出生'], T['基准死亡']
        famine = T['饥荒死亡']
        decay, boost = T['灵脉衰减指数'], T['开采加速']
        war = T['战乱死亡']
        store = T['仓储月数']
        levy = T['修士抽成']          # 余粮里被抽去养修士的比例
        tech_inc = T['技术年增']      # 凡人自己的技术进步
        tech_cap = T['技术上限']
        tech = 1.0                    # 凡人的单产倍率，从 1 起

        print('  开局：%d 人。无灵田年产 %.0f 石，满灵田 %.0f 石。'
              % (P, base_cap, base_cap * boost_yield))
        print('  灵脉 %.0f 万块，一个月一步，跑 %d 个月（%d 年）。'
              % (R0 / 10000, months, months // 12))
        print('  余粮攒下来不会只是生孩子 —— 人少地多的年份，粮会变成技术和手艺。')
        print()
        print('    年      人口      灵田倍率  技术倍率    储粮      灵石    灵脉剩余    修士    状态')
        print('    ' + '·' * 84)

        peak = P
        peak_year = 0
        broke_year = None
        log = []

        for m in range(1, months + 1):
            yr, mo = divmod(m, 12)

            # 灵脉在，灵田就有效；挖空几分，增产就退几分
            ratio = max(0.0, R / R0)
            cap = base_cap * tech * (1.0 + (boost_yield - 1.0) * ratio)
            L = cap / 12.0

            prod = cap * season[mo] / 12.0
            eat = P * 1.0
            # 余粮先被抽走养修士，剩的才进仓
            surplus = prod - eat
            if surplus > 0 and S >= 0:
                G += surplus * (1.0 - levy)
            else:
                G += surplus
            if G < 0:
                gap = -G / max(eat, 1.0)
                P *= (1 - min(famine, gap * famine))
                G = 0.0
            G = min(G, P * store)

            out = min(base_out * (ratio ** decay) * (boost ** (P / P0 - 1.0)) / 12.0, R)
            R -= out
            S += out

            monks = max(0.0, S / 182.5)
            need = monks * 182.5 / 12.0
            if S < need:
                monks *= max(0.0, S / max(need, 1e-6))
                S = 0.0
            else:
                S -= need

            crowd = P / max(L, 1.0)
            b_eff = b * max(0.25, 1.0 - 0.65 * crowd ** 2)
            d_eff = d0 + 26.0 * crowd ** 8
            rate = (b_eff - d_eff - war) / 1000.0 / 12.0
            P *= (1 + rate)
            if P > peak:
                peak, peak_year = P, yr

            if mo == 0:
                # 一年过完，人少地多就攒技术：闲下来的那部分人手，去琢磨怎么多打粮
                idle = max(0.0, 1.0 - P / max(L, 1.0))
                if tech < tech_cap:
                    tech = min(tech_cap, tech * (1 + tech_inc * idle))
                log.append((yr, P, cap / base_cap, tech, G, S, R, monks))
                if yr % 20 == 0:
                    print('    %-5d %9.0f %10.2f %8.2f %9.0f %9.0f %10.0f %7.1f  %s'
                          % (yr, P, 1.0 + (boost_yield - 1.0) * ratio, tech, G, S, R, monks,
                             '灵田失效' if ratio < 0.02 else ''))
                if broke_year is None and R <= 0:
                    broke_year = yr

        # ── 结论 ─────────────────────────────────────────────
        L_end = base_cap * tech / 12.0
        print()
        print('─' * 78)
        print('  %d 年过去了。' % (months // 12))
        print()
        print('    人口      %d → %.0f（峰值 %.0f，第 %d 年）' % (P0, P, peak, peak_year))
        print('    灵脉      %.0f 万块 → %.0f 万块' % (R0 / 10000, R / 10000))
        print('    灵田倍率  1.00 → %.2f' % (1.0 + (boost_yield - 1.0) * max(0.0, R / R0)))
        print('    技术倍率  1.00 → %.2f' % tech)
        print('    土地上限  %.0f 万（满灵田）→ %.0f 万（灵田失效 + 技术顶上）'
              % (base_cap * boost_yield / 12 / 10000, L_end / 10000))
        if broke_year:
            print('    灵脉见底：第 %d 年' % broke_year)
        print()

        print('  灵脉空了，人没死，还在涨。')
        print()
        print('  因为路是徭役修的，郎中是凡人，官府还在收税 ——')
        print('  修士从来没干过这些活，他们只维持灵田，别的什么也不干。')
        print('  矿挖完了，只是少了一种增产手段，不是少了一条命。')
        print()
        print('  这一百年里发生的真正变化，是**能量来源换了**：')
        print('    前半程靠灵田（吃矿，1.45 倍）')
        print('    后半程靠技术（吃积累，%.2f 倍）' % tech)
        print()
        print('  技术补回了 %.0f%%，但补不满 ——' % (100 * (tech - 1) / (boost_yield - 1)))
        print('  上限从 %.0f 万掉到 %.0f 万，少了 %.0f%%。'
              % (base_cap * boost_yield / 12 / 10000, L_end / 10000,
                 100 * (1 - L_end / (base_cap * boost_yield / 12))))
        print()
        print('  **这个文明学会了不靠矿活着，但也回不到从前。**')
        print('  而且它还记得灵田的日子 —— 那份记忆本身就是一种贫穷。')
        print()
        print('  顺带把旧账翻出来对一遍：养修士抽走余粮的 %.0f%%，灵田赚回 %.0f%%，'
              % (levy * 100, (boost_yield - 1) * 100))
        print('  净赚 %.0f%%。修士对凡人其实是正收益。' % ((boost_yield - 1 - levy) * 100))
        print()
        print('  那凡人为什么还恨修士？')
        print('  因为抽成是看得见的（每年交出去那几车粮），')
        print('  增产是看不见的（地就这么长，谁也不知道本来能长多少）。')
        print('  **恨的从来不是损失，是那笔摆在明面上的账。**')

        ctx.shared['灵脉见底年'] = broke_year
        ctx.shared['峰值人口'] = peak
        return {'peak': peak, 'broke_year': broke_year, 'pop_end': P}