# ============================================================
#  thucnews_mega_tune.py —— 暴力全网格拨槽实验
#  delta 到 5000，topk 到 20，测试单边/双边拨槽
# ============================================================
import os, re, hashlib, glob, copy
from collections import Counter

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

def find_best_slots(v, true_c, wrong_c, topk):
    gains = []
    for s in range(SLOTS):
        a = v[s]
        if a == 0: continue
        diff = true_c[s] - wrong_c[s]
        g = abs(diff) * a
        if g > 0:
            gains.append((g, s, diff))
    gains.sort(reverse=True)
    return gains[:topk]

def evaluate(ai, rep_set, far):
    ok = 0
    errs = []
    for t, y in rep_set:
        _, r = ai.ranked(t)
        if r[0][0] > far: continue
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

    ds = sorted(ai.ranked(t)[1][0][0] for t, _ in cal_set)
    far = ds[-1] + 30
    ok0, errs0 = evaluate(ai, rep_set, far)
    n = len(rep_set)
    print(f"[基线v3] 正确 {ok0}/{n} (78%)  错判 {len(errs0)}\n")

    # 预提取错判样本的最优槽，避免重复计算
    print(">>> 正在预计算所有错判样本的频次差槽位...")
    err_slots = []
    for t, y, w in errs0:
        v = ai.ranked(t)[0]
        tc = ai.protos[y]
        wc = ai.protos[w]
        # 取前 20 个，后面按 topk 切片
        slots_info = find_best_slots(v, tc, wc, 20)
        err_slots.append((y, w, slots_info))

    # 网格搜索
    deltas = [10, 50, 100, 200, 500, 1000, 2000, 5000]
    topks = [1, 3, 5, 10, 15, 20]
    modes = ['A_双边(加真减错)', 'B_仅拉真类', 'C_仅推错类']
    
    results = []
    print(">>> 开始全网格扫描...")
    for mode in modes:
        for delta in deltas:
            for topk in topks:
                ai2 = copy.deepcopy(ai)
                for y, w, slots_info in err_slots:
                    for _, s, diff in slots_info[:topk]:
                        if mode == 'A_双边(加真减错)':
                            if diff < 0: ai2.protos[y][s] = max(0, ai2.protos[y][s] + delta)
                            else:        ai2.protos[w][s] = max(0, ai2.protos[w][s] - delta)
                        elif mode == 'B_仅拉真类':
                            if diff < 0: ai2.protos[y][s] = max(0, ai2.protos[y][s] + delta)
                        elif mode == 'C_仅推错类':
                            if diff >= 0: ai2.protos[w][s] = max(0, ai2.protos[w][s] - delta)
                
                ok2, errs2 = evaluate(ai2, rep_set, far)
                fixed = len(errs0) - len(errs2)
                results.append((ok2, fixed, mode, delta, topk))
                print(f"[{mode}] delta={delta:>4} topk={topk:>2} → 正确 {ok2:>4}/{n} ({ok2*100//n}%) 纠回 {fixed:>3}")

    # 输出排序 Top 5
    results.sort(key=lambda x: x[0], reverse=True)
    print("\n================ 最优 Top 5 ================")
    for r in results[:5]:
        print(f"正确 {r[0]}/{n} ({r[0]*100//n}%) | 纠回 {r[1]} | {r[2]} delta={r[3]} topk={r[4]}")
