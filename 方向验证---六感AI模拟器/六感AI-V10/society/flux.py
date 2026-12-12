# -*- coding: utf-8 -*-
"""V12 · 通量：一个社会每年能从脚下取出多少东西，又拿什么去换。

判断是：科技就是再加速物质流通；加速不足，就亏空老本，就败德搞环境破坏。

  本地通量 F   一年能从腹地取出的可用物质
  消耗 D       一年要用掉多少
  可换入 X     本地用不掉的东西，能换回多少自己缺的东西

赤字 r = (D - F) / D。但 r 大于 0 不等于要死 ——
要看 X 够不够。够，就是靠路活着；不够，才轮到那三级。

第一版只算了 F，把丹霞山判成必败 —— 它粮产是零，可它有上千万两的木头。
错在把自给当成了生存。人不吃木头，但人可以卖木头买粮。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'core'))
sys.path.insert(0, os.path.join(ROOT, 'geo'))
sys.path.insert(0, os.path.join(ROOT, 'society'))

from matterbook import load_book          # noqa: E402
from terrain import load_geo              # noqa: E402
from template import load as load_defs    # noqa: E402
from woodchain import Wood, BURN_PER_HEAD # noqa: E402
from livelihood import Village, CROWD     # noqa: E402
from world import load_world              # noqa: E402

MILD = 0.10
HARD = 0.30

# 城和村是两种节点。村靠地，城靠权。
# 村子的换入能力是「我手里多余的料」；城是「我能抽多少税、调多少粮」。
# 拿料值去判一座城，等于问一个衙门「你家地里长多少谷子」。
CITIES = {'天澜城', '白石镇'}

GRAIN_PRICE = 1.2     # 一石一两二钱，正常年景
GRAIN_YEAR = 12.0     # 一人一月一石

BEHAVIOUR = {
    '省': ['掺糠', '烧湿柴与秸秆', '少做一顿', '把孩子送人'],
    '亏': ['砍绝户林（连根拔）', '吃种子粮', '掘草根剥树皮', '卖地', '卖儿卖女'],
    '败': ['劫道', '抢邻村粮仓', '屠城', '整族外逃', '弃老'],
}


def main():
    book, _ = load_book(os.path.join(ROOT, 'defs'))
    geo, _ = load_geo(os.path.join(ROOT, 'defs'))
    ld = load_defs(os.path.join(ROOT, 'defs'))
    wd = Wood(os.path.join(ROOT, 'defs'))
    w = load_world(os.path.join(ROOT, 'defs'))
    POP = w.POP
    CITIES = w.CITY | w.TOWN

    rows = []
    for name, pop in POP.items():
        v = Village(name, pop, geo, ld)
        m = v.month()
        grain_s = m['粮'] * 12
        grain_n = pop * GRAIN_YEAR
        pool = wd.supply(name, geo)
        wood_s = sum(pool.values())
        wood_n = pop * BURN_PER_HEAD
        spare = max(0.0, wood_s - wood_n)
        acc = sum(pool.values()) or 1.0
        spare_val = 0.0
        for t, q in pool.items():
            if t in book.resolved:
                spare_val += (q / acc) * spare * book.get(t).props['斤价'] * 100
        g_gap = max(0.0, grain_n - grain_s)
        g_gap_val = g_gap * GRAIN_PRICE
        g_r = g_gap / grain_n if grain_n else 0.0
        w_r = max(0.0, (wood_n - wood_s) / wood_n) if wood_n else 0.0
        cover = spare_val / g_gap_val if g_gap_val > 0.01 else 99.0
        rows.append({'地': name, '人': pop, '粮自给': grain_s / grain_n,
                     '柴自给': min(9.99, wood_s / wood_n),
                     '粮缺': g_gap, '粮缺值': g_gap_val,
                     '料值': spare_val, '覆盖': cover,
                     'r': (2 * g_r + w_r) / 3})

    for d in rows:
        if d['粮自给'] >= 1.0:
            d['态'] = '自足'
        elif d['地'] in CITIES:
            # 城不靠卖料活着，靠抽税。它的换入能力是权力，不是物产。
            # 用「料值」判它，等于问一个衙门「你地里长多少谷子」。
            d['态'] = '抽'
        elif d['覆盖'] >= 3.0:
            d['态'] = '靠路'
        elif d['覆盖'] >= 1.0:
            d['态'] = '紧'
        else:
            d['态'] = '崩'
    rows.sort(key=lambda d: d['粮自给'])

    print('=' * 78)
    print('  V12 · 通量账：脚下有多少，能换多少')
    print('=' * 78)
    print()
    print('  粮看六公里，柴看十二公里。两个半径不一样 —— 不同东西的流通半径本来就不同。')
    print('  粮价 %.1f 两/石，一人一年 %.0f 石。' % (GRAIN_PRICE, GRAIN_YEAR))
    print()
    print('  %-6s %6s %6s %6s %10s %9s %9s %7s %4s'
          % ('地方', '人口', '粮自给', '柴自给', '缺粮石', '折银两', '余料值', '覆盖', '态'))
    print('  ' + '·' * 72)
    for d in rows:
        print('  %-6s %6d %5.0f%% %5.0f%% %10.0f %9.0f %9.0f %6.1f倍 %4s'
              % (d['地'], d['人'], 100 * d['粮自给'], 100 * d['柴自给'],
                 d['粮缺'], d['粮缺值'], d['料值'], d['覆盖'], d['态']))

    # ---------- 一 ----------
    print()
    print('─' * 78)
    print()
    print('【一】丹霞山粮产为零，为什么标靠路而不是崩')
    print()
    d = next(x for x in rows if x['地'] == '丹霞山')
    print('  它有 %.0f 人，粮产 0 —— 山坡上种不出谷子。' % d['人'])
    print('  但它一年余下 %.0f 两的木头，缺粮只值 %.0f 两。' % (d['料值'], d['粮缺值']))
    print('  覆盖 %.1f 倍。它饿不死，只要有人买木头、有人卖粮。' % d['覆盖'])
    print()
    print('  这就是第一版错的地方：把自给当成了生存。')
    print('  人不吃木头，但人可以卖木头买粮。区别只在于路能不能走通。')
    print()
    print('  换句话说：丹霞山不是穷，是离不开路。')
    print('  它所有的富，都停在十二公里的边缘上，必须有人来换才变成饭。')

    # ---------- 二 ----------
    print()
    print('─' * 78)
    print()
    print('【二】把这张图当成一个国家：粮够不够')
    print()
    # 全图地类统计 —— 这才是「全区有多少地」，而不是九个点加起来
    N = len(geo.grid)
    cnt = {}
    for y in range(N):
        for x in range(N):
            c = geo.at(x, y)
            if c:
                cnt[c.地] = cnt.get(c.地, 0) + 1
    # 一格一平方公里，能站 CROWD 个人干活
    yield_of = {'农田': CROWD * 1.60 * 12, '草甸': CROWD * 0.62 * 12,
                '水域': CROWD * 0.50 * 12}
    print('  全图 %d×%d = %d 平方公里，地类：' % (N, N, N * N))
    for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])[:8]:
        y = yield_of.get(k, 0)
        print('    %-4s %4d 格 %s' % (k, v, ('年产 %.0f 石' % (v * y)) if y else ''))
    total_yield = sum(cnt.get(k, 0) * y for k, y in yield_of.items())
    print()
    print('  全图年产粮 %.0f 石。' % total_yield)
    settled = w.in_settlement
    scat = w.scattered(N * N, sum(w.wall_area(n) for n in CITIES))
    total = settled + scat
    print('  人口：聚落 %d + 散居 %d = %d 人' % (settled, scat, total))
    print('  一年要吃 %.0f 石。' % (total * GRAIN_YEAR))
    print()
    print('  自给率 %.0f%%，缺 %.0f 石。'
          % (100 * total_yield / (total * GRAIN_YEAR),
             total * GRAIN_YEAR - total_yield))
    print()
    print('  城市化率 %.0f%%（城里 %d 人 / 总 %d）。' % (100 * w.urban_ratio(N * N), w.urban, total))
    print('  宋代最繁华时也不到 20% —— 这个数如果还在 20%% 以上，说明散居那层没算进去。')


    # ---------- 人口平衡 ----------
    print()
    print('==== 这一段不是宋代 ====')
    print()
    SHI = {r.s('项'): r.f('值') for r in ld.rows('世情')}
    prod = total_yield * SHI['单产倍率']
    need = total * GRAIN_YEAR
    surplus = prod - need
    print('  单产翻 %.2f 倍（灵田、灵植、器修农具）→ 全图年产 %.0f 石。' % (SHI['单产倍率'], prod))
    print('  %d 人吃 %.0f 石。' % (total, need))
    print('  余粮 %.0f 石，是口粮的 %.0f%%。' % (surplus, 100 * surplus / need))
    print()
    print('  粮不是问题，地也不是问题。人是问题。')
    print()
    soldiers = max(0.0, surplus * SHI['战乱兵耗比'] / SHI['兵年耗'])
    sratio = soldiers / total
    wear = min(1.0, sratio / SHI['兵占比满格'])
    m = SHI['死亡率底'] + wear * SHI['战乱死亡率上限']
    b = SHI['出生率']
    print('  余粮的 %.0f%% 变军备 —— 修士、护山大阵、官军、匪帮，都要吃饭。' % (SHI['战乱兵耗比'] * 100))
    print('  %.0f 石 ÷ 每人 %.0f 石 = 脱产武装 %.0f 人，占人口 %.1f%%。'
          % (surplus * SHI['战乱兵耗比'], SHI['兵年耗'], soldiers, 100 * sratio))
    print()
    print('  这个比例换来的死亡：常态 %.0f‰ + 战乱 %.1f‰ = %.1f‰；出生 %.0f‰。'
          % (SHI['死亡率底'], wear * SHI['战乱死亡率上限'], m, b))
    print('  → 每年净 %+.1f‰，%+.0f 人。' % (b - m, total * (b - m) / 1000))
    print()
    if b - m < -3:
        print('  人口在放血。不是稳住了，是被压住了。')
        print('  这正是「正邪交错」的用处：它不让这个种族攒够人。')
        print('  攒够人就会出统一朝廷；有朝廷，护山大阵就没人买了。')
    elif b - m > 3:
        print('  人口在涨。长期为正，说明战乱不够狠，或者单产还不够低——总得有一头挡着。')
    else:
        print('  大致持平。死人刚好补上生人 —— 最省事的稳态，也最脆。')
    print()


    print('  那么人口到底停在哪？只看一件事：余粮有多少变成了刀。')
    print()
    print('    情景        脱产武装      占人口    死亡率    每年净增')
    for kr, tag in ((0.02, '太平'), (0.10, '常态'), (0.30, '乱世')):
        sl = surplus * kr / SHI['兵年耗']
        sr = sl / total
        wr = min(1.0, sr / SHI['兵占比满格'])
        m2 = SHI['死亡率底'] + wr * SHI['战乱死亡率上限']
        net = b - m2
        print('    %-4s  %8.0f 人  %6.1f%%  %6.1f‰  %+7.1f‰  %+.0f 人/年'
              % (tag, sl, 100 * sr, m2, net, total * net / 1000))
    print()
    print('  三行的差别全在一个数上：余粮有多大比例被拿去养刀。')
    print('  太平年两分，人口几十年就撞上土地上限，然后地力被吃穿；')
    print('  乱世三成，人口每年掉零点几，村一个个空掉。')
    print('  中间那一行才是常态：涨得慢，但一直在涨 —— 涨到某一年')
    print('  某个宗门算错了一步，一场大乱打掉三成，回到原点再涨。')
    print()
    cap = prod / GRAIN_YEAR
    print('  土地上限 %.0f 人（把全图的产能全换成口粮）。现在是 %d 人，%.0f%%。'
          % (cap, total, 100 * total / cap))
    print('  差的那 %.0f%% 不是荒着，是打荒的 —— 地还在，人没了。'
          % (100 - 100 * total / cap))
    print()

    # ---------- 三 ----------
    print()
    print('─' * 78)
    print()
    print('【三】两种节点：村靠地，城靠权')
    print()
    print('  表里天澜城的余料值是 0 —— 它柴都不够烧，哪来的余料。')
    print('  但它是 %d 人的都城。它靠什么活？' % POP['天澜城'])
    print()
    print('    村：卖余料换粮。手里的东西是木头、是麻、是炭。')
    print('    城：抽税换粮。手里的东西是官印、是兵、是路卡。')
    print()
    print('  拿料值去判一座城，等于问衙门「你家地里长多少谷子」。')
    print('  城的问题不是「有多少料」，是「能抽多远」。')
    print()
    print('  天澜城能抽多远？全区一年产 %.0f 石，它自己缺 %.0f 石。'
          % (sum(d['粮自给'] * d['人'] * GRAIN_YEAR for d in rows),
             next(d['粮缺'] for d in rows if d['地'] == '天澜城')))
    print('  把全区余粮全抽干（%.0f 石），也只填得上 %.0f%%。'
          % (sum(b for _, b in [(d['地'], d['粮自给'] * d['人'] * GRAIN_YEAR - d['人'] * GRAIN_YEAR)
                                for d in rows if d['粮自给'] > 1.0]),
             100 * sum(b for _, b in [(d['地'], d['粮自给'] * d['人'] * GRAIN_YEAR - d['人'] * GRAIN_YEAR)
                                      for d in rows if d['粮自给'] > 1.0])
             / next(d['粮缺'] for d in rows if d['地'] == '天澜城')))
    print()
    print('  **所以它必须从图外抽。** 官道通到哪里，它的粮就抽到哪里。')
    print('  这就是都城的本质：它不是生产中心，是一个把远处的粮吸过来的口子。')

    # ---------- 三之二 ----------
    print()
    print('─' * 78)
    print()
    print('【三之二】赤字到哪里，人先干什么')
    print()
    for lo, hi, key in (('0', '10%', '省'), ('10%', '30%', '亏'), ('30%', '无限', '败')):
        print('  r %s~%s  →  %s' % (lo, hi, '、'.join(BEHAVIOUR[key])))
    print()
    print('  这不是道德堕落，是成本排序：')
    print('    掺糠不用出门，抢邻村要死人。人先挑不用死的那个。')
    print()
    print('  而砍绝户林排在第二级第一个 —— 它是全场最便宜的：')
    print('    不用商量，不用组织，不用分赃。一个人一把斧头就能干。')
    print('    所以环境破坏总是比战争先到。')
    print()
    print('  原话是「加速不足，就亏空老本，就败德搞环境破坏」。')
    print('  算下来顺序要掉一下：先破坏环境，再败德。')
    print('  因为破坏环境不需要同伙，抢劫需要。')

    # ---------- 四 ----------
    print()
    print('─' * 78)
    print()
    print('【四】争斗从哪来')
    print()
    print('  战意 = 赤字率 × 人口 ÷ 距离')
    print()
    hot = [d for d in rows if d['态'] in ('紧', '崩')]
    print('  %-6s %6s %7s %10s %6s' % ('地方', '人口', '赤字r', '最近余量', '天数'))
    for d in hot:
        better = [x for x in rows if x['r'] < d['r'] - 0.05]
        if not better:
            print('  %-6s %6d %6.1f%% %10s %6s'
                  % (d['地'], d['人'], 100 * d['r'], '无', '无'))
            continue
        near = min(better, key=lambda x: geo.days(d['地'], x['地']))
        print('  %-6s %6d %6.1f%% %10s %6.1f'
              % (d['地'], d['人'], 100 * d['r'], near['地'],
                 geo.days(d['地'], near['地'])))
    print()
    print('  这张表就是战争地图。不是谁跟谁有仇，是谁离谁近、谁比谁饿。')
    print()
    print('  争斗不是因为有人野心大，是因为有人算出来：抢比种便宜。')
    print('  只要这个算式成立，换谁当家都会打。')
    print('  换一个不想打的，他先被自己人换掉 —— 因为饿的人等不了。')

    # ---------- 五 ----------
    print()
    print('─' * 78)
    print()
    print('【五】科技插在哪一格')
    print()
    print('  科技不是第四个维度，它直接改 F。三种改法：')
    print()
    print('    ① 加流速    化肥、农药、灌溉、轮作、铁犁。同一块地，一年出更多。')
    print('    ② 减损耗    仓储、腌制、水利、道路。同样收成，到嘴的更多。')
    print('    ③ 换载体    石炭、水力、畜力集中。同样的活，少一半人。')
    print()
    print('  三种都指向同一件事：提高每年通过这个社会的物质量。')
    print('  所以那句判断是对的 —— 科技就是再加速物质流通。')
    print()
    print('  而它带来的第二件事，才是文明真正的分水岭：')
    print('    F 超过 D 之后，人有了余粮。有余粮才养得起不种地的人。')
    print('    有闲人才有工匠、书生、兵。城就是余粮堆出来的。')
    print()
    print('  所以天澜城必须先有官道再有城，不是先有城再修路：')
    print('  路是它的 F，城是 F 的产物。')
    print()
    print('  反过来也成立：路一断，城比村子死得快。')
    print('  因为村子还能自己种，城里 %d 人只会等粮车。' % POP['天澜城'])

    print()
    print('=' * 78)


if __name__ == '__main__':
    main()