# -*- coding: utf-8 -*-
"""配表的结构化读写。

问题：
    以前改表，是拿正则去改文本。一行 `{天资·上品}{上品}{1.00}{...}`，
    想加一列，就得在字符串里插 `{}`，还得保证 PowerShell / 正则的转义不出错。
    这个月初连着两次把表改坏，都是这么坏的。

结论（用户原话）：
    「这东西不就是读取时先转为多维数组放内存么 —— [条目ID][行][列]」

所以这一层只做一件事：
    load → 结构（注释 / 表 / 行 / 列 都在内存里，按 key 索引）
    set / add / del → 直接改结构
    save → 整体重写

    **读写之间不经过正则，改表不经过文本。**

用法：
    from core.sheet import Doc
    d = Doc('data/09_关卡.def.txt')
    d.set('条件', '天资·上品', '系数', '1.35')
    d.add('条件', {'档名': '天资·绝品', '项': '天资', '档': '绝品',
                   '系数': '1.60', '说明': '百年不遇'})
    d.save()

命令行：
    py -3.15 edit.py data/09_关卡.def.txt 条件 天资·上品 系数 1.35
    py -3.15 edit.py data/09_关卡.def.txt --roundtrip
"""
import os
import re

_CELL = re.compile(r"\{([^{}]*)\}")


class Tbl(object):
    def __init__(self, name, cols):
        self.name = name
        self.cols = list(cols)
        self.rows = []            # 每行是 dict，保序
        self.index = {}           # 第一列值 → 行

    # ---- 读 ----
    def find(self, key):
        r = self.index.get(key)
        if r is None:
            raise KeyError('%s 里没有「%s」' % (self.name, key))
        return r

    def get(self, key, col):
        return self.find(key).get(col, '')

    def getf(self, key, col, default=0.0):
        try:
            return float(self.get(key, col))
        except (TypeError, ValueError):
            return default

    # ---- 写 ----
    def set(self, key, col, val):
        if col not in self.cols:
            raise KeyError('%s 没有列「%s」，现有：%s' % (self.name, col, '、'.join(self.cols)))
        self.find(key)[col] = str(val)

    def add(self, rec, replace=False):
        vals = {}
        for c in self.cols:
            vals[c] = str(rec.get(c, ''))
        k = vals[self.cols[0]]
        if k in self.index:
            if not replace:
                raise KeyError('%s 里已有「%s」' % (self.name, k))
            self.index[k].update(vals)
            return self.index[k]
        self.rows.append(vals)
        self.index[k] = vals
        return vals

    def drop(self, key):
        r = self.find(key)
        self.rows.remove(r)
        del self.index[key]

    def add_col(self, col, default=''):
        if col in self.cols:
            return
        self.cols.append(col)
        for r in self.rows:
            r[col] = default


class Doc(object):
    """一个 .def.txt 文件 = 一串块（注释行 / 空行 / 表）"""

    def __init__(self, path):
        self.path = path
        self.blocks = []          # ('raw', text) 或 ('tbl', Tbl)
        self.tables = {}
        self._parse()

    def _parse(self):
        t = None
        with open(self.path, encoding='utf-8') as f:
            for ln, raw in enumerate(f, 1):
                line = raw.rstrip('\n').rstrip()
                s = line.strip()
                if not s or s.startswith('#'):
                    self.blocks.append(('raw', line))
                    continue
                if s.startswith('@cols'):
                    head = s.split(None, 1)[1]
                    name = head.split()[0]
                    cols = _CELL.findall(head)
                    t = Tbl(name, cols)
                    self.tables[name] = t
                    self.blocks.append(('tbl', t))
                    continue
                if t is None:
                    raise SystemExit('%s 第 %d 行：还没声明 @cols' % (self.path, ln))
                vals = _CELL.findall(line)
                if len(vals) != len(t.cols):
                    raise SystemExit('%s 第 %d 行：应有 %d 列，实际 %d 列 —— %s'
                                     % (self.path, ln, len(t.cols), len(vals), s))
                if vals[0] in t.index:
                    raise SystemExit('%s 第 %d 行：第一列「%s」重复' % (self.path, ln, vals[0]))
                rec = dict(zip(t.cols, vals))
                t.rows.append(rec)
                t.index[vals[0]] = rec

    # ---- 取表 ----
    def t(self, name):
        if name not in self.tables:
            raise KeyError('%s 里没有表「%s」，现有：%s'
                           % (self.path, name, '、'.join(self.tables)))
        return self.tables[name]

    # ---- 存 ----
    def save(self):
        out = []
        for kind, obj in self.blocks:
            if kind == 'raw':
                out.append(obj)
                continue
            out.append('@cols %s %s' % (obj.name, ''.join('{%s}' % c for c in obj.cols)))
            for r in obj.rows:
                out.append(''.join('{%s}' % r.get(c, '') for c in obj.cols))
        txt = '\n'.join(out).rstrip() + '\n'
        with open(self.path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
        return self.path


def load_folder(folder):
    """整个目录读成一个 {表名: Tbl}，越界检查跟 tables.load_tables 一致"""
    out = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith('.def.txt'):
            continue
        d = Doc(os.path.join(folder, fn))
        for name, t in d.tables.items():
            if name in out:
                raise SystemExit('配表撞名：%s 在两份文件里都出现' % name)
            out[name] = t
    return out