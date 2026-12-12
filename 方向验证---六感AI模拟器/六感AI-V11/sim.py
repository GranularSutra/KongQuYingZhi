# -*- coding: utf-8 -*-
"""入口 · 装配，然后跑

    py -3.15 sim.py                  全跑
    py -3.15 sim.py --only sect      只跑一块
    py -3.15 sim.py --off sect       关掉一块
    py -3.15 sim.py --list           看有哪些插件

数据从两个地方来：defs/（老表）和 data/（新表）。
加数据 = 往目录里扔 .txt。加逻辑 = 往 plugins/ 扔 .py。
两者都不需要改这个文件。
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
for sub in ('core', 'geo', 'society'):
    sys.path.insert(0, os.path.join(ROOT, sub))

from template import Loader, load_tables        # noqa: E402
from plugin import Registry, Ctx                # noqa: E402
from matterbook import load_book                # noqa: E402
from terrain import load_geo                    # noqa: E402
from world import load_world                    # noqa: E402


def load_all():
    ld = Loader(os.path.join(ROOT, 'defs'))
    extra = load_tables(os.path.join(ROOT, 'data'))
    ld.t.update(extra)
    ld.check()
    return ld


def main():
    argv = sys.argv[1:]
    reg = Registry().discover(os.path.join(ROOT, 'plugins'))

    if '--list' in argv:
        print('  插件：')
        for p in reg.plugins:
            print('    %-14s %-8s order=%-3d 需要 %s'
                  % (p.NAME, p.TITLE, p.ORDER, '、'.join(p.NEEDS) or '—'))
        return

    def grab(flag):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 < len(argv):
                return [x for x in argv[i + 1].split(',') if x]
        return []

    only = grab('--only')
    off = grab('--off')
    if only:
        reg.only(only)
    if off:
        reg.off(off)

    ld = load_all()
    book, _ = load_book(os.path.join(ROOT, 'defs'))
    geo, _ = load_geo(os.path.join(ROOT, 'defs'))
    w = load_world(os.path.join(ROOT, 'defs'))

    print('=' * 78)
    print('  六感AI · 世界账本')
    print('  表 %d 张 ｜ 聚落 %d 人 ｜ 插件 %d 个'
          % (len(ld.t), w.in_settlement, len(reg.plugins)))
    print('=' * 78)

    ctx = Ctx(ld, w, book, geo)
    reg.run(ctx)

    if len(ctx.out) > 1:
        print()
        print('=' * 78)
        print('  黑板 ctx.shared（插件之间只能通过这里交换）')
        for k, v in ctx.shared.items():
            print('    %-12s %s' % (k, v))
        print('=' * 78)


if __name__ == '__main__':
    main()