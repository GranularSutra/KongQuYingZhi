# -*- coding: utf-8 -*-
"""配表读取：一行一条，大括号分列。

    @cols 境界 {阶} {寿元} {突破} {战力} {进度}

    炼气一层 {1} {80} {92} {1} {120}

列名在 @cols 里声明，数据行按顺序对位。空行和 # 注释忽略。
和 V4 的 defs/ 是同一套思路：数据在表里，代码只认格式。
"""
import os
from typing import Dict, List, Optional


class Row:
    def __init__(self, name: str, vals: List[str], cols: List[str], src: str):
        self.name = name
        self.src = src
        self._d = {}
        for i, c in enumerate(cols):
            self._d[c] = vals[i] if i < len(vals) else ""

    def s(self, k: str) -> str:
        return self._d.get(k, "")

    def i(self, k: str) -> int:
        v = self.s(k).strip()
        try:
            return int(float(v))
        except ValueError:
            return 0

    def f(self, k: str) -> float:
        try:
            return float(self.s(k).strip())
        except ValueError:
            return 0.0

    def __repr__(self):
        return "Row(%s)" % self.name


class Table:
    def __init__(self, path: str):
        self.path = path
        self.rows: List[Row] = []
        self.by_name: Dict[str, Row] = {}
        self.cols: List[str] = []
        self._parse()

    def _parse(self):
        cur_cols: List[str] = []
        with open(self.path, encoding="utf-8") as f:
            for lineno, raw in enumerate(f, 1):
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                if s.startswith("@cols"):
                    head = s[5:].strip()
                    first = head.find("{")
                    self.table_name = head[:first].strip()
                    cur_cols = [x for x in _braces(head[first:])]
                    self.cols = cur_cols
                    continue
                i = s.find("{")
                if i < 0:
                    continue
                name = s[:i].strip()
                vals = _braces(s[i:])
                r = Row(name, vals, cur_cols, "%s:%d" % (os.path.basename(self.path), lineno))
                self.rows.append(r)
                if name in self.by_name:
                    raise SystemExit("配表重复条目：%s（%s）" % (name, r.src))
                self.by_name[name] = r

    def get(self, name: str) -> Optional[Row]:
        return self.by_name.get(name)

    def names(self) -> List[str]:
        return [r.name for r in self.rows]


def _braces(s: str) -> List[str]:
    out, buf, depth = [], [], None
    for ch in s:
        if ch == "{":
            if depth is None:
                depth = 0
                buf = []
            else:
                buf.append(ch)
        elif ch == "}":
            if depth is not None:
                out.append("".join(buf).strip())
                depth = None
        elif depth is not None:
            buf.append(ch)
    return out


def load_tables(root: str) -> Dict[str, Table]:
    """读目录下全部 *.def.txt，按 @cols 里的表名登记。"""
    out: Dict[str, Table] = {}
    for fn in sorted(os.listdir(root)):
        if not fn.endswith(".def.txt"):
            continue
        t = Table(os.path.join(root, fn))
        out[getattr(t, "table_name", fn)] = t
    return out