# -*- coding: utf-8 -*-
"""一条命令，把所有的账重算一遍。

改完 defs 里任何一个数，跑这个。
不想看细节就只看最后那张表。

    py -3.15 run_all.py            全跑，只出摘要
    py -3.15 run_all.py -v         全跑，出全文
    py -3.15 run_all.py flux       只跑一个
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

# 名字、路径、看哪一行算结论
JOBS = [
    ('数据核对', 'verify_data.py', '→'),
    ('木材链', 'verify_wood.py', '验收'),
    ('地理', 'verify_geo.py', '五条'),
    ('推理链', 'verify_chain.py', '五条'),
    ('模板', 'verify_template.py', '五条'),
    ('木作账', os.path.join('story', 'demo_wood.py'), '【五】'),
    ('货运', os.path.join('society', 'freight.py'), '【五】'),
    ('通量', os.path.join('society', 'flux.py'), '自给率'),
    ('灵力账', os.path.join('society', 'qi.py'), '养得起金丹'),
    ('世界账本', 'sim.py', '修士总数占人口'),
    ('模板总账', 'tpl.py --check', '引用全通'),
    ('人物', 'sim.py --only people', '全图'),
    ('缺口', 'sim.py --only niche', '名声租金'),
    ('朝廷', 'sim.py --only court', '这叫不存在'),
    ('时序', 'sim.py --only tick', '见底'),
    ('一生', 'sim.py --only life', '总评'),
    ('器物', 'sim.py --only estate', '年年要还'),
    ('屋', 'sim.py --only shelter', '组织比砖先坏'),
    ('宗职', 'sim.py --only role', '养不起自己'),
    ('选种', 'sim.py --only crop', '敢不敢'),
    ('潮汐', 'sim.py --only tide', '路窄'),
    ('呼吸', 'sim.py --only breath', '另一套能源'),
    ('资质', 'sim.py --only fate', '看见门'),
    ('关卡', 'sim.py --only gate', '七项'),
    ('晋身', 'sim.py --only ascend', '盘子从来没变大'),
    ('解析', os.path.join('mind', 'parse.py') + ' --demo', '总计'),
    ('活着', 'verify_alive.py --no-regress', '通过'),
]


def run(path, verbose):
    parts = path.split()
    cmd = [PY, os.path.join(ROOT, parts[0])] + parts[1:]
    p = subprocess.run(cmd, cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    return p.returncode, out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('-')]
    verbose = '-v' in sys.argv
    picked = [j for j in JOBS if not args or any(a in j[1] for a in args)]

    bad = 0
    for name, path, key in picked:
        code, out = run(path, verbose)
        if verbose:
            print(out)
            continue
        # 摘出结论行
        hits = [ln.strip() for ln in out.splitlines()
                if key in ln or ('验收' in ln) or ('五条：' in ln) or ('自给率' in ln)]
        mark = '✗' if (code != 0 or '[FAIL]' in out or '[不过]' in out) else '✓'
        if mark == '✗':
            bad += 1
        print('%s %-8s %s' % (mark, name, hits[0] if hits else '(无结论行)'))
        for h in hits[1:3]:
            print('           ' + h)

    print()
    print('  %d 项里 %d 项有错。' % (len(picked), bad) if bad else '  全部通过。')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())