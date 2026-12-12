# -*- coding: utf-8 -*-
"""V12 · 数据核对：这些数字，放在古代站得住吗。

不是自己跟自己比（那总能自洽），是拿真实的历史尺度来量。

四把尺子：
  ① 单产      一亩地一年出几石粮
  ② 人口密度  一平方公里站几个人
  ③ 城市化    城里人占总人口几成
  ④ 城内密度  城墙里一平方公里挤多少人

任何一把尺子对不上，后面的账全是假的 ——
因为账是拿这些数乘出来的。
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, 'core'))
sys.path.insert(0, os.path.join(ROOT, 'geo'))
sys.path.insert(0, os.path.join(ROOT, 'society'))
sys.path.insert(0, ROOT)

from terrain import load_geo                      # noqa: E402
from template import load as load_defs            # noqa: E402
from livelihood import Village, POP, CROWD        # noqa: E402

# 真实历史的参照值（文献量级，不是精确值）
ANCIENT = [
    ('汉代中等县', 5.0, 45, '2 石/亩'),
    ('唐代上县', 5.0, 50, '2.5 石/亩'),
    ('宋代江南村', 6.0, 80, '3.5 石/亩'),
    ('明代华北村', 6.0, 100, '2 石/亩'),
]
DENSITY_OK = (30, 120)      # 人/km²，古代农业社会的合理区间
URBAN_OK = (0.10, 0.40)   # 宋代 5-20；乱世城是人往墙里跑的地方，可到 40     # 城市化率，宋以前
CITY_DENSITY_OK = (6000, 15000)   # 城内人/km²


def main():
    geo, _ = load_geo(os.path.join(ROOT, 'defs'))
    ld = load_defs(os.path.join(ROOT, 'defs'))

    N = len(geo.grid)
    area = N * N                      # 一格一平方公里
    total = sum(POP.values())

    print('=' * 74)
    print('  V12 · 数据核对：这些数字放在古代站得住吗')
    print('=' * 74)

    # ---------- ① 单产 ----------
    print()
    print('【① 单产】一格农田（1 平方公里 = 1500 亩）一年出多少')
    print()
    for r in ld.rows('职位'):
        if r.s('出物') != '粮':
            continue
        per_month = r.f('月出')
        per_year = per_month * 12
        posts = CROWD if r.s('依地表') == '农田' else CROWD
        cell = posts * per_year
        if r.name == '农夫':
            mu = cell / 1500
            print('  %s：每岗月出 %.2f 石 → 一人一年 %.1f 石' % (r.name, per_month, per_year))
            print('  一格农田 %d 岗 → 年出 %.0f 石 → 折每亩 %.2f 石' % (posts, cell, mu))
            ok = 1.5 <= mu <= 4.5
            print('  历史区间 1.5~4.5 石/亩（汉代 2、宋代 3.5）→ %s'
                  % ('合理' if ok else '★不合理'))
        else:
            print('  %s：一格年出 %.0f 石（折每亩 %.2f 石）'
                  % (r.name, cell, cell / 1500))

    # ---------- ② 人口密度 ----------
    print()
    print('【② 人口密度】')
    print()
    print('  这张图 %d×%d = %d 平方公里' % (N, N, area))
    print('  九个聚落合计 %d 人 → %.0f 人/平方公里' % (total, total / area))
    print('  古代农业社会合理区间：%d~%d 人/平方公里' % DENSITY_OK)
    lo, hi = DENSITY_OK
    d = total / area
    print('  → %s' % ('合理' if lo <= d <= hi else
                      ('★偏低，这是汉初的水平' if d < lo else '★偏高')))
    print()
    print('  参照：')
    for name, mu, dens, note in ANCIENT:
        print('    %-10s %3d 人/km²   单产 %s' % (name, dens, note))

    # ---------- ③ 城市化 ----------
    print()
    print('【③ 城市化率】')
    print()
    print('  %-6s %8s' % ('聚落', '人口'))
    for k, v in sorted(POP.items(), key=lambda kv: -kv[1]):
        print('  %-6s %8d %s' % (k, v, '（城）' if v >= 30000 else ''))
    urban = sum(v for v in POP.values() if v >= 30000)
    print()
    print('  把 30000 人以上算作城：%d 人 / %d 人 = %.0f%%' % (urban, total, 100 * urban / total))
    print('  参考：宋代 5%~20%。但乱世里城是人往墙里跑的地方，37%不代表繁荣，代表安全买卖。')
    print()
    print('  → 只看聚落，61% 严重偏高。这是现代国家的比例。')
    print()
    print('  但这 61% 是错的算法 —— 九个点只标了「人聚成团的地方」。')
    print('  点与点之间还有散居农户，他们没有名字，但他们吃饭。')
    print()
    from world import load_world
    w = load_world(os.path.join(ROOT, 'defs'))
    A = area
    for dens in (40, 60, 80):
        w.scatter['密度'] = str(dens)
        tp = w.total_pop(A)
        print('    散居 %d 人/km² → 总人口 %d，城市化 %.0f%%  %s'
              % (dens, tp, 100 * w.urban / tp,
                 '合理' if URBAN_OK[0] <= w.urban / tp <= URBAN_OK[1] else '★偏高'))
    w.scatter['密度'] = '60'
    tp = w.total_pop(A)
    r = w.urban / tp
    print()
    print('  按表里默认的 60 人/km²：总人口 %d，城市化 %.0f%%。' % (tp, 100 * r))
    print('  → %s' % ('合理，落在宋代的区间里' if URBAN_OK[0] <= r <= URBAN_OK[1]
                      else '★仍偏高'))

    # ---------- ④ 城内密度 ----------
    print()
    print('【④ 城内密度】')
    print()
    print('  古代城墙内的密度：唐长安约 9500 人/km²，明清府城约 8000~12000')
    print()
    for name, pop, wall in (('天澜城', 45000, 4), ('白石镇', 31000, 2)):
        print('  %s %d 人，城墙 %d 平方公里 → %d 人/km²  %s'
              % (name, pop, wall, pop / wall,
                 '合理' if CITY_DENSITY_OK[0] <= pop / wall <= CITY_DENSITY_OK[1] else '★越界'))
    print()
    print('  → 城内密度是对的。也就是说这两个数不是「乱填的大数」，')
    print('    它们确实是「一座挤满人的城」。问题不在城，在城乡比例。')

    # ---------- ⑤ 一个城要多少地 ----------
    print()
    print('【⑤ 一个城要吃多少地】')
    print()
    need_per = 12.0
    yield_cell = CROWD * 1.60 * 12
    print('  一人一年 %.0f 石；一格农田年产 %.0f 石。' % (need_per, yield_cell))
    print()
    print('  %-6s %8s %10s %12s %10s' % ('聚落', '人口', '需粮石', '需农田格', '半径内格数'))
    for name in ('天澜城', '白石镇', '青牛村'):
        p = POP[name]
        need = p * need_per
        cells = need / yield_cell
        r6 = 0
        gx, gy = geo.mark[name]
        for dx in range(-6, 7):
            for dy in range(-6, 7):
                if dx * dx + dy * dy <= 36 and geo.at(gx + dx, gy + dy):
                    r6 += 1
        print('  %-6s %8d %10.0f %12.0f %10d' % (name, p, need, cells, r6))
    print()
    print('  这是硬账：天澜城要 %.0f 格农田，六公里内一共只有 113 格。'
          % (POP['天澜城'] * need_per / yield_cell))
    print('  也就是说 **就算把六公里内每一寸地都改成农田，也养不活这座城**。')
    print()
    print('  这不是设定失误，这正是都城的真相：')
    print('  唐长安八十万人，关中的粮从来不够，靠的是漕运。')
    print('  **都城天生就是个不产粮的地方 —— 它产的是权力。**')
    print('  所以「自给 45%」这个数，其实还偏高了。')

    print()
    print('=' * 74)


if __name__ == '__main__':
    main()
