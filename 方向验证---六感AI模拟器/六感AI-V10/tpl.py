# -*- coding: utf-8 -*-
'''
tpl.py —— 所有模板表的一张总账

以前每加一张表，就要写一个 verify_xxx.py，加一个 plugins/xxx.py 才能看见。
现在一条命令看全部：

    py -3.15 tpl.py            总账：每张表多少行多少列
    py -3.15 tpl.py 人物        打印某张表
    py -3.15 tpl.py 人物 建筑    打印几张
    py -3.15 tpl.py --check     只查引用完整性，不打印

「引用」指的是：建筑的主材要能在材质表里找到，
丹药的主料要是植物或物质，功法的阶要在门槛表里有价。
查不出来就是死链 —— 死链比错数更坏，因为它不报错。
'''
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.template import load_tables


def load_all():
    t = {}
    for d in ('defs', 'data'):
        if os.path.isdir(d):
            t.update(load_tables(d))
    return t


def width(s):
    w = 0
    for ch in str(s):
        w += 2 if ord(ch) > 127 else 1
    return w


def pad(s, n):
    s = str(s)
    return s + ' ' * max(0, n - width(s))


def show(name, t):
    if name not in t:
        print('  ✗ 没有这张表：%s' % name)
        return
    tb = t[name]
    cols = list(tb.cols)
    head = ['#'] + cols
    body = [[str(i + 1)] + [tb.rows[i].s(c) for c in cols] for i in range(len(tb.rows))]
    ws = [max(width(x) for x in [head[i]] + [b[i] for b in body]) for i in range(len(head))]
    print()
    print('  ▸ %s  ·  %d 行 × %d 列' % (name, len(tb.rows), len(cols)))
    print('  ' + '─' * (sum(ws) + 2 * len(ws)))
    print('  ' + '  '.join(pad(x, ws[i]) for i, x in enumerate(head)))
    for b in body:
        print('  ' + '  '.join(pad(x, ws[i]) for i, x in enumerate(b)))


def refs(t):
    '''引用完整性。不是数据对不对，是名字找不找得到。'''
    bad = []

    def keys(tbl):
        if tbl not in t:
            return set()
        tb = t[tbl]
        k = tb.cols[0]
        return {tb.rows[i].s(k) for i in range(len(tb.rows))}

    def has(tbl, key):
        return key in keys(tbl)

    # 建筑主材 → 材质 / 通用料
    GENERIC = ('泥', '石', '草', '木', '土', '砖', '竹')
    if '建筑' in t:
        mat = keys('材质')
        tb = t['建筑']
        for r in tb.rows:
            m = r.s('主材')
            if m not in mat and m not in GENERIC:
                bad.append(('建筑.%s 主材' % r.s('名'), m, '材质'))

    # 丹药主料 → 药材 / 植物 / 物质 / 矿类词
    if '丹药' in t:
        pool = set()
        for tbl in ('药材', '植物', '物质', '树种'):
            pool |= keys(tbl)
        tb = t['丹药']
        for r in tb.rows:
            m = r.s('主料')
            if m in pool:
                continue
            if any(w in m for w in ('灵石', '髓', '参', '精', '硝', '草')):
                continue
            bad.append(('丹药.%s 主料' % r.s('名'), m, '药材/植物/物质'))

    # 功法 / 阵法 / 傀儡 的阶 → 门槛
    for tbl in ('功法', '阵法', '傀儡'):
        if tbl in t and '门槛' in t:
            tb = t[tbl]
            for r in tb.rows:
                if not has('门槛', r.s('阶')):
                    bad.append(('%s.%s 阶' % (tbl, r.s('名')), r.s('阶'), '门槛'))

    # 人物 欲主/欲辅 → 欲望
    if '人物' in t and '欲望' in t:
        yb = t['欲望']
        yw = {yb.rows[i].s('缺口') for i in range(len(yb.rows))}
        yw |= {yb.rows[i].s('标签') for i in range(len(yb.rows))}
        tb = t['人物']
        for r in tb.rows:
            for k in ('欲主', '欲辅'):
                if r.s(k) not in yw:
                    bad.append(('人物.%s %s' % (r.s('模板'), k), r.s(k), '欲望'))

    # 人物 职 → 职位
    if '人物' in t and '职位' in t:
        jobs = keys('职位')
        tb = t['人物']
        for r in tb.rows:
            if r.s('职') not in jobs:
                bad.append(('人物.%s 职' % r.s('模板'), r.s('职'), '职位'))

    # 植物 产 → 材质 / 物质
    if '植物' in t:
        pool = keys('材质') | keys('物质')
        tb = t['植物']
        for r in tb.rows:
            v = r.s('产')
            if v in ('', '-') or v in pool:
                continue
            bad.append(('植物.%s 产' % r.s('植'), v, '材质/物质'))

    # 造物 主料 → 材质
    if '造物' in t:
        mat = keys('材质') | {'陶', '麻', '草', '纸', '铜', '铁', '丝', '皮', '布', '石', '玉', '骨'}
        tb = t['造物']
        for r in tb.rows:
            v = r.s('主料')
            if v not in mat:
                bad.append(('造物.%s 主料' % r.s('造物'), v, '材质'))

    # 经营 主职 → 职位，产物 → 材质/物质
    if '经营' in t:
        jobs = keys('职位')
        pool = keys('材质') | keys('物质')
        tb = t['经营']
        for r in tb.rows:
            if r.s('主职') not in jobs:
                bad.append(('经营.%s 主职' % r.s('经营'), r.s('主职'), '职位'))
            v = r.s('产物')
            if v not in ('', '-') and v not in pool:
                bad.append(('经营.%s 产物' % r.s('经营'), v, '材质/物质'))

    # 法器 / 炼器 阶 → 境界
    for tbl in ('法器', '炼器'):
        if tbl in t and '境界' in t:
            lv = keys('境界')
            tb = t[tbl]
            for r in tb.rows:
                if r.s('阶') not in lv:
                    bad.append(('%s.%s 阶' % (tbl, r.s('名')), r.s('阶'), '境界'))

    return bad


def main():
    t = load_all()
    args = [a for a in sys.argv[1:] if not a.startswith('--')]

    print()
    print('  ▸ 模板总账  ·  %d 张表' % len(t))
    print('  ' + '─' * 66)
    total = 0
    for name in sorted(t):
        tb = t[name]
        total += len(tb.rows)
        print('  %-12s %5d 行  ×  %2d 列   %s' %
              (name, len(tb.rows), len(tb.cols),
               '、'.join(list(tb.cols)[:4]) + ('…' if len(tb.cols) > 4 else '')))
    print('  ' + '─' * 66)
    print('  合计 %d 行' % total)

    for name in args:
        show(name, t)

    bad = refs(t)
    print()
    if bad:
        print('  ✗ 死链 %d 条：' % len(bad))
        for a, b, c in bad:
            print('     %s = 「%s」  在 %s 里找不到' % (a, b, c))
    else:
        print('  ✓ 引用全通：建筑的主材、丹药的主料、功法的阶、人的欲望和职位，全都能找到出处。')


if __name__ == '__main__':
    main()