# -*- coding: utf-8 -*-
"""parse · 自由输入能被听懂多少

问题不是「能不能解析一句话」，是「**内置的字够不够用**」。

做法：
    1. 先把纯虚词删掉（个、了、的、点、些……），中文的插入词基本都在这里
    2. 动作别名摊开，按字数从长到短排
    3. 名词从现成的表里直接抽（丹药、法器、功法、建筑、阵法、境界、宗职……）
    4. 从左到右扫，先咬动作，再咬名词，咬不动的才算「漏」
    5. 漏字里去掉虚词，剩下的才是**真缺的词**

用法：
    py -3.15 mind/parse.py "我想去逛街"
    py -3.15 mind/parse.py --demo       跑一批测试句，报总覆盖率
    py -3.15 mind/parse.py --vocab      看现在认识多少个词
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'core'))

from tables import load_tables                                # noqa: E402

# 预处理时直接删掉的纯虚词
DROP = set('个了着的点儿些吧呢啊嘛呀哈')

# 不算「缺」的字：语气、代词、介词、虚词
SKIP = set('我你他她它的了要去想能会就都也还再很把被给和跟与在从到为一有没不这那个几时候些么呢吧啊呀好的得着一上下里进出过起把将让使')

# 数字与量词：算识别，不算缺
NUM = set('一二三四五六七八九十百千万两半零几')
MEASURE = set('年月天日颗块石次门趟招只件张条把口亩尺斤分刻载')
SKIP |= NUM | MEASURE

# 抽名词的表：表名 → 取哪一列
NOUN_SRC = [
    ('丹药', '名'), ('法器', '名'), ('功法', '名'), ('阵法', '名'),
    ('傀儡', '名'), ('建筑', '名'), ('灵脉', '名'), ('宗职', '职'),
    ('组织', '名'), ('境界', '境界'), ('人物', '模板'), ('宗规模', '规模'),
]

DEMO = [
    '我想去逛街',
    '闭关三年，冲一次筑基',
    '去坊市买一颗破境丹',
    '上山采药换点灵石',
    '拜个师父，学门功法',
    '杀人夺宝，抢了他的丹',
    '在家种田养家',
    '每天打坐吐纳',
    '跟师兄切磋两招',
    '下一趟秘境碰碰运气',
    '把家传的玉佩卖了换钱',
    '借一百石，明年还三百',
    '逃到别的宗门去投靠',
    '替人守夜，换一颗丹',
    '等下一个潮',
    '我不想努力了',
]


def load_all():
    tb = load_tables(os.path.join(ROOT, 'data'))

    acts = {}
    for r in tb['动作'].rows:
        name = r.s('动作')
        acts[name] = {
            'alias': [x.strip() for x in r.s('别名').split('、') if x.strip()],
            'need': r.s('要件'),
            'obj': r.s('对象'),
            'book': r.s('动哪本账'),
            'note': r.s('说明'),
        }

    nouns = {}
    if '词' in tb:
        for r in tb['词'].rows:
            w = r.s('词')
            if w:
                nouns.setdefault(w, r.s('类'))
    for tbl, col in NOUN_SRC:
        if tbl not in tb:
            continue
        for r in tb[tbl].rows:
            w = r.s(col)
            if w and len(w) >= 2:
                nouns.setdefault(w, tbl)

    keys = []
    for name, a in acts.items():
        for al in a['alias']:
            keys.append((al, 'A', name))
    for w, tbl in nouns.items():
        keys.append((w, 'N', tbl))
    keys.sort(key=lambda x: (-len(x[0]), x[0]))
    return acts, nouns, keys


def clean(text):
    return ''.join(c for c in text if c not in DROP)


def parse(text, keys):
    s = clean(text)
    hits = []
    miss = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in ' ，。、；：！？\t\n「」（）':
            i += 1
            continue
        for w, kind, name in keys:
            if s.startswith(w, i):
                hits.append((kind, name, w))
                i += len(w)
                break
        else:
            miss.append(ch)
            i += 1
    return hits, ''.join(miss), s


def report(text, acts, keys, verbose=True):
    hits, miss, s = parse(text, keys)
    solid = [c for c in miss if c not in SKIP]
    total = len([c for c in s if c not in ' ，。、；：！？\t\n'])
    got = total - len(solid)
    if verbose:
        print('  输入  %s' % text)
        if hits:
            for kind, name, w in hits:
                if kind == 'A':
                    a = acts[name]
                    print('    动作  %-6s ←「%s」  要件 %-10s 动账 %s'
                          % (name, w, a['need'] or '—', a['book']))
                else:
                    print('    名词  %-6s ←「%s」  （出自 %s 表）' % (name, w, name))
        else:
            print('    命中  （一个都没有）')
        if solid:
            print('    漏    「%s」  ← 这些字我们的表里没有' % ''.join(solid))
            if not [h for h in hits if h[0] == 'A']:
                print('    你是不是想   %s' % ' / '.join(suggest(text, acts)))
        elif miss:
            print('    漏    「%s」（全是虚词，不算缺）' % miss)
        needs = []
        for kind, name, w in hits:
            if kind == 'A':
                nd = acts[name]['need']
                if nd:
                    needs.extend([x for x in nd.split('、') if x])
        if needs:
            print('    这一条要  %s  —— 有没有，他自己心里有数'
                  % '、'.join(sorted(set(needs))))
        print('    覆盖  %d/%d = %d%%' % (got, total, round(100.0 * got / max(1, total))))
        print()
    return got, total, solid


def suggest(text, acts, k=3):
    """没认出来时，给几个最像的动作。不是猜，是把选项摆回给玩家。"""
    import difflib
    names = list(acts.keys())
    pool = []
    for n, a in acts.items():
        pool.extend(a['alias'])
    hit = difflib.get_close_matches(text, pool, n=k, cutoff=0.3)
    out = []
    for h in hit:
        for n, a in acts.items():
            if h in a['alias'] and n not in out:
                out.append(n)
    if not out:
        out = names[:k]
    return out[:k]


def main():
    acts, nouns, keys = load_all()
    a = sys.argv[1:]

    if '--vocab' in a:
        al = sum(len(v['alias']) for v in acts.values())
        print()
        print('  动作 %d 个，别名 %d 条' % (len(acts), al))
        print('  名词 %d 个（来自 %d 张现成的表）' % (len(nouns), len(NOUN_SRC)))
        print('  合计可识别词条 %d' % (al + len(nouns)))
        print()
        print('  名词按表分布：')
        cnt = {}
        for w, t in nouns.items():
            cnt[t] = cnt.get(t, 0) + 1
        for t, c in sorted(cnt.items(), key=lambda x: -x[1]):
            print('    %-8s %3d' % (t, c))
        return 0

    if a and a[0] != '--demo':
        for q in a:
            report(q, acts, keys)
        return 0

    print()
    print('  ▸ 自由输入：这些字我们认不认')
    print()
    G = T = 0
    gaps = {}
    worst = []
    for q in DEMO:
        g, t, solid = report(q, acts, keys)
        G += g
        T += t
        for c in solid:
            gaps[c] = gaps.get(c, 0) + 1
        if t and g / t < 0.8:
            worst.append((q, g, t))
    print('  ' + '─' * 68)
    print('  总计  %d/%d = %d%%   词表 %d 条'
          % (G, T, round(100.0 * G / max(1, T)), len(keys)))
    print()
    print('  最常漏的字：%s'
          % '、'.join('%s×%d' % (k, v) for k, v in
                      sorted(gaps.items(), key=lambda x: -x[1])[:12]))
    print()
    if worst:
        print('  覆盖不到八成的句子：')
        for q, g, t in worst:
            print('    %-20s %d%%' % (q, round(100.0 * g / t)))
        print()
    print('  **能忍的空缺在 15% 以内**：漏几个虚词没关系，')
    print('  漏一个实词，玩家写的话就变成另一个意思了。')
    return 0


if __name__ == '__main__':
    sys.exit(main())