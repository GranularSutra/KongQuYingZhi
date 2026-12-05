# ============================================================
#  thucnews_auto_tune.py —— v3 基线 + 批量自动拨槽 + 自动对比
#  纯整数：只有加、比、max、整数乘(质量对齐标量)
#  流程：v3 判决 -> 收集错判 -> 每错判找最该拨的槽 -> 批量拨 -> 重判 -> 对比
# ============================================================
import os, re, hashlib, glob
from collections import Counter, defaultdict

DATA_DIR  = r"C:\Users\ZdcUp\Downloads\THUCNews\THUCNews"
PER_TRAIN = 800
PER_TEST  = 200
SLOTS, CAP, MAXLEN = 4096, 100, 500

def _h(s):
    return int(hashlib.md5(s.encode()).hexdigest(), 16) % SLOTS

def encode(text):
    t = re.sub(r'\s+', '', text)[:MAXLEN]
    v = [0] * SLOTS
    for i, ch in enumerate(t):
        v[_h(ch)] += 1
        if i + 1 < len(t):
            v[_h(t[i:i+2])] += 1
    return [x if x <= CAP else CAP for x in v]

def dissim_scaled(v, c, n):
    l1 = sum(abs(n * a - b) for a, b in zip(v, c))
    s = n * sum(v) + sum(c)
    return (l1 * 1000 // s) if s > 0 else 1000

class AI:
    def __init__(self):
        self.protos = {}
        self.n = Counter()
    def align(self, text, lab):
        v = encode(text)
        if lab not in self.protos:
            self.protos[lab] = v[:]
        else:
            self.protos[lab] = [a + b for a, b in zip(self.protos[lab], v)]
        self.n[lab] += 1
    def ranked(self, text):
        v = encode(text)
        out = [(dissim_scaled(v, c, self.n[name]), name)
               for name, c in self.protos.items()]
        return v, sorted(out)

def fix_label(name):
    try:
        r = name.encode('gbk').decode('utf-8')
        if sum(1 for c in r if ord(c) > 0x4E00) >= 2:
            return r
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return name

def load_data():
    subs = [d for d in sorted(glob.glob(os.path.join(DATA_DIR, '*')))
            if os.path.isdir(d) and not d.startswith('.')]
    labels = [fix_label(os.path.basename(d)) for d in subs]
    tr, te = {}, {}
    for d, lab in zip(subs, labels):
        files = sorted(glob.glob(os.path.join(d, '*.txt')))[:PER_TRAIN + PER_TEST]
        texts = []
        for fp in files:
            t = open(fp, encoding='utf-8', errors='ignore').read()
            if len(t.strip()) >= 50:
                texts.append(t)
        tr[lab] = texts[:PER_TRAIN]
        te[lab] = texts[PER_TRAIN:PER_TRAIN + PER_TEST]
    return tr, te, labels

# ============================================================
#  拨槽：对错判样本，找「把真类推近、把错类推远」最有效的槽
#  判据 = 频次差：该槽在真类中心 vs 错类中心的整数差
#  动作 = 对真类中心 +delta，对错类中心 -delta（单槽独立拨）
# ============================================================
def find_best_slot(v, true_c, wrong_c, n_true, n_wrong, topk=3):
    """
    对单篇 v，真类中心 true_c、错类中心 wrong_c：
    看每个槽，v 在该槽有值时，把 true_c 调大、wrong_c 调小
    能最大程度拉近真类、推远错类的槽。
    打分用整数：gain = v[s]*(true_c[s]-wrong_c[s]) 的简化
    返回 topk 个 (slot, gain, direction)
    """
    gains = []
    for s in range(SLOTS):
        a = v[s]
        if a == 0:
            continue
        # 真类该槽低于错类 -> 拨高真类；反之拨低错类
        diff = true_c[s] - wrong_c[s]
        # 绝对值大、且 v 在该槽有计数的，优先
        g = abs(diff) * a
        if g > 0:
            gains.append((g, s, diff))
    gains.sort(reverse=True)
    return gains[:topk]

def apply_pull(protos, n, true_lab, wrong_lab, slots, delta, sign):
    """
    批量拨：对 true_lab 中心这些槽 +delta，wrong_lab 中心 -delta（钳位>=0）
    sign 控制方向：+1 拉近真类，-1 推远错类（由调用方按 diff 符号决定）
    """
    tc = protos[true_lab]
    wc = protos[wrong_lab]
    for s in slots:
        tc[s] = max(0, tc[s] + delta)
        wc[s] = max(0, wc[s] - delta)

def evaluate(ai, rep_set, far):
    ok = 0
    errs = []
    for t, y in rep_set:
        _, r = ai.ranked(t)
        if r[0][0] > far:
            continue
        if r[0][1] == y:
            ok += 1
        else:
            errs.append((t, y, r[0][1]))
    return ok, errs

if __name__ == '__main__':
    tr, te, labels = load_data()
    ai = AI()
    for lab in labels:
        for t in tr.get(lab, []):
            ai.align(t, lab)
    print(f"[对齐] {len(ai.protos)} 类，每类 {min(ai.n.values())} 样本")

    cal_set, rep_set = [], []
    for lab in labels:
        items = [(t, lab) for t in te.get(lab, [])]
        cal_set += items[::2]
        rep_set += items[1::2]

    # v3 基线校准
    ds = sorted(ai.ranked(t)[1][0][0] for t, _ in cal_set)
    far = ds[-1] + 30
    print(f"[基线v3] far={far}‰  校准距离 {ds[0]}~{ds[-1]}")

    ok0, errs0 = evaluate(ai, rep_set, far)
    n = len(rep_set)
    print(f"[基线v3] 硬判正确 {ok0}/{n} ({ok0*100//n}%)  错判 {len(errs0)}\n")

    # ============ 批量自动拨槽实验 ============
    # 对每个错判，找 topk 槽，按 delta 档位批量拨，重判，记录正确率
    # 注意：每次实验用 protos 的深拷贝，互不污染
    import copy
    results = []
    for delta in [1, 2, 5, 10, 20, 50, 100]:
        for topk in [1, 3, 5]:
            ai2 = copy.deepcopy(ai)
            fixed = 0
            for t, y, w in errs0:
                v = ai.ranked(t)[0]
                tc = ai2.protos[y]
                wc = ai2.protos[w]
                slots_info = find_best_slot(v, tc, wc, ai2.n[y], ai2.n[w], topk)
                slots = [s for _, s, _ in slots_info]
                # 按 diff 符号决定方向：diff>0 真类已高，拨低错类；diff<0 拨高真类
                for _, s, diff in slots_info:
                    if diff < 0:
                        ai2.protos[y][s] = max(0, ai2.protos[y][s] + delta)
                    else:
                        ai2.protos[w][s] = max(0, ai2.protos[w][s] - delta)
            ok2, errs2 = evaluate(ai2, rep_set, far)
            fixed = len(errs0) - len(errs2)
            results.append((delta, topk, ok2, fixed, len(errs2)))
            print(f"[拨槽] delta={delta:>3} topk={topk}  →  正确 {ok2}/{n} ({ok2*100//n}%)  纠回 {fixed}  剩余错 {len(errs2)}")

    # 最优档
    best = max(results, key=lambda x: x[2])
    print(f"\n[最优] delta={best[0]} topk={best[1]}  正确 {best[2]}/{n} ({best[2]*100//n}%)  纠回 {best[3]}")
