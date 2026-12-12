# -*- coding: utf-8 -*-
"""缺口 · 空着的位置一定有人来填，问题是他填得起吗

上一版把「病没人治」「路没人修」当成结论写在账上，好像这世上有个洞就永远在那。

这是最不像人的一种假设。

**病没人治，那就是一个行业缺口，就是一个暂时的铁饭碗 —— 一定有人去钻研。**
**路没人修，那就稍微修一修收过路费；或者修一修，当业绩上报。**

所以这一版要做的是：把每个缺口当成一个位置，
算出 需要几个人、够格的有几个、现在有几个、进去的人一年挣多少、
这个铁饭碗能端几年 —— 以及，为什么明明挣钱还是空着。

最后一条才是真问题。空位长期空着，只有两种可能：
一是没人看见（读书人少，看不见）；
二是看见了，但进去的代价高于收益（学十年，家里先饿死）。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402


WAGE = 0.08       # 一个工日折几两银。农夫年入 25 两 / 300 工日
LIT = 0.05        # 识字率。乱世，二十个里没有一个
FARM = 25.0       # 农夫年收入，是所有"值不值"的标尺
RICH = 0.08       # 供得起十年脱产的家庭比例
UPKEEP = 0.10     # 年维护 = 一次大修成本的十分之一


class Niche(Plugin):
    NAME = 'niche'
    TITLE = '缺口 · 空位一定有人来填'
    ORDER = 60
    NEEDS = ('缺口', '工程', '聚落')

    def run(self, ctx):
        ld = ctx.defs
        pop = sum(int(float(r.s('人口'))) for r in ld.t['聚落'].rows)
        gap = ld.t['缺口']
        eng = ld.t['工程']

        print()
        print('  全图 %d 口。识字率按 %.0f%% 算（乱世，二十个里没有一个）。' % (pop, LIT * 100))
        print('  标尺：农夫一年挣 %.0f 两。' % FARM)
        print()

        # ── 一、每个缺口需要几个人、现在有几个 ──────────────────
        print('    缺口    年人次      需要    现有    缺    满负荷年收  实收   几倍农夫')
        print('    ' + '─' * 74)

        rows = []
        for r in gap.rows:
            name = r.s('缺口')
            need_rate = float(r.s('年需求'))
            price = float(r.s('单价两'))
            per = float(r.s('每人年接'))
            supply_rate = float(r.s('供给')) / 10000.0

            visits = need_rate * pop
            need = visits / per
            have = supply_rate * pop
            miss = need - have
            market = visits * price
            full = per * price                      # 一个人接满能挣多少
            # 实收：市场按人头分，但超负荷最多只能把价抬到满负荷的 1.5 倍
            real = min(market / max(have, 1.0), full * 1.5)
            rows.append((name, visits, need, have, miss, real, r))

            print('    %-6s %8.0f %9.1f %8.1f %7.1f %11.0f %7.0f %9.1f'
                  % (name, visits, need, have, miss, full, real, real / FARM))

        # ── 二、空位为什么空着 ────────────────────────────────
        print()
        print('  ▸ 空位为什么空着')
        print()
        print('  挣钱的位置空着，只有两种原因：看不见，或者进不去。')
        print()

        for name, visits, need, have, miss, income, r in rows:
            if miss <= 0:
                continue
            lit = float(r.s('要识字')) > 0
            tech = float(r.s('要技'))
            cap = float(r.s('要本钱'))

            # 够格池：识字是硬闸，技是第二道，本钱是第三道
            pool = pop
            if lit:
                pool *= LIT
            # 技按人物模板的分布估：技≥0.4 约六成，≥0.55 约四成，≥0.7 约两成
            pool *= 0.60 if tech <= 0.40 else (0.40 if tech <= 0.55 else 0.20)
            # 本钱：一年能攒下的钱，够不够交学费/买工具
            pool *= min(1.0, FARM * 5.0 / max(cap * 20.0, 1.0))

            learners = pool * RICH * 0.1     # 真去学的，还得家里供得起十年脱产

            print('    %s —— 缺 %.1f 个。' % (name, miss))
            print('      门槛三道：%s%s本钱 %.0f 两'
                  % ('要识字，' if lit else '', '要技 %.2f，' % tech, cap))
            print('      这 %d 口人里，够格的只有 %.0f 个（识字 %.0f%% × 技 × 出得起本钱）'
                  % (pop, pool, LIT * 100 if lit else 100))
            print('      真去学的一年 %.1f 个 —— %s'
                  % (learners,
                     '补得上。' if learners >= miss else '补不上。缺 %.1f 个，一年只出 %.1f 个。' % (miss, learners)))
            print()

        # ── 三、铁饭碗能端几年 ───────────────────────────────
        print('  ▸ 铁饭碗能端几年')
        print()
        print('  先占住位置的人，端的是名声，不是手艺。')
        print('  后来者手艺一样好也没用 —— 病人只认那个治好的。')
        print()

        for name, visits, need, have, miss, income, r in rows:
            if income < FARM * 1.2:
                continue
            # 建名声要几年：名医十年，稳婆五年，先生二十年
            build = 10 if name in ('小病', '外伤') else (5 if name == '难产' else 20)
            premium = income - FARM
            print('    %-6s 年收 %.0f 两（比农夫多 %.0f 两）' % (name, income, premium))
            print('           后来者要 %d 年才能建起名声。这 %d 年里，先入者白拿 %.0f 两。'
                  % (build, build, premium * build))
            print('           —— 这就是"铁饭碗"的真名：**名声租金**。')
            print()

        # ── 四、路 ────────────────────────────────────────────
        print('  ▸ 路：修得好不好，看它能不能收钱')
        print()
        print('  一工日 %.2f 两，年维护按一次大修成本的 %.0f%% 摊。' % (WAGE, UPKEEP * 100))
        print()
        print('    工程    产权  质量   实际流量   年收费   年维护    净')
        print('    ' + '─' * 66)

        for r in eng.rows:
            name = r.s('工程')
            full = float(r.s('满流量'))
            good = float(r.s('好修工')) * (10 if r.s('基数') == '百里' else 1)
            toll = float(r.s('收费两'))
            owner = r.s('产权')
            q = float(r.s('稳态质量'))

            flow = full * q
            income = 0.0 if owner == '官' else flow * toll
            cost = good * WAGE * UPKEEP
            net = income - cost

            print('    %-6s %-4s %5.2f %9.0f %8.1f %8.1f %7.1f  %s'
                  % (name, owner, q, flow, income, cost, net,
                     '靠徭役和税填' if net < 0 else '维持得住'))

        print()
        print('  三点：')
        print()
        print('  1. **质量不是修出来的，是收出来的。**')
        print('     渡口 0.92、木桥 0.88 —— 因为收钱的人最怕桥塌。')
        print('     官道 0.55 —— 因为修它的人一分钱收不到，只拿报账差价。')
        print('     这不是贪，是**没有收入的地方，投入一定不足**。')
        print()
        print('  2. **官道净亏，但社会离不了它。**')
        print('     靠徭役和税硬撑，撑到 0.55 就是极限。')
        print('     驿道 0.75，因为它传的是军令，断了要掉脑袋 —— 考核指标落在谁头上，')
        print('     哪条路就修得好。')
        print()
        print('  3. **只要允许承包，路马上就平了。**')
        print('     官道若把收费权卖给商人：修到 0.9，年入 3000×0.9×0.02 ≈ 54 两，')
        print('     改造一次 32 两，一年回本 —— 商人肯出 %.0f 两买这个权（十二年回本算）。'
              % (3000 * 0.9 * 0.02 * 12))
        print('     官府本来在这条路上收一百年也收不到一分钱，所以一定卖。')
        print()
        print('  **路烂不是没钱，是修的人收不到费；一给收费权，几个月就平。**')
        print('  这就是"当业绩上报"的经济学：考核的是修了几里，不是路好不好走。')
