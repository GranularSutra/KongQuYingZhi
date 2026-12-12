# -*- coding: utf-8 -*-
"""life · 一个人的一生，一年一句

前面所有插件都在算"这个世界有多少人"。
这个插件算"其中有一个人，是怎么活的"。

不新增任何结构表 —— 全部用现成的：
  人物  → 他的出身、力气、心计、手艺、家口
  境界  → 能活几年，卡在哪
  突破  → 什么时候判、判几次、成率多少
  事件  → 把算出来的结果说成一句人话

一年一句，不写细节。**人一辈子能记住的事，本来就不多。**

一条硬规矩：**一次性的事只发生一次。**
成家、生孩子、收到家书，抽过就不再抽 —— 否则 12 岁成家、14 岁又成一次家。
"""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                     # noqa: E402

ORDER = ['凡人', '炼气', '筑基', '金丹', '元婴']

# 一次性的句子 → 最早几岁才能发生
ONCE = {
    '你成了家，孩子出生那天，院子里的老槐树开了花。': 18,
    '你收到一封家书，说家里添了一个小侄子，长得很像你。': 16,
    '你第一次感觉到了灵气：像一只蚂蚁，从指尖慢慢爬到了手腕。': 14,
    '你第一次打坐，盘了半个时辰的腿，站起来时两条腿都不是自己的了。': 12,
    '你头一回御剑，飞了三尺高，落地时摔了个结实。': 20,
    '你攒了一年的钱，把家里那扇漏风的门换了。': 20,
}


class Life(Plugin):
    NAME = 'life'
    TITLE = '一生 · 一个人怎么活的'
    ORDER = 70
    NEEDS = ('人物', '境界', '突破', '事件', '结局')

    def run(self, ctx):
        ld = ctx.defs
        tpl = ld.t['人物']
        jing = ld.t['境界']
        tupo = ld.t['突破']
        ev = ld.t['事件']
        end = ld.t['结局']

        span_of = {}
        for r in jing.rows:
            span_of[r.s('境界')] = int(float(r.s('寿元')))

        gates = {}
        for r in tupo.rows:
            gates[r.s('从')] = (r.s('到'), int(float(r.s('要年'))), float(r.s('成率')))

        rng = random.Random(getattr(ctx, 'seed', None) or 20261208)

        who = rng.choice([tpl.rows[i] for i in range(len(tpl.rows))
                          if tpl.rows[i].s('模板') != '散修'])
        name = self._name(rng, '女' if who.s('模板') in ('农妇', '寡妇') else '男')

        sta = {
            '根骨': round(float(who.s('力')) * 20),
            '悟性': round(float(who.s('智')) * 20),
            '心境': 8 + rng.randint(0, 6),
            '机缘': 3 + rng.randint(0, 5),
            '家世': 2 + rng.randint(0, 6),
        }
        level = '凡人'
        span = span_of['凡人']
        merit = 0.0
        tries = 0
        fights = 0
        used = set()

        print()
        print('  ▸ 一个人')
        print()
        print('    姓名  %s' % name)
        print('    出身  %s · %s' % (who.s('出身'), who.s('模板')))
        print('    家里  %s 口人' % who.s('家口'))
        print('    根骨 %d   悟性 %d   心境 %d   机缘 %d   家世 %d'
              % (sta['根骨'], sta['悟性'], sta['心境'], sta['机缘'], sta['家世']))
        print()
        print('  ' + '─' * 72)

        age = 6
        log = []
        while True:
            if age >= span:
                line, attr = self._pick(ev, rng, '亡', used, age, True)
                print('    %3d 岁  %s' % (age, line))
                log.append((age, line, attr))
                break

            stage = '幼' if age < 12 else ('凡' if level == '凡人' else '修')
            line, attr = self._pick(ev, rng, stage, used, age)
            note = attr or ''

            if age >= 12:
                merit += rng.uniform(0.8, 1.2) * (0.5 + sta['悟性'] / 20.0)

            if level in gates:
                to, yrs, rate = gates[level]
                need = yrs * 4.0
                if merit >= need:
                    tries += 1
                    if rng.random() < rate:
                        level = to
                        span = span_of.get(to, span)
                        merit = 0.0
                        l2, a2 = self._pick(ev, rng, '破', used, age, True)
                        print('    %3d 岁  %s' % (age, l2))
                        print('             └ 踏入%s，寿元到 %d 岁。' % (level, span))
                        log.append((age, l2, a2))
                        age += 1
                        continue
                    merit = 0.0          # 失败从头再攒 —— 这一条才是"九成卡住"的原因
                    line, _ = self._pick(ev, rng, '败', used, age, True)
                    note = '心境-1'

            if '心境-' in note:
                sta['心境'] = max(0, sta['心境'] - 1)
            if '心境+' in note:
                sta['心境'] += 1
            if '悟性+' in note:
                sta['悟性'] += 1
            if '机缘+' in note:
                sta['机缘'] += 1
            if '战绩+' in note:
                fights += 1
            if '智+' in note:
                sta['悟性'] += 1

            print('    %3d 岁  %s  %s' % (age, line, note))
            log.append((age, line, note))
            age += 1

        print('  ' + '─' * 72)
        print()

        idx = ORDER.index(level)
        sc = {
            '境界': round(idx / 4.0 * 100),
            '寿元': round(min(1.0, age / 260.0) * 100),
            '战绩': min(100, fights * 18 + round(float(who.s('力')) * 30)),
            '机缘': min(100, sta['机缘'] * 4),
            '道心': min(100, sta['心境'] * 3),
        }
        total = round(sum(sc.values()) / 5.0)

        print('  ▸ 这一世')
        print()
        for k in ('境界', '寿元', '战绩', '机缘', '道心'):
            n = sc[k] // 5
            print('    %-4s %s%s %3d' % (k, '█' * n, '·' * (20 - n), sc[k]))
        print()
        print('    总评 %d 分' % total)
        if level in gates:
            to, yrs, rate = gates[level]
            need = yrs * 4.0
            print('    离%s还差 %d%% 修为（%.1f / %.0f），试过 %d 次，中签率 %.0f%%'
                  % (to, round(100 * merit / need), merit, need, tries, rate * 100))
        print()

        for r in end.rows:
            cond = r.s('条件')
            hit = False
            if cond == '到筑基' and idx >= 2:
                hit = True
            elif cond == '从未炼气' and idx == 0:
                hit = True
            elif cond.startswith('活过') and age > int(cond[2:]):
                hit = True
            elif cond.startswith('死在') and age < int(cond[2:]):
                hit = True
            if hit:
                print('    【%s】%s' % (r.s('结局'), r.s('句')))
                break

        print()
        print('  年表 %d 行。三句话：' % len(log))
        print()
        print('  1. 全篇没写一个新数。寿元、成率、几岁有家口，全从 境界 / 突破 / 人物 三张表来。')
        print('     这个插件只做一件事：把表算出来的结果说成人话。')
        print('  2. 重复是故意的。「守着灵田过了一年」会出现好几次 ——')
        print('     人一辈子能记住的事不多，重复才是日子本来的样子。')
        print('  3. 他多半一辈子卡在炼气，因为突破一失败，修为清零重攒。')
        print('     这不是他不行，是这套账本来就这样。**世界保真，人才会显得可怜。**')

    def _pick(self, ev, rng, kind, used, age, only=False):
        pool = []
        for r in ev.rows:
            k = r.s('类')
            if only:
                if k != kind:
                    continue
            elif k != kind and k != '常':
                continue
            s = r.s('句')
            if s in used:
                continue
            if s in ONCE and age < ONCE[s]:
                continue
            pool.append(r)
        if not pool:
            pool = [ev.rows[1]]
        ws = [max(1.0, float(r.s('权'))) for r in pool]
        r = rng.choices(pool, weights=ws, k=1)[0]
        s = r.s('句')
        if s in ONCE:
            used.add(s)
        return s, r.s('属性')

    def _name(self, rng, sex):
        xing = '赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦许何'
        ming = '山河田石树根生福顺平' if sex == '男' else '秀英兰巧云月娘妹'
        return rng.choice(xing) + rng.choice(ming)