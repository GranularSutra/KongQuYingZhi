# -*- coding: utf-8 -*-
"""动态地图 · 给一个种子，长出一片大陆

原来的图是手画的：九个地标的海拔写在代码里，一个字都不能错。
那不是生成，那是描图。

这一版把「九个点在哪、多高、脚下是什么」全部交给种子。
剩下的还是老规矩：高程插值、坡度分带、洼地积水 —— 一格一格算出来。

    py -3.15 geo/worldgen.py 42         看 42 号世界
    py -3.15 geo/worldgen.py 42 7 99    并排看三个世界

同一个种子永远同一片大陆。图要能重跑，不可以每次都不一样。
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'core'))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402
from terrain import Terrain      # noqa: E402

# 生成的点长什么样：类型 -> (海拔下限, 上限, 脚下地类)
KINDS = [
    ('城', 0.12, 160, 360, '官道'),
    ('镇', 0.20, 220, 480, '农田'),
    ('村', 0.28, 260, 620, '农田'),
    ('山', 0.24, 900, 2100, '裸岩'),
    ('泽', 0.16, 140, 260, '沼泽'),
]

NAME_HEAD = '青白丹断黑云枯落天石雾寒赤黄苍碧'
NAME_TAIL = {'城': '城', '镇': '镇', '村': '村', '山': '山', '泽': '泽'}


class Row:
    """最小的行对象。够 Terrain 用就行：s() 取串，i() 取整。"""

    def __init__(self, **kw):
        self._d = kw

    def s(self, k, d=''):
        return str(self._d.get(k, d))

    def i(self, k, d=0):
        return int(self._d.get(k, d))

    def f(self, k, d=0.0):
        return float(self._d.get(k, d))


def _pick_kind(rng):
    r = rng.random()
    acc = 0.0
    for k, p, lo, hi, foot in KINDS:
        acc += p
        if r <= acc:
            return k, lo, hi, foot
    return KINDS[-1][0], KINDS[-1][2], KINDS[-1][3], KINDS[-1][4]


def make(seed, n=60, k=9, mind=2):
    """种子 -> (places, elev, foot)。同一个 seed 永远同一个结果。"""
    rng = random.Random(seed)
    pts = []
    guard = 0
    while len(pts) < k and guard < 6000:
        guard += 1
        gx, gy = rng.randint(1, n // 6 - 1), rng.randint(1, n // 6 - 1)
        if all((gx - a) ** 2 + (gy - b) ** 2 > mind ** 2 for a, b, _, in pts):
            pts.append((gx, gy, None))

    used = set()
    places, elev, foot = [], {}, {}
    for gx, gy, _ in pts:
        kd, lo, hi, ft = _pick_kind(rng)
        # 起名：一个字 + 一个字 + 类型字，撞了就换
        for _try in range(50):
            name = (rng.choice(NAME_HEAD) + rng.choice(NAME_HEAD) + NAME_TAIL[kd])
            if name not in used:
                break
        used.add(name)
        z = rng.randint(lo, hi)
        places.append(Row(地=name, x=gx, y=gy, 归属='', 灵脉='-'))
        elev[name] = z
        foot[name] = ft
    return places, elev, foot


def show(seed, n=60):
    places, elev, foot = make(seed, n)
    surf = load_tables(os.path.join(ROOT, 'defs'))['地表'].rows
    geo = Terrain(places, surf, n=n, elev=elev, foot=foot)
    cnt = {}
    for y in range(n):
        for x in range(n):
            c = geo.at(x, y)
            cnt[c.地] = cnt.get(c.地, 0) + 1
    print('  ── 种子 %d ──' % seed)
    tags = '  '.join('%s(%dm,%s)' % (p.s('地'), elev[p.s('地')], foot[p.s('地')])
                     for p in places)
    print('  地标 %d 个：%s' % (len(places), tags))
    print('  地类：%s' % '  '.join('%s%d' % (k, v) for k, v in
                                 sorted(cnt.items(), key=lambda kv: -kv[1])))
    return places, elev, foot, cnt


def main():
    seeds = [int(a) for a in sys.argv[1:]] or [42]
    print('=' * 78)
    print('  动态地图 · 一个种子，一片大陆')
    print('=' * 78)
    print()
    for s in seeds:
        show(s)
        print()
    if len(seeds) > 1:
        print('  同一批种子永远长出同一批图。改一个数，整张图跟着变。')


if __name__ == '__main__':
    main()