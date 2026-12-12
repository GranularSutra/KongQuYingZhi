# -*- coding: utf-8 -*-
'''
people —— 从模板里生出具体的人

前面所有插件都在算"有多少人"。这个插件算"是哪些人"。

一个世界有二十二万口，你不可能一个个看。所以它做两件事：
  1. 按 50_人物.def.txt 的模板 × 聚落人口，算出每一类人有多少
  2. 从每一类里抽一个具体的人，给他起名字、定年纪、指出他此刻最想要什么

第 2 件事才是重点。因为"农户 8 万口"这种话谁都会说，
  而"周根，三十四岁，樵夫，家里五张嘴，他今天想的是别让山封了"
  —— 这句话才是世界。

抽人用固定种子，同样的种子永远是同一个人。可复现才可调试。
'''
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))

from plugin import Plugin                                   # noqa: E402


class People(Plugin):
    NAME = 'people'
    ORDER = 50
    NEEDS = ('人物', '姓氏', '名用字', '聚落', '欲望')

    def run(self, ctx):
        ld = ctx.defs
        tpl = ld.t['人物']
        sur = ld.t['姓氏']
        nm = ld.t['名用字']
        want = ld.t['欲望']
        pops = ld.t['聚落']

        rng = random.Random(getattr(ctx, 'seed', None) or 20261208)

        # ── 一、每一类人有多少 ────────────────────────────────
        towns = []
        for r in pops.rows:
            towns.append((r.s('名'), int(float(r.s('人口')))))
        total = sum(p for _, p in towns)

        # 模板权重：不是平均分。地少人多的地方，农夫多；城里的活人杂。
        WEIGHT = {
            '农家少年': 0.20, '壮年樵夫': 0.13, '老农': 0.11, '农妇': 0.20,
            '货郎': 0.040, '郎中': 0.0006, '账房': 0.0010, '铁匠': 0.030,
            '衙役': 0.002, '散修': 0.001, '说书人': 0.001, '寡妇': 0.10,
        }

        print()
        print('  ▸ 人是哪些人')
        print()
        print('  全图 %d 口。按模板分下去（权重归一，加起来正好是这个数）：' % total)
        print()
        wsum = sum(WEIGHT.get(r.s('模板'), 0.02) for r in tpl.rows)
        print('    %-8s %8s %6s  %s' % ('模板', '人数', '占比', '一句话'))
        print('    ' + '─' * 66)
        for r in tpl.rows:
            k = r.s('模板')
            w = WEIGHT.get(k, 0.02) / wsum
            n = int(round(total * w))
            print('    %-8s %8d %5.1f%%  %s' % (k, n, 100 * w, r.s('说明')))

        # ── 二、从每一类抽一个具体的人 ────────────────────────
        def pick_weighted(tb, key, wkey):
            ws = []
            for i in range(len(tb.rows)):
                ws.append(max(1.0, float(tb.rows[i].s(wkey) or 1)))
            idx = rng.choices(range(len(tb.rows)), weights=ws, k=1)[0]
            return tb.rows[idx]

        def name_of(sex, used):
            for _ in range(50):
                s = pick_weighted(sur, '姓', '频').s('姓')
                cands = [nm.rows[i] for i in range(len(nm.rows)) if nm.rows[i].s('用于') == sex]
                g = rng.choice(cands).s('字')
                if s + g not in used:
                    used.add(s + g)
                    return s + g
            return s + g

        # 欲望：先按缺口挑一条具体欲望，再拿它的「投影」当这一天的念头
        def urge(gap):
            cands = [want.rows[i] for i in range(len(want.rows)) if want.rows[i].s('缺口') == gap]
            if not cands:
                return (gap, '说不上来，就是心里空')
            r0 = rng.choice(cands)
            return (r0.s('标签'), r0.s('投影') or '说不上来，就是心里空')

        print()
        print('  ▸ 抽二十个人看看')
        print()
        print('    %-6s %-4s %-10s %-6s %5s %5s %5s %-4s %-8s %-12s %s'
              % ('姓名', '年', '出身', '活', '力', '智', '德', '家口', '住在', '欲望', '此刻'))
        print('    ' + '─' * 104)

        town_names = [t[0] for t in towns]
        town_w = [t[1] for t in towns]

        used = set()
        sample = list(tpl.rows)
        rng.shuffle(sample)
        rng.shuffle(sample)
        sample = (sample * 2)[:20]

        for r in sample:
            age_rng = r.s('年龄').split('-')
            age = rng.randint(int(age_rng[0]), int(age_rng[1]))
            sex = '女' if r.s('模板') in ('农妇', '寡妇') else '男'
            tag, proj = urge(r.s('欲主'))
            tag2, _ = urge(r.s('欲辅'))
            town = rng.choices(town_names, weights=town_w, k=1)[0]
            print('    %-6s %-4d %-10s %-6s %5.2f %5.2f %5.2f %-4s %-8s %-12s %s'
                  % (name_of(sex, used), age, r.s('出身'), r.s('职'),
                     float(r.s('力')), float(r.s('智')), float(r.s('德')),
                     r.s('家口'), town, tag + '·' + tag2, proj))

        # ── 三、指出这套东西还缺什么 ──────────────────────────
        print()
        print('  要说清的三件事：')
        print()
        print('  1. 上面的「人数」是按权重摊的，不是真生出来的。')
        print('     真要生，得让每个聚落自己往外分人 —— 那是下一步。')
        print('  2. 人的「活」只能填职位表里有的十一项。')
        print('     医、账、役、艺这四种活原本不在表里，是今天补进去的；')
        print('     补的时候发现它们「不依地表」—— 靠人吃饭的活，不靠地。')
        print('  3. 欲望只到「缺口」这一层（财富、饱腹、名望……十四类），')
        print('     再往下那七十条具体欲望（贪婪、窥探、争胜）是临场抽的。')
        print('     一个人一辈子的欲主是稳定的，今天想什么是不稳定的。')
        print('  4. 「住在」这一列只按聚落人口摊，没按职业分。')
        print('     樵夫不该住在城里，账房不该住在山沟 —— 这是下一个要修的。')
        print('  5. 这里的九个聚落是手写在 defs/90_聚落 里的。')
        print('     geo/worldgen.py 其实能按种子长出另一套世界（连着聚落名一起长），')
        print('     但那一套还没接进主模拟。两套世界并存，中间断着。')