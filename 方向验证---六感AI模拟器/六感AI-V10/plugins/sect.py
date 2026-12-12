# -*- coding: utf-8 -*-
"""宗门与灵脉 · 谁在挖，挖到哪一年，谁先急

这个插件只回答三个问题：
  一、全图的灵脉一年能挖多少块，够养几个修士
  二、这些修士分给谁（按脉分，不按人多分）
  三、每条脉还剩多少年 —— 剩得越少的那家，越先动手
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..' + os.sep + 'core')

from plugin import Plugin                                   # noqa: E402

# 一个人一年吃多少块灵石（跟 qi.py 同一套数，写在这里是故意重复一次：
# 插件不 import 插件，宁可抄一遍常数，也不建立隐式依赖）
AND = {'炼气': 18.2, '筑基': 182.5, '金丹': 1825.0}


class Sect(Plugin):
    NAME = 'sect'
    TITLE = '宗门 · 灵脉是矿，挖一块少一块'
    ORDER = 20
    NEEDS = ('灵脉', '组织')

    def prepare(self, ctx):
        self.v = {r.s('名'): r for r in ctx.rows('灵脉')}
        self.org = ctx.rows('组织')

    def run(self, ctx):
        veins = list(self.v.values())
        total_out = sum(r.f('年产块') for r in veins)
        total_res = sum(r.f('储量') for r in veins)

        print('  全图 %d 条灵脉，一年出 %d 块，地下还压着 %.0f 万块。'
              % (len(veins), total_out, total_res / 10000))
        print()
        print('  年产 %d 块能养多少修士（全养一种的极端）：' % total_out)
        for k in ('炼气', '筑基', '金丹'):
            print('    全是%s：%.0f 人' % (k, total_out / AND[k]))
        print()
        print('  但没人只养一种。一个像样的混合结构是：')
        n_and, n_zhu, n_jin = 1500, 60, 6
        cost = n_and * AND['炼气'] + n_zhu * AND['筑基'] + n_jin * AND['金丹']
        print('    %d 炼气 + %d 筑基 + %d 金丹 = 一年烧 %.0f 块，占年产 %.0f%%。'
              % (n_and, n_zhu, n_jin, cost, 100 * cost / total_out))
        print('    剩下 %.0f 块是储备、是损耗、是上贡。' % (total_out - cost))
        print()
        print('  → 修士总数占人口 %.2f%%。（余粮那道闸门更松，卡住的是灵脉，不是粮）'
              % (100 * (n_and + n_zhu + n_jin) / ctx.world.in_settlement))

        # ── 按脉分人 ──────────────────────────────────────────
        print()
        print('  按脉分：谁占着几成，就养得起几个人。')
        print()
        print('    组织            类型  灵脉        占    到手年产   养得起金丹')
        print('    ' + '·' * 74)
        ranks = []
        for r in self.org:
            vn = r.s('灵脉', '-')
            if vn == '-' or vn not in self.v:
                continue
            share = r.f('占')
            if share <= 0:
                continue
            out = self.v[vn].f('年产块') * share
            ranks.append((out, r.s('名'), r.s('类型'), vn, share, out / AND['金丹']))
        for out, name, typ, vn, share, jin in sorted(ranks, reverse=True):
            print('    %-14s  %-4s  %-10s %4.0f%% %9.0f  %8.2f'
                  % (name, typ, vn, 100 * share, out, jin))

        # ── 还剩多少年 ────────────────────────────────────────
        print()
        print('  每条脉被几家咬着 —— 加起来超过十成的，就是在抢同一块：')
        print()
        print('    灵脉        阶      年产    被占      剩余     谁在挖')
        print('    ' + '·' * 70)
        taken = {}
        for r in self.org:
            vn = r.s('灵脉', '-')
            if vn != '-':
                taken.setdefault(vn, []).append((r.s('名'), r.f('占')))
        rows = []
        for r in veins:
            life = r.f('储量') / r.f('年产块')
            got = taken.get(r.s('名'), [])
            tot = sum(s for _, s in got)
            rows.append((life, r.s('名'), r.s('阶'), r.f('年产块'), tot,
                         '、'.join('%s%.0f%%' % (n, 100 * s) for n, s in got) or '—'))
        for life, name, tier, out, tot, w in sorted(rows):
            flag = '  ★超分' if tot > 1.001 else ''
            print('    %-10s  %-4s  %6d  %5.0f%%  %5.0f%%  %s%s'
                  % (name, tier, out, 100 * tot, 100 * max(0, 1 - tot), w, flag))

        print()
        print('  还能挖多少年：这是这个世界的倒计时。')
        print()
        for life, name, tier, out, tot, w in sorted(rows)[:3]:
            print('    %s 剩 %.0f 年' % (name, life))
        print('    ……')
        print('    %s 剩 %.0f 年' % (sorted(rows)[-1][1], sorted(rows)[-1][0]))
        print()
        thin = min(rows)
        fat = max(rows)
        print('  最薄的是 %s（%.0f 年），最厚的是 %s（%.0f 年）。'
              % (thin[1], thin[0], fat[1], fat[0]))
        print()
        print('  三百年，对凡人是十代人，对金丹是三代人。')
        print('  所以「急」是有时间感的：%s 那家已经能看见坑底了，'
              % thin[1])
        print('  %s 那家还看不见 —— 但他知道别人看得见。' % fat[1])
        print()
        print('  这就是所有摩擦的形状：不是穷打富，是快挖完的打快挖完的。')

        return {'total_out': total_out, 'total_res': total_res,
                'thinnest': thin[1], 'thinnest_life': thin[0]}