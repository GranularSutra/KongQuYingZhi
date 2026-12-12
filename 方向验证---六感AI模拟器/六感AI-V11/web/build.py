# -*- coding: utf-8 -*-
"""
六感一世 · 构建器
把 data/*.def.txt 里的账，编译成前端能吃的 WORLD，再注入 template.html。

一句话：这个游戏不是新写的，是那 61 张表的渲染器。
改数值 → 改表 → 重跑本脚本 → 网页跟着变。

用法：
    py -3.15 web/build.py
    py -3.15 web/build.py --out "C:\\...\\六感一世.html"
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, '六感一世.html')

# 前端"属性"字 → 五维下标
ATTR_IDX = {'根骨': 0, '悟性': 1, '心境': 2, '机缘': 3, '家世': 4, '智': 1}


def parse_def(path):
    """解析 .def.txt：@cols 表名 {列1}{列2}... 随后每行 {值1}{值2}..."""
    tables = {}
    name = None
    cols = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n').strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('@cols'):
                m = re.match(r'@cols\s+(\S+)\s+(.*)$', line)
                if not m:
                    continue
                name = m.group(1)
                cols = re.findall(r'\{([^}]*)\}', m.group(2))
                tables[name] = {'cols': cols, 'rows': []}
                continue
            if line.startswith('{') and name:
                vals = re.findall(r'\{([^}]*)\}', line)
                if len(vals) == len(cols):
                    tables[name]['rows'].append(dict(zip(cols, vals)))
    return tables


def load(fn):
    p = os.path.join(DATA, fn)
    return parse_def(p) if os.path.exists(p) else {}


def num(s, d=0.0):
    try:
        return float(str(s).replace('年', '').replace('%', '').strip())
    except Exception:
        return d


def attr_eff(text):
    """把「心境+1」「财+1」这类字转成声明式效果"""
    if not text:
        return None
    m = re.match(r'^\s*(根骨|悟性|心境|机缘|家世|智)\s*([+\-])\s*(\d+)', text)
    if m:
        k, sign, v = m.group(1), m.group(2), int(m.group(3))
        n = v if sign == '+' else -v
        if k == '财':
            return {'stone': n * 20}
        return {'attr': {str(ATTR_IDX[k]): n}}
    m = re.match(r'^\s*财\s*([+\-])\s*(\d+)', text)
    if m:
        n = int(m.group(2))
        if m.group(1) == '-':
            n = -n
        return {'stone': n * 20}
    return None


def build_world():
    w = {'meta': {'built': time.strftime('%Y-%m-%d %H:%M'), 'sources': [], 'tables': 0, 'rows': 0}}

    def note(fn, tabs):
        n = sum(len(t['rows']) for t in tabs.values())
        w['meta']['sources'].append({'file': fn, 'tables': list(tabs.keys()), 'rows': n})
        w['meta']['tables'] += len(tabs)
        w['meta']['rows'] += n
        return n

    # ---- 境界 / 突破 ----
    j = load('境界.def.txt')
    note('境界.def.txt', j)
    w['realm'] = []
    for r in j.get('境界', {}).get('rows', []):
        w['realm'].append({
            'n': r['境界'], 'life': int(num(r['寿元'])),
            'cost': int(num(r['年耗石'])), 'cum': int(num(r['累计石'])),
            'bottle': r['瓶颈'], 'power': int(num(r['战力'], 1))
        })
    w['breakthrough'] = []
    for r in j.get('突破', {}).get('rows', []):
        fail = r['失败后果']
        code = ('death' if '身死' in fail else
                'cripple' if '废人' in fail else
                'life10' if ('寿减' in fail or '十年' in fail) else
                'none')
        w['breakthrough'].append({
            'from': r['从'], 'to': r['到'],
            'stone': int(num(r['要石'])), 'year': int(num(r['要年'])),
            'rate': num(r['成率']), 'fail': fail, 'failCode': code
        })

    # ---- 关卡 ----
    g = load('09_关卡.def.txt')
    note('09_关卡.def.txt', g)
    cond = {}
    for r in g.get('条件', {}).get('rows', []):
        k = r['项']
        cond.setdefault(k, {})
        cond[k][r['档']] = num(r['系数'])
    w['cond'] = cond
    w['stage'] = []
    for r in g.get('关卡', {}).get('rows', []):
        w['stage'].append({
            'name': r['关'], 'base': num(r['基础成率']),
            'items': int(num(r['乘几项'])),
            'which': [x.strip() for x in re.split(r'[、,，]', r['哪几项']) if x.strip()],
            'note': r['说明']
        })
    w['tryInfo'] = {}
    for r in g.get('试错', {}).get('rows', []):
        w['tryInfo'][r['项']] = {'v': num(r['值'], None), 'note': r['说明']}

    # ---- 灵气 ----
    q = load('06_灵气.def.txt')
    note('06_灵气.def.txt', q)
    w['qi'] = []
    for r in q.get('灵气', {}).get('rows', []):
        w['qi'].append({
            'n': r['地类'], 'density': num(r['密度']),
            'plant': num(r['草木倍率']), 'breath': int(num(r['吐纳石'])),
            'note': r['说明']
        })

    # ---- 晋身成本 ----
    a = load('10_晋身成本.def.txt')
    note('10_晋身成本.def.txt', a)
    w['ascend'] = []
    for r in a.get('晋身', {}).get('rows', []):
        w['ascend'].append({'key': r['档名'], 'gate': r['关'], 'item': r['项'],
                            'stone': int(num(r['要石'])), 'note': r['说明']})
    w['seats'] = []
    for r in a.get('座位', {}).get('rows', []):
        w['seats'].append(r)

    # ---- 宗门 ----
    s = load('宗门.def.txt')
    note('宗门.def.txt', s)
    w['sect'] = s.get('宗职', {}).get('rows', [])

    # ---- 事件（真·表驱动） ----
    e = load('55_事件.def.txt')
    note('55_事件.def.txt', e)
    w['events'] = []
    for i, r in enumerate(e.get('事件', {}).get('rows', [])):
        w['events'].append({
            'id': 'e%d' % i, 'text': r['句'], 'seg': r['类'],
            'w': num(r['权'], 1), 'tag': r['属性'] or '',
            'eff': attr_eff(r['属性']) or {}
        })

    return w


TEMPLATE = os.path.join(HERE, 'template.html')


def main():
    out = DEFAULT_OUT
    args = sys.argv[1:]
    if '--out' in args:
        out = args[args.index('--out') + 1]

    w = build_world()
    with open(TEMPLATE, encoding='utf-8') as f:
        html = f.read()

    payload = 'var WORLD = ' + json.dumps(w, ensure_ascii=False, separators=(',', ':')) + ';'
    if '/*__WORLD__*/' not in html:
        print('[FAIL] template.html 里没有 /*__WORLD__*/ 标记')
        sys.exit(1)
    html = html.replace('/*__WORLD__*/', payload)

    with open(out, 'w', encoding='utf-8') as f:
        f.write(html)

    m = w['meta']
    print('[OK] %s' % out)
    print('     表 %d 张 / 行 %d / 事件 %d / 关卡 %d / 灵气 %d 档'
          % (m['tables'], m['rows'], len(w['events']), len(w['stage']), len(w['qi'])))
    for src in m['sources']:
        print('     %-24s %s' % (src['file'], '+'.join(src['tables']) + ' %d 行' % src['rows']))


if __name__ == '__main__':
    main()