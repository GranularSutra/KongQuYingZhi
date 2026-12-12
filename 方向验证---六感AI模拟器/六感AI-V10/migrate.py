# -*- coding: utf-8 -*-
"""migrate.py —— 把 lab 里测通的表搬进主库

跑一次就够。留下的价值是：哪天想重来，知道当时是怎么搬的。

    py -3.15 migrate.py

规则：
  1. 替代表（植物/造物/经营）按 @cols 段落整段替换 defs/50_生计.def.txt
  2. 新表（宗门/法器/境界）直接落到 data/
  3. 物质表补四行（麻、草、漆、靛），因为植物表的"产"要指过去
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.join(HERE, 'lab')
DEFS = os.path.join(HERE, 'defs')
DATA = os.path.join(HERE, 'data')

LIFE = os.path.join(DEFS, '50_生计.def.txt')
MATTER = os.path.join(DEFS, '20_物质与地.def.txt')


def read(p):
    return io.open(p, encoding='utf-8').read()


def write(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


def lab_block(fn, newname=None, rename=None):
    """取 lab 文件里从 # 注释到表结束的整段。"""
    s = read(os.path.join(LAB, fn))
    if newname:
        s = s.replace('@cols ' + s.split('@cols ', 1)[1].split('\n')[0].split(' ')[0],
                      '@cols ' + newname, 1)
    if rename:
        for a, b in rename.items():
            s = s.replace('{%s}' % a, '{%s}' % b)
    return s.rstrip() + '\n'


def replace_section(text, table, block):
    """把 text 里 @cols table 到下一个 @cols 之前整段换掉（含前一行注释块）。"""
    lines = text.split('\n')
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith('@cols ' + table + ' '):
            start = i
            break
    if start is None:
        raise SystemExit('找不到表：' + table)
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith('@cols '):
            end = j
            break
    return '\n'.join(lines[:start]) + '\n' + block + '\n' + '\n'.join(lines[end:])


def add_matter_rows(text):
    """物质表末尾补四行。"""
    rows = [
        '{麻}{纤}{斤}{0.02}{0}{1}{织粗布、搓绳、编鞋。一年一收，收了要沤}',
        '{草}{饲}{斤}{0.005}{0.1}{1}{喂牲口、编席、盖顶。最贱的一样东西}',
        '{漆}{漆}{斤}{0.05}{0}{1}{割木得的汁。刷船刷伞，十年不坏}',
        '{靛}{染}{斤}{0.06}{0}{1}{蓝草打的。一缸靛染半村的布}',
    ]
    lines = text.split('\n')
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith('@cols 物质 '):
            start = i
            break
    if start is None:
        raise SystemExit('找不到物质表')
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith('@cols '):
            end = j
            break
    # 插在最后一行数据之后
    k = end
    while k > start and lines[k - 1].strip() == '':
        k -= 1
    add = [r for r in rows if r.split('}')[0][1:] not in text]
    return '\n'.join(lines[:k] + add + lines[k:])


def main():
    # ---- 1. 物质表补行 ----
    m = read(MATTER)
    before = m.count('\n')
    m2 = add_matter_rows(m)
    if m2 != m:
        write(MATTER, m2)
        print('物质表：补了 %d 行' % (m2.count('\n') - before))

    # ---- 2. 替代表 ----
    life = read(LIFE)

    plant = lab_block('植物.def.txt', newname='植物', rename={'漆木': '漆', '蓝草': '靛'})
    life = replace_section(life, '植物', plant)
    print('植物：已替换')

    craft = lab_block('造物.def.txt', newname='造物',
                      rename={'耐久年': '耐久', '值石': '值'})
    life = replace_section(life, '造物', craft)
    print('造物：已替换')

    biz = lab_block('经营.def.txt', newname='经营')
    life = replace_section(life, '经营', biz)
    print('经营：已替换')

    write(LIFE, life)

    # ---- 3. 新表 ----
    for fn in ('宗门.def.txt', '法器.def.txt', '境界.def.txt'):
        s = read(os.path.join(LAB, fn))
        write(os.path.join(DATA, fn), s)
        print('新表：data/%s' % fn)

    print()
    print('搬完了。跑 py -3.15 tpl.py --check 看有没有死链。')


if __name__ == '__main__':
    main()