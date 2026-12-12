# -*- coding: utf-8 -*-
"""edit · 改表的唯一入口

不要再拿正则去改 .def.txt。这个工具把表读成 [表][行][列]，改完整体重写。

    py -3.15 edit.py <文件> <表名> <第一列值> <列名> <新值>
    py -3.15 edit.py <文件> --list                 看这张文件里有哪些表
    py -3.15 edit.py <文件> --roundtrip            读一遍写一遍，验证不丢东西
    py -3.15 edit.py <目录> --check                整个目录读一遍

例：
    py -3.15 edit.py data/09_关卡.def.txt 条件 天资·上品 系数 1.35
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))

from sheet import Doc                                       # noqa: E402


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 1
    path = a[0]

    if '--roundtrip' in a:
        d = Doc(path)
        before = {(t.name, k): dict(v) for t in d.tables.values()
                  for k, v in t.index.items()}
        d.save()
        d2 = Doc(path)
        after = {(t.name, k): dict(v) for t in d2.tables.values()
                 for k, v in t.index.items()}
        if before != after:
            diff = [k for k in before if before.get(k) != after.get(k)]
            print('✗ 不一致 %d 处：%s' % (len(diff), diff[:5]))
            return 1
        print('✓ roundtrip %d 张表 %d 行，读写无损'
              % (len(d2.tables), sum(len(t.index) for t in d2.tables.values())))
        return 0

    if '--list' in a:
        d = Doc(path)
        for t in d.tables.values():
            print('  %-12s %3d 行  %s' % (t.name, len(t.rows), '、'.join(t.cols)))
        return 0

    if len(a) != 5:
        print('用法：edit.py 文件 表名 第一列值 列名 新值')
        return 2

    _, tbl, key, col, val = a
    d = Doc(path)
    t = d.t(tbl)
    old = t.get(key, col)
    t.set(key, col, val)
    d.save()
    print('✓ %s · %s · %s：%s → %s' % (tbl, key, col, old, val))
    return 0


if __name__ == '__main__':
    sys.exit(main())