# -*- coding: utf-8 -*-
"""role · 宗职 —— 一个组织怎么分石头

`宗职` 表 10 行：掌门 1825 石、长老 182 石、执事 18 石。
`宗规模` 表 4 行：中宗 180 人，年耗 9800 石。

表上写着"年耗石"。**真问题是：这些石头从哪来，分给谁，谁不修炼。**

一条硬规矩：**管事的人不修炼。** 宗职表里"管事=1"的三行（掌门、执事、库房），
他们的年耗全是纯支出 —— 不产修为，只产秩序。

所以一个宗门的规模，不是被"想收多少人"决定的，
是**被"养得起几个不修炼的人"决定的**。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402


class Role(Plugin):
    NAME = 'role'
    TITLE = '宗职 · 一个组织怎么分石头'
    ORDER = 45
    NEEDS = ('宗职', '宗规模', '灵脉')

    def run(self, ctx):
        ld = ctx.defs
        zhi = ld.t['宗职']
        gui = ld.t['宗规模']
        mai = ld.t['灵脉']

        print()
        print('  【一】谁在管事，管事的人吃多少')
        print()
        print('    %-4s %-4s %6s %8s %6s %s' % ('职', '类', '占脉%', '年耗石', '管事', '约束'))
        print('    ' + '-' * 58)

        manage_cost = 0.0
        manage_n = 0
        for r in zhi.rows:
            g = r.s('管事')
            cost = float(r.s('年耗石'))
            if g == '1':
                manage_cost += cost
                manage_n += 1
            print('    %-4s %-4s %6s %8s %6s %s'
                  % (r.s('职'), r.s('类'), r.s('占脉%'), r.s('年耗石'), g, r.s('约束')))

        print()
        print('    管事岗位 %d 个，年耗 %.0f 石。' % (manage_n, manage_cost))
        print('    **这几个位置吃掉的钱，等于好几个金丹的修为。**')
        print('    他们不是不干活 —— 是干的是"让宗门还存在"的活，不产修为。')
        print()

        print('  【二】四个规模，账对不对得上')
        print()
        print('    %-4s %5s %5s %5s %5s %8s %7s %9s'
              % ('规模', '人数', '金丹', '筑基', '炼气', '年耗石', '人均', '不产修%'))
        print('    ' + '-' * 56)

        for r in gui.rows:
            n = float(r.s('人数'))
            jd = float(r.s('金丹'))
            zj = float(r.s('筑基'))
            lq = float(r.s('炼气'))
            need = float(r.s('年耗石'))
            calc = jd * 1825 + zj * 182 + lq * 18
            extra = need - calc
            print('    %-4s %5.0f %5.0f %5.0f %5.0f %8.0f %7.0f %8.0f%%'
                  % (r.s('规模'), n, jd, zj, lq, need, need / n,
                     max(0.0, extra) / need * 100))
        print()
        print('    「不产修%」= (总耗 − 按境界算出的修为耗) ÷ 总耗。')
        print('    差的那部分花在长辈供养、阵法维持、法器修补、往来人情上 —— 全是维持成本。')
        print('    **小宗最惨：** 二十个弟子养一个宗门的架子，摊在那一个架子上的石头，')
        print('    比他们自己修炼用的多好几倍。**这就是小宗长不大的原因 —— 不是没人，是摊不开。**')
        print()

        print('  【三】石头从哪来 —— 灵脉够不够')
        print()
        prod = []
        for r in mai.rows:
            try:
                y = float(r.s('年产块'))
            except (KeyError, ValueError):
                continue
            prod.append((r.s(mai.cols[0]), r.s('阶'), y))

        for name, jie, y in prod:
            print('    %-6s %-4s 年产 %6.0f 块' % (name, jie, y))
        total = sum(y for _, _, y in prod)
        print('    ' + '-' * 40)
        print('    全图合计年产 %.0f 石' % total)
        print()

        need_super = None
        for r in gui.rows:
            if r.s('规模') == '超级宗':
                need_super = float(r.s('年耗石'))
        if need_super:
            print('    超级宗一年要 %.0f 石 —— **全图所有灵脉加起来才 %.0f 石。**' % (need_super, total))
            print('    也就是说：这个图上根本长不出超级宗，不是没有野心，是没有石头。')
            print()

        print('  【四】结论：规模是被"不修炼的人"卡住的')
        print()
        print('    中宗 180 人，年耗 9800 石。一条二阶脉年产 5000-6000 石。')
        print('    **一个中宗至少要占两条脉，或者收凡人的租。**')
        print()
        print('    而宗职表里 %d 个管事位置，年耗 %.0f 石 —— 占一个中宗总耗的 %.0f%%。'
              % (manage_n, manage_cost, manage_cost / 9800 * 100))
        print('    这 %.0f%% 一分修为都不产。**所以一个宗门想扩编，先扩的不是弟子，是管事。**'
              % (manage_cost / 9800 * 100))
        print('    管事不扩，弟子多了没人管；管事扩了，石头又不够。')
        print('    这就是那道卡死的墙：**不是打不过别人，是自己养不起自己。**')
        print()
        print('    也解释了为什么"修仙王朝不存在"：')
        print('    朝廷要的是一个不修炼的官僚层，宗门要的是一个能修炼的弟子里；')
        print('    两者的石头，是同一批石头。')

    def _f(self, s, d=0.0):
        try:
            return float(s)
        except (TypeError, ValueError):
            return d