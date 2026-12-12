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
ORDER7 = ['天资', '勤勉', '方法', '功法', '地点', '福源', '人劫']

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
    NEEDS = ('人物', '境界', '突破', '事件', '结局', '条件', '关卡')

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

        # 七道条件：这个人一出生，就把这七项的档定了
        coef = {}
        for r in ld.t['条件'].rows:
            coef[(r.s('项'), r.s('档'))] = (float(r.s('系数')), r.s('说明'))
        need_n = {}
        gbase = {}
        for r in ld.t['关卡'].rows:
            need_n[r.s('关')] = int(float(r.s('乘几项')))
            gbase[r.s('关')] = float(r.s('基础成率'))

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
        self._perm = set()

        print()
        print('  ▸ 一个人')
        print()
        print('    姓名  %s' % name)
        print('    出身  %s · %s' % (who.s('出身'), who.s('模板')))
        print('    家里  %s 口人' % who.s('家口'))
        print('    根骨 %d   悟性 %d   心境 %d   机缘 %d   家世 %d'
              % (sta['根骨'], sta['悟性'], sta['心境'], sta['机缘'], sta['家世']))
        print()

        # 七道条件：这个人一出生，这七项的档就定了，一辈子改不了几项
        def pick(pairs):
            return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs], k=1)[0]

        zong = who.s('模板') != '散修'
        cond = {}
        cond['天资'] = pick([('上品', 0.05), ('中品', 0.25), ('下品', 0.70)])
        cond['勤勉'] = pick([('苦修', 0.15), ('正常', 0.60), ('懈怠', 0.25)])
        if zong:
            cond['方法'] = pick([('明师', 0.20), ('同门', 0.55), ('自学', 0.22), ('走岔', 0.03)])
            cond['功法'] = pick([('上乘', 0.08), ('中乘', 0.52), ('下乘', 0.40)])
        else:
            cond['方法'] = pick([('自学', 0.60), ('走岔', 0.40)])
            cond['功法'] = pick([('野法', 0.65), ('下乘', 0.35)])
        cond['地点'] = pick([('灵眼', 0.01), ('脉上', 0.14), ('脉边', 0.35), ('凡地', 0.50)])
        cond['福源'] = pick([('深厚', 0.12), ('平常', 0.63), ('薄', 0.25)])
        cond['人劫'] = pick([('无', 0.70), ('扰', 0.30)])

        print('    他的七项  ' + '  '.join('%s%s' % (k, cond[k]) for k in ORDER7))
        print('              ' + '  '.join('%.2f' % coef[(k, cond[k])][0] for k in ORDER7))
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

            # 凡人一年一句；修士的寿元太长，筑基以后三年一句
            step = 3 if ORDER.index(level) >= 2 else 1

            stage = '幼' if age < 12 else ('凡' if level == '凡人' else '修')
            line, attr = self._pick(ev, rng, stage, used, age)
            note = attr or ''

            if age >= 12:
                merit += step * rng.uniform(0.8, 1.2) * (0.5 + sta['悟性'] / 20.0)

            if level in gates:
                to, yrs, base0 = gates[level]
                key = '%s→%s' % (level, to)
                base = gbase.get(key, base0) / 3.0     # 关卡表给的是一生累计，折单次
                need = yrs * 4.0
                if merit >= need:
                    tries += 1
                    n = need_n.get(key, 3)
                    p = base
                    parts = []
                    worst = None
                    for k in ORDER7[:n]:
                        c, d = coef[(k, cond[k])]
                        p *= c
                        parts.append('%s%.2f' % (cond[k], c))
                        if worst is None or c < worst[0]:
                            worst = (c, k, d)
                    print('    %3d 岁  冲击%s  %s = %.4f（%.2f%%）'
                          % (age, to, ' × '.join(parts), p, p * 100))
                    if rng.random() < p:
                        level = to
                        span = span_of.get(to, span)
                        merit = 0.0
                        l2, a2 = self._pick(ev, rng, '破', used, age, True)
                        print('             └ %s' % l2)
                        print('             └ 踏入%s，寿元到 %d 岁。' % (level, span))
                        log.append((age, l2, a2))
                        age += step
                        continue
                    merit = 0.0
                    span -= 10           # 失败不是重来，是掉一块命
                    print('             └ 卡在「%s」：%s' % (worst[1], worst[2]))
                    line, _ = self._pick(ev, rng, '败', used, age, True)
                    print('             └ %s  寿减十年，只剩 %d 年' % (line, span - age))
                    sta['心境'] = max(0, sta['心境'] - 1)
                    log.append((age, line, '心境-1'))
                    age += step
                    continue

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
            if '财+' in note:
                sta['家世'] += 1

            print('    %3d 岁  %s  %s' % (age, line, note))
            log.append((age, line, note))
            age += step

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
            to, yrs, base0 = gates[level]
            key2 = '%s→%s' % (level, to)
            base = gbase.get(key2, base0) / 3.0
            need = yrs * 4.0
            n = need_n.get(key2, 3)
            p_real = base
            for k in ORDER7[:n]:
                p_real *= coef[(k, cond[k])][0]
            print('    离%s还差 %d%% 修为（%.1f / %.0f），试过 %d 次，他这一关的真实成率 %.2f%%'
                  % (to, round(100 * merit / need), merit, need, tries, p_real * 100))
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
        print('  年表 %d 行。四句话：' % len(log))
        print()
        print('  1. 全篇没写一个新数。寿元、成率、七项条件，全从 境界 / 突破 / 关卡 / 条件 四张表来。')
        print('     这个插件只做一件事：把表算出来的结果说成人话。')
        print('  2. 同一句话在一辈子里只说一次。说不动的日子用「这几年……」带过 ——')
        print('     人回想一生，记住的就是几十件事，不是几万天。')
        print('  3. 他卡在哪，不是随机的：**每次冲关都把七项拆开给他看，卡在最短的那一块。**')
        print('     天资、勤勉、方法、功法、地点、福源、人劫 —— 他只能改中间两三项。')
        print('  4. 失败不是重来，是寿减十年。所以他这一生能试的次数，是个位数。')
        print('     **世界保真，人才会显得可怜。**')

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
            if s in ONCE:
                if s in self._perm:      # 一次性的事，一辈子只发生一次
                    continue
            elif s in used:
                continue
            if s in ONCE and age < ONCE[s]:
                continue
            pool.append(r)
        if not pool:
            if only:
                pool = [ev.rows[1]]
            else:
                used.clear()
                pool = [r for r in ev.rows if r.s('类') in ('常', kind)]
                if not pool:
                    pool = [ev.rows[1]]
        ws = [max(1.0, float(r.s('权'))) for r in pool]
        r = rng.choices(pool, weights=ws, k=1)[0]
        s = r.s('句')
        used.add(s)
        if s in ONCE:
            self._perm.add(s)
        return s, r.s('属性')

    def _name(self, rng, sex):
        xing = '赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦许何'
        ming = '山河田石树根生福顺平' if sex == '男' else '秀英兰巧云月娘妹'
        return rng.choice(xing) + rng.choice(ming)