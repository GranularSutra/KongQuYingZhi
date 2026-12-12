# -*- coding: utf-8 -*-
"""lab_check.py —— 新表先在 lab/ 里过一遍，不进主库

规矩：**新表不许直接写进 data/ 或 defs/。**
先在 lab/ 单独跑，跑通了再搬。搬之前主库一点不受影响。

    py -3.15 lab_check.py              看 lab 下所有表
    py -3.15 lab_check.py 植物           看一张

查四件事：
  1. 表头列数和每行列数对不对得上（对不上就是 { } 打错）
  2. 第一列（唯一键）有没有重
  3. 数字列里有没有混进非数字
  4. 引用的东西在不在主库里（主料、生境、职位、境界）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core.template import load_tables, load      # noqa: E402

LAB = os.path.join(HERE, 'lab')
DEFS = os.path.join(HERE, 'defs')
DATA = os.path.join(HERE, 'data')

# 每条：表名 → [(列名, 指向的表, 是否必填)]
REFS = {
    '食植': [('生境', '地表', False)],
    '器物': [('主料', '材质', False)],
    '经营': [('主职', '职位', True), ('产物', '物质+材质', False)],
    '宗职': [],
    '法器': [('阶', '境界', True)],
    '炼器': [('阶', '境界', True)],
    '境界': [],
    '突破': [('从', '境界', True), ('到', '境界', True)],
    '事件': [],
    '结局': [],
}

# 器物专用料：不进木作链，但确实是材质。木作链只认木竹，所以单列。
GENERIC = {'陶', '麻', '草', '纸', '铜', '铁', '丝', '皮', '布', '石', '玉', '骨'}

NUMERIC = {
    '食植': ['亩产斤', '价文'],
    '器物': ['工', '耐久年', '值石'],
    '经营': ['岗数', '耗量', '产量', '范围里'],
    '宗职': ['占脉%', '年耗石', '管事'],
    '宗规模': ['人数', '金丹', '筑基', '炼气', '杂役', '年耗石'],
    '法器': ['工日', '成率', '价石', '年养石'],
    '炼器': ['成率基准'],
    '境界': ['寿元', '年耗石', '累计石', '战力'],
    '突破': ['要石', '要年', '成率'],
    '事件': ['权'],
}


def main():
    lab = load_tables(LAB) if os.path.isdir(LAB) else {}
    if not lab:
        print('  lab/ 是空的。')
        return 1

    main_t = {}
    for d in (DEFS, DATA):
        if os.path.isdir(d):
            main_t.update(load_tables(d))

    bad = 0
    only = [a for a in sys.argv[1:] if not a.startswith('-')]

    for name in sorted(lab):
        if only and name not in only:
            continue
        tb = lab[name]
        cols = list(tb.cols)
        rows = tb.rows
        issues = []

        # 1. 列数
        for i, r in enumerate(rows, 1):
            got = len(r._d)
            if got != len(cols):
                issues.append('第 %d 行列数 %d ≠ 表头 %d：%s' % (i, got, len(cols), r._d))

        # 2. 唯一键
        seen = {}
        for i, r in enumerate(rows, 1):
            k = r.s(cols[0])
            if k in seen:
                issues.append('第 %d 行键「%s」与第 %d 行重复' % (i, k, seen[k]))
            seen[k] = i

        # 3. 数字列
        for col in NUMERIC.get(name, []):
            if col not in cols:
                issues.append('缺数字列「%s」' % col)
                continue
            for i, r in enumerate(rows, 1):
                v = r.s(col).strip()
                if v in ('', '-', '全年'):
                    continue
                try:
                    float(v.rstrip('%'))
                except ValueError:
                    issues.append('第 %d 行「%s」不是数字：%s' % (i, col, v))

        # 4. 引用
        for col, tbl, must in REFS.get(name, []):
            if col not in cols:
                issues.append('缺引用列「%s」' % col)
                continue
            pool = set()
            for one in tbl.split('+'):
                src = lab.get(one) or main_t.get(one)
                if src is not None:
                    pool |= {src.rows[i].s(src.cols[0]) for i in range(len(src.rows))}
            for i, r in enumerate(rows, 1):
                v = r.s(col).strip()
                if v in ('', '-') and not must:
                    continue
                if v not in pool and v not in GENERIC:
                    issues.append('第 %d 行「%s」=「%s」在 %s 里找不到' % (i, col, v, tbl))

        # 5. 字段里不许出现裸大括号 —— 会撑破列边界，且是静默错位
        for col in cols:
            for i, r in enumerate(rows, 1):
                v = r.s(col)
                if '{' in v or '}' in v:
                    issues.append('第 %d 行「%s」含大括号：%s' % (i, col, v))

        mark = '✓' if not issues else '✗'
        print('%s %-6s %3d 行 × %2d 列' % (mark, name, len(rows), len(cols)))
        for s in issues:
            print('    ' + s)
        bad += len(issues)

    print()
    print('  %d 个问题。' % bad if bad else '  lab 全通，可以搬进 data/ 了。')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())