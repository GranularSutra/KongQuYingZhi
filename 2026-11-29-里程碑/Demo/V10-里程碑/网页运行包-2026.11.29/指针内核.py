#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os as _os
# -*- coding: utf-8 -*-
"""
指针内核 v1.0 —— 按《AI总框架》《词性分类思考11》《低功耗追加式口语》重排

与 v0.8 的根本区别：
  v0.8：导入时把句子抽成事实边（预编译三元组），查询时查表
  v1.0：导入时只建“词条 + 指针(+ 词性候选)”，语义在提问时刻沿指针走

六层结构（对应文档）
  ① 词表层  词 → 候选细标签列表（一词多性多义是常态，不预设）
  ② 存储层  文本 → 词条编号；每条记录词序列/信源/认知层
  ③ 指针层  邻接指针 + 组合命中表 + 反向指针（词→词条）
  ④ 推理层  F 层句法算子（转折/把/被/条件/否定/判断）+ 链式定位（查询期计算）
  ⑤ 指代层  实体编号，代词→编号；多候选即标“指代未定”，不猜
  ⑥ 表达层  提问类型 → 模板 → 槽位填充

用法：
  python3 指针内核.py 语料.txt                 # 交互
  python3 指针内核.py 语料.txt --demo          # 自检
  python3 指针内核.py 语料.txt --lex 词库.csv  # 指定词表
"""

import csv
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

# =====================================================================
# ① 词表层：加载词库，保留全部候选词性与义项
# =====================================================================

ROLE_OF_PREFIX = {'n': 'N', 'v': 'V', 'a': 'A', 'f': 'F'}


class Lexicon:
    """词 → 候选标签列表。一个词允许同时是 F 和 A（和）、V 和 N（用）。"""

    def __init__(self):
        self.tags: Dict[str, List[str]] = {}
        self.senses: Dict[str, List[str]] = {}
        self.freq: Dict[str, int] = {}
        self.usage: Dict[str, List[str]] = {}      # 词典层：词 → 用法标签（不属于分类）
        self.max_len = 1

    def add(self, word: str, tags: List[str], senses: str = '', freq: int = 0):
        word = word.strip()
        if not word:
            return
        cur = self.tags.setdefault(word, [])
        for t in tags:
            if t and t not in cur:
                cur.append(t)
        if senses:
            self.senses.setdefault(word, [])
            for s in re.split(r'[;；]', senses):
                s = s.strip()
                if s and s not in self.senses[word]:
                    self.senses[word].append(s)
        self.freq[word] = freq
        self.max_len = max(self.max_len, len(word))

    def roles(self, word: str) -> List[str]:
        out = []
        for t in self.tags.get(word, []):
            r = ROLE_OF_PREFIX.get(t[0], 'N')
            if r not in out:
                out.append(r)
        return out or ['N']

    def add_usage(self, word: str, tag: str, note: str = ''):
        word = word.strip()
        if not word or not tag:
            return
        cur = self.usage.setdefault(word, [])
        if tag not in cur:
            cur.append(tag)

    def has(self, word: str) -> bool:
        return word in self.tags

    @classmethod
    def load_csv(cls, path: str) -> 'Lexicon':
        lex = cls()
        with open(path, 'r', encoding='utf-8-sig', newline='') as fh:
            rd = csv.DictReader(fh)
            for row in rd:
                w = (row.get('词条') or '').strip()
                tags = [t.strip() for t in (row.get('词性标签') or '').split('|') if t.strip()]
                try:
                    fq = int(row.get('频次') or 0)
                except ValueError:
                    fq = 0
                lex.add(w, tags, row.get('义项（多义词）') or '', fq)
        return lex


# 词库缺失时的最小后备（保证 demo 能跑）
FALLBACK_SEED = {
    '的': ['f_relation_de'], '了': ['f_time_done'], '在': ['f_at_loc', 'f_at_time'],
    '是': ['v_link'], '为': ['v_link'], '属于': ['v_link'], '有': ['v_exist'],
    '和': ['f_logic_and', 'a_norm'], '与': ['f_logic_and'],
    '不': ['f_not_neg'], '没': ['f_not_no'], '没有': ['f_not_no', 'v_exist'],
    '但是': ['f_logic_but'], '但': ['f_logic_but'], '然而': ['f_logic_but'],
    '虽然': ['f_logic_if'], '因为': ['f_logic_because'], '所以': ['f_logic_result'],
    '导致': ['f_logic_result', 'v_cause'], '如果': ['f_logic_if'], '一旦': ['f_logic_if'],
    '把': ['f_relation_make'], '将': ['f_relation_make'], '被': ['f_relation_be'],
    '很': ['a_deg'], '挺': ['a_deg'], '非常': ['a_deg'], '极': ['a_deg'],
    '也': ['f_logic_other'], '都': ['a_scope'], '就': ['f_logic_then'], '才': ['f_logic_then'],
    '吗': ['f_oh'], '呢': ['f_oh'], '什么': ['n_pron_question'], '为什么': ['n_pron_question'],
    '怎么': ['n_pron_question'], '谁': ['n_pron_question'], '哪': ['n_pron_question'],
    '他': ['n_pron_normal'], '她': ['n_pron_normal'], '它': ['n_pron_normal'],
    '我': ['n_pron_normal'], '你': ['n_pron_normal'],
    '他们': ['n_pron_normal'], '它们': ['n_pron_normal'],
    '的': ['f_relation_de'], '之': ['f_relation_de'],
    # 这/那 分类仍是 N（指代），N_F 是词典层的用法，不写进 tags
    '这': ['n_pron_normal'], '那': ['n_pron_normal'],
    '种': ['n_unit', 'n_common'], '类': ['f_same', 'n_common'],
    '个': ['n_unit'], '只': ['n_unit'], '件': ['n_unit'],
    '鸟': ['n_common'], '物种': ['n_common'], '植物': ['n_common'], '动物': ['n_common'],
    # 语义词（词库有则覆盖，无则兜底）
    '松树': ['n_common'], '叶子': ['n_common'], '叶子形状': ['n_common'], '针形': ['a_vision'],
    '木本植物': ['n_common'], '植物': ['n_common'], '冬天': ['n_time'], '寒冷': ['a_touch'],
    '青绿': ['a_vision'], '耐寒': ['a_touch'], '寿命': ['n_common'], '长': ['a_vision', 'v_do'],
    '山雀': ['n_common'], '巢': ['n_common'], '树洞': ['n_loc'], '种子': ['n_common'],
    '小明': ['n_person'], '厨房': ['n_loc'], '饿': ['a_touch'], '想': ['v_need'],
    '吃': ['v_do'], '东西': ['n_common'], '去': ['v_loc'], '来': ['v_loc'],
    '幼苗': ['n_common'], '冻': ['v_freeze', 'a_touch'], '常绿': ['a_vision'],
    '老张': ['n_person'], '记性': ['n_common'], '差': ['a_norm'], '聪明': ['a_norm'],
    '人': ['n_common'], '家门': ['n_common'], '撞': ['v_strike'], '上': ['v_loc', 'n_pos'],
    '结果': ['f_logic_result', 'n_abstract_event'], '真': ['a_deg'], '个': ['n_unit'],
    '根': ['n_common'], '深': ['a_vision'], '干旱': ['a_touch'], '山坡': ['n_loc'],
    '活': ['v_do', 'a_norm'], '下来': ['v_do'], '筑': ['v_do'], '靠': ['v_tool', 'f_logic_base'],
    '储存': ['v_hold'], '过冬': ['v_do'], '读书': ['v_do', 'n_abstract_event'],
    '家里': ['n_loc'], '天下': ['n_common'], '平': ['a_norm', 'v_cause'],
}


def build_lexicon(csv_path: str = '') -> Lexicon:
    lex = Lexicon()
    if csv_path and os.path.exists(csv_path):
        lex = Lexicon.load_csv(csv_path)
        print(f'  词表：{csv_path}（{len(lex.tags)} 词，最大词长 {lex.max_len}）')
    for w, tags in FALLBACK_SEED.items():
        if not lex.has(w):
            lex.add(w, tags)
    use_path = os.path.join(os.path.dirname(os.path.abspath(csv_path)), '用法词典.csv') if csv_path else ''
    if use_path and os.path.exists(use_path):
        with open(use_path, encoding='utf-8-sig', newline='') as fh:
            for row in csv.DictReader(fh):
                lex.add_usage(row.get('词条') or '', row.get('用法标签') or '')
        print(f'  用法词典：{use_path}（{len(lex.usage)} 词，' +
              f'{sum(len(v) for v in lex.usage.values())} 条用法）')
    if not csv_path:
        print(f'  词表：内置兜底（{len(lex.tags)} 词）—— 可用 --lex 词库.csv 换用完整词表')
    return lex


# =====================================================================
# ② 存储层：文本 → 词条（导入期不产生任何事实）
# =====================================================================

DOC_TAG_RE = re.compile(r'^#\[\[\s*source\s*:\s*([^\]]+)\]\]\s*$')


class Entry:
    """一条词条 = 一句话。只存形式与出处，不存结论。"""

    __slots__ = ('eid', 'text', 'doc', 'source', 'tokens', 'patterns', 'layer')

    def __init__(self, eid: int, text: str, doc: str, source: str, tokens: List[dict]):
        self.eid = eid
        self.text = text
        self.doc = doc
        self.source = source
        self.tokens = tokens          # [{'w','tags','roles','qi'}]
        self.patterns: List[str] = []
        self.layer = '字面'            # 认知层标签（字面/引申），由标注块设置


def split_sentences(text: str) -> List[str]:
    parts = re.split(r'(?<=[。！？!?；;\n])', text)
    return [p.strip().strip('“”"') for p in parts if p.strip()]


PUNCT = set('，。、；：！？,.;:!?\"“”\'‘’（）《》〈〉…—·')


# ══════════════════════════════════════════════════════════════
# 结构并合表：相邻两个角色怎么合成一个
# NN=N  AN=N  VN=N  VV=V  AA=A  （A|N|F 作指代即 N）
# NA=定语后置（N 是主体，A 是属性）  NV=定语后置（N 是 V 的主语）
# ══════════════════════════════════════════════════════════════
COMPOSE_TABLE = {
    ('N', 'N'): ('N',    '名词堆叠：前项限定后项，整体仍是一个名词（南京大学 / 小米手机）'),
    ('A', 'N'): ('N',    '定语前置：A 限定 N，整体是名词（长头发）'),
    ('V', 'N'): ('N',    '动宾作名：整体是一个事件名（踢球）；前面已有主语时作谓语'),
    ('V', 'V'): ('V',    '动作并列：两个动作都执行（推敲）'),
    ('A', 'A'): ('A',    '修饰并列：程度/评价叠加（极冷 / 真高）'),
    ('N', 'A'): ('后置',  '定语后置：N 是主体，A 是它的属性 → N has_attr A（面黄 / 肌瘦）'),
    ('N', 'V'): ('后置',  '定语后置：N 是 V 的主语 → N act V（王立于沼上）'),
    ('F', 'N'): ('N',    '指代即名词：功能词作指代时按名词算'),
}
# ── 读法打分：N A N 到底「A 后置」还是「A 前置」，按可核验的证据算分，不靠猜 ──
# 这张表就是“常识”的可核验版本：改这里就等于改判据，判据会跟着打印出来。
NAN_FIT = {
    'n_body':        ('NA', 2.0, '身体部位：后面的 A 是它此刻的状态（面黄 / 肌瘦）'),
    'n_nature':      ('NA', 2.0, '自然物：后面的 A 是它此刻的状态（海枯 / 石烂）'),
    'n_person':      ('AN', 2.0, '人：后面的 N 更可能是他身上的特征/所有物（长头发）'),
    'n_pron_normal': ('AN', 2.0, '指人代词：同上（她长头发）'),
    'n_common':      ('AN', 1.0, '普通物：默认按前置修饰读'),
}
NAN_FALLBACK = ('AN', 0.5, '没有类型证据，按前置修饰读')


def score_nan(a: dict, b: dict, c: dict, lex=None):
    """N A N 三元组：返回 (后置分数+证据, 前置分数+证据)。"""
    kind = next((k for k in NAN_FIT if k in a['tags']), None)
    fit = NAN_FIT.get(kind, NAN_FALLBACK)
    na_s = fit[1] if fit[0] == 'NA' else 0.0
    an_s = fit[1] if fit[0] == 'AN' else 0.0
    na_ev = [f'主语「{a["w"]}」类型 {kind or "未知"} → 表里倾向 {fit[0]}（{fit[2]}）']
    an_ev = list(na_ev)
    if lex is not None:
        if a['w'] + b['w'] in lex.tags:
            na_s += 1.5
            na_ev.append(f'「{a["w"]}{b["w"]}」在词表里 +1.5')
        if b['w'] + c['w'] in lex.tags:
            an_s += 1.5
            an_ev.append(f'「{b["w"]}{c["w"]}」在词表里 +1.5')
    return (na_s, na_ev), (an_s, an_ev)


DEG_WORDS = {'很', '极', '真', '太', '最', '更', '挺', '非常', '特别', '十分', '好'}
# 真做归并的：NN（仅前项未登录/合成）、AN、VV。NA/NV 只打后置标记（不能合并，合了就丢主体）
MERGE_RULES = {'NN', 'AN', 'VV'}


def _merged(a: dict, b: dict, w: str, rule: str, role: str) -> dict:
    return {'w': w, 'tags': [rule], 'roles': [role], 'qi': a['qi'],
            'unknown': False, 'usage': [], 'amb': a.get('amb', False),
            'fwd': a.get('fwd', ''), 'bwd': a.get('bwd', ''),
            'composed': True, 'comp': rule}


def compose_tokens(toks: List[dict], lex=None) -> List[dict]:
    """只做结构切分：标出这一对是什么组合、NP 里谁是谁。

    不合并 token、不造新词。词还是原来那些词，拼名字时才把同一 NP / 同一动作串接起来。
    """
    n = len(toks)
    # ① N A N：先打分再决定 A 挂谁（分数与理由都写进 token，可打印）
    for i in range(n - 2):
        x, y, z = toks[i], toks[i + 1], toks[i + 2]
        if 'P' in (x['roles'][0], y['roles'][0], z['roles'][0]):
            continue
        if x['roles'][0] == 'N' and y['roles'][0] == 'A' and z['roles'][0] == 'N':
            (na_s, na_ev), (an_s, an_ev) = score_nan(x, y, z, lex)
            y['nan_score'] = f'后置 {na_s:.1f} : 前置 {an_s:.1f}'
            if na_s >= an_s:
                y['post_of'] = x['w']
                y['nan_why'] = '后置：' + '；'.join(na_ev)
            else:
                y['anan'] = True
                y['nan_why'] = '前置：' + '；'.join(an_ev)

    for i in range(n - 1):
        a, b = toks[i], toks[i + 1]
        if 'P' in (a['roles'][0], b['roles'][0]):
            continue
        ra, rb = a['roles'][0], b['roles'][0]
        rule = ra + rb
        if rule in ('NN', 'AN', 'VV', 'AA', 'VN'):
            a.setdefault('cnext', rule)
            b.setdefault('cprev', rule)
            if rule == 'NN':
                b['np_mod'] = a['w']          # 前项是限定语
        if rule == 'NV':
            b.setdefault('post_of', a['w'])   # N V：V 的主语就是前面那个 N

    # NP 分组：起点是 N 或 A，向右只吸收 N（且前一项没有 post_of）
    span, i = 0, 0
    while i < n:
        t = toks[i]
        if 'P' in t['roles']:
            i += 1
            continue
        if t['roles'][0] in ('N', 'A'):
            if any(tg == 'n_time' for tg in t['tags']):
                t['np'] = span                 # 时间词自成一体，不与后面的名词合并
                span += 1
                i += 1
                continue
            group, j = [t], i + 1
            while (j < n and toks[j]['roles'][0] == 'N'
                   and 'V' not in toks[j]['roles']      # 双角色词（上/锁）不吞进 NP，它是谓语
                   and not any(tg == 'n_time' for tg in toks[j]['tags'])   # 时间词是状语，不进主体名
                   and 'post_of' not in toks[j - 1]
                   and 'P' not in toks[j]['roles']):
                group.append(toks[j])
                j += 1
            for g in group:
                g['np'] = span
            group[-1]['np_head'] = True
            i = j
            span += 1
        else:
            i += 1
    return toks


def np_text(clause: List[dict], i: int) -> str:
    """把同一个 NP 的词串回一个名字（只在取值时拼，不改分词）。"""
    sp = clause[i].get('np')
    if sp is None:
        return clause[i]['w']
    return ''.join(t['w'] for t in clause if t.get('np') == sp)


def np_end(clause: List[dict], i: int) -> int:
    sp = clause[i].get('np')
    if sp is None:
        return i + 1
    j = i
    while j < len(clause) and clause[j].get('np') == sp:
        j += 1
    return j


COARSE_TG = {'n_common', 'v_do', 'a_norm', 'n_other', 'v_other', 'a_other', 'backN', ''}


def score_cut(cut: List[str], lex: Lexicon) -> int:
    """一种切法的概率分：整词命中越多越高，未登录段和单字碎片扣分。"""
    sc = 0
    for w in cut:
        if w in PUNCT:
            continue
        if not lex.has(w):
            sc -= 5
        else:
            tg = (lex.tags.get(w) or [''])[0]
            sc += 2 if tg not in COARSE_TG else 1
            if len(w) == 1:
                sc -= 1        # 单字碎片，减分
    return sc


def all_cuts(s: str, lex: Lexicon, cap: int = 6) -> List[List[str]]:
    """列出所有「每一段都是词表词」的切法。词表优先，但优先 ≠ 只有一种切法。"""
    n, out = len(s), []
    def rec(i, path):
        if len(out) >= cap:
            return
        if i >= n:
            if path:
                out.append(path)
            return
        if s[i] in PUNCT:
            rec(i + 1, path + [s[i]])
        for L in range(min(lex.max_len, n - i), 0, -1):
            w = s[i:i + L]
            if lex.has(w):
                rec(i + L, path + [w])
    rec(0, [])
    return out


def tokenize(text: str, lex: Lexicon) -> List[dict]:
    """正反向最大匹配取共识；未登录字按字切，标 backN（对应文档的 backN 回退）。"""
    s = re.sub(r'\s+', '', text)
    n = len(s)
    fwd, i = [], 0
    while i < n:
        if s[i] in PUNCT:
            fwd.append((i, s[i]))
            i += 1
            continue
        hit = ''
        for L in range(min(lex.max_len, n - i), 0, -1):
            cand = s[i:i + L]
            if lex.has(cand):
                hit = cand
                break
        if hit:
            fwd.append((i, hit))
            i += len(hit)
        else:
            fwd.append((i, s[i]))
            i += 1
    bwd, j = [], n
    while j > 0:
        if s[j - 1] in PUNCT:
            bwd.append((j - 1, s[j - 1]))
            j -= 1
            continue
        hit = ''
        for L in range(min(lex.max_len, j), 0, -1):
            cand = s[j - L:j]
            if lex.has(cand):
                hit = cand
                break
        if hit:
            bwd.append((j - len(hit), hit))
            j -= len(hit)
        else:
            bwd.append((j - 1, s[j - 1]))
            j -= 1
    bwd.reverse()
    # 正反两遍：一致就用；不一致**标出来**（不静默选正向）
    fwd_words = [w for _, w in fwd]
    bwd_words = [w for _, w in bwd]
    amb = fwd_words != bwd_words
    words = fwd
    # 未登录连续字合并成一个词（专名/新词处理，对应文档“专名有专门函数”）
    merged: List[tuple] = []
    buf = ''
    for _, w in words:
        if w in PUNCT:
            if buf:
                merged.append(buf)
                buf = ''
            merged.append(w)
        elif lex.has(w):
            if buf:
                merged.append(buf)
                buf = ''
            merged.append(w)
        else:
            buf += w
    if buf:
        merged.append(buf)

    compounds: set = set()

    cuts = all_cuts(s, lex)
    if cuts:
        m = min(len(c) for c in cuts)
        cuts = [c for c in cuts if len(c) == m]
        cuts.sort(key=lambda c: -score_cut(c, lex))   # 概率最高的排第一
        cuts = cuts[:4]
    cut_strs = ['|'.join(c) for c in cuts]
    multi_cut = len(cut_strs) > 1
    out = []
    for qi, w in enumerate(merged):
        if w in PUNCT:
            out.append({'w': w, 'tags': ['punct'], 'roles': ['P'], 'qi': qi,
                        'unknown': False, 'usage': [], 'senses': []})
            continue
        if w in compounds:
            out.append({'w': w, 'tags': ['n_common', 'backN'], 'roles': ['N'],
                        'qi': qi, 'unknown': True, 'usage': [], 'senses': []})
            continue
        tags = lex.tags.get(w, [])
        if tags:
            roles = lex.roles(w)
        else:
            # 未登录：默认回退名词（backN）；若后面紧跟名词，则它是修饰语 -> A
            nxt = merged[qi + 1] if qi + 1 < len(merged) else ''
            nxt_is_n = lex.has(nxt) and 'N' in lex.roles(nxt)
            roles = ['A'] if nxt_is_n else ['N']
            tags = ['a_other' if roles == ['A'] else 'backN']
        out.append({'w': w, 'tags': list(tags), 'roles': roles, 'qi': qi,
                    'unknown': not lex.has(w),
                    'usage': list(lex.usage.get(w, [])),
                    'senses': list(lex.senses.get(w, [])),   # 词典召回：词性/词义/用法
                    'amb': amb or multi_cut, 'fwd': '|'.join(fwd_words),
                    'bwd': '|'.join(bwd_words), 'cuts': cut_strs})
    return compose_tokens(out, lex)


def pattern_of(tokens: List[dict]) -> str:
    """词条的组合串：每个词按候选“角色”展开，命中表用（不是打分用）。"""
    return ' '.join('/'.join(t['roles']) for t in tokens)


def bare_patterns(tokens: List[dict], cap: int = 8) -> List[str]:
    """枚举候选读法（每条最多 2 种角色，总组合封顶）。多读法全部保留。"""
    combos = ['']
    for t in tokens:
        rs = t['roles'][:2]
        nxt = []
        for c in combos:
            for r in rs:
                nxt.append(c + r)
            if len(nxt) >= cap:
                break
        combos = nxt[:cap]
    return [c for c in combos if c]


class Store:
    """词条库：反向指针（词→词条）+ 组合命中表（模式→词条）+ 邻接指针。"""

    def __init__(self, lex: Lexicon):
        self.lex = lex
        self.entries: List[Entry] = []
        self.reverse: Dict[str, List[int]] = {}       # 词 → 词条号
        self.combo: Dict[str, List[int]] = {}         # 组合串 → 词条号
        self.docs: Dict[str, dict] = {}               # 文档 → {'entities': [...], 'refs': [...]}

    # ---------- 导入 ----------
    def add_text(self, text: str, doc: str = '文档', source: str = '记载'):
        cur_source = source
        if doc not in self.docs:
            self.docs[doc] = {'entities': [], 'refs': []}
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            m = DOC_TAG_RE.match(line)
            if m:
                cur_source = m.group(1).strip()
                continue
            if line.startswith('#['):
                continue
            for sent in split_sentences(line):
                toks = tokenize(sent, self.lex)
                if not toks:
                    continue
                eid = len(self.entries)
                e = Entry(eid, sent, doc, cur_source, toks)
                e.patterns = bare_patterns(toks)
                self.entries.append(e)
                for t in toks:
                    if not t['unknown']:
                        self.reverse.setdefault(t['w'], []).append(eid)
                for p in e.patterns:
                    self.combo.setdefault(p, []).append(eid)

    # ---------- 指针查询 ----------
    def prev_subject(self, eid: int) -> str:
        """前一条词条里第一个非代词实体词 —— 就近指代的落点。"""
        PRON = {'他', '她', '它', '他们', '她们', '它们', '我', '你', '这', '那'}
        for k in range(eid - 1, -1, -1):
            if k < 0 or k >= len(self.entries):
                break
            for t in self.entries[k].tokens:
                if not is_role(t, 'N') or t['w'] in PRON:
                    continue
                if any(tg in ('n_time', 'n_loc', 'n_number', 'n_unit', 'a_amount')
                       for tg in t['tags']):
                    continue          # 时间/地点/数量不是可指代对象
                return t['w']
        return ''

    def by_word(self, w: str, limit: int = 20) -> List[Entry]:
        ids = self.reverse.get(w, [])
        return [self.entries[i] for i in ids][:limit]

    def by_combo(self, pat: str, limit: int = 20) -> List[Entry]:
        return [self.entries[i] for i in self.combo.get(pat, [])][:limit]

    def stats(self) -> str:
        pats = len(self.combo)
        return (f'  词条 {len(self.entries)} 条 / 词 {len(self.reverse)} 个 / 组合命中 {pats} 种\n'
                f'  导入期事实边：0（语义只在提问时计算）')


# =====================================================================
# ③ 指针层辅助：邻接 + 实体编号（指代）
# =====================================================================

ENTITY_KINDS = ('n_person', 'n_common', 'n_loc', 'n_time', 'n_org', 'n_abstract_event')


def number_entities(store: Store, doc: str):
    """⑤ 指代层：给文档内每个实体编号（E1、E2…），代词绑定到编号。"""
    ents: List[dict] = []
    refs: List[dict] = []
    last_of_kind: Dict[str, str] = {}

    def kind_of(t) -> str:
        for tg in t['tags']:
            if tg in ENTITY_KINDS:
                return tg
        return 'n_common'

    for e in [x for x in store.entries if x.doc == doc]:
        for idx, t in enumerate(e.tokens):
            tags = t['tags']
            if any(tg == 'n_pron_normal' for tg in tags):
                # 代词 → 最近同类的编号；同类多个则记歧义
                kind = 'n_person' if t['w'] in ('他', '她') else None
                cand = [x for x in ents if (kind is None or x['kind'] == kind)]
                if not cand:
                    cand = ents[:]
                refs.append({'eid': e.eid, 'idx': idx, 'surface': t['w'],
                             'to': cand[-1]['id'] if cand else None,
                             'ambig': len([x for x in cand if x['kind'] == (kind or cand[-1]['kind'])]) > 1
                             if cand else False})
                if cand:
                    t['ref'] = cand[-1]['id']
                    t['ref_name'] = cand[-1]['name']
            elif any(tg in ENTITY_KINDS for tg in tags):
                name = t['w']
                exist = next((x for x in ents if x['name'] == name), None)
                if exist:
                    exist['last_eid'] = e.eid
                else:
                    kind = kind_of(t)
                    ent = {'id': f'E{len(ents) + 1}', 'name': name, 'kind': kind,
                           'first_eid': e.eid, 'last_eid': e.eid}
                    ents.append(ent)
                last_of_kind[kind_of(t)] = name
    store.docs[doc]['entities'] = ents
    store.docs[doc]['refs'] = refs
    # 反查：被指的实体名也能命中这些词条（否则“小明想做什么”找不到“他想吃东西”）
    for r in refs:
        if not r['to']:
            continue
        ent = next((x for x in ents if x['id'] == r['to']), None)
        if ent and r['eid'] not in store.reverse.get(ent['name'], []):
            store.reverse.setdefault(ent['name'], []).append(r['eid'])
    return ents, refs


# =====================================================================
# ④ 推理层：F 层句法算子（查询期计算，不落存储）
# =====================================================================

F_BUT = {'但是', '但', '然而', '可是', '不过'}
F_CAUSE = {'因为', '由于'}
F_RESULT = {'所以', '因此', '导致', '于是'}
F_IF = {'如果', '一旦', '假使', '只要'}
F_CONCESS = {'虽然', '虽', '尽管'}
F_ASP = {'了', '着', '过', '起来', '下去', '起来'}
F_MAKE = {'把', '将'}
F_BE = {'被', '受', '挨'}
F_MODAL = {'能', '会', '可以', '可', '要', '必须', '应该', '应当', '得', '愿意', '能够'}

F_NEG = {'不', '没', '没有', '未', '无', '别'}
F_LINK = {'是', '为', '属于', '算', '叫做', '称为', '叫', '等于'}
F_TIME_DONE = {'了', '已经', '曾', '过'}
F_AT = {'在', '于'}
DEG_PRE = {'很', '挺', '非常', '十分', '相当', '太', '更', '最', '特别', '多', '真', '好'}
DEG_POST = {'极', '透了', '死了', '极了', '死', '透'}
DEG = DEG_PRE | DEG_POST
FREQ = {'老', '老是', '经常', '常常', '总是', '偶尔', '时常', '还是', '仍然', '依然'}
F_BASE = {'根据', '依据', '基于', '按', '据', '按照', '依照', '凭'}
F_INSTR = {'用', '使用', '拿', '靠', '借', '仗', '以', 'with', 'by'}
ATTR_STOP = DEG | {'通常', '容易', '会', '可能', '依旧', '仍然', '都', '也', '真', '个', '就', '才', '还', '又'}


class Fact:
    """查询期得出的关系。带读法标记与证据，不写回存储。"""
    __slots__ = ('subj', 'rel', 'obj', 'topic', 'cond', 'neg', 'eid', 'reading', 'src',
                 'deg', 'deg_pos', 'mode', 'quant')

    def __init__(self, subj, rel, obj, topic='', cond='', neg=False, eid=-1, reading='', src=''):
        self.subj, self.rel, self.obj = subj, rel, obj
        self.topic, self.cond, self.neg = topic, cond, neg
        self.eid, self.reading, self.src = eid, reading, src
        self.deg, self.deg_pos = '', ''
        self.mode = ''
        self.quant = ''

    def key(self):
        return (self.subj, self.rel, self.obj, self.topic, self.cond, self.neg)

    def __repr__(self):
        return f'<{self.subj} {self.rel} {self.obj} topic={self.topic} cond={self.cond} neg={self.neg}>'


def is_role(t: dict, role: str) -> bool:
    return role in t['roles']


N_F_USAGE = 'N_F'          # 词典层用法标签：标“用法”，不进分类
N_F_WORDS = {'这', '那'}   # 字面兜底（词典未加载时）


def _is_nf(t: dict) -> bool:
    return N_F_USAGE in t.get('usage', []) or t['w'] in N_F_WORDS


def _is_unit(t: dict) -> bool:
    return 'n_unit' in t.get('tags', []) or 'unit' in t.get('usage', [])


def classify_marks(clause: List[dict], entry: Entry) -> Tuple[List[dict], List['Fact']]:
    """N_F 用法：这/那 是 N（标记属性强、用法槽非空），必须由中心语补足。

      1) X + 这/那 + (量词) + Y   ⇒ X 归入 Y 那一类，产 is_a，重心在 Y
      2) X + 这/那 + (量词)       ⇒ 中心语被省略，落在量词上（“你这种”→“种”），
                                    产 is_a(X, 量词)；这就是“指代后置，突出的是种/人/桌”
      3) 这/那 + (量词) + Y       ⇒ 无 X，合体成“这种鸟/那桌”整体作指代短语，
                                    重心记为 demon_head，等查询期回指前文同类

    X 可跨多 token（雨+燕）、位置不限、不要求未登录。
    """
    facts: List[Fact] = []
    i = 0
    while i < len(clause):
        if not _is_nf(clause[i]):
            i += 1
            continue
        # 量词段
        j = i + 1
        q: List[dict] = []
        while j < len(clause) and _is_unit(clause[j]) and not is_role(clause[j], 'V'):
            q.append(clause[j])
            j += 1
        if j < len(clause) and is_role(clause[j], 'N'):
            anchor, ai = clause[j], j          # 名词中心语
            omitted = False
        elif q:
            anchor, ai = q[-1], i + len(q)     # 中心语省略，落在量词上
            omitted = True
        else:
            i += 1
            continue
        # 左侧 X
        k = i - 1
        while k >= 0 and not _is_nf(clause[k]) \
                and (is_role(clause[k], 'N') or clause[k].get('unknown')):
            k -= 1
        seg = clause[k + 1:i]
        head = anchor['w']
        if seg:
            name = ''.join(x['w'] for x in seg)
            atags = [tg for tg in anchor.get('tags', [])
                     if tg.startswith('n_')
                     and tg not in (N_F_USAGE, 'n_proper', 'n_demon', 'n_unit', 'n_number')]
            mt = dict(seg[0])
            mt['w'] = name
            mt['unknown'] = False
            mt['roles'] = ['N']
            # 分类不动：已知词保留原类；只有未登录（本来没类）才用锚的类补
            mt['tags'] = list(seg[0].get('tags', [])) if not seg[0].get('unknown') else (atags or ['backN'])
            mt['usage'] = list(seg[0].get('usage', [])) + [N_F_USAGE]
            mt['demon_head'] = head
            mt['anchor_omitted'] = omitted
            clause = clause[:k + 1] + [mt] + clause[ai + 1:]
            anchor['class_anchor'] = True
            facts.append(Fact(name, 'is_a', head, topic='demon' if omitted else 'classify',
                              eid=entry.eid, src=entry.source))
            i = k + 2
            continue
        # 无 X：合体，整体是指代短语
        name = ''.join(x['w'] for x in clause[i:ai + 1])
        mt = dict(anchor)
        mt['w'] = name
        mt['unknown'] = False
        mt['roles'] = ['N']
        mt['tags'] = list(anchor.get('tags', []))          # 分类照抄中心语，不动
        mt['usage'] = list(anchor.get('usage', [])) + [N_F_USAGE]
        mt['demon_head'] = head
        mt['anchor_omitted'] = omitted
        clause = clause[:i] + [mt] + clause[ai + 1:]
        i += 1
    return clause, facts


def is_word(t: dict, group) -> bool:
    return t['w'] in group


def find_ref(t: dict) -> str:
    return t.get('ref_name') or t['w']


def tokens_from_cut(cut: List[str], lex) -> List[dict]:
    """按指定切法重建 token 串（切法歧义时逐个切法各读一遍用）。"""
    out = []
    for w in cut:
        if w in PUNCT:
            out.append({'w': w, 'tags': ['punct'], 'roles': ['P'], 'qi': 0,
                        'unknown': False, 'usage': [], 'senses': []})
            continue
        tags = lex.tags.get(w, [])
        roles = lex.roles(w) if tags else ['N']
        out.append({'w': w, 'tags': list(tags), 'roles': roles, 'qi': 0,
                    'unknown': not lex.has(w), 'usage': list(lex.usage.get(w, [])),
                    'senses': list(lex.senses.get(w, []))})
    return compose_tokens(out, lex)


FIXED_PHRASE = {'你好': 'greet', '谢谢': 'thank', '再见': 'bye', '好的': 'agree',
                '所以呢': 'ask_reason', '为什么呢': 'ask_reason', '好吧': 'agree',
                '算了': 'drop', '加油': 'encourage', '没办法': 'helpless'}


def interpret(entry: Entry, store: Store, bind_pron: bool = True) -> List[Fact]:
    """把一条词条按 F 层算子读成若干关系。多读法都产出，互不覆盖。"""
    toks = entry.tokens
    bare = ''.join(t['w'] for t in toks if 'P' not in t['roles'])
    if bare in FIXED_PHRASE:          # 固定短语：整句就是一个招呼，不拆
        return [Fact('', FIXED_PHRASE[bare], bare, eid=entry.eid,
                     src=entry.source, reading='固定短语')]
    facts: List[Fact] = []
    pending_cond = ''
    pats = bare_patterns(toks)
    # 每个候选读法（组合串）都试一遍；读法只用于标注，不用来打分排序
    for reading in pats[:6]:
        clauses = split_clauses(toks)
        carry = None
        ctx: dict = {'_store': store}
        for clause, marker in clauses:
            if marker == 'cond':
                pending_cond = '若:' + clause_text(clause)
                got0 = read_clause(clause, entry, '', carry=carry, ctx=ctx, bind_pron=bind_pron)
                for f0 in got0:
                    f0.cond = pending_cond + (' ' if f0.cond else '')
                facts.extend(got0)
                continue
            if marker == 'concess':
                ctx['concess'] = '虽:' + clause_text(clause)
                pending_cond = ctx['concess']
                continue
            use_carry = None if (clause and is_role(clause[0], 'N')) else carry
            got = read_clause(clause, entry, pending_cond, carry=use_carry, ctx=ctx,
                              bind_pron=bind_pron)
            if not got and len(clause) >= 2 and is_role(clause[0], 'N') \
                    and is_role(clause[1], 'N') and clause[1].get('composed'):
                got = [Fact(clause[0]['w'], 'has_attr', clause[1]['w'], eid=entry.eid,
                            reading='N+N 合成名词，作属性（无谓词）')]
            if marker == 'result':
                pending_cond = '因:' + clause_text(clause)
            elif marker in ('main', 'but', 'concess'):
                pending_cond = ctx.get('concess', '') if marker == 'concess' else ''
            for f in got:
                first = next((x for x in toks if x['roles'] != ['P']), None)
                if first is not None:
                    f.mode = ('描述态（N 起头：先说这个对象）' if is_role(first, 'N')
                              else '执行态（V 起头：先说这个动作）' if is_role(first, 'V') else '')
                f.reading = reading
                f.src = entry.source
                facts.append(f)
            # 主语承接只在“本句自己没给主体”时启用：
            #   句首是名词 → 用它当主语（松树常绿 / 幼苗怕冻）
            #   句首是否定词/动词（不怕寒冷）→ 沿用上句主语
            if got:
                carry = got[0].subj
            elif clause and is_role(clause[0], 'N'):
                carry = find_ref(clause[0])
            # 句首不是名词 → carry 原样留给下一句
            if marker == 'main':
                pending_cond = ''
    # 未知单字属性丢弃：单字未登录多由分词断裂而来，不进结论
    unk = {t['w'] for t in toks if t['unknown']}
    facts = [f for f in facts if not (f.rel == 'has_attr' and len(f.obj) == 1 and f.obj in unk)]

    # 去重（同一关系同一读法只留一条）
    uniq, seen = [], set()
    for f in facts:
        k = f.key()
        if k in seen:
            continue
        seen.add(k)
        uniq.append(f)
    return uniq


MARK_MAIN, MARK_COND, MARK_RESULT, MARK_BUT = 'main', 'cond', 'result', 'but'


def split_clauses(toks: List[dict]) -> List[Tuple[List[dict], str]]:
    """按标点 / 转折 / 因果 / 条件词切分句。转折两侧都保留（不合并、不覆盖）。"""
    out, cur = [], []
    mode = MARK_MAIN
    for t in toks:
        w = t['w']
        if w in (',', '，', '。', '；', ';', '！', '？', '、'):
            if cur:
                out.append((cur, mode))
                cur = []
            mode = MARK_MAIN          # 标点后回到主句模式（“虽然…，他还是去了”）
            continue
        if w in F_BUT:
            if cur:
                out.append((cur, mode))
                cur = []
            mode = MARK_BUT
            continue
        if w in F_CONCESS:
            if cur:
                out.append((cur, mode))
                cur = []
            mode = 'concess'
            continue
        if w in F_IF:
            if cur:
                out.append((cur, mode))
                cur = []
            mode = MARK_COND
            continue
        if w in ('就', '才', '则', '那么'):
            if cur:
                out.append((cur, mode))
                cur = []
            mode = MARK_MAIN
            continue
        if w in F_CAUSE or w in F_RESULT:
            if cur:
                out.append((cur, mode))
                cur = []
            mode = MARK_RESULT if w in F_CAUSE else MARK_MAIN
            continue
        cur.append(t)
    if cur:
        out.append((cur, mode))
    return out


def clause_text(clause: List[dict]) -> str:
    skip = {'的'}
    return ''.join(t['w'] for t in clause if t['w'] not in skip)


def merge_unknown_head(clause: List[dict]) -> List[dict]:
    """句首「已知名词 + 未登录单字」合并成一个名词（雨+燕 -> 雨燕）"""
    if len(clause) >= 2 and is_role(clause[0], 'N') \
            and clause[1].get('unknown') and len(clause[1]['w']) == 1:
        merged = dict(clause[0])
        merged['w'] = clause[0]['w'] + clause[1]['w']
        merged['tags'] = clause[0]['tags'] + ['backN']
        merged['unknown'] = True
        return [merged] + clause[2:]
    return clause


def read_clause(clause: List[dict], entry: Entry, cond: str,
                carry: Optional[str] = None, ctx: Optional[dict] = None,
                bind_pron: bool = True) -> List[Fact]:
    """单句读法：锚点先落地 → 场景 → 状态 → 动作 → 判断。F 层决定谁把谁怎么了。

    carry：上一层的主语。转折/让步从句里再冒出一个名词时，它是这个主体的限定项，
    不是新主体（“松树虽然常绿，但幼苗怕冻” = 松树·幼苗 怕冻）。
    """
    facts: List[Fact] = []
    if not clause:
        return facts
    ctx = ctx if ctx is not None else {}
    clause = merge_unknown_head(clause)
    clause, cls_facts = classify_marks(clause, entry)
    facts.extend(cls_facts)
    subj: Optional[str] = carry
    carried = carry is not None
    subj_tok: Optional[dict] = None
    topic = ''
    obj = ''
    verb = ''
    neg = False
    loc = ''
    time=''
    basis = ''      # F18 依据/基础
    freq = ''       # 频率（老/经常/总是）
    tool = ''       # F19 使用/凭借
    i = 0
    n = len(clause)

    def emit(rel: str, o: str, extra_topic: str = '', deg: str = '', quant: str = ''):
        nonlocal neg
        if o and o != subj:            # 无主语也成句（VN：踢球、做饭、研究生物）
            facts.append(Fact(subj, rel, o, topic=extra_topic or topic,
                              cond=' '.join(dict.fromkeys(
                                  x for x in (cond, basis, tool,
                                              ctx.get('basis', ''), ctx.get('concess', '')) if x)),
                              neg=neg, eid=entry.eid, src=entry.source))
            if deg:
                facts[-1].deg = deg
                facts[-1].deg_pos = '得后'
            if quant:
                facts[-1].quant = quant
            if not ctx.get('quant'):
                neg = False      # 否定只咬最近一个谓词，不管到句末

    while i < n:
        t = clause[i]
        w = t['w']
        roles = t['roles']

        # 模态（F 槽）：能/会/可以/要/必须/应该 + 动作 → 挂在动作前，不丢不倒序
        if w in F_MODAL and i + 1 < n and is_role(clause[i + 1], 'V') \
                and clause[i + 1]['w'] not in F_LINK:
            ctx['modal'] = w
            i += 1
            continue

        # 否定：翻转极性，不落“反事实”
        if w in F_NEG:
            neg = not neg
            i += 1
            continue
        # 以后 / 以前 / 之后 / 之前：先后标记，不洗不丢
        if w in ('以后', '之后', '以前', '之前'):
            time = '时:' + w
            if facts:
                facts[-1].cond = ' '.join(x for x in (facts[-1].cond, '时:' + w) if x)
            i += 1
            continue
        # 频率：老 ≈ often，不进属性
        if w in FREQ or any(tg == 'a_freq' for tg in t['tags']):
            freq = w
            i += 1
            continue
        # 程度词：连续追加刻画的头一段，并到下一个 A 拼成一条属性（不是“条件”）
        if w in DEG_PRE:
            j = i + 1
            if j < n and is_role(clause[j], 'A') and not is_role(clause[j], 'V'):
                tail = ''
                j2 = j + 1
                while j2 < n and clause[j2]['w'] in DEG_POST:
                    tail += clause[j2]['w']; j2 += 1
                if j2 < n and clause[j2]['w'] == '了' and tail:
                    tail += '了'; j2 += 1
                emit('has_attr', clause[j]['w'])       # 属性刻画（a_qual）
                if facts:
                    facts[-1].deg = w + tail          # 程度刻画（a_deg），另占一槽
                    facts[-1].deg_pos = '前置'
                i = j2
                continue
            i += 1
            continue
        # 疑问词落在“V 的”后面：你今天买的什么 → 提问对象是“买的什么”
        if ctx.get('de_ref') and w in ('什么', '谁', '哪个', '哪些', '哪儿', '哪里', '怎么', '为什么'):
            facts.append(Fact(subj or '', 'ask', ctx.pop('de_ref') + '的' + w,
                              eid=entry.eid, src=entry.source))
            i += 1
            continue

        # 判断词：X 是 Y
        if w in F_LINK or (is_role(t, 'V') and any(tg == 'v_link' for tg in t['tags'])):
            if ctx.get('de_ref'):              # 他拿的（指代）是 酱油（补正本体）
                topic_de = ctx.pop('de_ref') + '的'
                j = i + 1
                buf = []
                while j < n and (is_role(clause[j], 'N') or is_role(clause[j], 'A')):
                    buf.append(clause[j]['w'])
                    j += 1
                if buf:
                    facts.append(Fact(subj or '', 'is_a' if w in ('是', '为') else 'is_not',
                                      ''.join(buf), topic=topic_de,
                                      neg=neg or w not in ('是', '为'),
                                      eid=entry.eid, src=entry.source))
                i = j
                continue
            j = i + 1
            if j < n and clause[j]['w'] == '的':
                ctx['de_ref'] = w        # 我打的 / 你今天买的：指代占位，等本体来补
                i = j
                continue
            buf = []
            while j < n and (is_role(clause[j], 'N') or is_role(clause[j], 'A')
                             or clause[j]['w'] in ('的',)):
                t2 = clause[j]
                if any(tg == 'n_time' for tg in t2['tags']):
                    time = t2['w']          # 时长是时间状语，不是宾语（推敲了很久）
                    j += 1
                    continue
                if any(tg == 'n_loc' for tg in t2['tags']):
                    loc = t2['w']           # 地点是状语，不是宾语（想去厨房吃东西）
                    j += 1
                    continue
                if t2.get('class_anchor'):
                    j += 1
                    continue    # 类别锚（“这种鸟”的“鸟”）已由 is_a 记过，不重复进宾语
                if any(tg in ('n_number', 'a_amount') for tg in t2['tags']):
                    qty_txt = t2['w']            # 数量是信息，不丢
                    j += 1
                    continue
                if any(tg == 'n_unit' for tg in t2['tags']):
                    qty_txt = (qty_txt if 'qty_txt' in locals() else '') + t2['w']
                    j += 1
                    continue
                qty = t2['w'] in ('一种', '一个', '一只', '这件', '那件', '这', '那',
                                  '这种', '这类', '那种', '一类')
                if t2['w'] != '的' and not qty:
                    buf.append(find_ref(t2))
                j += 1
            if buf:
                x = ''.join(buf).rstrip('都')
                if j > 0 and clause[j - 1]['w'] == '的':
                    x = x + '的'      # 宾语是“我的/你的”这种代词用法
                if w in ('叫', '称为', '称', '名叫', '叫做'):
                    # 「X 叫 Y」是命名：被命名的是 Y，X 只提供类
                    head = ''
                    for k in range(i - 1, -1, -1):
                        if is_role(clause[k], 'N') and not any(
                                tg in ('n_unit', 'n_number') for tg in clause[k]['tags']):
                            head = clause[k]['w']
                            break
                    for pre in ('这种', '这类', '那种', '这些', '那些', '这', '那', '种', '类'):
                        if head.startswith(pre) and len(head) > len(pre):
                            head = head[len(pre):]      # 「这种鸟」的中心语是「鸟」
                            break
                    if head:
                        subj = x
                        emit('is_a', head)      # 雨燕 is_a 鸟
                    i = j
                    continue
                if subj:
                    emit('is_a', x)
                else:
                    subj = x
                    ctx['quant'] = True      # 量化否定保留到动词
            i = j
            continue
        # 把 / 将：受事前置
        if w in F_MAKE:
            j = i + 1
            objbuf = []
            while j < n and is_role(clause[j], 'N'):
                objbuf.append(find_ref(clause[j]))
                j += 1
            obj = ''.join(objbuf)
            i = j
            continue
        # 被 / 受：施事后置
        if w in F_BE:
            j = i + 1
            buf = []
            while j < n and is_role(clause[j], 'N'):
                buf.append(find_ref(clause[j]))
                j += 1
            if buf:
                emit('act', verb or ('被' + ''.join(buf)))
            i = j
            continue
        # 在 / 于 + N：地点或时间
        if w in F_AT and (not (is_role(t, 'V') and (subj or carried) and i > 0)
                          or (i + 1 < n and any(tg in ('n_loc', 'n_time')
                                                for tg in clause[i + 1]['tags']))):
            j = i + 1
            buf = []
            while j < n and is_role(clause[j], 'N') and not clause[j]['unknown']:
                tags = clause[j]['tags']
                is_plc = any(tg in ('n_loc', 'n_time', 'n_org', 'n_pos') for tg in tags)
                if buf and not is_plc:
                    break
                buf.append(clause[j]['w'])
                j += 1
                if len(buf) >= 2:
                    break
            place = ''.join(buf)
            if place:
                if any(tg == 'n_time' for k in clause[i + 1:j] for tg in k['tags']):
                    time = place
                else:
                    loc = place
            i = j
            continue
        # F18 依据 / F19 凭借：后接名词短语，回填到上一条动作的条件
        if any(tg in ('f_logic_base', 'f_instrument') for tg in t['tags']) \
                or w in F_BASE or w in F_INSTR:
            j = i + 1
            if j < n and clause[j]['w'] == '的':
                ctx['de_ref'] = w        # 我打的 / 你今天买的：指代占位，等本体来补
                i = j
                continue
            buf = []
            while j < n and (is_role(clause[j], 'N') or is_role(clause[j], 'A')):
                if clause[j].get('class_anchor') or clause[j]['w'] in ('的',):
                    j += 1
                    continue
                buf.append(find_ref(clause[j]))
                j += 1
            if buf:
                x = ''.join(buf)
                if any(tg == 'f_logic_base' for tg in t['tags']) or w in F_BASE:
                    basis = '依:' + x
                    ctx['basis'] = basis
                else:
                    tool = '用:' + x
                if facts:                      # 状语后置，回填到已落的那条
                    facts[-1].cond = ' '.join(y for y in (facts[-1].cond, basis or tool) if y)
            i = j
            continue
        # 的：A 的 B -> 话题/限定，中心语作锚点
        if w in ('的', '之'):
            # V 的（后面紧跟 N 或“是”）→ 指代占位，本体在后面补
            prev = clause[i - 1] if i > 0 else None
            if prev is not None and is_role(prev, 'V') and not is_role(prev, 'N'):
                ctx['de_ref'] = prev['w']
                i += 1
                continue
            # X 的 + 判断词（是/不是）→ “X的”整体作名词性替代，直接当主体（我的不是你的）
            if subj and i + 1 < n and (clause[i + 1]['w'] in F_NEG or clause[i + 1]['w'] in F_LINK):
                subj = subj + '的'
                i += 1
                continue
            # N 的 N 且到此为止 → 归属（我的鞋子）
            if subj and not verb and i + 1 < n and is_role(clause[i + 1], 'N') \
                    and all(clause[z]['roles'] == ['P'] for z in range(i + 2, n)):
                facts.append(Fact(clause[i + 1]['w'], 'own_by', subj,
                                  eid=entry.eid, src=entry.source))
                i = n
                continue
            if i + 1 < n and is_role(clause[i + 1], 'N') and subj:
                head = clause[i + 1]['w']
                topic = head
                subj = subj            # 主体不变，中心语进话题
                i += 2
                continue
            i += 1
            continue
        # 属性：N + A（追加刻画）；前一词是未登录单字时视作断裂，不落
        # 程度词前置：很/挺/非常/太 + 特征（“他很傻”）
        if any(tg == 'a_deg' for tg in t.get('tags', [])) and not is_role(t, 'N'):
            nxtt = clause[i + 1] if i + 1 < n else None
            if nxtt is not None and is_role(nxtt, 'A') and not is_role(nxtt, 'V'):
                deg = w
                owner = subj or (clause[i - 1]['w'] if i > 0 and is_role(clause[i - 1], 'N') else '')
                tail = ''
                j2 = i + 2
                while j2 < n and clause[j2]['w'] in DEG_POST:
                    tail += clause[j2]['w']; j2 += 1
                if j2 < n and clause[j2]['w'] == '了' and tail:
                    tail += '了'; j2 += 1
                old = subj
                if owner:
                    subj = owner
                emit('has_attr', nxtt['w'])
                if facts:
                    facts[-1].deg = deg + tail
                    facts[-1].deg_pos = '前置'
                subj = old
                i = j2
                continue
        if is_role(t, 'A') and not is_role(t, 'V'):
            prev = clause[i - 1] if i > 0 else None
            broken = prev is not None and prev['unknown'] and len(prev['w']) == 1
            nxt = clause[i + 1]['w'] if i + 1 < n else ''
            owner = subj
            if prev is not None and is_role(prev, 'N') and prev['w'] not in subj:
                owner = prev['w']          # 定语后置：A 挂在紧邻的那个名词上
            tail = ''
            j2 = i + 1
            while j2 < n and clause[j2]['w'] in DEG_POST:
                tail += clause[j2]['w']; j2 += 1
            if j2 < n and clause[j2]['w'] == '了' and tail:
                tail += '了'; j2 += 1
            if (owner or not broken) and w not in ATTR_STOP:
                old_subj = subj
                if owner:
                    subj = owner
                emit('has_attr', w)             # 属性刻画
                if facts and tail:
                    facts[-1].deg = tail            # 程度刻画，后置
                    facts[-1].deg_pos = '后置'
                subj = old_subj
                i = j2
                continue
            if not owner and not broken and w not in ATTR_STOP \
                    and (i + 1 >= n or nxt in DEG):
                emit('has_attr', w)          # 光一个形容词也成句（漂亮）
                if facts and tail:
                    facts[-1].deg = tail
                    facts[-1].deg_pos = '后置'
                i = j2
                continue
            i += 1
            continue
        # 动词（允许 想/要 + 动词 的连动：想 吃 东西）
        if is_role(t, 'V'):
            # 想/要 + 去 + 地点 + 动作 → 合并成一个动作，地点单独记（“想去厨房吃东西”）
            if w in ('想', '要', '打算', '准备') and i + 3 < n \
                    and is_role(clause[i + 1], 'V') \
                    and any(tg == 'n_loc' for tg in clause[i + 2]['tags']) \
                    and is_role(clause[i + 3], 'V'):
                ctx['intent'] = w
                loc = clause[i + 2]['w']
                i = i + 3
                continue
            # V 与后项组成 NP（AN / NN：长+头发）→ 这是限定语，不是动作
            if t.get('cnext') in ('AN', 'NN') and subj:
                emit('has_attr', np_text(clause, i))
                i = np_end(clause, i)
                continue
            verb = w
            j = i + 1
            verb2 = ''
            if j < n and is_role(clause[j], 'V') \
                    and clause[j]['w'] not in F_LINK \
                    and clause[j]['w'] not in F_AT \
                    and clause[j]['w'] not in F_MAKE \
                    and clause[j]['w'] not in F_BE and clause[j]['w'] != '得':
                verb2 = clause[j]['w']
                j += 1
            asp = []
            while j < n and clause[j]['w'] in F_ASP:
                asp.append(clause[j]['w'])
                j += 1
            tail = ''
            if j < n and clause[j]['w'] == '得':
                j += 1                                    # V 得 A：固定结构
                while j < n and (is_role(clause[j], 'A') or clause[j]['w'] in DEG) \
                        and clause[j]['w'] not in PUNCT:
                    tail += clause[j]['w']
                    j += 1
            if j < n and clause[j]['w'] in ('以后', '之后', '以前', '之前'):
                pass
            if j < n and clause[j]['w'] == '的':
                ctx['de_ref'] = w        # 我打的 / 你今天买的：指代占位，等本体来补
                i = j
                continue
            qty_txt = qty_txt if 'qty_txt' in dir() else ''
            buf = []
            while j < n and (is_role(clause[j], 'N') or is_role(clause[j], 'A')
                             or clause[j]['w'] == '的'):
                if clause[j]['w'] == '的':
                    break        # 交给“的”分支：V + 的 → 指代占位 / 本体补正
                if clause[j]['w'] in ('以后', '之后', '以前', '之前'):
                    break
                if any(tg in ('f_instrument', 'f_logic_base') for tg in clause[j].get('tags', [])):
                    break
                if is_role(clause[j], 'A') and not is_role(clause[j], 'N') \
                        and (j + 1 >= n or clause[j + 1]['w'] in PUNCT):
                    break   # 句末形容词是谓语，不是宾语
                t2 = clause[j]
                if any(tg == 'n_time' for tg in t2['tags']):
                    time = t2['w']          # 时长是时间状语，不是宾语（推敲了很久）
                    j += 1
                    continue
                if any(tg == 'n_loc' for tg in t2['tags']):
                    loc = t2['w']           # 地点是状语，不是宾语（想去厨房吃东西）
                    j += 1
                    continue
                if t2.get('class_anchor'):
                    j += 1
                    continue    # 类别锚（“这种鸟”的“鸟”）已由 is_a 记过，不重复进宾语
                if any(tg in ('n_number', 'a_amount') for tg in t2['tags']):
                    qty_txt = t2['w']            # 数量是信息，不丢
                    j += 1
                    continue
                if any(tg == 'n_unit' for tg in t2['tags']):
                    qty_txt = (qty_txt if 'qty_txt' in locals() else '') + t2['w']
                    j += 1
                    continue
                qty = t2['w'] in ('一种', '一个', '一只', '这件', '那件', '这', '那',
                                  '这种', '这类', '那种', '一类')
                if t2['w'] != '的' and not qty:
                    buf.append(find_ref(t2))
                j += 1
            obj2 = ''.join(buf).rstrip('的') or obj
            if j > 0 and clause[j - 1]['w'] == '的':
                obj2 = obj2 + '的'          # 宾语是“我的/你的”这种代词用法
            de = ctx.pop('de_ref', '')
            emit('act', ctx.pop('modal', '') + ctx.pop('intent', '') + w + verb2
                 + ''.join(asp) + obj2, extra_topic=(de + '的') if de and obj2 else '',
                 deg=tail, quant=qty_txt)
            i = j
            continue
        # 结果：容易/反而/会/可能 + N/V -> 结果
        if w in ('反而', '容易', '会', '可能', '导致', '引起'):
            j = i + 1
            buf = []
            while j < n and (is_role(clause[j], 'N') or is_role(clause[j], 'V')):
                if clause[j]['w'] in F_LINK or clause[j]['w'] in ('反而',):
                    break
                buf.append(clause[j]['w'])
                j += 1
            if subj and buf:
                emit('result', ''.join(buf))
            i = j
            continue
        # 名词
        if is_role(t, 'N'):
            if bind_pron and w in ('他', '她', '它', '他们', '她们', '它们') and not subj:
                st = ctx.get('_store')
                prev = st.prev_subject(entry.eid) if (st and entry.eid >= 0) else ''
                if prev:
                    subj = prev
                    ctx['ref_from'] = w
                    i += 1
                    continue
            name = np_text(clause, i)      # NP 里拼名字，token 不动
            i2 = np_end(clause, i)
            if ctx.get('de_ref') and subj:
                de = ctx.pop('de_ref')
                facts.append(Fact(subj, 'act', de + '的' + name, topic=de + '的',
                                  eid=entry.eid, src=entry.source))
                i = i2
                continue
            if any(tg == 'n_time' for tg in t['tags']):
                time = name
                i = i2
                continue
            if any(tg == 'n_loc' for tg in t['tags']):
                loc = name
                i = i2
                continue
            i = i2
            if subj is None:
                subj = name
                subj_tok = t
            elif carried and not topic:
                topic = name          # 承前主语时，新冒出的名词是限定/话题
                carried = False
            else:
                if not obj:
                    obj = name
            continue
        i += 1

    # 光一个名词也成句：苹果 / 这是苹果之前，先记它是被指称的东西
    words = [t for t in clause if t['roles'] != ['P']]
    if not facts and subj and not verb and not obj and len(words) == 1:
        # 只对“整句就一个名词”兜底；两个名词凑一起不叫成句，得回头换切法
        facts.append(Fact('', 'refer', subj, eid=entry.eid, src=entry.source))

    # 句末收口：地点/时间各自成一条事实
    if subj and time:
        facts.append(Fact(subj, 'at', time, eid=entry.eid))
    if subj and loc:
        facts.append(Fact(subj, 'loc', loc, cond=time, neg=neg, eid=entry.eid))
    elif loc and not facts:
        facts.append(Fact('', 'loc', loc, cond=time, neg=neg, eid=entry.eid))
    return facts


def interpret_with_cuts(entry: Entry, store: Store) -> List[Fact]:
    """词表 → 切词 → 读。读通了就到这，不再折腾。
    读不通才回头：换切法 + 把词典里的词性/义项/用法召回来，再读一遍。"""
    cuts = (entry.tokens[0].get('cuts') if entry.tokens else []) or []
    if cuts:                                  # 先用概率最高的切法读
        tk = tokens_from_cut(cuts[0].split('|'), store.lex)
        if tk:
            facts = interpret(Entry(entry.eid, entry.text, entry.doc, entry.source, tk), store)
            if facts:
                return facts
    facts = interpret(entry, store)
    if facts:
        return facts
    if len(cuts) <= 1:                       # 只有一种切法，换无可换
        return facts
    for cs in cuts:
        tk = tokens_from_cut(cs.split('|'), store.lex)   # 换切法，token 带上义项/用法
        if not tk:
            continue
        sub = interpret(Entry(entry.eid, entry.text, entry.doc, entry.source, tk), store)
        if sub:
            for f in sub:
                f.reading = (f.reading + ' ｜ ' if f.reading else '') + '补救切法：' + cs
            return sub
    return facts



def infer(store: Store, rounds: int = 3) -> List[Fact]:
    """集合推：X is_a C，C 有属性/动作 P ⇒ X 也有 P。只做可核验的传递闭包，不做联想。"""
    base: List[Fact] = []
    for e in store.entries:
        base.extend(interpret(e, store, bind_pron=False))
    isa: Dict[str, set] = {}
    att: Dict[str, set] = {}

    def head(cls: str) -> str:
        for pre in ('所有', '一切', '每个', '每'):
            if cls.startswith(pre) and len(cls) > len(pre):
                return cls[len(pre):]
        return cls

    for f in base:
        if f.rel == 'is_a' and f.subj and f.obj:
            isa.setdefault(f.subj, set()).add(f.obj)
        elif f.rel in ('has_attr', 'act') and f.subj and f.obj:
            att.setdefault(head(f.subj), set()).add((f.rel, f.obj))
    out: List[Fact] = []
    for _ in range(rounds):
        got = 0
        for x, cs in list(isa.items()):
            for c in cs:
                for (rel, o) in att.get(c, ()):
                    if (rel, o) not in att.setdefault(x, set()):
                        att[x].add((rel, o))
                        out.append(Fact(x, rel, o, eid=-1,
                                        reading='推导：%s is_a %s，%s %s %s' % (x, c, c, rel, o),
                                        src='推导'))
                        got += 1
        if not got:
            break
    return out


def interpret_all(store: Store) -> Dict[int, List[Fact]]:
    """对全库跑一遍读法（用于 demo 展示与检索辅助；不缓存成事实表，仅本次内存）"""
    return {e.eid: interpret(e, store) for e in store.entries}


# =====================================================================
# ⑥ 表达层：提问类型 → 模板 → 槽位
# =====================================================================

Q_TYPE = [
    ('why', ('为什么', '为何', '原因')),
    ('intent', ('想做什么', '要做什么', '打算做什么', '准备做什么')),
    ('obj', ('怕什么', '喜欢什么', '吃什么', '靠什么', '用什么', '怕谁')),
    ('attr', ('怎么样', '什么样', '什么形状', '什么颜色', '什么味道', '有什么')),
    ('how', ('怎么', '如何', '怎样')),
    ('where', ('在哪里', '在哪', '哪儿', '哪里', '何处')),
    ('when', ('什么时候', '何时', '几时')),
    ('what', ('是什么', '什么是', '属于什么', '叫什么')),
    ('attr', ('什么样', '什么形状', '什么颜色', '什么味道', '怎么样', '如何', '有什么')),
    ('act', ('做什么', '干什么', '会做什么', '怎么办')),
    ('count', ('几种', '几个', '多少', '几次', '几种')),
    ('yesno', ('吗', '么', '是不是', '会不会', '有没有')),
]

TEMPLATE = {
    'what': lambda s, o, e: f'「{s}」属于「{o}」。',
    'attr': lambda s, o, e: f'「{s}」的「{e}」是「{o}」。' if e else f'「{s}」的属性：{o}。',
    'act':  lambda s, o, e: f'「{s}」的动作是「{o}」。',
    'where': lambda s, o, e: f'「{s}」在「{o}」。',
    'when': lambda s, o, e: f'「{s}」在「{o}」。',
    'why':  lambda s, o, e: f'因为「{s}」，所以「{o}」。',
}


def qtype_of(q: str) -> str:
    for name, kws in Q_TYPE:
        if any(k in q for k in kws):
            return name
    return 'attr'


QWORDS = {'什么', '为什么', '怎么', '谁', '哪', '吗', '呢', '如何', '怎样', '多少', '几',
          '什么样', '什么样', '是不是', '会不会', '有没有', '属于', '的', '是'}


# =====================================================================
# ⑦ 组装：检索 → 沿指针走 → 组答
# =====================================================================

class SessionCtx:
    """会话上下文栈（运行时临时，不写进词条库）。

    只做三件事：
      1. 记本轮谁被提到（实体 + 轮次），供下一轮代词回指；
      2. 记上一轮主体，供省略主语的问句承前；
      3. 歧义时把候选全部摊开，不替用户挑。
    """

    def __init__(self, window: int = 4):
        self.window = window
        self.turn = 0
        self.entities: Dict[str, dict] = {}   # 名字 -> {hits, last, why}
        self.last_subject: Optional[str] = None
        self.last_pron: Optional[str] = None
        self.log: List[dict] = []

    def begin(self, q: str):
        self.turn += 1

    def note(self, name: Optional[str], why: str = ''):
        if not name:
            return
        rec = self.entities.setdefault(name, {'hits': 0, 'last': 0, 'why': ''})
        rec['hits'] += 1
        rec['last'] = self.turn
        rec['why'] = why or rec['why']
        self.last_subject = name

    def candidates(self, window: Optional[int] = None) -> List[str]:
        w = self.window if window is None else window
        alive = [(n, r) for n, r in self.entities.items()
                 if self.turn - r['last'] <= w]
        alive.sort(key=lambda x: (-x[1]['last'], -x[1]['hits']))
        return [n for n, _ in alive]

    def resolve(self, pron: str) -> Tuple[List[str], str]:
        """代词 -> 候选实体：先看“上一轮”说了谁（最紧的语境），
        上一轮唯一 → 直接绑定；上一轮多个 → 并列不猜；上一轮没有 → 放宽窗口。"""
        near = [n for n, r in self.entities.items() if self.turn - r['last'] <= 1]
        if len(near) == 1:
            return near, '上一轮只提到过「%s」' % near[0]
        if len(near) > 1:
            return near, '上一轮同时提到 %d 个实体' % len(near)
        cands = self.candidates()
        if not cands:
            return [], '会话里还没有出现过实体，无法回指'
        if len(cands) == 1:
            return cands, '最近 %d 轮只提到过「%s」' % (self.window, cands[0])
        return cands, '最近 %d 轮里出现过 %d 个实体' % (self.window, len(cands))

    def show(self) -> str:
        if not self.entities:
            return '  （会话栈为空）'
        rows = []
        for n, r in sorted(self.entities.items(), key=lambda x: -x[1]['last']):
            rows.append(f'  · {n}：提到 {r["hits"]} 次，最近第 {r["last"]} 轮'
                        + (f'（{r["why"]}）' if r['why'] else ''))
        return '\n'.join(rows)

    def reset(self):
        self.__init__(self.window)


POSISH = {'上', '下', '里', '中', '内', '外', '前', '后', '边', '面'}

SUBJ_SKIP = {'它', '他', '她', '我', '你', '他们', '它们', '这', '那'}


def resolve_pronoun(store: Store, text: str) -> Tuple[Optional[str], str]:
    """提问侧含代词：取该文档最近编号的实体；多候选则说明（不猜）。"""
    for doc, info in store.docs.items():
        for r in info['refs']:
            if r['surface'] in text and r['to']:
                ent = next((x for x in info['entities'] if x['id'] == r['to']), None)
                if ent:
                    return ent['name'], f'按编号 {r["to"]} 绑定到「{ent["name"]}」'
    return None, ''


def subject_of(q: str, store: Store, q_entries: List[Entry]) -> Tuple[Optional[str], str]:
    toks = tokenize(q, store.lex)
    # 句首「N + 单字」粘合（雨+燕 -> 雨燕）：只认语料里真出现过的写法
    if len(toks) >= 2 and len(toks[0]['w']) == 1 and toks[1]['w'] in q:
        joined = toks[0]['w'] + toks[1]['w']
        if any(joined in e.text for e in store.entries):
            return joined, '问句开头「%s」在语料里作为整体出现' % joined
    for t in toks:
        w = t['w']
        if w in QWORDS or w in SUBJ_SKIP or w in POSISH:
            continue
        if is_role(t, 'N') and (len(w) >= 2 or w not in QWORDS) \
                and (w in store.reverse or any(w in e.text for e in store.entries)):
            return w, '问句里第一个名词是「%s」' % w
    if any(p in q for p in SUBJ_SKIP):
        return resolve_pronoun(store, q)
    return None, ''


def chain_is_a(store: Store, subj: str, max_depth: int = 4) -> List[Tuple[str, int]]:
    """链式定位：A 是 B，B 是 C ⇒ A 是 C。纯查询期计算。"""
    out, seen = [], {subj}
    frontier = [(subj, 0)]
    while frontier:
        cur, d = frontier.pop(0)
        if d >= max_depth:
            continue
        for e in store.by_word(cur):
            for f in interpret(e, store):
                if f.rel == 'is_a' and f.subj == cur and f.obj not in seen:
                    seen.add(f.obj)
                    out.append((f.obj, d + 1))
                    frontier.append((f.obj, d + 1))
    return out


def candidate_entries(store: Store, q: str) -> List[Entry]:
    qt = tokenize(q, store.lex)
    words = [t['w'] for t in qt if t['w'] not in QWORDS and not t['unknown']]
    hits: Dict[int, int] = {}
    for w in words:
        for eid in store.reverse.get(w, []):
            hits[eid] = hits.get(eid, 0) + 1
    # 组合命中：问句自身模式与词条模式有交集
    pat = ''.join(t['roles'][0] for t in qt)
    for eid in store.combo.get(pat, []):
        hits[eid] = hits.get(eid, 0) + 0.5
    order = sorted(hits.items(), key=lambda x: (-x[1], x[0]))
    return [store.entries[i] for i, _ in order]


def answer(store: Store, q: str, verbose: bool = False,
           ctx: Optional['SessionCtx'] = None) -> str:
    q = q.strip()
    if not q:
        return ''
    PRON_ALL = {'他', '她', '它', '他们', '她们', '它们'}
    if ctx:
        ctx.begin(q)

    def finish(text: str) -> str:
        if ctx and subj and len(subj) >= 2 and (subj in store.reverse
                             or any(subj in e.text for e in store.entries)):
            ctx.note(subj, pron_why)
            if pron_why:
                text += '\n\n（指代：%s）' % pron_why
        return text

    qtype = qtype_of(q)
    subj, why_subj = subject_of(q, store, [])
    facts: List[Fact] = []
    used: List[Fact] = []
    cand = candidate_entries(store, q)[:8]
    for e in cand:
        for f in interpret(e, store, bind_pron=False):
            facts.append(f)

    pron_why = ''
    pron = next((p for p in SUBJ_SKIP if p in q), None)

    # —— 代词：先问会话栈；栈里唯一则绑定，多个则并列不猜
    if pron:
        cands, why = (ctx.resolve(pron) if (ctx and pron) else ([], '未启用会话栈'))
        if len(cands) == 1:
            subj = cands[0]
            pron_why = '「%s」回指「%s」：%s' % (pron, subj, why)
        elif len(cands) > 1:
            return finish('代词「%s」有多个候选，不猜：%s\n请点名其中一位再问。'
                          % (pron, '、'.join('「%s」' % c for c in cands)))
        else:
            ents = [x['name'] for d in store.docs.values() for x in d['entities']]
            if ents and (ctx or True):
                prev = pron
                subj = ents[-1]
                pron_why = '「%s」回指「%s」（语料内最近的实体）' % (prev, subj)
            elif pron:
                return finish('代词「%s」在本会话里没有可回指的对象，不猜。' % pron)

    # —— 省略主语（问句里一个名词都没有）：承上一轮主体
    if not subj and ctx and ctx.last_subject:
        toks = tokenize(q, store.lex)
        WH = QWORDS | {'哪里', '哪儿', '哪', '谁', '什么', '怎么', '为什么',
                       '多少', '几个', '几种', '什么时候'}
        nouns = [t['w'] for t in toks if is_role(t, 'N') and t['w'] not in WH
                 and t['w'] not in SUBJ_SKIP]
        if not nouns:
            subj = ctx.last_subject
            pron_why = '问句省略主语，承上一轮主体「%s」' % subj

    # 指代绑定：代词作主体的那条事实，主体换成绑定到的人
    persons = {t['w'] for e in store.entries for t in e.tokens
               if any(tg == 'n_person' for tg in t['tags'])}
    # 代词回指 / 省略承前 / 语料里只有一个“人” → 都把代词主体换成他
    if subj and (pron_why or (len(persons) == 1 and subj in persons)):
        for f in facts:
            if f.subj in PRON_ALL:
                f.subj = subj

    # 指代绑定：该实体名下（含代词已绑定）的词条一并纳入
    if subj:
        seen = {e.eid for e in cand}
        for e in store.entries:
            if e.eid in seen:
                continue
            if subj in e.text or any(t.get('ref_name') == subj for t in e.tokens):
                for f in interpret(e, store, bind_pron=False):
                    facts.append(f)

    # 没有主语（也不是代词/省略承前）→ 问题本身不成立，直接说没有
    if not subj:
        return finish('资料不足：问句里没有可定位的主体，语料无法作答。')

    # 问的是语料里没出现过的实体 → 直接说没有，不做近似
    if subj and not any(subj in e.text for e in store.entries) \
            and subj not in store.reverse:
        return finish('资料不足：语料中没有关于「%s」的记载。' % subj)

    # 按问题类型取关系
    PRON_ALL = {'他', '她', '它', '他们', '她们', '它们'}

    def pick(pred) -> List[Fact]:
        got = []
        for f in facts:
            # 主体可以是问句里点名的另一个名词（“老张记性怎么样” → 主体「记性」）
            if subj and f.subj != subj and f.subj not in PRON_ALL \
                    and not (len(f.subj) >= 2 and f.subj in q):
                continue
            if pred(f):
                if f.key() not in {g.key() for g in got}:
                    got.append(f)
        return got

    def topic_in_q2(topic: str) -> bool:
        return bool(topic) and (topic in q or len(set(topic) & set(q)) / max(1, len(set(topic))) >= 0.6)

    if qtype == 'intent':
        used = pick(lambda f: f.rel == 'act' and f.obj[:1] in ('想', '要', '打算', '准备'))
        if not used:
            used = pick(lambda f: f.rel == 'act')
    elif qtype == 'obj':
        used = pick(lambda f: f.rel == 'act')
    elif qtype == 'what':
        used = pick(lambda f: f.rel == 'is_a' and not f.topic) \
            or pick(lambda f: f.rel == 'is_a')
        if not used and subj:
            for anc, d in chain_is_a(store, subj):
                used.append(Fact(subj, 'is_a', anc, eid=-1, reading=f'{d} 跳链式定位'))
    elif qtype == 'act':
        used = pick(lambda f: f.rel == 'act')
    elif qtype == 'why':
        used = [f for f in facts if f.rel in ('result',) or '原因' in f.cond] or \
               [f for f in facts if f.rel == 'has_attr']
    elif qtype == 'where':
        used = pick(lambda f: f.rel == 'loc')
        if not used:
            def is_place(f):
                if f.rel != 'act':
                    return False
                e = next((x for x in store.entries if x.eid == f.eid), None)
                if not e:
                    return False
                if any(any(tg == 'n_loc' for tg in t['tags']) and t['w'] in f.obj
                       for t in e.tokens):
                    return True
                # 无 n_loc 标注时，看句子是否带趋向/居留标记
                return bool(f.obj) and any(m in e.text for m in ('去', '到', '回', '在'))
            used = pick(is_place) or pick(lambda f: f.rel == 'act' and bool(f.cond))
    elif qtype == 'yesno':
        used = pick(lambda f: f.rel in ('has_attr', 'is_a', 'act'))
    else:  # attr
        topic_q = any(tw in q for tw in ('形状', '颜色', '味道', '寿命', '大小', '重量', '样子'))
        used = []
        if topic_q:
            used = pick(lambda f: bool(f.topic) and topic_in_q2(f.topic)) \
                or pick(lambda f: bool(f.topic))
        used = used or pick(lambda f: f.rel == 'has_attr') \
            or pick(lambda f: f.rel == 'is_a' and bool(f.topic)) \
            or pick(lambda f: f.rel == 'act' and bool(f.cond))

    # 话题过滤：问句里点了某个话题（叶子形状/颜色/寿命…），只留该话题的关系
    def topic_in_q(topic: str) -> bool:
        if not topic:
            return False
        if topic in q:
            return True
        return len(set(topic) & set(q)) / max(1, len(set(topic))) >= 0.6

    topics = [f.topic for f in used if topic_in_q(f.topic)]
    if topics:
        used = [f for f in used if f.topic in topics]

    # 是/否问句：只回答被问的那个谓词，不把全部事实倒出来
    qnouns = [t['w'] for t in tokenize(q, store.lex)
              if is_role(t, 'N') and t['w'] not in QWORDS]
    if qtype == 'yesno' and used:
        keys = [t['w'] for t in tokenize(q, store.lex)
                if (is_role(t, 'A') or is_role(t, 'V')) and t['w'] not in QWORDS]
        keys = [k for k in keys if k not in ('结论',)]
        hit = [f for f in used
               if any(w in (f.obj + f.topic + f.subj + f.cond) for w in keys)]
        # 话题落在问句没提到的另一个实体上（松树·幼苗 怕冻 问的是松树）→ 不算
        hit = [f for f in hit if not f.topic or f.topic in q] or hit
        if not hit:
            # 该谓词在语料里只挂在别的主体上（松树·幼苗 怕冻）→ 是相反情况，不是资料不足
            other = [f for f in facts
                     if any(w in (f.obj + f.topic + f.subj + f.cond) for w in keys)
                     and f.subj != subj]
            if other:
                return finish('相反：语料里是「%s」%s，不是「%s」。'
                              % (other[0].subj, other[0].obj or other[0].rel, subj))
            return finish('资料不足：语料中没有关于「%s」的记载，无法判断。'
                          % ''.join(k for k in keys if k != subj))
        neg_hit = [f for f in hit if f.neg]
        pos_hit = [f for f in hit if not f.neg]
        if neg_hit and not pos_hit:
            used = neg_hit[:1]
        elif pos_hit:
            used = pos_hit[:2]
        else:
            used = hit[:2] or [f for f in used if f.rel == 'has_attr'][:1] or used[:1]

    if not used:
        # 无关系可给 → 退回原文；若连一个内容词都不相交，直接说资料不足
        content = [t['w'] for t in tokenize(q, store.lex)
                   if t['w'] not in QWORDS and t['w'] not in SUBJ_SKIP
                   and (is_role(t, 'N') or is_role(t, 'V') or is_role(t, 'A')
                        or t.get('unknown'))]
        hits = [e for e in candidate_entries(store, q)[:2]
                if any(w in e.text for w in content)]
        if not hits:
            return finish('资料不足：语料中没有关于这个问题的记载。')
        if hits:
            body = '\n'.join(f'  · {e.text}（{e.doc}·词条 {e.eid}）' for e in hits)
            return finish('没有可走通的指针。语料里相关的词条如下，仅供你自行判断：\n' + body +
                      '\n（这是检索结果，不是结论。）')
        return finish('资料不足：语料中没有关于这个问题的记载。')

    REL_TPL = {'is_a': 'what', 'has_attr': 'attr', 'act': 'act', 'loc': 'where'}
    lines = []
    for f in used[:4]:
        if f.rel == 'is_a' and f.topic:
            body = TEMPLATE['attr'](f.subj, f.obj, f.topic)
            lines.append(body if body.endswith('。') else body + '。')
            continue
        if qtype == 'where' and f.rel == 'act':
            place = f.obj[1:] if f.obj[:1] in '去到回在往里' else f.obj
            lines.append('「%s」在「%s」。' % (f.subj, place))
            continue
        tpl = TEMPLATE[REL_TPL.get(f.rel, 'attr')]
        head = ''
        if f.neg:
            head = '（否定）'
        if qtype == 'yesno':
            head = '结论：语料说的是相反的。' if f.neg else '结论：是的。'
        val = f.cond if qtype == 'where' and f.cond else f.obj
        if qtype == 'where' and val[:1] in '去到回在往里':
            val = val[1:]
        txt = tpl(f.subj, val, f.topic)
        if qtype == 'attr' and f.cond:
            txt = f'在「{f.cond}」时，' + txt
        lines.append(head + txt)

    out = '\n'.join(f'{i + 1}. {s}' if len(lines) > 1 else s for i, s in enumerate(lines))
    ev = []
    seen_src = set()
    for f in used[:4]:
        if f.eid < 0:
            ev.append(f'  · 链式定位：{f.subj} → {f.obj}（{f.reading}）')
            continue
        if f.eid in seen_src:
            continue
        seen_src.add(f.eid)
        e = store.entries[f.eid]
        ev.append(f'  · {e.text}（{e.doc}·词条 {e.eid}·信源 {e.source}·读法 {f.reading}）')
    out += '\n\n依据：\n' + '\n'.join(ev)
    if verbose:
        out += '\n\n读法明细：\n' + '\n'.join(
            '  ' + repr(f) for f in used[:6])
    return finish(out)


# =====================================================================
# ⑧ 交互 / 自检
# =====================================================================


def load_corpus(path: str, store: Store):
    with open(path, 'r', encoding='utf-8') as fh:
        text = fh.read()
    title = os.path.splitext(os.path.basename(path))[0]
    before = len(store.entries)
    store.add_text(text, title)
    for doc in store.docs:
        if doc == title:
            number_entities(store, doc)
    print(f'  导入：{path} → 新增词条 {len(store.entries) - before} 条')


DEMO_QS = [
    '松树是什么',
    '松树叶子什么形状',
    '松树耐寒吗',
    '山雀把巢筑在哪里',
    '松树幼苗怕冻吗',
    '老张记性怎么样',
    '小明想做什么',
    '他在哪里',
    '木本植物寿命长吗',
    '量子计算是什么',
]


def run_demo(store: Store):
    print('\n==== 自检（v1.1：同一会话，跨轮指代生效） ====')
    ctx = SessionCtx()
    for q in DEMO_QS:
        print(f'\n问：{q}')
        print(answer(store, q, ctx=ctx))


HELP = """命令：
  :stats              词条 / 词 / 组合命中 / 实体编号
  :word 和            该词的全部词性、义项，以及在语料里的各种用法
  :称 我 大伯         称呼层：亲缘路径 → 称谓（可加 古代/现代 与 场域）
                      例： :称 我 堂弟 / :称 伙计 掌柜 古代 商会
  :ctx                看会话栈（谁被提到过、第几轮）
  :reset              清空会话栈
  :entry 3            看第 3 条词条的词序列与候选读法
  :ask 松树是什么      单问
  :trace on           回答时附读法明细
  :quit"""


def main():
    args = sys.argv[1:]
    path = next((a for a in args if not a.startswith('--')), '')
    lex_path = ''
    if '--lex' in args:
        i = args.index('--lex')
        if i + 1 < len(args):
            lex_path = args[i + 1]
        args = [a for a in args if a not in ('--lex', lex_path)]
    demo = '--demo' in args

    print('\n指针内核 v1.0 · 导入只建指针，语义在提问时计算')
    lex = build_lexicon(lex_path)
    store = Store(lex)

    if not path:
        path = '语料-v1.txt'
    if os.path.exists(path):
        load_corpus(path, store)
    for extra in args:
        if extra.endswith('.txt') and extra != path and os.path.exists(extra):
            load_corpus(extra, store)

    print(store.stats())
    if demo:
        run_demo(store)
        return
    print(HELP)
    trace = False
    ctx = SessionCtx()
    while True:
        try:
            q = input('\n问 > ').strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        q = q.replace('：', ':').strip()
        if q in (':quit', ':q', 'quit', 'exit'):
            break
        if q == ':stats':
            print(store.stats())
            for doc, info in store.docs.items():
                print(f'  {doc}：实体 ' + '、'.join(f"{x['id']}={x['name']}" for x in info['entities']))
            continue
        if q.startswith(':word'):
            w = q[len(':word'):].strip()
            if not w:
                print('  用法： :word 和')
                continue
            print(f'\n  「{w}」')
            print(f'    候选词性：{" / ".join(store.lex.tags.get(w, [])) or "（未登录）"}')
            print(f'    顶层角色：{" / ".join(store.lex.roles(w))}')
            for s in store.lex.senses.get(w, []):
                print(f'    义项：{s}')
            print(f'    在语料里出现 {len(store.reverse.get(w, []))} 条词条：')
            for e in store.by_word(w)[:5]:
                for f in interpret(e, store):
                    print(f'      · {e.text}  →  {f.subj}-[{f.rel}]->{f.obj}  (读法 {f.reading})')
            continue
        if q.startswith(':称'):
            arg = q[len(':称'):].strip().split()
            try:
                import 称呼内核 as call
            except ImportError:
                print('  未找到 称呼内核.py')
                continue
            r = call.Resolver()
            if _os.path.exists('家谱.txt'):
                r.load_file('家谱.txt')
            a = arg[0] if arg else '我'
            b = arg[1] if len(arg) > 1 else ''
            era = arg[2] if len(arg) > 2 else '现代'
            dom = arg[3] if len(arg) > 3 else '家庭'
            out = r.address(a, b, era, dom)
            if not out['term']:
                print(f'  {out["reason"]}')
                continue
            print(f'  {out["a"]} 对 {out["b"]}（{dom}·{era}）：叫「{out["term"]}」')
            if out['ambig']:
                print('  [多路径] ' + ' / '.join(c['term'] for c in out['candidates']))
            for c in out['candidates']:
                print(f'    路径 {c["path"]}   归约键 {c["key"]}   步数 {c["steps"]}')
            continue
        if q == ':ctx':
            print(ctx.show())
            continue
        if q in (':reset', ':clear'):
            ctx.reset()
            print('  会话栈已清空')
            continue
        if q.startswith(':entry'):
            arg = q[len(':entry'):].strip()
            if not arg.isdigit() or int(arg) >= len(store.entries):
                print('  用法： :entry 0')
                continue
            e = store.entries[int(arg)]
            print(f'\n  词条 {e.eid}：{e.text}（{e.doc}·{e.source}·层 {e.layer}）')
            print('  词序列：' + ' '.join(f"{t['w']}[{'/'.join(t['tags']) or 'backN'}]"
                                        for t in e.tokens))
            print('  候选读法：' + ' ，'.join(e.patterns[:6]))
            for f in interpret(e, store):
                print(f'    → {f.subj}-[{f.rel}]->{f.obj} 话题={f.topic} 条件={f.cond} 否定={f.neg}')
            continue
        if q.startswith(':trace'):
            trace = q.endswith('on')
            print(f'  读法明细：{"开" if trace else "关"}')
            continue
        if q.startswith(':ask'):
            q = q[len(':ask'):].strip()
            if not q:
                continue
        print()
        print(answer(store, q, verbose=trace, ctx=ctx))


if __name__ == '__main__':
    main()
