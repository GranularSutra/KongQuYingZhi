# -*- coding: utf-8 -*-
"""defs 加载器：把 defs/*.txt 编译成内核词表。

设计照抄游戏业的三件套（这是 20 年摸出来的，不是发明）：

  1. 数据驱动      —— 词条、别称、规则全在 txt 里，代码里一个具体的字都不许硬编码
  2. 加载顺序      —— 文件名排序就是加载顺序，后面的覆盖前面的（Skyrim load order）
  3. 覆盖补丁      —— @override / @remove / @alias，不改原件也能改行为（RimWorld PatchOperation）

另加一条游戏业用血换来的规矩：

  4. 强制校验      —— 配表系统最大的坑是"改错一个字，没人拦，静默跑歪"。
                     所以加载前先跑 lint，ERROR 一律拒绝加载（Minecraft datapack 就是这么干的）。

用法：
    from defs_loader import load
    lx = load()                     # 读 defs/ 下全部 *.def.txt
    lx.cid("野")                     # 和 lexicon_v4.KernelLexicon 同一套接口
    lx.lint_errors                   # 加载期错误（空列表才算健康）

命令行：
    py -3.15 defs_loader.py              # 编译 + 打印统计
    py -3.15 defs_loader.py --lint       # 只跑校验
"""
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

DEFS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "defs")

ALLOWED_CHANNELS = {"物", "动", "视", "听", "触", "嗅味", "意",
                    "关系", "数", "逻辑", "价值", "指代"}
ALLOWED_TIERS = {"S1", "S2", "S3"}

ENTRY_RE = re.compile(r"^\s*(?P<name>[^{}]+?)\s*"
                      r"\{(?P<chan>[^{}]*)\}\s*"
                      r"\{(?P<tier>[^{}]*)\}\s*"
                      r"\{(?P<en>[^{}]*)\}\s*"
                      r"\{(?P<comp>[^{}]*)\}\s*$")
DIRECTIVE_RE = re.compile(r"^\s*@(?P<kind>\w+)\s*(?P<rest>.*)$")


class Entry:
    __slots__ = ("name", "chan", "tier", "en", "comp", "src")

    def __init__(self, name, chan, tier, en, comp, src):
        self.name = name
        self.chan = chan
        self.tier = tier
        self.en = en
        self.comp = comp
        self.src = src

    def __repr__(self):
        return "Entry(%s %s %s %s %s)" % (self.name, self.chan, self.tier,
                                          "|".join(self.en), self.comp)


def _parse_pairs(rest):
    """@alias 旧 {新} → ('旧', '新')；@order 大 > 小 → ('大','小')"""
    m = re.match(r"^\s*(\S+)\s*\{(.*?)\}\s*$", rest)
    if m:
        return m.group(1), m.group(2).strip()
    m = re.match(r"^\s*(\S+)\s*>\s*(\S+)\s*$", rest)
    if m:
        return m.group(1), m.group(2)
    return None


class Defs:
    def __init__(self):
        self.entries: List[Entry] = []
        self.alias: Dict[str, str] = {}       # 旧写法 → 内核名
        self.sim: Dict[str, str] = {}
        self.order: List[Tuple[str, str]] = []
        self.value: Dict[str, int] = {}
        self.actions: List[str] = []
        self.errors: List[str] = []
        self.warns: List[str] = []
        self.files: List[str] = []

    # ---------- 加载 ----------
    def load_dir(self, path: str = DEFS_DIR) -> "Defs":
        names = sorted(f for f in os.listdir(path) if f.endswith(".def.txt"))
        if not names:
            self.err("E00", "defs 目录里没有 *.def.txt：%s" % path)
            return self
        for fn in names:
            self.files.append(fn)
            self.load_file(os.path.join(path, fn), fn)
        return self

    def load_file(self, full: str, short: str = "") -> "Defs":
        with open(full, encoding="utf-8") as f:
            for lineno, raw in enumerate(f, 1):
                self._line(raw.rstrip("\n"), "%s:%d" % (short or os.path.basename(full), lineno))
        return self

    def _line(self, s: str, where: str):
        s = s.strip()
        if not s or s.startswith("#"):
            return
        m = DIRECTIVE_RE.match(s)
        if m:
            self._directive(m.group("kind"), m.group("rest"), where)
            return
        m = ENTRY_RE.match(s)
        if not m:
            self.err("E01", "%s 这一行不符合 `名字 {通道} {层} {英文} {组成}`：%s" % (where, s))
            return
        name = m.group("name").strip()
        en = tuple(x.strip() for x in m.group("en").split("|") if x.strip())
        comp = m.group("comp").strip()
        e = Entry(name, m.group("chan").strip(), m.group("tier").strip(), en, comp, where)
        idx = self._find(name)
        if idx is None:
            self.entries.append(e)
        else:
            self.entries[idx] = e       # 后加载的覆盖先加载的（load order）

    def _directive(self, kind, rest, where):
        if kind == "override":
            m = ENTRY_RE.match(rest)
            if not m:
                self.err("E02", "%s @override 格式不对：%s" % (where, rest))
                return
            name = m.group("name").strip()
            if self._find(name) is None:
                self.err("E03", "%s @override 目标不在内核里：%s" % (where, name))
                return
            self._line(rest, where)
        elif kind == "remove":
            name = rest.strip()
            idx = self._find(name)
            if idx is None:
                self.err("E04", "%s @remove 目标不在内核里：%s" % (where, name))
            else:
                self.entries.pop(idx)
        elif kind in ("alias", "sim"):
            p = _parse_pairs(rest)
            if not p:
                self.err("E05", "%s @%s 格式不对（要 `@%s 旧 {新}`）：%s" % (where, kind, kind, rest))
                return
            tbl = self.alias if kind == "alias" else self.sim
            old, new = p
            if old in tbl and tbl[old] != new:
                self.warn("W01", "%s 别名 %s 被重复指向：%s → %s（先前是 %s）"
                          % (where, old, old, new, tbl[old]))
            tbl.setdefault(old, new)
        elif kind == "order":
            p = _parse_pairs(rest)
            if not p:
                self.err("E06", "%s @order 格式不对：%s" % (where, rest))
            else:
                self.order.append(p)
        elif kind == "value":
            p = _parse_pairs(rest)
            try:
                self.value[p[0]] = int(float(p[1]))
            except (TypeError, ValueError, IndexError):
                self.err("E07", "%s @value 格式不对：%s" % (where, rest))
        elif kind == "action":
            self.actions.append(rest.strip())
        elif kind == "file":
            pass
        else:
            self.err("E08", "%s 未知指令 @%s" % (where, kind))

    def _find(self, name):
        for i, e in enumerate(self.entries):
            if e.name == name:
                return i
        return None

    # ---------- 校验 ----------
    def err(self, code, msg):
        self.errors.append("%s %s" % (code, msg))

    def warn(self, code, msg):
        self.warns.append("%s %s" % (code, msg))


class DefLexicon:
    """和 lexicon_v4.KernelLexicon 同接口，但数据来自 defs/。"""

    def __init__(self, defs: Defs):
        self.defs = defs
        atoms = [e for e in defs.entries if not e.comp]
        derivs = [e for e in defs.entries if e.comp]
        self._atoms, self._derivs = atoms, derivs
        self.entries = [(e.name, e.chan, e.tier, e.en) for e in atoms + derivs]
        self.words = [e[0] for e in self.entries]
        self.id = {w: i for i, w in enumerate(self.words)}
        self.size = len(self.words)
        self.n_atom = len(atoms)
        self._chan = [e[1] for e in self.entries]
        self._tier = [e[2] for e in self.entries]
        self._comp = [e.comp for e in atoms + derivs]
        self._cluster = [e[3] for e in self.entries]
        self._alias: Dict[str, int] = {}
        self._sim: Dict[str, int] = {}
        for i, e in enumerate(self.entries):
            for a in e[3]:
                self._alias.setdefault(a.lower(), i)
        for i, w in enumerate(self.words):
            self._alias.setdefault(w, i)
        for old, new in defs.alias.items():
            tgt = self.id.get(new)
            if tgt is not None:
                self._alias.setdefault(old, tgt)
        for old, new in defs.sim.items():
            tgt = self.id.get(new)
            if tgt is not None:
                self._alias.setdefault(old, tgt)
                self._sim[old] = tgt
        self.lint_errors = defs.errors
        self.lint_warns = defs.warns

    # ---- 查（与 KernelLexicon 一致）----
    def cid(self, key: str) -> Optional[int]:
        i = self.id.get(key)
        if i is not None:
            return i
        return self._alias.get(key.lower()) if key else None

    def word(self, cid: int) -> str:
        return self.words[cid] if 0 <= cid < self.size else "?"

    def is_kernel(self, key: str) -> bool:
        return self.cid(key) is not None

    def is_atom(self, cid: int) -> bool:
        return 0 <= cid < self.n_atom

    def channel(self, cid: int) -> str:
        return self._chan[cid] if 0 <= cid < self.size else ""

    def tier(self, cid: int) -> str:
        return self._tier[cid] if 0 <= cid < self.size else ""

    def cluster(self, cid: int) -> Tuple[str, ...]:
        return self._cluster[cid] if 0 <= cid < self.size else ()

    def compose_of(self, cid: int) -> Optional[Tuple[int, ...]]:
        if not (self.n_atom <= cid < self.size):
            return None
        comp = self._comp[cid]
        if not comp:
            return None
        out = tuple(self.id[p] for p in comp.split("+") if p in self.id)
        return out or None

    def origin(self, cid: int) -> str:
        return "defs"

    def by_channel(self, ch: str) -> List[int]:
        return [i for i, c in enumerate(self._chan) if c == ch]

    def by_tier(self, tier: str) -> List[int]:
        return [i for i, t in enumerate(self._tier) if t == tier]

    def stats(self) -> Dict[str, int]:
        d: Dict[str, int] = {}
        for c in self._chan:
            d[c] = d.get(c, 0) + 1
        return d


# ------------------------------------------------------------
# lint：配表系统的命门
# ------------------------------------------------------------
def lint(defs: Defs) -> Defs:
    names = [e.name for e in defs.entries]
    seen = {}
    for e in defs.entries:
        if e.name in seen:
            defs.err("E10", "重复 ID：%s（%s 与 %s）" % (e.name, seen[e.name], e.src))
        seen[e.name] = e.src
        if e.chan not in ALLOWED_CHANNELS:
            defs.err("E11", "通道非法：%s 用了 %r（%s）" % (e.name, e.chan, e.src))
        if e.tier not in ALLOWED_TIERS:
            defs.err("E12", "层非法：%s 用了 %r（%s）" % (e.name, e.tier, e.src))

    name_set = set(names)
    atom_set = {e.name for e in defs.entries if not e.comp}
    for e in defs.entries:
        if not e.comp:
            continue
        parts = [p.strip() for p in e.comp.split("+") if p.strip()]
        if len(parts) != 2:
            defs.err("E13", "派生必须是两元：%s = %s（%s）" % (e.name, e.comp, e.src))
            continue
        if e.name in parts:
            defs.err("E14", "自引用：%s 的组成里有自己（%s）" % (e.name, e.src))
        for p in parts:
            if p not in name_set:
                defs.err("E15", "组成部件不在内核：%s 引用了 %s（%s）" % (e.name, p, e.src))
            elif p not in atom_set and p != e.name:
                defs.err("E16", "组成必须落在原子上：%s 引用了派生 %s（%s）" % (e.name, p, e.src))

    for old, new in list(defs.alias.items()) + list(defs.sim.items()):
        if new not in name_set and new not in defs.alias:
            defs.err("E17", "别名目标不在内核：%s → %s" % (old, new))
        if old == new:
            defs.warn("W02", "别名指向自己，等于没写：%s" % old)

    eng = {}
    for e in defs.entries:
        for a in e.en:
            w = a.lower()
            eng.setdefault(w, []).append(e.name)
    for w, owners in eng.items():
        if len(owners) > 1 and len(set(owners)) > 1:
            defs.warn("W03", "英文词挂在多个概念上：%s → %s" % (w, owners))
    return defs


def load(path: str = DEFS_DIR, strict: bool = True) -> DefLexicon:
    defs = Defs().load_dir(path)
    lint(defs)
    lx = DefLexicon(defs)
    if strict and defs.errors:
        raise SystemExit("defs 校验失败，拒绝加载：\n  " + "\n  ".join(defs.errors[:20]))
    return lx


if __name__ == "__main__":
    lx = load(strict=False)
    print("文件：", "、".join(lx.defs.files))
    print("内核：原子 %d + 派生 %d = %d 条" % (lx.n_atom, lx.size - lx.n_atom, lx.size))
    print("层：", {t: len(lx.by_tier(t)) for t in ("S1", "S2", "S3")})
    print("通道：", lx.stats())
    print("别名 %d 条 / 模拟标签 %d 条 / 序数种子 %d 对 / 价值种子 %d 条 / 动作 %d 个"
          % (len(lx.defs.alias), len(lx.defs.sim), len(lx.defs.order),
             len(lx.defs.value), len(lx.defs.actions)))
    if lx.lint_errors:
        print("\nERROR %d：" % len(lx.lint_errors))
        for e in lx.lint_errors:
            print("  ", e)
    if lx.lint_warns:
        print("\nWARN %d：" % len(lx.lint_warns))
        for w in lx.lint_warns[:30]:
            print("  ", w)
    if not lx.lint_errors:
        print("\n校验通过。")