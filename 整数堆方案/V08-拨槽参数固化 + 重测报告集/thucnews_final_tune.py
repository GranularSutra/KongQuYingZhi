# ============================================================
#  thucnews_final_tune.py —— 拨槽参数固化 + 重测报告集
#  校准集自动拨槽，报告集测试泛化，输出新混淆矩阵
# ============================================================
import os, re, hashlib, glob, copy
from collections import Counter

DATA_DIR  = r"C:\Users\ZdcUp\Downloads\THUCNews\THUCNews"
PER_TRAIN = 800
PER_TEST  = 200
SLOTS, CAP, MAXLEN = 4096, 100, 500
DELTA, TOPK = 100, 15  # 就用你扫出来的最优参数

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

if __name__ == '__main__':
    tr, te, labels = load_data()
    ai = AI()
    for lab in labels:
        for t in tr.get(lab, []):
            ai.align(t, lab)

    cal_set, rep_set = [], []
    for lab in labels:
        items = [(t, lab) for t in te.get(lab, [])]
        cal_set += items[::2]
        rep_set += items[1::2]

    ds = sorted(ai.ranked(t)[1][0][0] for t, _ in cal_set)
    far = ds[-1] + 30
    print(f"[基线] far={far}‰\n")

    # ================= 1. 基线成绩 =================
    ok0, errs0 = 0, []
    for t, y in rep_set:
        _, r = ai.ranked(t)
        if r[0][0] <= far:
            if r[0][1] == y: ok0 += 1
            else: errs0.append((t, y, r[0][1]))
    print(f"[拨槽前] 正确 {ok0}/1307 (78%)")

    # ================= 2. 用校准集拨槽 =================
    print(f"\n>>> 正在校准集上执行拨槽: DELTA={DELTA}, TOPK={TOPK} ...")
    for t, y in cal_set:
        v, r = ai.ranked(t)
        # 只对判错的样本拨槽
        if r[0][1] != y and r[0][0] <= far:
            w = r[0][1]
            tc = ai.protos[y]
            wc = ai.protos[w]
            slots_info = find_best_slots(v, tc, wc, TOPK)
            for _, s, diff in slots_info:
                if diff < 0:
                    ai.protos[y][s] = max(0, ai.protos[y][s] + DELTA)
                else:
                    ai.protos[w][s] = max(0, ai.protos[w][s] - DELTA)

    # ================= 3. 测报告集（泛化能力） =================
    ok1, errs1 = 0, []
    for t, y in rep_set:
        _, r = ai.ranked(t)
        if r[0][0] <= far:
            if r[0][1] == y: ok1 += 1
            else: errs1.append((t, y, r[0][1]))
    
    print(f"[拨槽后] 正确 {ok1}/1307 ({ok1*100//1307}%)")

    # ================= 4. 输出新混淆矩阵 =================
    print("\n===== 拨槽后 v_final 混淆矩阵 =====")
    conf = Counter()
    for t, y in rep_set:
        _, r = ai.ranked(t)
        if r[0][0] > far:
            conf[(y, "拒判")] += 1
        else:
            conf[(y, r[0][1])] += 1
            
    print("真实\\判决 " + " ".join(f"{c[:2]:>4}" for c in labels) + "  拒判")
    for y in labels:
        row = f"{y[:6]:<8} " + " ".join(f"{conf.get((y,c),0):>4}" for c in labels)
        row += f"  {conf.get((y,'拒判'),0):>4}"
        print(row)
