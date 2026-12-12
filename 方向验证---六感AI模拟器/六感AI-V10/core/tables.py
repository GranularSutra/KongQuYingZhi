# -*- coding: utf-8 -*-
"""配表读取：一行一个词条，大括号分列。改数据不用改代码。

    @cols 欲望 {标签} {主根} {辅根} {缺口} {投影}
    {贪婪}{意}{眼}{财富}{多要、囤积}

规则：
    - 以 # 开头是注释；空行跳过
    - @cols 声明这一张表的列名
    - 重复的条目直接报错退出，不静默覆盖（改表最容易出的错就是撞名）
"""
import os
import re

_CELL = re.compile(r"\{([^{}]*)\}")


class Row:
    def __init__(self, cols, vals):
        self._d = dict(zip(cols, vals))

    def s(self, k, default=""):
        return self._d.get(k, default)

    def f(self, k, default=0.0):
        try:
            return float(self._d.get(k, default))
        except (TypeError, ValueError):
            return default

    def i(self, k, default=0):
        try:
            return int(float(self._d.get(k, default)))
        except (TypeError, ValueError):
            return default

    @property
    def name(self):
        for k in self._d:
            return self._d[k]


class Table:
    def __init__(self, name, cols):
        self.name = name
        self.cols = cols
        self.rows = []
        self._seen = {}

    def add(self, vals, where):
        r = Row(self.cols, vals)
        key = r.s(self.cols[0])
        if key in self._seen:
            raise SystemExit("配表撞名：%s 里的「%s」在 %s 与 %s 各出现一次"
                             % (self.name, key, self._seen[key], where))
        self._seen[key] = where
        self.rows.append(r)
        return r


def load_tables(folder):
    out = {}
    if not os.path.isdir(folder):
        raise SystemExit("找不到配表目录：%s" % folder)
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".def.txt"):
            continue
        path = os.path.join(folder, fn)
        t = None
        with open(path, encoding="utf-8") as f:
            for ln, raw in enumerate(f, 1):
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("@cols"):
                    parts = line.split(None, 1)[1]
                    name = parts.split()[0]
                    cols = _CELL.findall(parts)
                    t = Table(name, cols)
                    out[name] = t
                    continue
                if t is None:
                    raise SystemExit("%s 第 %d 行：还没声明 @cols" % (fn, ln))
                vals = _CELL.findall(line)
                if len(vals) != len(t.cols):
                    raise SystemExit("%s 第 %d 行：应有 %d 列，实际 %d 列"
                                     % (fn, ln, len(t.cols), len(vals)))
                t.add(vals, "%s:%d" % (fn, ln))
    return out